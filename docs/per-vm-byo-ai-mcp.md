# Per-VM Custom Remote MCP Servers (BYO-AI Team Gateway)

Instead of forcing every teammate onto one vendor UI, each isolated Proxmox VM exposes its own **Remote MCP Server** over HTTPS (Streamable HTTP JSON-RPC + OAuth 2.1 PKCE). Every team member connects the AI client they prefer:

- **Claude Desktop / Claude Code** via Remote MCP connector (OAuth 2.1 PKCE)
- **Grokbot (Voice-to-MCP)** for hands-free spoken task orchestration
- **Gemini Custom Connected Apps** via `/.well-known/oauth-protected-resource` discovery
- **Cursor / OpenCode** via Bearer-authenticated Streamable HTTP MCP

## How to Build One per VM

1. **Isolate by VM, never share one super-server:**
   - Each VM runs its own `mcp-server` process (PM2 on localhost, e.g. `127.0.0.1:5271`), scoped strictly to that VM's allowed workspace directories.
   - Cross-VM access is read-only or disabled, preventing data bleed between separate projects or entities.
2. **Expose RFC 9728 + OAuth 2.1 PKCE Discovery via Caddy:**
   - Mount `/mcp`, `/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`, and `/oauth/*` behind Caddy + Cloudflare Tunnel.
   - Require `S256` PKCE verification (no `plain` downgrade) and issue scoped Bearer tokens (`vm:read` for read-only teammates, `vm:write` only for explicitly allowlisted owners).
3. **Fail-Closed File & Secret Guard:**
   - Resolve every requested path with `os.path.realpath()` before checking root containment (blocks `../` and symlink escapes).
   - Reject `.env*`, `secrets/`, `.ssh/`, `*.pem`/`*.key`, and `credentials.json`/`auth.json` at the server layer regardless of prompt content.
4. **Add Team-Specific Tools:**
   - Expose read/search tools (`read_file`, `list_dir`, hybrid FTS5/vector search, session-map lookup) and optional audited write tools (`append_note`, CRM task creation) gated on `vm:write`.

## Reference Code

- Streamable-HTTP MCP JSON-RPC + scope enforcement: [`scripts/vm_mcp_server.py`](../scripts/vm_mcp_server.py)
- OAuth 2.1 PKCE (`S256`) + `realpath` secret-denylist guard: [`scripts/mcp_security.py`](../scripts/mcp_security.py)
- Unit tests covering PKCE, symlink escape blocking, secret denial, and read/write scopes: [`scripts/test_stack_tools.py`](../scripts/test_stack_tools.py)
