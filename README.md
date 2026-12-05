# Sovereign AI Stack

Reference architecture, systemd/Caddy configs, and operational guides for running a 24/7 personal and enterprise AI stack on owned hardware with zero cloud lock-in.

## Architecture overview

Four isolated Proxmox LXC containers share one dedicated bare-metal GPU node over private LAN:

| Node | Role | Key services |
|---|---|---|
| Daily-driver container | Personal agents, search, RAG, knowledge hub | Hermes Telegram gateway, Remote MCP v2.0, SearXNG + Crawl4AI, hybrid RAG, AFFiNE SSO |
| Isolated work containers | Tenant-separated sales, CRM, and client apps | Strict zero-cross-copy isolation, independent auth and storage |
| Shared GPU node | Dedicated bare-metal inference | 2x AMD RX 7900 XTX (48 GB VRAM), T7 hot-weight SSD (944 MB/s), `llm-pool` slot router |

Public HTTPS terminates through an outbound tunnel into Caddy with `forward_auth` and zero exposed application ports.

## Guides and configs

- [Proxmox and Bare-Metal GPU Serving](docs/proxmox-gpu-serving.md): Dual RX 7900 XTX passthrough, T7 NVMe/USB4 staging, ROCm idle-power fix (106 W to 9 W), thermal caps, and engine selection (`llama.cpp`, `hipfire`, `Nib`).
- [Hermes, Telegram, and Grokbot Voice-to-Agent](docs/hermes-telegram-and-grokbot.md): Running a reactive local-first Telegram agent, persistent tmux bridges to coding agents, voice-to-agent orchestration over MCP, and upgrade-safe hardening.
- [Remote VM MCP Server with OAuth 2.1 PKCE](docs/remote-mcp-oauth21.md): Streamable HTTP MCP architecture for remote AI clients with explicit consent, `realpath` secret denylists, and async session spawning.
- [Self-Hosted Search and Hybrid RAG](docs/self-hosted-search-and-rag.md): SearXNG into FlashRank into Crawl4AI replacing metered web APIs, plus SQLite FTS5 + local GPU vector search.

### Copy-ready templates

- [configs/systemd-rocm-idle-fix.conf](configs/systemd-rocm-idle-fix.conf): Systemd drop-in eliminating the 106 W dual-process ROCm idle draw.
- [configs/caddy-private-auth.Caddyfile](configs/caddy-private-auth.Caddyfile): Fail-closed `forward_auth` and CDN cache-bypass template.
- [configs/hermes-local-routing.example.yaml](configs/hermes-local-routing.example.yaml): Local GPU primary routing with cloud failover.

## Related repos

- [ai-deployment-playbook](https://github.com/duycaoxyz/ai-deployment-playbook): Operational standards and runnable QA linters.
- [ai-growth-ops](https://github.com/duycaoxyz/ai-growth-ops): Multi-channel AI sales, CRM, and Notion/AFFiNE sync patterns.
- [ai-video-pipeline](https://github.com/duycaoxyz/ai-video-pipeline): Code-driven 4K launch film pipeline on local GPUs.
