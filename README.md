# Sovereign AI Stack

Production bare-metal GPU serving, multi-channel Hermes-to-Antigravity orchestration (Telegram and Slack), per-VM custom OAuth 2.1 PKCE MCP servers (BYO-AI: Claude, Grokbot, Gemini, Cursor), and host-resilience tooling across isolated Proxmox LXC containers.

- Live hardware and 38-model benchmark companion: [ai.duycao.xyz](https://ai.duycao.xyz/)
- Live full-stack AI PoV workbench: [ai.duycao.xyz/pov/](https://ai.duycao.xyz/pov/)

## Live Dual-GPU Serving (`Qwen4-35B-A3B` on ROCm 7.2.4)

Both AMD RX 7900 XTX cards run independent single-card replicas of `Qwen4-35B-A3B-Heretic` with `V2-DenseOnly:1.5` baked at `Q8_0` (0% refusal, zero runtime LoRA overhead):

- **Card A (`configs/llama-card-a-qwen4.service`, OCuLink `:8080`):** `stew675/llama.cpp` `rdna-boosts` (`97fade1`), `SMX4_L-V2`, 256K unified context, 2 slots, `q8_0` KV cache + Q8_0 vision projector. Measured live: **111-121 tok/s** short and **88.4 tok/s** at 65K. Dedicated to Hermes interactive orchestration, vision, and guarded overflow.
- **Card B (`configs/llama-card-b-qwen4.service`, USB4 `:8082` / `:8085` / `:8089`):** `nicejunjie/Strata-rdna3` (`5a2a4d3`, `q4_lite` + `STRATA_PREFILL_MMQ=ON`) with Heretic-distilled DFlash2 (`--spec 8 --draft-conf 0.35`) and elastic GPU vision (`strata-vision-hip`), 256K `int8` KV, 100% VRAM resident. Measured live: **232-244 tok/s** code (74% draft acceptance), **135-142 tok/s** prose, **144.6 tok/s** at 115K, **5,342 tok/s** prefill at 115K, and **220.2 tok/s** 3-concurrent FIFO aggregate.
- **Open-silicon expansion (ordered Dec 2026):** Dedicated AMD EPYC 7532 + Gigabyte MZ32-AR0 + 128 GB 8-channel ECC server hosting **2x Tenstorrent Blackhole `p150a` (64 GB)** linked by **4x 800G QSFP-DD cross DACs** ([BOM and bring-up guide](docs/tenstorrent-epyc-build.md)).

## Runnable Production Code and Reference Implementations

### GPU Serving, Scheduling, and Network Shaping

- [`server/hf-proxy.py`](server/hf-proxy.py): OpenAI-compatible local GPU inference proxy.
- [`server/llm-pool.py`](server/llm-pool.py): Multi-slot worker pool load balancer for parallel coding and subagent runs.
- [`server/gpu-sched`](server/gpu-sched), [`server/gpu-ctl`](server/gpu-ctl), [`server/gpu-health`](server/gpu-health), [`server/gpu-card-guard`](server/gpu-card-guard): Whole-card job scheduler, service controller, VRAM/thermal health checker, and ROCm card guard.
- [`server/comfy-vram-first.py`](server/comfy-vram-first.py): VRAM-first ComfyUI job wrapper.
- [`netcap/wan-cap`](netcap/wan-cap): Per-container SFQ egress/ingress bandwidth shaper.

### Hermes Orchestration and Per-VM Custom MCP (BYO-AI)

- [`orchestration/agy-orchestrator.mjs`](orchestration/agy-orchestrator.mjs): Persistent named-channel MCP bridge (`agy_ask`, `agy_channels`, `vm_brief`, `vm_search`) with single-writer locking so Hermes delegates multi-file engineering tasks to Antigravity without losing context.
- [`scripts/hermes_agy_bridge.py`](scripts/hermes_agy_bridge.py): Per-VM Telegram/Slack allowlist router dispatching interactive chat to Card A, parallel research to Card B `llm-pool`, and `/code` tasks to Antigravity.
- [`scripts/vm_mcp_server.py`](scripts/vm_mcp_server.py) and [`scripts/mcp_security.py`](scripts/mcp_security.py): Per-VM Streamable-HTTP Remote MCP server with RFC 9728 OAuth 2.1 discovery, PKCE S256 verification, `vm:read`/`vm:write` scopes, and symlink-resolved `realpath` secret denylists so teammates connect Claude, Grokbot, Gemini, or Cursor to their authorized VM.
- [`scripts/agent_runtime_guard.py`](scripts/agent_runtime_guard.py): Sandboxed async coding-agent runtime guard with hard concurrency caps, destructive/secret command denylist, and append-only JSONL audit logging.
- [`scripts/bench_llama_depth.py`](scripts/bench_llama_depth.py) and [`scripts/gpu_pool_router.py`](scripts/gpu_pool_router.py): Context-depth benchmark script (short / 18K / 65K / 115K + parallel slots) and circuit-breaking GPU pool router.

```bash
# Run unit tests for benchmark script, GPU pool router, PKCE/MCP server, agent guard, and Hermes router
cd scripts && python3 -m unittest -v test_stack_tools.py
```

## Architecture Guides and Configs

- [Open-Silicon Bare-Metal Build: EPYC 7532 + 2x Tenstorrent Blackhole p150a](docs/tenstorrent-epyc-build.md)
- [Proxmox and Bare-Metal GPU Serving](docs/proxmox-gpu-serving.md)
- [Measured ROCm / llama.cpp Inference Levers](docs/inference-levers.md)
- [Hermes -> Antigravity, Telegram, and Slack](docs/hermes-antigravity-telegram-slack.md)
- [Hermes, Telegram, and Grokbot Voice-to-Agent](docs/hermes-telegram-and-grokbot.md)
- [Per-VM Custom Remote MCP (BYO-AI: Claude, Grokbot, Gemini)](docs/per-vm-custom-mcp-byo-ai.md)
- [Remote MCP OAuth 2.1 Deep Dive](docs/remote-mcp-oauth21.md)
- [Self-Hosted Search and Hybrid RAG](docs/self-hosted-search-and-rag.md)
- Configs: `configs/llama-card-a-qwen4.service`, `configs/llama-card-b-qwen4.service`, `configs/caddy-private-auth.Caddyfile`, `configs/hermes-local-routing.example.yaml`, `configs/systemd-rocm-idle-fix.conf`
