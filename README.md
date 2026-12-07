# Sovereign AI Stack

Reference architecture, systemd/Caddy configs, and operational guides for running a 24/7 personal and enterprise AI stack on owned hardware with zero cloud lock-in.

## Architecture overview

Four isolated Proxmox LXC containers share one dedicated bare-metal GPU node over private LAN, with strict per-card ownership and zero cross-card model splitting:

| Node | Role | Key services |
|---|---|---|
| Daily-driver container | Agents, search, RAG, knowledge hub | Hermes Telegram gateway, `agy-orchestrator.mjs` + `vm-index` (FTS5), Remote MCP v2.0 (OAuth 2.1 PKCE), SearXNG + Crawl4AI, hybrid RAG, AFFiNE SSO |
| Isolated work containers | Tenant-separated ops and client apps | Strict zero-cross-copy isolation, independent auth and storage |
| Shared GPU node | Dedicated bare-metal inference | 2x AMD RX 7900 XTX (independent single-card replicas): Card A interactive/vision (320K, 2 slots), Card B 3-slot `q8_0` `llm-pool` (`opencode` + `delegate_task`), local voice stack |
| Proxmox host (`pve`) | Control plane and resilience | `wan-cap` (`sfq` leaf), `pve-mem-sentinel`, `pve-storage-sentinel`, hourly `nvme-headroom` guard, `gpu-card-guard`, encrypted PBS over 10GbE (`sshfs`) |

Public HTTPS terminates through an outbound tunnel into Caddy with `forward_auth` and zero exposed application ports.

## Guides and configs

- [Proxmox and Bare-Metal GPU Serving](docs/proxmox-gpu-serving.md): Dual RX 7900 XTX single-card replicas (`rdna-boosts` `97fade1`, Card A interactive vs Card B `opencode` pool), T7 NVMe/USB4 staging, ROCm idle-power fix (106 W to 9 W), full-duplex local voice stack (Whisper, Kokoro-82M, Moshi, MiniCPM-o 4.5), host resilience (`wan-cap`, sentinels, PBS), and hardware roadmap (4x Tenstorrent p150a + Mac Studio M5 Ultra 256 GB).
- [Hermes, Telegram, and Grokbot Voice-to-Agent](docs/hermes-telegram-and-grokbot.md): Running a reactive local-first Telegram agent, persistent multi-VM orchestration (`agy-orchestrator.mjs` with single-writer locks, `agy_ask`, `agy_channels`, `vm_search`), voice-to-agent orchestration over MCP, and upgrade-safe hardening.
- [Remote VM MCP Server with OAuth 2.1 PKCE](docs/remote-mcp-oauth21.md): Streamable HTTP MCP architecture for remote AI clients with explicit consent, `realpath` secret denylists, and async session spawning.
- [Self-Hosted Search and Hybrid RAG](docs/self-hosted-search-and-rag.md): SearXNG into FlashRank into Crawl4AI replacing metered web APIs, plus SQLite FTS5 + local GPU vector search.

### Copy-ready templates

- [configs/systemd-rocm-idle-fix.conf](configs/systemd-rocm-idle-fix.conf): Systemd drop-in eliminating the 106 W dual-process ROCm idle draw.
- [configs/caddy-private-auth.Caddyfile](configs/caddy-private-auth.Caddyfile): Fail-closed `forward_auth` and CDN cache-bypass template.
- [configs/hermes-local-routing.example.yaml](configs/hermes-local-routing.example.yaml): Local GPU primary routing with cloud failover.

## Related repos and runnable code

- [ai-deployment-playbook](https://github.com/duycaoxyz/ai-deployment-playbook): Runnable FastAPI tool-calling analyst (`examples/ask_the_data_fastapi/`), eval-gated hybrid RAG (`examples/hybrid_rag_eval/`), operational playbooks, and QA linters (`prose_lint.py`, `site_lint.py`).
- [xyz](https://github.com/duycaoxyz/xyz): Engineering overview, architecture diagrams, and 38-model benchmark tracker ([ai.duycao.xyz](https://ai.duycao.xyz/)).
- [ai-growth-ops](https://github.com/duycaoxyz/ai-growth-ops): Multi-channel CRM, outreach, and Notion/AFFiNE sync patterns.
- [ai-video-pipeline](https://github.com/duycaoxyz/ai-video-pipeline): Code-driven 4K launch film pipeline on local GPUs.
