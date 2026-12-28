# Sovereign AI Stack

Production bare-metal open-silicon inference (live Tenstorrent Blackhole `p150a` + AMD RX 7900 XTX), multi-channel Hermes-to-Antigravity orchestration (Telegram and Slack), per-VM custom OAuth 2.1 PKCE MCP servers (BYO-AI: Claude, Grokbot, Gemini, Cursor), and host-resilience tooling across isolated Proxmox LXC containers.

- Live hardware, 51-model Artificial Analysis v2 benchmark tracker, and 12 optimization levers: [ai.duycao.xyz](https://ai.duycao.xyz/)
- Daily-refreshed 278-model Tenstorrent Blackhole `p150a` catalog (669 HF repos): [ai.duycao.xyz/tenstorrent/](https://ai.duycao.xyz/tenstorrent/)
- Standalone single-device Blackhole TTNN LLM + Vision runtime: [muse-glimmer-1.5-p150a](https://github.com/duycaoxyz/muse-glimmer-1.5-p150a) (`v11 Uncensored`: `Muse-Glimmer-1.5-30B` + native 5-layer DFlash2, 96-core Split-KV FlashGQA, `461.6 GB/s` `x_coop` matmul, 1M native `BFP4` KV on 32 GB, `743.9 tok/s` `B=32` batched, 8-slot continuous batching HTTP with `--trace-mode none` Metal trace fix, on-demand 50L ViT-G/14 vision, prompt n-gram hybrid)
- Standalone single-device Blackhole joint Video + Stereo Audio DiT runtime: [tt-hyperflow-h3-1p150](https://github.com/duycaoxyz/tt-hyperflow-h3-1p150) (`VideoRebirthAI/hyperflow-h3-flash`: 102 factored SVD projections in `14.53 GiB` `bfp8`, `PCC 0.9994-0.9999`, isolated `gpu hyperflow` CLI, and 12-clip dual-card 45 s 1080p film run)

## Live Inference Serving (Dec 2026: Phase 0 Dual-Card `14-22`-Slot Pool + Stateless Render Engine)

- **Card B (Blackhole `p150a` 32 GiB, TB5/USB4, `:8082` / `:8085`):** Upgraded to **RapidTT** calibrated `Qwen4-35B-A3B` (**8-16 slots**, **524K KV**, native Vision, `enable_thinking=True` reasoning-toggle default, hot-switchable via `gpu ctl rapidtt`), alongside bare-metal `tt-lab-qwen4` (`deef4b23a76e`, 120 Tensix tiles, **1M BFP8 KV**, **134.9 tok/s** code, **3,398 tok/s** prefill, **0.21 s** cached TTFT, **102-107 tok/s** live at **187K context**, **54-60 W / 65 C**, **2,348+ completions / 0 faults**) and `muse-glimmer-1.5-p150a` v11.
- **Card A (AMD RX 7900 XTX 24 GiB, OCuLink, `:8080` / `:8089` / `:8085`):** Runs `rdna-boosts` 6-slot `Muse Glimmer 1.5` (**262K** KV + Vision/OCR, **74.3 tok/s** 1x code decode / **109.1 tok/s** 6x aggregate, **919 tok/s** 6K prefill). Swaps on demand to the 8-service `card-c-tools` specialist bundle or stateless RAM-only (`/dev/shm` `PreviewImage` with hourly 60-minute purge timer) ComfyUI (`NoctQ V4` + 8-step turbo LoRA, `Qwen-Image 2.1` RGBA/multi-ref/2K presets, `Z-Image-Turbo` with `Qwen3-4B`).
- **Canonical `:8085` `llm-pool` (`14-22` pooled slots, `384K` default pool context):** Single context-, load-, and capability-aware router across RapidTT (`8-16` slots) and RX 7900 XTX (`6` slots) with automatic `LONG_CTX_UPSTREAM` overflow (prompts >180K route directly to the `p150a` long-context backend), `MAX_TOKENS_CAP` clamping for speculative/DFlash2 backends, and `gpu ctl rapidtt` hot-switching.
- **Centralized Stateless Render Engine (`gpu render` + `gpu hyperflow`):** The `52 GiB` GPU node runs Node 22, HyperFrames `0.10.79`, Remotion, and Puppeteer Chromium on fast NVMe/SSD scratch (`gpu render hyperframes`, `gpu render remotion`) so thin agent VMs offload heavy 4K Chromium compositions into isolated `0700` temp dirs and stream back `.mp4` without OOMing. Also exposes `gpu hyperflow` for dual-card joint AV production (RX 7900 XTX 32B prompt encode + VAE decode, `p150a` 47-block denoise).
- **Phased Open-Silicon Scaling (Phase 0 Live to Phase 3b):** Scaling from single-host Phase 0 (UM890 Pro, Cloud Gemini 4 Neon orchestrator) to **Phase 1 (Mid Jan 2027)** dedicated EPYC 7532 rig (`2x p150a` + `2x RX 7900 XTX` + 128 GB ECC + 4x 800G QSFP-DD DACs, freeing UM890 for control plane and LXCs), **Phase 2 (Feb 2027)** cloud-independent local orchestration (`+ 1x Mac Studio M5 Ultra 256 GB`), **Phase 3a** EPYC expansion (`4x p150a` 2x2 mesh + `2x 7900 XTX` + 256 GB ECC), and **Phase 3b** dual Mac Studio EXO cluster (`512 GB` unified memory over TB5 RDMA). Full hardware BOM, measurements, and model roadmap: [docs/tenstorrent-epyc-build.md](docs/tenstorrent-epyc-build.md).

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

- [Open-Silicon Build: Phase 0 Live to Phase 3b Roadmap (EPYC + Blackhole p150a + Mac Studio EXO)](docs/tenstorrent-epyc-build.md)
- [Proxmox and Bare-Metal GPU Serving](docs/proxmox-gpu-serving.md)
- [Measured ROCm / llama.cpp Inference Levers](docs/inference-levers.md)
- [Hermes -> Antigravity, Telegram, and Slack](docs/hermes-antigravity-telegram-slack.md)
- [Hermes, Telegram, and Grokbot Voice-to-Agent](docs/hermes-telegram-and-grokbot.md)
- [Per-VM Custom Remote MCP (BYO-AI: Claude, Grokbot, Gemini)](docs/per-vm-custom-mcp-byo-ai.md)
- [Remote MCP OAuth 2.1 Deep Dive](docs/remote-mcp-oauth21.md)
- [Self-Hosted Search and Hybrid RAG](docs/self-hosted-search-and-rag.md)
- Configs: `configs/llm-card-b-tt-p150a.service`, `configs/llama-card-a-qwen4.service`, `configs/llama-card-b-qwen4.service`, `configs/caddy-private-auth.Caddyfile`, `configs/hermes-local-routing.example.yaml`, `configs/systemd-rocm-idle-fix.conf`
