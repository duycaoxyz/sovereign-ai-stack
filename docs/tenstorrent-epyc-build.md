# Open-Silicon Inference Build: Phase 0 to Phase 3b Roadmap

Phased bare-metal infrastructure roadmap scaling from a live single-host Proxmox node (`Phase 0`, Dec 2026) to a dedicated 4-card AMD EPYC open-silicon inference rig (`Phase 1`, Mid Jan 2027), cloud-independent local orchestration on Apple Silicon (`Phase 2`, Feb 2027), a 6-card `4x p150a` mesh expansion (`Phase 3a`), and a dual Mac Studio Thunderbolt 5 RDMA cluster (`Phase 3b`).

## Phased Architecture Overview

We are currently operating in **Phase 0**. **Phase 1** starts Mid Jan 2027 when the dedicated EPYC rig takes over all inference and frees the UM890 Pro hypervisor for control-plane and isolated LXC workloads.

| Phase | Timeline | Inference Hosts | Accelerators | Inference RAM | Orchestrator |
|---|---|---|---|---|---|
| **Phase 0** | Live now | UM890 Pro (`pve` / CT104) | 1x `p150a` (32 GB) + 1x `7900 XTX` (24 GB) | ~32 to 38 GiB usable (shared 60 GiB host) | Cloud (Gemini 4 Neon) |
| **Phase 1** | Mid Jan 2027 | Dedicated EPYC rig (UM890 inference-free) | 2x `p150a` (64 GB) + 2x `7900 XTX` (48 GB) | ~115 to 120 GiB usable (128 GB ECC) | Cloud (Gemini 4 Neon) |
| **Phase 2** | Feb 2027 | EPYC rig + 1x Mac Studio | Phase 1 + 1x M5 Ultra GPU | EPYC 128 GB + Mac 256 GB (192 GB default / ~220 GB wired) | Local (1x Mac Studio) |
| **Phase 3a** | EPYC expansion | EPYC rig (expanded) + 1x Mac Studio | 4x `p150a` (128 GB) + 2x `7900 XTX` (48 GB) + 1x M5 Ultra GPU | EPYC 256 GB (~240+ GiB usable) + Mac 256 GB | Local (1x Mac Studio) |
| **Phase 3b** | Mac cluster | EPYC rig (expanded) + 2x Mac Studio (EXO) | 4x `p150a` (128 GB) + 2x `7900 XTX` (48 GB) + 2x M5 Ultra GPU | EPYC 256 GB + 2x Mac 512 GB (384 GB default / ~440 GB wired) | Local (2x Mac Studio EXO cluster) |

## Phase 0: Single-Host Dual-Card Node (Live Now, Dec 2026)

A Minisforum UM890 Pro (`pve`, 16c CPU, 60 GiB host RAM, 15 GiB swap) hosts both the Proxmox fleet and the CT104 inference container. Storage combines a 512 GB internal NVMe (Proxmox and LXCs), a T7 #2 2 TB USB4 SSD (`/mnt/t7-hot`) for hot model weights and Python venvs, an 8 TB NAS HDD model vault, and a T7 #1 Proxmox Backup Server (PBS) target.

