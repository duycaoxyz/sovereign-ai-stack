# Sovereign AI Stack

Production bare-metal open-silicon inference (live Tenstorrent Blackhole `p150a` + AMD RX 7900 XTX), multi-channel Hermes-to-Antigravity orchestration (Telegram and Slack), per-VM custom OAuth 2.1 PKCE MCP servers (BYO-AI: Claude, Grokbot, Gemini, Cursor), and host-resilience tooling across isolated Proxmox LXC containers.

- Live hardware and 38-model benchmark companion: [ai.duycao.xyz](https://ai.duycao.xyz/)
- Live full-stack AI PoV workbench: [ai.duycao.xyz/pov/](https://ai.duycao.xyz/pov/)

## Live Inference Serving (Dec 2026: Phase 0 Tenstorrent Blackhole `p150a`)

- **Card B (`configs/llm-card-b-tt-p150a.service`, Tenstorrent Blackhole `p150a` 32 GiB, TB5/USB4, `:8080` / `:8082` / `:8085` / `:8089`):** Sole production local LLM for Hermes chat, OpenCode coding, and subagents on bare-metal `tt-lab-qwen4` (`deef4b23a76e`, 120 Tensix tiles, FW `19.17.1.0`, `tt-kmd 2.13.1-pre`, 1 GiB hugepage DMA). Runs `OpenUncensored/Qwen4-35B-A3B-Uncensored` (`fast` BFP4/BFP8 images, **1M-token BFP8 KV cache**, MTP to 262K, 21.1 GB resident int8 n-gram table, 4 GiB host prefix cache). Measured live at **1350 MHz AICLK / 54-60 W / 65 C**: **134.9 tok/s** code, **110.2-117.5 tok/s** prose, **3,398 tok/s** 14K prefill (**3,135 tok/s** at 57K), **0.21 s** cached TTFT (**135.7 tok/s**), and **102-107 tok/s** live agent turns at **187K context** with **zero faults across 2,348+ completions**.
- **Card A (AMD RX 7900 XTX 24 GiB, OCuLink):** Unloaded and idle for on-demand ComfyUI media generation and local tools. Prior ROCm 7.2.4 LLM baseline (`configs/llama-card-a-qwen4.service`, `configs/llama-card-b-qwen4.service`) measured **232-244 tok/s** code and **144.6 tok/s** at 115K on `Strata-rdna3` + Heretic DFlash2 (256K `int8` KV, elastic GPU vision) and **111-121 tok/s** on `llama.cpp` `rdna-boosts` (`SMX4_L-V2`, 256K `q8_0` KV).
- **Phased Open-Silicon Scaling (Phase 1 Jan 2027 to Phase 2):** Dedicated AMD EPYC 7532 + Gigabyte MZ32-AR0 rack build scaling from **2x Blackhole `p150a` (64 GiB) + 128 GB 8-channel ECC + 4x 800G QSFP-DD cross DACs** (Phase 1) to **4x `p150a` (128 GiB) + 256 GB ECC** (Phase 2). Full BOM, live measurements, and model catalog: [docs/tenstorrent-epyc-build.md](docs/tenstorrent-epyc-build.md).

## Runnable Production Code and Reference Implementations

### GPU Serving, Scheduling, and Network Shaping

- [`server/hf-proxy.py`](server/hf-proxy.py): OpenAI-compatible local GPU inference proxy.
- [`server/llm-pool.py`](server/llm-pool.py): Multi-slot worker pool load balancer for parallel coding and subagent runs.
- [`server/gpu-sched`](server/gpu-sched), [`server/gpu-ctl`](server/gpu-ctl), [`server/gpu-health`](server/gpu-health), [`server/gpu-card-guard`](server/gpu-card-guard): Whole-card job scheduler, service controller, VRAM/thermal health checker, and ROCm card guard.
- [`server/comfy-vram-first.py`](server/comfy-vram-first.py): VRAM-first ComfyUI job wrapper.
- [`netcap/wan-cap`](netcap/wan-cap): Per-container SFQ egress/ingress bandwidth shaper.

### Hermes Orchestration and Per-VM Custom MCP (BYO-AI)

- [`orchestration/agy-orchestrator.mjs`](orchestration/agy-orchestrator.mjs): Persistent named-channel MCP bridge (`agy_ask`, `agy_channels`, `vm_brief`, `vm_search`) with single-writer locking so Hermes delegates multi-file engineering tasks to Antigravity without losing context.
- [`scripts/hermes_agy_bridge.py`](scripts/hermes_agy_bridge.py): Per-VM Telegram/Slack allowlist router dispatching interactive chat, parallel research, and `/code` tasks to Antigravity.
- [`scripts/vm_mcp_server.py`](scripts/vm_mcp_server.py) and [`scripts/mcp_security.py`](scripts/mcp_security.py): Per-VM Streamable-HTTP Remote MCP server with RFC 9728 OAuth 2.1 discovery, PKCE S256 verification, `vm:read`/`vm:write` scopes, and symlink-resolved `realpath` secret denylists so teammates connect Claude, Grokbot, Gemini, or Cursor to their authorized VM.
- [`scripts/agent_runtime_guard.py`](scripts/agent_runtime_guard.py): Sandboxed async coding-agent runtime guard with hard concurrency caps, destructive/secret command denylist, and append-only JSONL audit logging.
- [`scripts/bench_llama_depth.py`](scripts/bench_llama_depth.py) and [`scripts/gpu_pool_router.py`](scripts/gpu_pool_router.py): Context-depth benchmark script (short / 18K / 65K / 115K + parallel slots) and circuit-breaking GPU pool router.

```bash
# Run unit tests for benchmark script, GPU pool router, PKCE/MCP server, agent guard, and Hermes router
cd scripts && python3 -m unittest -v test_stack_tools.py
```

## Architecture Guides and Configs

- [Open-Silicon Build: Tenstorrent Blackhole p150a (Phase 0 Live to Phase 2 EPYC Rack)](docs/tenstorrent-epyc-build.md)
- [Proxmox and Bare-Metal GPU Serving](docs/proxmox-gpu-serving.md)
- [Measured ROCm / llama.cpp Inference Levers](docs/inference-levers.md)
- [Hermes -> Antigravity, Telegram, and Slack](docs/hermes-antigravity-telegram-slack.md)
- [Hermes, Telegram, and Grokbot Voice-to-Agent](docs/hermes-telegram-and-grokbot.md)
- [Per-VM Custom Remote MCP (BYO-AI: Claude, Grokbot, Gemini)](docs/per-vm-custom-mcp-byo-ai.md)
- [Remote MCP OAuth 2.1 Deep Dive](docs/remote-mcp-oauth21.md)
- [Self-Hosted Search and Hybrid RAG](docs/self-hosted-search-and-rag.md)
- Configs: `configs/llm-card-b-tt-p150a.service`, `configs/llama-card-a-qwen4.service`, `configs/llama-card-b-qwen4.service`, `configs/caddy-private-auth.Caddyfile`, `configs/hermes-local-routing.example.yaml`, `configs/systemd-rocm-idle-fix.conf`
