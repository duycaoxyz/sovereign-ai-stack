"""Sandboxed async coding-agent runtime guard with concurrency caps, command policy, and JSONL audit log.

Models the runtime boundary enforced on autonomous engineering sessions:
- Hard cap on concurrent active sessions (default: 4) to prevent host resource exhaustion.
- Command policy denylist blocking destructive filesystem ops, secret reads, and remote pipe-to-shell.
- Immutable JSONL audit trail of every admitted, rejected, and completed session.
"""
from __future__ import annotations

import dataclasses
import json
import pathlib
import re
import threading
import time
from typing import Any

BLOCKED_COMMAND_PATTERNS = (
    re.compile(r"\brm\s+-[rf]{1,2}\s+/(?:\s|$)", re.I),
    re.compile(r"\b(?:curl|wget)\b.*\|\s*(?:sh|bash)\b", re.I),
    re.compile(r"/etc/agent/secrets|\.env\b|id_rsa|credentials\.json", re.I),
    re.compile(r"\bmkfs\.|\bdd\s+if=", re.I),
)


@dataclasses.dataclass
class AgentSession:
    session_id: str
    principal: str
    repo: str
    started_at: float
    status: str = "running"


class AgentRuntimeGuard:
    def __init__(
        self,
        max_concurrent: int = 4,
        audit_log_path: pathlib.Path | None = None,
    ) -> None:
        self.max_concurrent = max_concurrent
        self.audit_log_path = audit_log_path
        self._lock = threading.Lock()
        self._active: dict[str, AgentSession] = {}

    def _audit(self, event: str, **fields: Any) -> None:
        if self.audit_log_path is None:
            return
        self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"ts": int(time.time()), "event": event, **fields}
        with self.audit_log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, sort_keys=True) + "\n")

    def check_command(self, cmd: str) -> tuple[bool, str]:
        for pat in BLOCKED_COMMAND_PATTERNS:
            if pat.search(cmd):
                return False, f"blocked by policy: {pat.pattern}"
        return True, "ok"

    def admit(self, session_id: str, principal: str, repo: str, now: float | None = None) -> tuple[bool, str]:
        t = time.monotonic() if now is None else now
        with self._lock:
            if session_id in self._active:
                return False, "duplicate session_id"
            if len(self._active) >= self.max_concurrent:
                self._audit("admit_denied", session_id=session_id, principal=principal, reason="max_concurrent")
                return False, f"concurrency limit reached ({self.max_concurrent})"
            self._active[session_id] = AgentSession(session_id=session_id, principal=principal, repo=repo, started_at=t)
            self._audit("session_started", session_id=session_id, principal=principal, repo=repo)
            return True, "ok"

    def finish(self, session_id: str, status: str = "completed") -> bool:
        with self._lock:
            sess = self._active.pop(session_id, None)
            if sess is None:
                return False
            self._audit("session_finished", session_id=session_id, principal=sess.principal, status=status)
            return True

    def active_count(self) -> int:
        with self._lock:
            return len(self._active)