- **Card B (RapidTT + 1M Brain, TB5/USB4):** `1x Tenstorrent Blackhole p150a` (32 GB GDDR6, 120 Tensix tiles) upgraded to **RapidTT** calibrated `Qwen4-35B-A3B` (`8-16` slots, **524K KV**, native Vision, `enable_thinking=True` reasoning-toggle default, hot-switchable via `gpu ctl rapidtt`), alongside bare-metal `tt-lab-qwen4` (`deef4b23a76e`, 1M BFP8 KV, ~135 tok/s code, 54-60 W).
- **Card A (6-Slot Multimodal Coder + Stateless Media, OCuLink):** `1x Sapphire RX 7900 XTX` (24 GB) running `rdna-boosts` 6-slot `Muse Glimmer 1.5` (`262K` KV + Vision/OCR; **74.3 tok/s** 1x decode, **109.1 tok/s** 6x agg, **919 tok/s** 6K prefill). Swaps on demand to the 8-service `card-c-tools` specialist stack or stateless RAM-only (`/dev/shm`, hourly 60-min purge) ComfyUI (`NoctQ V4` + 8-step turbo LoRA, `Qwen-Image 2.1` RGBA/multi-ref/2K, `Z-Image-Turbo`).
- **Canonical `:8085` `llm-pool` (`14-22` slots, `384K` default context) + Stateless `gpu render`:** Routes bursts across both cards, triggers automatic `LONG_CTX_UPSTREAM` overflow (>180K prompts route to the `p150a` long-context backend), and enforces `MAX_TOKENS_CAP` clamping for speculative/DFlash2 backends. The `52 GiB` GPU node also runs `gpu render hyperframes` (`0.10.79`) and `gpu render remotion` in isolated `0700` temp dirs so thin agent VMs stream back 4K `.mp4` renders without OOMing.
- **Standalone Blackhole TTNN Runtimes (single `p150a`):**
  - **[muse-glimmer-1.5-p150a](https://github.com/duycaoxyz/muse-glimmer-1.5-p150a) (`v11 Uncensored`):** Custom single-device TTNN port of `dealignai/Muse-Glimmer-1.5-30B-UNCENSORED-BF16` + native 5-layer DFlash2 (`Tree32` + Prompt N-Gram hybrid) with `x_coop` DRAM-streaming matmuls (`461.6 GB/s`), 96-core 3-way Split-KV FlashGQA (`+76.2%` 64K decode to **52.3 tok/s**), **1M** native `BFP4` KV on 32 GB (**47.7 tok/s**), **57.7 tok/s** code (**16/16** ATEM tool calling), **743.9 tok/s** `B=32` batched, 8-slot continuous batching HTTP + `POST /v1/prefill` (`--trace-mode none` Metal trace fix), and on-demand **50L ViT-G/14 vision** (**0 MB** idle VRAM, `PCC 0.990`).
  - **[tt-hyperflow-h3-1p150](https://github.com/duycaoxyz/tt-hyperflow-h3-1p150):** Standalone `1x p150a` `ttnn` runtime for `VideoRebirthAI/hyperflow-h3-flash` generating joint 24 fps video + 32 kHz stereo audio (`t2va`) by keeping all 102 SVD low-rank projections factored (`14.53 GiB` `bfp8`, `PCC 0.9994-0.9999`), exposed via isolated `gpu hyperflow` and validated on a 12-clip dual-card 45 s 1080p launch film cut.
- **Host RAM constraint:** ~32 to 38 GiB usable for the inference host alongside system guests.
- **Orchestrator:** Cloud (Gemini 4 Neon).

### Measured Live Phase 0 Performance (`tt-lab-qwen4`)

| Metric | Measured Result |
|---|---|
| Model & image profile | `OpenUncensored/Qwen4-35B-A3B-Uncensored` (`0b86787a`), `fast` BFP4/BFP8 images (`v2-t120-e7-d62-h7-mtp`, 19.56 GiB) |
| Short decode (code / prose) | **134.9 tok/s** code / **110.2-117.5 tok/s** prose |
| Cold prefill (14K / 41K / 57K) | **3,398** / **3,309** / **3,135 tok/s** |
| Mid-context decode (14K / 57K) | **101.2** / **107.3 tok/s** (exact needle recall at 57K) |
| Prefix-cache hit (14.5K, 99.8% cached) | **0.21 s** TTFT, **135.7 tok/s** decode |
| Live overnight agent turns at 187K context | **102-107 tok/s** end-to-end incl. tool calls (`187,680 / 187,706` cached) |
| Max context window | **1,048,576 tokens (1M)** BFP8 KV (MTP speculative decoding active to **262,144**) |
| Concurrency | 1-slot FIFO (`max_queued: 8`) |
| Reliability | **2,348+ live completions** across 13+ hours, **zero faults** |
| Clocks / Power / Temp | **1350 MHz** AICLK, **960 MHz** AXICLK, **54 W** idle / **60 W** load, **64.8 C**, 2,000 RPM |
| Firmware / Driver | FW `19.17.1.0` (M3 `0.33.1.0`), `tt-kmd 2.13.1-pre`, 1 GiB hugepage DMA persisted in GRUB |

On-chip memory sits at ~31.4 GiB (`19.56 GiB` BFP4/BFP8 weights and MTP head, `11.24 GiB` BFP8 1M KV and 262K MTP buffers, `~0.6 GiB` across 5 on-chip prefix-cache slots). Host RAM uses `25.9 GiB` (`MemoryHigh=27G`, `MemoryMax=30G`, `SwapMax=0`) for the `21.1 GB` resident int8 n-gram table and `4.0 GiB` host prefix cache. Reference systemd unit: [`configs/llm-card-b-tt-p150a.service`](../configs/llm-card-b-tt-p150a.service).

## Phase 1: Dedicated 4-Card EPYC Inference Rig (Mid Jan 2027)

Phase 1 splits control-plane hosting from bare-metal inference. The UM890 Pro (`pve`, 16c CPU, 60 GiB RAM, 512 GB NVMe, T7 #2 USB4 SSD, 8 TB NAS, T7 #1 PBS) drops all GPUs and inference duties so all 60 GiB RAM stays free for the Proxmox control plane, isolated agent LXCs, and backups. All inference moves to a dedicated AMD EPYC 7532 open-air rig with 4 accelerators on PCIe 4.0 x16. Cloud orchestration remains on Gemini 4 Neon.

### Dedicated EPYC Rig Bill of Materials (Ordered Dec 2026)

| Subsystem | Component | Role and Sizing Rationale |
|---|---|---|
| CPU & Cooler | **AMD EPYC 7532** (32c/64t, SP3, unlocked) + **ARCTIC Freezer 4U-M Rev. 2** | 128 PCIe 4.0 lanes for unthrottled x16 accelerator slots plus CPU headroom for tokenization, prefix caches, and RAG indexing. |
| Motherboard | **Gigabyte MZ32-AR0 Rev 1.0** (16 DIMM slots, 5x PCIe 4.0 + 2x PCIe 3.0) | Server IPMI/BMC management and multi-card PCIe 4.0 topology sized for 4 cards in Phase 1 and 6 cards in Phase 3a. |
| Memory | **128 GB Micron DDR4-3200 ECC** (8x16 GB across all 8 channels; ~115 to 120 GiB usable; 8 slots open) | Populates all 8 EPYC memory channels for hybrid n-gram/engram table offload, host prefix caches, concurrent models, and RAG indexes. |
| Storage | **Corsair MP600 Elite 2 TB** PCIe 4.0 NVMe (~7,000 MB/s read) | Local weight staging for BF16 checkpoints, BFP4/BFP8 device images, and memory-mapped engram tables. |
| Power | **2x Thermaltake Toughpower GT 1200W** ATX 3.1 (4x 12V-2x6 + 10x 6+2-pin PCIe) + **ELFJMZP** dual-PSU 24-pin splitter | 2,400 W combined headroom sized for `2x p150a` (~300 W TBP each) and `2x RX 7900 XTX` (~355 W each), with margin for Phase 3a. |
| Frame, Airflow, Risers | **Kingwin KC-8GPU** 8-GPU aluminum frame, **5x Arctic P12 Pro PST** 120 mm fans, **4x GLOTRENDS** 300 mm PCIe 4.0 x16 risers (90 deg), **Plyisty** 2 m external power button | Open-air blower airflow and flexible slot routing across all 4 cards (2 more risers added in Phase 3a for slots 5 and 6). |
| Open-Silicon Brain | **2x Tenstorrent Blackhole `p150a`** (64 GB GDDR6 total) + **4x QSFP-DD 800G** cross DAC cables | Direct 1x2 card-to-card QSFP-DD fabric bypassing host PCIe for collectives, or 2x independent long-context LLM lanes. |
| Specialist & Media GPUs | **2x AMD RX 7900 XTX** (48 GB GDDR6 total, 24 GB each) | Permanent separation between resident tool specialists and permanent ComfyUI media / burst coding with zero service restarts. |

### Accelerator Allocation (All 4 Cards on PCIe 4.0 x16)

- **2x Tenstorrent Blackhole `p150a` (64 GB GDDR6 + 4x 800G QSFP-DD DACs):** Runs 2x independent `tt-lab-qwen4` lanes behind `llm-pool` (~270 tok/s aggregate target, 2x 1M context) with speculative decoding (MTP/DFlash2), or moves interactive coding onto the calibrated BFP8-expert `default` image while the second card serves parallel agent traffic. Also supports 1x2 QSFP-DD `TP=2` collectives (`Qwen4` full-FP8 experts, `Inkling-2-Mini` TP=2, 80B-106B MoEs) or optional hybrid `Qwen3.8-Flash-Next` offload into the 128 GB ECC RAM.
- **1x RX 7900 XTX #1 (24 GB):** Permanent host for `card-c-tools` specialists (Whisper STT, Kokoro TTS, PaddleOCR, embeddings, and MiniCPM-V 4.6 vision).
- **1x RX 7900 XTX #2 (24 GB):** Permanent host for `comfyui-c` local media generation (Qwen-Image 2.1, FLUX, short video with Wan/LTX), or on-demand burst coder (`Strata-rdna3` at 232-244 tok/s or `Inkling-2-Mini`).

### Practical Scope and Honest Gaps vs Cloud

Phase 1 handles day-to-day agentic loops (Hermes, OpenCode, tool calls, browser automation, hybrid RAG, and 256K-1M context synthesis), interactive coding, resident voice/vision/OCR specialists, and local image/short-video pipelines over an OpenAI-compatible serving layer. Electricity replaces per-token API spend for routine workloads, and all inference, agent state, and backups stay on-prem behind Tailscale/WireGuard.

Known boundaries that remain in Phase 1 before Phase 2-3b land:

- **Peak frontier reasoning:** Frontier cloud models still outperform 35B-class local MoEs on the hardest multi-step planning edge cases (handled by the cloud orchestrator in Phase 0-1, then moved to local Mac Studio MLX in Phase 2).
- **Very long prefill:** Long-document prefill stays slower than high-end datacenter NVIDIA GPUs, though custom kernels and host prefix caching narrow interactive latency.
- **Long-form high-res video and from-scratch training:** Practical for stills and short clips; long video renders remain slow, and this rig targets inference and light fine-tuning rather than pretraining.
- **Occasional CUDA-only custom nodes:** Rare for core ROCm/ComfyUI workflows, though niche community nodes still assume CUDA.

### Bring-Up Checklist (Mid Jan 2027)

1. **Pre-POST BMC and BIOS check:** Verify Gigabyte MZ32-AR0 BIOS revision over IPMI/BMC for EPYC 7532 (Rome), enable Above 4G Decoding, SR-IOV, ReBAR/IOMMU, and persist 1 GiB hugepages in GRUB.
2. **MZ32-AR0 slot mapping:** Map all four x16 accelerators onto slots delivering uncontended PCIe 4.0 x16, avoiding Slot 7 NVMe and Gen3 lane sharing. Verify link width and speed with `lspci -vv`.
3. **Power isolation:** Split rails cleanly across the dual 1200 W ATX 3.1 PSUs via the 24-pin sync splitter so no single card mixes power rails across PSUs.
4. **Mesh and dual-lane validation:** Match `tt-kmd` and Blackhole firmware (`19.17.1.0+`), confirm 800G QSFP-DD training across all 4 cross DACs, and benchmark 2x independent `tt-lab-qwen4` lanes (`llm-pool`) against QSFP `TP=2` and hybrid ECC offload.

## Phase 2: Cloud-Independent Local Orchestration (Feb 2027)

Phase 2 leaves the UM890 Pro (`pve`) and EPYC rig unchanged and adds a **Mac Studio M5 Ultra 256 GB #1** over Tailscale to replace the cloud orchestrator with local MLX / `oMLX` inference.

- **Unified memory:** 256 GB total (192 GB usable at the 75% macOS default; ~215 to 224 GB if `iogpu.wired_limit_mb` is raised).
- **Local Orchestrator models:** Runs `ERNIE 5.5 Flash`, `Qwen3.8-Flash-Next`, `GLM-5.3-Flash`, `MiMo-V2.6-Flash`, or `Hy4 Flash` comfortably inside 192 GB, or `DeepSeek-V4.1-Flash-1214` (mixed 2/3/4-bit MLX + internal NVMe Engram) at ~200 to 220 GB wired.
- **System role split:** Mac Studio handles top-level planning and orchestration; the EPYC rig handles parallel 1M-context open-silicon coding/agent lanes (`2x p150a`), permanent specialists (`7900 XTX #1`), and media/burst coding (`7900 XTX #2`).

## Phase 3a: 6-Card EPYC Mesh Expansion

Phase 3a keeps the UM890 Pro (`pve`) and Mac Studio #1 unchanged while expanding the EPYC rig in place on the same `EPYC 7532`, `Gigabyte MZ32-AR0`, `2 TB` MP600 Elite NVMe, `2x 1200W` PSUs, and `Kingwin KC-8GPU` frame (adding 2 PCIe risers for slots 5 and 6).

- **RAM upgrade:** 256 GB DDR4-3200 ECC (16x16 GB populating all 16 DIMM slots; ~240+ GiB usable).
- **6 accelerators total (`4x p150a` on PCIe 4.0 + `2x RX 7900 XTX` on remaining slots):**
  - **4x Tenstorrent Blackhole `p150a` (128 GB GDDR6 total, 2x2 QSFP-DD 800G mesh):** Runs 4x `TP=1` `tt-lab-qwen4` lanes (~540 tok/s aggregate, 4M aggregate context), 2x `TP=2` full-BFP8 pairs, or 1x `TP=4` mesh (`Qwen3.8-Flash-Next`, batched agent swarms, or a future `DeepSeek-V4.1-Flash-1214` engine across 384 GB combined VRAM + RAM).
  - **2x RX 7900 XTX (48 GB discrete):** Card #1 stays on permanent specialists; Card #2 stays on permanent media / burst coding.

## Phase 3b: Dual Mac Studio Thunderbolt 5 RDMA Cluster (EXO)

Phase 3b keeps the UM890 Pro (`pve`) and expanded Phase 3a EPYC rig unchanged and adds a second **Mac Studio M5 Ultra 256 GB**, forming a **2x Mac Studio EXO + MLX Distributed cluster** linked over direct Thunderbolt 5 RDMA and exposed to the fleet over Tailscale.

- **Combined unified memory:** 512 GB total (**384 GB usable** at the 75% default per Mac; **~430 to 448 GB usable** when `iogpu.wired_limit_mb` is raised on both).
- **Clean 4-bit `DeepSeek-V4.1-Flash-1214`:** Fits the full 4-bit backbone (~290 GB with NVMe Engram, or full 430 GB with RAM-resident Engram under raised wired limits) instead of squeezed 2/3/4-bit quants, preserving reasoning quality and abliteration while scaling decode bandwidth across both M5 Ultras.
- **Flagship 700B+ MoEs and higher-precision Flash models:** Fits 4-bit `GLM-5.3` (753B, ~380 to 440 GB with raised wired limits), plus uncompromised 6-bit/8-bit builds of `GLM-5.3-Flash`, `ERNIE 5.5 Flash`, and `Qwen3.8-Flash-Next` inside the strict 384 GB default cap.
- **Optional split mode:** Run the two 256 GB Macs independently as two parallel local orchestrators (for example, Mac #1 on `DeepSeek-V4.1-Flash-1214` and Mac #2 on `Qwen3.8-Flash-Next` or `ERNIE 5.5 Flash`) instead of one `TP=2` cluster.
- **Ceiling boundary:** Multi-trillion models such as `Kimi K3.1 Pro` (2.8T, ~1.56 TB native MXFP4) still exceed 512 GB and remain outside this footprint.
