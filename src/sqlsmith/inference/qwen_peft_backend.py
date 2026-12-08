"""Qwen2.5-Coder + LoRA (PEFT) backend: 4-bit NF4 on one NVIDIA GPU.

Matches the frozen N24/N27/N32 inference configuration: greedy decoding, 256 new tokens,
8,192-token prompt cap, NF4 without double quantization, fp16 compute.

Before loading anything, the adapter is verified:
* ``adapter_config.json`` must declare the configured base model;
* ``adapter_model.safetensors`` must match a pinned SHA-256 (no pin => refuse to start).
The hash check proves the bytes match the pin. It cannot prove the pin itself is the approved
release; verify the pin against artifacts/manifests/artifact_registry.json out of band.

Heavy imports are lazy so the package (and CI) never needs torch.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path

from sqlsmith.inference.interfaces import Generation, GenerationError
from sqlsmith.inference.prompt_builder import (
    MAX_NEW_TOKENS,
    PROMPT_CONTEXT_LIMIT,
    extract_sql,
    make_messages,
)


class AdapterVerificationError(RuntimeError):
    pass


def sha256_file(path: Path, chunk: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_adapter(adapter_dir: Path, base_model_id: str, expected_sha256: str) -> str:
    adapter_dir = Path(adapter_dir).resolve(strict=True)
    weights = adapter_dir / "adapter_model.safetensors"
    config = adapter_dir / "adapter_config.json"
    if not weights.is_file() or not config.is_file():
        raise AdapterVerificationError("adapter_model.safetensors / adapter_config.json missing")
    declared = json.loads(config.read_text(encoding="utf-8")).get("base_model_name_or_path")
    if declared != base_model_id:
        raise AdapterVerificationError(
            f"Adapter declares base {declared!r}, configured base is {base_model_id!r}"
        )
    actual = sha256_file(weights)
    if len(expected_sha256) != 64 or actual != expected_sha256:
        raise AdapterVerificationError("Adapter SHA-256 does not match the pinned value")
    return actual


class QwenPeftBackend:
    name = "qwen"

    def __init__(self, model_id: str, adapter_dir: Path, expected_sha256: str):
        self.model_id = model_id
        self.adapter_dir = Path(adapter_dir)
        self._lock = threading.Lock()  # one generation at a time per GPU (N29: serialized on T4)
        self.adapter_sha256 = verify_adapter(self.adapter_dir, model_id, expected_sha256)
        self._load()

    def _load(self) -> None:
        try:
            import torch
            from peft import PeftModel
            from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
        except ImportError as exc:  # pragma: no cover - depends on optional extras
            raise RuntimeError("Install the GPU extras: pip install -e '.[gpu]'") from exc
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA is unavailable; the qwen backend needs an NVIDIA GPU")
        self._torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_id, use_fast=True)
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token
        quant = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=False,
        )
        base = AutoModelForCausalLM.from_pretrained(
            self.model_id,
            quantization_config=quant,
            device_map={"": 0},
            torch_dtype=torch.float16,
            low_cpu_mem_usage=True,
        )
        self.model = PeftModel.from_pretrained(base, str(self.adapter_dir), is_trainable=False)
        self.model.eval()

    @property
    def ready(self) -> bool:
        return getattr(self, "model", None) is not None

    def describe(self) -> dict:
        return {
            "backend": self.name,
            "model_loaded": self.ready,
            "model_id": self.model_id,
            "adapter_sha256": self.adapter_sha256,
        }

    def generate(self, question: str, schema_ddl: str) -> Generation:
        torch = self._torch
        rendered = self.tokenizer.apply_chat_template(
            make_messages(schema_ddl, question), tokenize=False, add_generation_prompt=True
        )
        batch = self.tokenizer(rendered, return_tensors="pt", add_special_tokens=False)
        prompt_tokens = int(batch["input_ids"].shape[-1])
        if prompt_tokens > PROMPT_CONTEXT_LIMIT:
            raise GenerationError("prompt_too_long", "Prompt exceeds the context budget")
        inputs = {
            k: v.to(self.model.device)
            for k, v in batch.items()
            if k in ("input_ids", "attention_mask")
        }
        with self._lock:
            started = time.perf_counter()
            with torch.inference_mode():
                output = self.model.generate(
                    **inputs,
                    max_new_tokens=MAX_NEW_TOKENS,
                    do_sample=False,
                    num_beams=1,
                    pad_token_id=self.tokenizer.eos_token_id,
                )
            torch.cuda.synchronize()
            elapsed = time.perf_counter() - started
        new_tokens = output[0, prompt_tokens:]
        raw = self.tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
        return Generation(
            raw_output=raw,
            sql=extract_sql(raw),
            latency_ms=round(elapsed * 1000, 3),
            prompt_tokens=prompt_tokens,
            output_tokens=int(new_tokens.shape[-1]),
        )
