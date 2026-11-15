"""Full-parameter Qwen3 completion SFT with FP32 FSDP/Adam states and BF16 compute.

Only target positions are projected to vocabulary logits. This is exactly masked
causal CE, without allocating 32k x vocabulary prompt logits. Microbatch size 1
means no padding, and the real endoftext target is always supervised.
"""
import argparse
from functools import partial
import json
import math
import os
from pathlib import Path
import random
import time

import pyarrow.parquet as pq
import torch
import torch.distributed as dist
from torch.distributed.fsdp import FullyShardedDataParallel as FSDP, MixedPrecision, ShardingStrategy, StateDictType, FullStateDictConfig
from torch.distributed.fsdp.wrap import transformer_auto_wrap_policy
from torch.distributed.algorithms._checkpoint.checkpoint_wrapper import apply_activation_checkpointing, checkpoint_wrapper, CheckpointImpl
from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup
from transformers.models.qwen3.modeling_qwen3 import Qwen3DecoderLayer
from artifacts import write_json, sha256
from save_resume import save_resume_state


def target_inputs(row, device):
    ids = torch.tensor(row["input_ids"], dtype=torch.long, device=device)[None, :]
    start = row["prompt_length"]
    # Logit at p-1 predicts token p. Last target is the real EOS, including when
    # tokenizer.pad_token_id == tokenizer.eos_token_id.
    positions = torch.arange(start - 1, ids.shape[1] - 1, device=device)
    targets = ids[:, start:]
    return ids, positions, targets


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text())
    rank, world = int(os.environ["RANK"]), int(os.environ["WORLD_SIZE"])
    local_rank = int(os.environ["LOCAL_RANK"])
    torch.cuda.set_device(local_rank)
    dist.init_process_group("nccl")
    device = torch.device("cuda", local_rank)
    torch.manual_seed(cfg["seed"])
    random.seed(cfg["seed"])
    torch.set_num_threads(4)
    torch.backends.cuda.matmul.allow_tf32 = True
    out = Path(cfg["output_dir"])
    if args.smoke:
        out = out.parent / "smoke"
    if rank == 0:
        out.mkdir(parents=True, exist_ok=True)
        write_json(out / "config.json", cfg)
        write_json(out / "status.json", {"state": "loading", "started_at": time.time(), "world_size": world, "config_sha256": sha256(args.config)})
    rows = pq.read_table(cfg["train_file"]).to_pylist()
    expected_rows = cfg.get("expected_rows", len(rows))
    assert len(rows) == expected_rows and cfg["effective_batch_size"] % world == 0
    padding_count = sum(bool(row.get("is_padding", False)) for row in rows)
    real_rows = [index for index, row in enumerate(rows) if not row.get("is_padding", False)]
    assert padding_count == cfg.get("padding_rows", padding_count)
    assert len(real_rows) > 0
    assert sha256(cfg["train_file"]) == cfg["train_sha256"]
    for row in rows:
        assert row["input_ids"][-1] == 151643
        assert 0 < row["prompt_length"] < len(row["input_ids"])
    tokenizer = AutoTokenizer.from_pretrained(cfg["model"])
    assert tokenizer.eos_token_id == 151643
    model = AutoModelForCausalLM.from_pretrained(cfg["model"], dtype=torch.bfloat16, attn_implementation="sdpa")
    assert model.config.attention_dropout == cfg["attention_dropout"] == 0.0
    model.config.use_cache = False
    model.config.eos_token_id = 151643
    model.config.pad_token_id = 151643
    model.generation_config.eos_token_id = 151643
    model.generation_config.pad_token_id = 151643
    model.float()  # FP32 master weights and FP32 Adam moments; FSDP casts compute.
    fsdp = FSDP(model, auto_wrap_policy=partial(transformer_auto_wrap_policy, transformer_layer_cls={Qwen3DecoderLayer}),
                mixed_precision=MixedPrecision(param_dtype=torch.bfloat16, reduce_dtype=torch.float32, buffer_dtype=torch.bfloat16),
                sharding_strategy=ShardingStrategy.FULL_SHARD, device_id=device,
                limit_all_gathers=True, use_orig_params=True, sync_module_states=True)
    apply_activation_checkpointing(fsdp, checkpoint_wrapper_fn=partial(checkpoint_wrapper, checkpoint_impl=CheckpointImpl.NO_REENTRANT),
                                   check_fn=lambda m: isinstance(m, Qwen3DecoderLayer))
    optimizer = torch.optim.AdamW(fsdp.parameters(), lr=cfg["learning_rate"], betas=tuple(cfg["betas"]),
                                 weight_decay=cfg["weight_decay"], fused=True)
    batch_size = cfg["effective_batch_size"]
    assert world == cfg["world_size"] and batch_size % world == 0
    assert len(rows) % world == 0 and len(real_rows) >= batch_size
    steps_per_epoch = math.ceil(len(rows) / batch_size)
    total_steps = steps_per_epoch * cfg["epochs"]
    start_epoch = int(cfg["start_epoch"])
    scheduler_steps = steps_per_epoch * (cfg["epochs"] - start_epoch)
    scheduler = get_cosine_schedule_with_warmup(optimizer, math.ceil(scheduler_steps * cfg["warmup_ratio"]), scheduler_steps)
    start_time, step = time.time(), start_epoch * steps_per_epoch
    fsdp.train()
    for epoch in range(start_epoch, cfg["epochs"]):
        order = list(range(len(rows)))
        random.Random(cfg["seed"] + epoch).shuffle(order)
        # Locally bucket lengths to avoid long-row stragglers across ranks.
        width = cfg["effective_batch_size"] * 8
        order = [j for i in range(0, len(order), width) for j in sorted(order[i:i+width], key=lambda k: len(rows[k]["input_ids"]), reverse=True)]
        if args.smoke:
            longest = sorted(real_rows, key=lambda k: len(rows[k]["input_ids"]), reverse=True)[:batch_size]
            # Repeat the long batch after Adam states exist to check two-GPU memory.
            order = longest + longest
        for offset in range(0, len(order), batch_size):
            optimizer.zero_grad(set_to_none=True)
            batch_indices = order[offset:offset + batch_size]
            microsteps = len(batch_indices) // world
            actual_examples = sum(not rows[j].get("is_padding", False) for j in batch_indices)
            assert actual_examples
            # FSDP averages across ranks. Normalize by the real global batch
            # so a short final update still averages all (and only) real rows.
            loss_divisor = actual_examples / world
            loss_sum = torch.zeros((), device=device)
            token_sum = torch.zeros((), device=device)
            step_start = time.time()
            for j in range(microsteps):
                row = rows[batch_indices[j * world + rank]]
                ids, positions, targets = target_inputs(row, device)
                with torch.autocast("cuda", dtype=torch.bfloat16):
                    logits = fsdp(input_ids=ids, use_cache=False, logits_to_keep=positions).logits
                    if row.get("is_padding", False):
                        # Keep every rank in the same FSDP backward collective,
                        # but make alignment rows contribute exactly zero
                        # gradient and zero reported loss/tokens.
                        loss = logits.float().sum() * 0.0
                    else:
                        loss = torch.nn.functional.cross_entropy(logits.float().reshape(-1, logits.shape[-1]), targets.reshape(-1))
                assert torch.isfinite(loss), (rank, row["sample_id"], loss)
                (loss / loss_divisor).backward()
                if not row.get("is_padding", False):
                    loss_sum += loss.detach() / loss_divisor
                    token_sum += ids.numel()
                del logits, loss, ids, positions, targets
            grad = fsdp.clip_grad_norm_(cfg["max_grad_norm"])
            assert torch.isfinite(grad), grad
            optimizer.step()
            scheduler.step()
            step += 1
            dist.all_reduce(loss_sum)
            dist.all_reduce(token_sum)
            if rank == 0:
                metric = {"step": step, "epoch": epoch + (offset + len(batch_indices))/len(rows), "loss": loss_sum.item()/world,
                          "grad_norm": grad.item(), "lr": scheduler.get_last_lr()[0], "step_seconds": time.time() - step_start,
                          "tokens": token_sum.item(), "examples": actual_examples, "padding_rows": padding_count,
                          "elapsed_seconds": time.time() - start_time,
                          "max_memory_gb_rank0": torch.cuda.max_memory_allocated() / 1024**3}
                with (out / "metrics.jsonl").open("a") as f:
                    f.write(json.dumps(metric) + "\n")
                print(json.dumps(metric), flush=True)
                write_json(out / "status.json", {"state": "training", **metric, "total_steps": total_steps})
        if args.smoke:
            if rank == 0:
                write_json(out / "status.json", {"state": "completed", "steps": step, "includes_longest_rows": True, "eos_supervised": True})
            break
        # Export each epoch for downstream evaluation.
        dist.barrier()
        with FSDP.state_dict_type(fsdp, StateDictType.FULL_STATE_DICT, FullStateDictConfig(offload_to_cpu=True, rank0_only=True)):
            state = fsdp.state_dict()
        if rank == 0:
            checkpoint = out / f"epoch-{epoch + 1}"
            state = {k: v.to(torch.bfloat16) for k, v in state.items()}
            model.save_pretrained(checkpoint, state_dict=state, max_shard_size="4GB")
            tokenizer.save_pretrained(checkpoint)
            write_json(checkpoint / "training_metadata.json", {"epoch": epoch + 1, "step": step, "config": cfg, "eos_supervised": True})
            print("CHECKPOINT_SAVED", checkpoint, flush=True)
        del state
        dist.barrier()
        if epoch + 1 == cfg["epochs"]:
            save_resume_state(fsdp, optimizer, scheduler, out / f"epoch-{epoch + 1}",
                              rank, world, epoch + 1, step, device)
            dist.barrier()
            if rank == 0:
                write_json(out / f"epoch-{epoch + 1}" / "resume_complete.json",
                           {"status": "complete", "world_size": world, "epoch": epoch + 1,
                            "global_step": step, "fp32_weights_and_adam_saved": True,
                            "files": {f"resume_state_rank{r}.pt": (out / f"epoch-{epoch + 1}" / f"resume_state_rank{r}.pt").stat().st_size for r in range(world)}})
            dist.barrier()
    if rank == 0 and not args.smoke:
        write_json(out / "status.json", {"state": "completed", "step": step, "elapsed_seconds": time.time()-start_time,
                                         "final_model": str(out / f"epoch-{cfg['epochs']}"), "config": cfg})
    dist.destroy_process_group()


if __name__ == "__main__":
    main()
