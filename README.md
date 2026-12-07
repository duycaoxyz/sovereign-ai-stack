# Sovereign AI Stack

Production bare-metal GPU serving, multi-channel Hermes-to-Antigravity orchestration (Telegram + Slack), per-VM custom OAuth 2.1 PKCE MCP servers (BYO-AI: Claude, Grokbot, Gemini), and host-resilience tooling across isolated Proxmox LXC containers.

- Live hardware and 38-model benchmark companion: [ai.duycao.xyz](https://ai.duycao.xyz/)

## Live Dual-GPU Serving (`Qwen4-35B-A3B` on `rdna-boosts`)

Both AMD RX 7900 XTX cards run independent single-card replicas of `Qwen4-35B-A3B-Heretic-IQ4_XS.gguf` on `stew675/llama.cpp` `rdna-boosts` (`97fade1`, ROCm 7.2.4 `gfx1100`):

- **Card A (`configs/llama-card-a-qwen4.service`):** 320K unified context + vision (`mmproj`), `q4_0` KV cache — **132.1 tok/s** short, **108.4 tok/s** at 65K, **80.3 tok/s** at 115K, **165.5 tok/s** 2-slot aggregate. Dedicated to Hermes interactive orchestration and vision.
- **Card B (`configs/llama-card-b-qwen4.service`):** 256K unified context, 3 slots, `q8_0` KV cache, `-ub 1024` — **98-100 tok/s** short, **87.2 tok/s** at 65K, **80.5 tok/s** at 115K, **2,718 tok/s** prefill. Dedicated to local coding agents (`opencode`) and parallel subagents (`llm-pool`).
- Plain `rdna-boosts` beat mainline `llama.cpp` + DFlash2 at deep context (**80.3 vs 48-51 tok/s at 115K**) while freeing 1-2 GiB VRAM.

## Runnable Production Code & Reference Implementations

### GPU Serving, Scheduling & Network Shaping
- [`server/hf-proxy.py`](server/hf-proxy.py) — OpenAI-compatible local GPU inference proxy.
- [`server/llm-pool.py`](server/llm-pool.py) — Multi-slot worker pool load balancer for parallel coding and subagent runs.
- [`server/gpu-sched`](server/gpu-sched), [`server/gpu-ctl`](server/gpu-ctl), [`server/gpu-health`](server/gpu-health), [`server/gpu-card-guard`](server/gpu-card-guard) — Whole-card job scheduler, service controller, VRAM/thermal health checker, and ROCm card guard.
- [`server/comfy-vram-first.py`](server/comfy-vram-first.py) — VRAM-first ComfyUI job wrapper.
- [`netcap/wan-cap`](netcap/wan-cap) — Per-container SFQ egress/ingress bandwidth shaper.

### Hermes -> Antigravity Orchestration & Per-VM Custom MCP (BYO-AI)
- [`orchestration/agy-orchestrator.mjs`](orchestration/agy-orchestrator.mjs) — Persistent named-channel MCP bridge (`agy_ask`, `agy_channels`, `vm_brief`, `vm_search`) with single-writer locking so Hermes delegates multi-file engineering tasks to Antigravity without losing context.
- [`scripts/hermes_agy_bridge.py`](scripts/hermes_agy_bridge.py) — Per-VM Telegram/Slack allowlist router dispatching interactive chat to Card A, parallel research to Card B `llm-pool`, and `/code` tasks to Antigravity.
- [`scripts/vm_mcp_server.py`](scripts/vm_mcp_server.py) & [`scripts/mcp_security.py`](scripts/mcp_security.py) — Per-VM Streamable-HTTP Remote MCP server with RFC 9728 OAuth 2.1 discovery, PKCE S256 verification, `vm:read`/`vm:write` scopes, and symlink-resolved `realpath` secret denylists so team members connect Claude, Grokbot, or Gemini to their authorized VM.
- [`scripts/agent_runtime_guard.py`](scripts/agent_runtime_guard.py) — Sandboxed async coding-agent runtime guard with hard concurrency caps, destructive/secret command denylist, and append-only JSONL audit logging.
- [`scripts/bench_llama_depth.py`](scripts/bench_llama_depth.py) & [`scripts/gpu_pool_router.py`](scripts/gpu_pool_router.py) — Context-depth benchmark harness (short / 18K / 65K / 115K + parallel slots) and circuit-breaking GPU pool router.

```bash
# Run unit tests for benchmark harness, GPU pool router, PKCE/MCP server, and Hermes router
cd scripts && python3 -m unittest -v test_stack_tools.py
```

## Architecture Guides & Configs

- [Hermes -> Antigravity, Telegram & Slack](docs/hermes-antigravity-telegram-slack.md)
- [Per-VM Custom Remote MCP (BYO-AI: Claude, Grokbot, Gemini)](docs/per-vm-custom-mcp-byo-ai.md)
- [Proxmox & Bare-Metal GPU Serving](docs/proxmox-gpu-serving.md)
- [Measured ROCm / llama.cpp Inference Levers](docs/inference-levers.md)
- [Remote MCP OAuth 2.1 Deep Dive](docs/remote-mcp-oauth21.md)
- [Self-Hosted Search & Hybrid RAG](docs/self-hosted-search-and-rag.md)
- Configs: `configs/llama-card-a-qwen4.service`, `configs/llama-card-b-qwen4.service`, `configs/caddy-private-auth.Caddyfile`, `configs/hermes-local-routing.example.yaml`, `configs/systemd-rocm-idle-fix.conf`
