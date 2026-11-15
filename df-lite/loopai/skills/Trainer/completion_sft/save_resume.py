"""Save FP32 parameter shards and Adam/RNG state for future two-GPU continuation."""
import os
import pathlib
import random
import torch


def cpu_tree(value):
    if isinstance(value, torch.Tensor):
        return value.detach().to('cpu', copy=True)
    if isinstance(value, dict):
        return {k: cpu_tree(v) for k, v in value.items()}
    if isinstance(value, list):
        return [cpu_tree(v) for v in value]
    if isinstance(value, tuple):
        return tuple(cpu_tree(v) for v in value)
    return value


def save_resume_state(model, optimizer, scheduler, folder, rank, world, epoch, step, device=None):
    params = {n: cpu_tree(p) for n, p in model.named_parameters()}
    assert all(p.dtype == torch.float32 for p in params.values())
    value = dict(format_version=1, rank=rank, world_size=world, epoch=epoch, global_step=step,
                 fp32_parameter_shards=params,
                 buffers={n: cpu_tree(b) for n, b in model.named_buffers()},
                 optimizer=cpu_tree(optimizer.state_dict()), scheduler=scheduler.state_dict(),
                 torch_rng=torch.get_rng_state(), python_rng=random.getstate(),
                 cuda_rng=torch.cuda.get_rng_state(device) if device is not None else None)
    folder = pathlib.Path(folder)
    target = folder / ('resume_state_rank' + str(rank) + '.pt')
    temp = target.with_suffix('.pt.tmp')
    with temp.open('wb') as f:
        torch.save(value, f)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(target)
    return target
