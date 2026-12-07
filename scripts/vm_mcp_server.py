"""Sanitized reference implementation of a per-VM Remote MCP server (Streamable HTTP + OAuth 2.1).

Lets each team member connect the AI client of their choice (Claude, Grokbot, Gemini Custom
Connected Apps, Cursor) to a specific VM over HTTPS with:
- RFC 9728 /.well-known/oauth-protected-resource discovery
- Bearer token + per-owner scope check (read-only vs scoped-write)
- Symlink-resolved realpath confinement + secret denylist on every tool call
"""
from __future__ import annotations

import dataclasses
import json
import os
import pathlib
from typing import Any

from mcp_security import is_path_allowed


@dataclasses.dataclass(frozen=True)
class Principal:
    subject: str
    scopes: frozenset[str]


class VmMcpServer:
    def __init__(
        self,
        vm_name: str,
        public_origin: str,
        allowed_roots: list[pathlib.Path],
        tokens: dict[str, Principal],
    ) -> None:
        self.vm_name = vm_name
        self.public_origin = public_origin.rstrip("/")
        self.allowed_roots = allowed_roots
        self.tokens = tokens

    def protected_resource_metadata(self) -> dict[str, Any]:
        return {
            "resource": f"{self.public_origin}/mcp",
            "authorization_servers": [self.public_origin],
            "scopes_supported": ["vm:read", "vm:write"],
            "bearer_methods_supported": ["header"],
        }

    def authenticate(self, auth_header: str | None) -> Principal | None:
        if not auth_header or not auth_header.startswith("Bearer "):
            return None
        token = auth_header.removeprefix("Bearer ").strip()
        return self.tokens.get(token)

    def handle_jsonrpc(self, payload: dict[str, Any], principal: Principal) -> dict[str, Any]:
        req_id = payload.get("id")
        method = payload.get("method", "")
        params = payload.get("params") or {}

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2025-03-26",
                    "serverInfo": {"name": f"{self.vm_name}-mcp", "version": "1.0.0"},
                    "capabilities": {"tools": {}},
                },
            }

        if method == "tools/list":
            tools = [
                {
                    "name": "read_file",
                    "description": "Read a text file inside allowed VM workspace roots (secrets denied).",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}},
                        "required": ["path"],
                    },
                },
                {
                    "name": "list_dir",
                    "description": "List entries in an allowed VM directory.",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}},
                        "required": ["path"],
                    },
                },
            ]
            if "vm:write" in principal.scopes:
                tools.append(
                    {
                        "name": "append_note",
                        "description": "Append a timestamped note to an allowed handoff file (requires vm:write).",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "path": {"type": "string"},
                                "text": {"type": "string"},
                            },
                            "required": ["path", "text"],
                        },
                    }
                )
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools}}

        if method == "tools/call":
            return self._call_tool(req_id, params.get("name", ""), params.get("arguments") or {}, principal)

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def _call_tool(
        self,
        req_id: Any,
        name: str,
        args: dict[str, Any],
        principal: Principal,
    ) -> dict[str, Any]:
        target = args.get("path", "")
        ok, reason = is_path_allowed(target, self.allowed_roots)
        if not ok:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32003, "message": f"Access denied: {reason}"},
            }

        p = pathlib.Path(os.path.realpath(target))
        if name == "read_file":
            if not p.is_file():
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32004, "message": "File not found"}}
            content = p.read_text(encoding="utf-8", errors="replace")[:32000]
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": content}]}}

        if name == "list_dir":
            if not p.is_dir():
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32004, "message": "Directory not found"}}
            entries = sorted(e.name for e in p.iterdir() if not e.name.startswith(".env"))
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(entries)}]}}

        if name == "append_note":
            if "vm:write" not in principal.scopes:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32003, "message": "vm:write scope required"}}
            with p.open("a", encoding="utf-8") as f:
                f.write(f"\n[{principal.subject}] {args.get('text', '')}\n")
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": "appended"}]}}

        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}
