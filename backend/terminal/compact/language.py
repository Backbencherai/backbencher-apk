"""FinBERT and MiniLM as ONNX files, in place of PyTorch. The files are checked against a known hash.

FinBERT is the 16-bit file: it gives the same answers as the original. The 8-bit file is half the size, but it
changed the label of one real headline in five."""
from __future__ import annotations

import hashlib
import os
from collections.abc import Iterator
from contextlib import contextmanager

import numpy as np
import requests

HUB = "https://huggingface.co/{repo}/resolve/{rev}/{file}"
FINBERT = {"repo": "Xenova/finbert", "rev": "8f269abebfdd9009d7d9b5e96af7e5c6bfe50b20", "files": {"onnx/model_fp16.onnx": "b1a3281da4b0978f4ffcf474152f7d8975419504ceeee26fd165a82239cec6a2", "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"}}
MINILM = {"repo": "Xenova/all-MiniLM-L6-v2", "rev": "751bff37182d3f1213fa05d7196b954e230abad9", "files": {"onnx/model_fp16.onnx": "2cdb5e58291813b6d6e248ed69010100246821a367fa17b1b81ae9483744533d", "tokenizer.json": "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0"}}
LABELS = ("positive", "negative", "neutral")  # id2label of ProsusAI/finbert


@contextmanager
def _file(spec: dict, name: str) -> Iterator[str]:
    """Path of a downloaded file held in memory. Not in /tmp: Vercel unpacks Python packages there and leaves too little
    room. Loading from a path also takes half the memory that loading from bytes does."""
    fd, h = os.memfd_create(name.rsplit("/", 1)[-1]), hashlib.sha256()
    try:
        with requests.get(HUB.format(file=name, **spec), stream=True, timeout=(10, 60)) as r, os.fdopen(os.dup(fd), "wb") as f:
            r.raise_for_status()
            for b in r.iter_content(1 << 20):
                h.update(b)
                f.write(b)
        if h.hexdigest() != spec["files"][name]:
            raise RuntimeError(f"{name} is not the expected version")
        yield f"/proc/self/fd/{fd}"
    finally:
        os.close(fd)


class OnnxModel:
    def __init__(self, spec: dict, max_length: int):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        model, vocab = spec["files"]
        with _file(spec, vocab) as p:
            self.tok = Tokenizer.from_file(p)
        self.tok.enable_truncation(max_length)
        self.tok.enable_padding()
        o = ort.SessionOptions()
        o.log_severity_level = 3
        o.enable_cpu_mem_arena = False  # the arena keeps 600 MB that is only needed for an instant
        with _file(spec, model) as p:
            self.net = ort.InferenceSession(p, o, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.net.get_inputs()}

    def run(self, texts: list[str]) -> tuple[np.ndarray, np.ndarray]:
        e = self.tok.encode_batch(texts)
        mask = np.array([x.attention_mask for x in e], dtype=np.int64)
        feed = {"input_ids": np.array([x.ids for x in e], dtype=np.int64), "attention_mask": mask, "token_type_ids": np.array([x.type_ids for x in e], dtype=np.int64)}
        return self.net.run(None, {k: v for k, v in feed.items() if k in self.inputs})[0], mask


class FinBert(OnnxModel):
    def __init__(self):
        super().__init__(FINBERT, 256)

    def probabilities(self, texts: list[str]) -> list[dict]:
        z, _ = self.run(texts)
        p = np.exp(z - z.max(-1, keepdims=True))
        p /= p.sum(-1, keepdims=True)
        return [dict(zip(LABELS, map(float, r), strict=True)) for r in p]


class MiniLm(OnnxModel):
    def __init__(self):
        super().__init__(MINILM, 128)

    def encode(self, texts: list[str], **_) -> np.ndarray:
        out = []
        for i in range(0, len(texts), 32):
            h, mask = self.run(texts[i:i + 32])
            v = (h * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
            out.append(v / np.linalg.norm(v, axis=1, keepdims=True))
        return np.concatenate(out)
