# Per-VM Custom MCP (BYO-AI) and Hermes-to-Antigravity Orchestration

Two core infrastructure patterns used across a multi-VM sovereign AI fleet so both automated agents and human teammates can operate VMs safely without vendor lock-in.

## 1. Per-VM Custom Remote MCP Server (BYO-AI Team Gateway)

Instead of forcing every teammate onto one AI client or handing out SSH keys, each isolated VM exposes its own **Remote MCP Server** over HTTPS (Streamable HTTP JSON-RPC behind Cloudflare Tunnel + Caddy):

- **Bring Your Own AI Client:**
  - **Claude (Desktop / Code):** Connects via OAuth 2.1 PKCE (`/.well-known/oauth-protected-resource` + `/oauth/authorize` behind the VM's portal login).
  - **Grokbot (Voice-to-MCP):** Connects over Bearer-authenticated `/mcp` so voice instructions drive VM inspection and agent handoffs hands-free.
  - **Gemini Custom Connected Apps / Cursor:** Discovers the same RFC 9728 metadata and calls the exact same tool schema.
- **Security Boundaries (Fail-Closed):**
  - **Per-VM isolation:** Each VM runs its own MCP instance and token store. A token issued for VM A cannot read or write VM B.
  - **Scoped principals:** Read-only teammates receive `vm:read` (`read_file`, `list_dir`, search); owners/maintainers receive `vm:write` (`append_note`, scoped task triggers).
  - **Symlink-resolved `realpath` secret denylist:** Every path argument is resolved via `os.path.realpath()` before checking allowed workspace roots and rejecting `.env*`, `secrets/`, `.ssh/`, `*.pem`, `*.key`, and credential JSON files.
- **Reference code:** [`scripts/vm_mcp_server.py`](../scripts/vm_mcp_server.py) and [`scripts/mcp_security.py`](../scripts/mcp_security.py).

## 2. Hermes Gateway -> Antigravity / Claude Code (Telegram + Slack)

Hermes runs under PM2 as each VM's always-on local gateway, backed by the dual-GPU `Qwen4-35B-A3B` inference host:

1. **Channel Isolation:**
   - **Telegram:** Each VM owns its own dedicated bot token and sender allowlist. Bots never cross-post for another VM.
   - **Slack:** Bound strictly to designated team agent channels (DMs disabled by policy so private human threads are never ingested).
2. **Tiered Execution Routing:**
   - **Interactive chat & vision (`Card A :8080`, 320K context):** Fast status checks, digests, and image analysis stay on local Card A.
   - **Parallel research & subagents (`Card B llm-pool :8085`, 3 slots):** Batch classification, web sweeps, and parallel subagent tasks fan out across Card B's 3-slot `q8_0` worker pool.
   - **Multi-file software engineering (`Antigravity` / `Claude Code`):** When a Telegram or Slack message requests code changes, refactors, or multi-step builds, Hermes packages a structured handoff envelope (origin channel, room, prompt, timestamp) and dispatches it to the local Antigravity conversation API (or writes to the VM's shared handoff/session map), avoiding blocking shells or polling loops.
- **Reference code:** [`scripts/hermes_agy_bridge.py`](../scripts/hermes_agy_bridge.py) and [`scripts/gpu_pool_router.py`](../scripts/gpu_pool_router.py).
