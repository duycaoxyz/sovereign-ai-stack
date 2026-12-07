#!/usr/bin/env python3
"""Context-depth and multi-slot throughput benchmark harness for OpenAI-compatible LLM servers.

Measures TTFT, prefill tok/s, decode tok/s across configurable prompt depths (e.g. short, 18K, 65K, 115K)
and concurrent multi-slot aggregate decode throughput against llama.cpp, vLLM, or hosted APIs.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import dataclasses
import json
import os
import time
import urllib.request
from typing import Any


@dataclasses.dataclass(frozen=True)
class BenchSample:
    label: str
    prompt_tokens: int
    completion_tokens: int
    ttft_s: float
    total_s: float
    prefill_tps: float
    decode_tps: float


def build_filler_prompt(target_tokens: int) -> str:
    """Deterministic ~4 chars/token synthetic technical prose for reproducible context-depth sweeps."""
    if target_tokens <= 64:
        return "Write a concise Python function implementing reciprocal rank fusion."
    unit = (
        "Telemetry node calibrated at 293.15 K with 15-minute interval logging across facade sensors. "
    )
    repeats = max(1, (target_tokens * 4) // len(unit))
    return (unit * repeats) + "\nSummarise the calibration temperature in one sentence."


def run_single(
    base_url: str,
    model: str,
    api_key: str,
    prompt: str,
    max_tokens: int = 128,
    label: str = "short",
    timeout: float = 180.0,
) -> BenchSample:
    payload = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.0,
            "stream": False,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
    total_s = max(time.monotonic() - t0, 1e-6)

    timings = data.get("timings") or {}
    usage = data.get("usage") or {}
    p_tok = int(timings.get("prompt_n") or usage.get("prompt_tokens") or 0)
    c_tok = int(timings.get("predicted_n") or usage.get("completion_tokens") or 0)
    prefill_ms = float(timings.get("prompt_ms") or 0.0)
    decode_ms = float(timings.get("predicted_ms") or 0.0)

    prefill_tps = (p_tok / (prefill_ms / 1000.0)) if prefill_ms > 0 else (p_tok / total_s)
    decode_tps = (c_tok / (decode_ms / 1000.0)) if decode_ms > 0 else (c_tok / total_s)
    ttft_s = (prefill_ms / 1000.0) if prefill_ms > 0 else total_s

    return BenchSample(
        label=label,
        prompt_tokens=p_tok,
        completion_tokens=c_tok,
        ttft_s=round(ttft_s, 3),
        total_s=round(total_s, 3),
        prefill_tps=round(prefill_tps, 1),
        decode_tps=round(decode_tps, 1),
    )


def run_parallel_slots(
    base_url: str,
    model: str,
    api_key: str,
    slots: int,
    max_tokens: int = 128,
) -> dict[str, Any]:
    prompt = build_filler_prompt(64)
    t0 = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=slots) as pool:
        futs = [
            pool.submit(run_single, base_url, model, api_key, prompt, max_tokens, f"slot-{i+1}")
            for i in range(slots)
        ]
        samples = [f.result() for f in futs]
    wall_s = max(time.monotonic() - t0, 1e-6)
    total_comp = sum(s.completion_tokens for s in samples)
    return {
        "slots": slots,
        "wall_s": round(wall_s, 3),
        "aggregate_decode_tps": round(total_comp / wall_s, 1),
        "per_slot_decode_tps": [s.decode_tps for s in samples],
    }


def format_markdown(samples: list[BenchSample]) -> str:
    lines = [
        "| Depth | Prompt tok | Completion tok | TTFT (s) | Prefill (tok/s) | Decode (tok/s) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for s in samples:
        lines.append(
            f"| {s.label} | {s.prompt_tokens} | {s.completion_tokens} | "
            f"{s.ttft_s:.3f} | {s.prefill_tps:.1f} | {s.decode_tps:.1f} |"
        )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Benchmark llama.cpp / OpenAI-compatible context depth.")
    ap.add_argument("--base-url", default=os.getenv("LLM_BASE_URL", "http://127.0.0.1:8080/v1"))
    ap.add_argument("--model", default=os.getenv("LLM_MODEL", "qwen4-35b-a3b"))
    ap.add_argument("--api-key", default=os.getenv("LLM_API_KEY", "local"))
    ap.add_argument("--depths", default="64,18000,65000,115000")
    ap.add_argument("--slots", type=int, default=2)
    ap.add_argument("--max-tokens", type=int, default=128)
    args = ap.parse_args()

    samples: list[BenchSample] = []
    for raw in args.depths.split(","):
        d = int(raw.strip())
        label = "short" if d <= 256 else f"{d // 1000}K"
        samples.append(
            run_single(args.base_url, args.model, args.api_key, build_filler_prompt(d), args.max_tokens, label)
        )
    print(format_markdown(samples))
    if args.slots > 1:
        agg = run_parallel_slots(args.base_url, args.model, args.api_key, args.slots, args.max_tokens)
        print(f"\nParallel ({agg['slots']} slots): {agg['aggregate_decode_tps']} tok/s aggregate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
