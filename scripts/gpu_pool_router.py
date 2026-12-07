"""Multi-slot GPU worker pool router with circuit breaking and least-loaded dispatch.

Models the single-card replica routing pattern used for local coding agents and parallel subagents:
- Never splits one model across slow eGPU links; routes each request to one healthy single-card worker.
- Opens a temporary circuit breaker on consecutive upstream failures so failed cards drain cleanly.
"""
from __future__ import annotations

import dataclasses
import threading
import time
from typing import Iterable


@dataclasses.dataclass
class WorkerState:
    name: str
    base_url: str
    max_slots: int
    in_flight: int = 0
    consecutive_failures: int = 0
    circuit_open_until: float = 0.0
    total_requests: int = 0
    total_errors: int = 0


class GpuPoolRouter:
    def __init__(
        self,
        workers: Iterable[tuple[str, str, int]],
        failure_threshold: int = 3,
        cooldown_seconds: float = 30.0,
    ) -> None:
        self._lock = threading.Lock()
        self._workers = [WorkerState(name=n, base_url=u.rstrip("/"), max_slots=s) for n, u, s in workers]
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds

    def acquire(self, now: float | None = None) -> WorkerState | None:
        t = time.monotonic() if now is None else now
        with self._lock:
            eligible = [
                w
                for w in self._workers
                if w.circuit_open_until <= t and w.in_flight < w.max_slots
            ]
            if not eligible:
                return None
            # Least-loaded by utilization ratio, tie-broken by lowest total_requests
            chosen = min(eligible, key=lambda w: (w.in_flight / max(w.max_slots, 1), w.total_requests))
            chosen.in_flight += 1
            chosen.total_requests += 1
            return chosen

    def release(self, worker_name: str, ok: bool, now: float | None = None) -> None:
        t = time.monotonic() if now is None else now
        with self._lock:
            for w in self._workers:
                if w.name != worker_name:
                    continue
                w.in_flight = max(0, w.in_flight - 1)
                if ok:
                    w.consecutive_failures = 0
                    w.circuit_open_until = 0.0
                else:
                    w.total_errors += 1
                    w.consecutive_failures += 1
                    if w.consecutive_failures >= self.failure_threshold:
                        w.circuit_open_until = t + self.cooldown_seconds
                return

    def health(self, now: float | None = None) -> dict[str, object]:
        t = time.monotonic() if now is None else now
        with self._lock:
            return {
                "workers": [
                    {
                        "name": w.name,
                        "base_url": w.base_url,
                        "in_flight": w.in_flight,
                        "max_slots": w.max_slots,
                        "circuit_open": w.circuit_open_until > t,
                        "total_requests": w.total_requests,
                        "total_errors": w.total_errors,
                    }
                    for w in self._workers
                ]
            }
