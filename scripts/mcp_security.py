"""OAuth 2.1 PKCE (S256) verification and realpath secret-denylist guard for remote MCP servers.

Enforces two fail-closed security invariants:
1. PKCE S256 constant-time code_verifier verification (no plain-method downgrade).
2. Symlink-resolved realpath confinement inside allowed roots with explicit secret path denylist.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import pathlib
import re
from typing import Sequence

SECRET_PATTERNS = (
    re.compile(r"(^|/)\.env(\.|$)", re.IGNORECASE),
    re.compile(r"(^|/)secrets(/|$)", re.IGNORECASE),
    re.compile(r"(^|/)\.ssh(/|$)", re.IGNORECASE),
    re.compile(r"\.(pem|key|p12|pfx|crt)$", re.IGNORECASE),
    re.compile(r"(credentials|token|auth)\.json$", re.IGNORECASE),
)


def compute_s256_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def verify_pkce_s256(code_verifier: str, expected_challenge: str) -> bool:
    if not (43 <= len(code_verifier) <= 128):
        return False
    actual = compute_s256_challenge(code_verifier)
    return hmac.compare_digest(actual, expected_challenge)


def is_path_allowed(target: str | os.PathLike[str], allowed_roots: Sequence[str | os.PathLike[str]]) -> tuple[bool, str]:
    """Resolve symlinks via realpath, enforce root confinement, and reject secret patterns."""
    resolved = pathlib.Path(os.path.realpath(target))
    resolved_str = resolved.as_posix()

    for pat in SECRET_PATTERNS:
        if pat.search(resolved_str):
            return False, f"denied by secret pattern: {pat.pattern}"

    for root in allowed_roots:
        root_resolved = pathlib.Path(os.path.realpath(root))
        try:
            resolved.relative_to(root_resolved)
            return True, "ok"
        except ValueError:
            continue

    return False, "outside allowed roots"
