# Per-VM Custom Remote MCP Server (BYO-AI Team Gateway)

Every isolated VM exposes its own custom Streamable-HTTP Remote MCP server over HTTPS so each team member can connect to the exact VM they are authorized for using the AI client of their choice:

- **Claude** (Claude Desktop / Claude Code / Claude Web Custom Connectors)
- **Grokbot** (voice-to-MCP workflow driving live VM agents)
- **Gemini** (Gemini Custom Connected Apps via OAuth 2.1 PKCE)
- **Cursor / OpenCode** (local IDE MCP clients)

## 1. Why One Custom MCP Server Per VM

- **Strict entity isolation:** Each VM hosts one company or personal boundary. A team member with a token for `vm-client` can never reach `vm-product` or personal storage.
- **Bring Your Own AI (BYO-AI):** Team members keep their preferred model and UI (Claude, Grokbot, Gemini) while operating on the same shared VM state, files, CRM, and session maps.
- **Least-privilege scopes:** Tokens carry explicit `vm:read` or `vm:write` scopes enforced per principal (`scripts/vm_mcp_server.py`).

## 2. OAuth 2.1 + PKCE Discovery & Caddy Routing

Modern remote MCP clients (Claude, Gemini Custom Connected Apps) discover OAuth metadata automatically using RFC 9728 and RFC 8414. Caddy exposes only the MCP and OAuth paths while keeping the rest of the host closed:

```caddyfile
http://mcp.example.com {
    handle /auth/* {
        reverse_proxy localhost:5203
    }
    @mcp path /mcp /.well-known/oauth-protected-resource /.well-known/oauth-protected-resource/* /.well-known/oauth-authorization-server /.well-known/openid-configuration /oauth/*
    handle @mcp {
        reverse_proxy 127.0.0.1:5271
    }
    handle {
        respond 404
    }
}
```

### Auth Flow
1. Client fetches `/.well-known/oauth-protected-resource` and `/.well-known/oauth-authorization-server`.
2. User signs in once through `/oauth/authorize` (backed by the VM's portal auth) using **PKCE S256** (`scripts/mcp_security.py` — plain downgrade is rejected).
3. Client exchanges the authorization code for a scoped Bearer token and sends JSON-RPC requests (`initialize`, `tools/list`, `tools/call`) to `POST /mcp`.

## 3. Fail-Closed Security Boundaries

Every tool call passes through `scripts/mcp_security.py` before touching the filesystem:

1. **Symlink-resolved confinement (`os.path.realpath`):** Blocks `../` traversal and symlinks pointing outside allowed workspace roots.
2. **Secret denylist:** Rejects `.env*`, `/secrets/`, `.ssh/`, `.pem`/`.key`/`.crt`, and `credentials.json`/`token.json`/`auth.json` even when inside an allowed directory.
3. **Scope enforcement:** Read-only principals only see `read_file` and `list_dir` in `tools/list` and receive `-32003 Access denied` if they invoke write tools.

Run the reference server and security tests locally:

```bash
cd scripts && python3 -m unittest -v test_stack_tools.py
```
