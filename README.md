# Sovereign AI Stack

Production bare-metal open-silicon inference (live Tenstorrent Blackhole `p150a` + AMD RX 7900 XTX), multi-channel Hermes-to-Antigravity orchestration (Telegram and Slack), per-VM custom OAuth 2.1 PKCE MCP servers (BYO-AI: Claude, Grokbot, Gemini, Cursor), and host-resilience tooling across isolated Proxmox LXC containers.

- Live hardware and 38-model benchmark companion: [ai.duycao.xyz](https://ai.duycao.xyz/)

## Live Inference Serving (Dec 2026: Phase 0 Brain + Specialist Layout)

- **Card B (Brain, `configs/llm-card-b-tt-p150a.service`, Tenstorrent Blackhole `p150a` 32 GiB, TB5/USB4, `:8080` / `:8082` / `:8085` / `:8089`):** Sole production local LLM for Hermes chat, OpenCode coding, and local voice on bare-metal `tt-lab-qwen4` (`deef4b23a76e`, 120 Tensix tiles, FW `19.17.1.0`, `tt-kmd 2.13.1-pre`, 1 GiB hugepage DMA). Runs `OpenUncensored/Qwen4-35B-A3B-Uncensored` (`fast` BFP4/BFP8 images, **1M-token BFP8 KV cache**, MTP to 262K, 21.1 GB resident int8 n-gram table, 4 GiB host prefix cache). Measured live at **1350 MHz AICLK / 54-60 W / 65 C**: **134.9 tok/s** code, **110.2-117.5 tok/s** prose, **3,398 tok/s** 14K prefill (**3,135 tok/s** at 57K), **0.21 s** cached TTFT (**135.7 tok/s**), and **102-107 tok/s** live agent turns at **187K context** with **zero faults across 2,348+ completions**.
- **Card A (Specialists, AMD RX 7900 XTX 24 GiB, OCuLink):** Runs resident `card-c-tools` (~10.3 GiB / 24 GiB VRAM: Whisper STT, Kokoro TTS, PaddleOCR, Qwen3-Embedding, and MiniCPM-V 4.6 vision). Stopped on demand for `comfyui-c` media or `llm-card-a` (prior ROCm 7.2.4 LLM baseline measured **232-244 tok/s** code and **144.6 tok/s** at 115K on `Strata-rdna3` + Heretic DFlash2, and **111-121 tok/s** on `llama.cpp` `rdna-boosts`).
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
