"""Verify the complete output head without changing official generation logic."""
from pathlib import Path
import json
import os
import time
from vllm.v1.worker.gpu_worker import Worker


class VerifiedWorker(Worker):
    def init_device(self):
        reservation = os.environ.get('LOOPAI_JUDGER_RESERVATION_RPC')
        if reservation:
            folder = Path(reservation)
            (folder/'release-request').touch()
            deadline = time.monotonic()+60
            while not (folder/'released').exists():
                if time.monotonic()>deadline:
                    raise TimeoutError('Judger GPU reservation did not acknowledge CUDA initialization')
                time.sleep(.05)
        super().init_device()

    def verify_output_head(self, model_path):
        import torch
        from safetensors import safe_open
        folder=Path(model_path);index=folder/'model.safetensors.index.json'
        weights=json.loads(index.read_text())['weight_map'] if index.exists() else {}
        tensor_file=folder/weights.get('lm_head.weight','model.safetensors')
        actual=self.model_runner.get_model().lm_head.weight
        with safe_open(tensor_file,framework='pt',device='cpu') as source:
            expected=source.get_slice('lm_head.weight');shape=expected.get_shape()
            if list(actual.shape)!=shape:raise RuntimeError('This preset requires a complete single-GPU output head')
            for start in range(0,shape[0],2048):
                if not torch.equal(actual[start:start+2048].detach().cpu(),expected[start:start+2048].to(actual.dtype)):
                    raise RuntimeError('Loaded lm_head does not match the checkpoint')
        return dict(status='passed',model=model_path,full_lm_head_verified=True,shape=shape)
