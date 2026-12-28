# Proxmox and Bare-Metal GPU Serving

How to serve local LLMs, embeddings, full-duplex voice, and diffusion models reliably from a single dedicated Proxmox LXC inference node to multiple isolated containers.

## Live Accelerator Layout (Dec 2026: Phase 0 Dual-Card `14-22`-Slot Pool + Stateless Render Engine)

- **Hypervisor:** Minisforum UM890 Pro running Proxmox VE (60.6 GiB host RAM, 1 GiB hugepage reserved via GRUB for Tenstorrent DMA; inference node provisioned with 52 GiB RAM).
- **Accelerators (56 GiB combined VRAM):** Passed exclusively to the inference container so no other guest contends for device memory:
  - **Card B (TB5/USB4, `/dev/tenstorrent/0`, RapidTT + 1M Long-Context Brain):** **Tenstorrent Blackhole `p150a`** (`32 GiB` GDDR6, 120 Tensix tiles, FW `19.17.1.0`, M3 `0.33.1.0`, `tt-kmd 2.13.1-pre`). Upgraded to **RapidTT** calibrated `Qwen4-35B-A3B` (**8-16 slots**, **524K KV**, native Vision, `enable_thinking=True` reasoning-toggle default, hot-switchable via `gpu ctl rapidtt`), alongside bare-metal `tt-lab-qwen4` (`deef4b23a76e`, **1M-token BFP8 KV**, **134.9 tok/s** code, **3,398 tok/s** prefill, **0.21 s** cached TTFT, **102-107 tok/s** live at **187K context**, **54-60 W / 65 C**, **2,348+ completions / 0 faults**). Reference unit: [`configs/llm-card-b-tt-p150a.service`](../configs/llm-card-b-tt-p150a.service). Standalone single-device Blackhole TTNN runtimes: [muse-glimmer-1.5-p150a](https://github.com/duycaoxyz/muse-glimmer-1.5-p150a) (`v11 Uncensored`: 1M `BFP4` KV, 96-core Split-KV FlashGQA, `461.6 GB/s` `x_coop` matmul, `743.9 tok/s` `B=32` batched, 8-slot continuous batching HTTP with `--trace-mode none` Metal trace fix, on-demand 50L ViT-G/14 vision) and [tt-hyperflow-h3-1p150](https://github.com/duycaoxyz/tt-hyperflow-h3-1p150) (`HyperFlow H3 Flash` joint 24 fps video + 32 kHz stereo audio in `14.53 GiB` `bfp8`, isolated `gpu hyperflow` CLI).
  - **Card A (OCuLink, PCIe 4.0 x4, 6-Slot Multimodal Coder + Stateless Media):** **Sapphire AMD RX 7900 XTX** (`24 GiB`) running `rdna-boosts` 6-slot `Muse Glimmer 1.5` (`262K` KV + Vision/OCR; **74.3 tok/s** 1x code decode, **109.1 tok/s** 6x aggregate, **919 tok/s** 6K prefill) behind `:8080`, `:8089`, and `:8085`. Swaps on demand to the 8-service `card-c-tools` specialist stack or stateless RAM-only (`/dev/shm` `PreviewImage`, hourly 60-minute purge timer) ComfyUI (`NoctQ V4` + 8-step turbo LoRA, `Qwen-Image 2.1` RGBA/multi-ref/2K presets, `Z-Image-Turbo` with `Qwen3-4B`).
  - **Canonical `:8085` `llm-pool` (`14-22` concurrent slots, `384K` default context):** Context-, load-, and capability-aware router across Card B (`8-16` RapidTT slots) and Card A (`6` `rdna-boosts` slots) with automatic `LONG_CTX_UPSTREAM` overflow (prompts >180K route directly to the `p150a` long-context backend), `MAX_TOKENS_CAP` clamping for speculative/DFlash2 backends, and `gpu ctl rapidtt` hot-switching.
- **Centralized Stateless Render Engine (`gpu render`):** The `52 GiB` GPU node runs Node 22, HyperFrames `0.10.79`, Remotion, and Puppeteer Chromium on fast NVMe/SSD scratch (`gpu render hyperframes`, `gpu render remotion`) so thin agent VMs offload heavy 4K Chromium compositions into isolated `0700` temp dirs and stream back `.mp4` without OOMing. Combined with `gpu hyperflow` (RX 7900 XTX 32B prompt encode + VAE decode, `p150a` 47-block denoise), this completed a 12-clip dual-card 45 s 1080p launch film with local music and TTS mix.
- **Prior dual-RX 7900 XTX ROCm 7.2.4 baseline (kept for reference):**
  - **Card A (`configs/llama-card-a-qwen4.service`):** `stew675/llama.cpp` `rdna-boosts` (`97fade1`) serving `Qwen4-35B-A3B-Heretic-SMX4_L-V2.gguf` + `mmproj-Qwen4-35B-A3B-Q8_0.gguf`, 256K unified context, 2 slots, `q8_0/q8_0` KV cache. Measured live: **111-121 tok/s** short and **88.4 tok/s** at 65K.
  - **Card B (`configs/llama-card-b-qwen4.service`):** `nicejunjie/Strata-rdna3` (`5a2a4d3`, `q4_lite` + `STRATA_PREFILL_MMQ=ON`) + Heretic-distilled DFlash2 (`--spec 8 --draft-conf 0.35`) + elastic GPU vision (`strata-vision-hip`), 256K `int8` KV, 100% VRAM resident. Measured live: **232-244 tok/s** code (74% draft acceptance), **135-142 tok/s** prose, **144.6 tok/s** at 115K, **5,342 tok/s** prefill at 115K, and **220.2 tok/s** 3-concurrent FIFO aggregate.
- **Hot weight cache:** A dedicated USB4 SSD holds hot weights (165 GB+), BF16 checkpoints, BFP4/BFP8 images, and Python venv images. Direct reads measure **944 MB/s** against **107 MB/s** on network storage, cutting ComfyUI cold starts from 13+ minutes to ~2 minutes.
- **Phased scaling (Phase 1 Mid Jan 2027 to Phase 3b):** Moves all inference off the UM890 Pro onto a dedicated AMD EPYC 7532 + Gigabyte MZ32-AR0 rig with **2x Tenstorrent Blackhole `p150a` (64 GB) + 2x RX 7900 XTX (48 GB) + 128 GB ECC** and 4x 800G QSFP-DD DACs (`Phase 1`, Mid Jan 2027), adds **1x Mac Studio M5 Ultra 256 GB** for cloud-independent local orchestration (`Phase 2`, Feb 2027), expands EPYC to **4x `p150a` (128 GB) + 2x `7900 XTX` + 256 GB ECC** (`Phase 3a`), and scales to a **2x Mac Studio EXO cluster (512 GB)** over TB5 RDMA (`Phase 3b`). Full BOM and phased model roadmap: [tenstorrent-epyc-build.md](tenstorrent-epyc-build.md).

## Full-duplex local voice stack

All voice services run locally on the inference node on demand behind a mandatory read-back confirmation guardrail before executing side effects:

- **Turn-based speech:** Whisper STT (`:8196`) + Kokoro-82M TTS (`:8197`).
- **Full-duplex speech-to-speech:** Moshi (`:8998`) and MiniCPM-o 4.5 (`:8006`).

## Critical bare-metal and host-resilience fixes

### 1. Dynamic `/dev/kfd` major number across kernel upgrades

On Linux, `/dev/kfd` receives a dynamic major device number (often `511` or `235`). After any Proxmox kernel upgrade, verify `grep kfd /proc/devices` on the host and update the LXC `cgroup2` allow rule, or ROCm silently loses GPU visibility.

### 2. Fixing the 106 W ROCm dual-process idle bug

Running two ROCm services on the same AMD GPU (for example, an omni voice model alongside an embedding server) can pin GPU core utilization at 100% and **106 W** while completely idle due to hardware queue oversubscription. Setting `GPU_MAX_HW_QUEUES=1` on the secondary service (see [configs/systemd-rocm-idle-fix.conf](../configs/systemd-rocm-idle-fix.conf)) drops idle draw to **9 W** with zero measurable latency impact (32-chunk embedding batch unchanged at 0.38 s).

### 3. Power caps for acoustic and thermal control

Decode on modern LLMs is memory-bandwidth bound, while prefill hits the compute/power wall. Capping a 32 GB Radeon AI PRO R9700 from 300 W stock down to 250 W lowered hotspot temperature from **92 C to 86 C** while keeping decode completely flat (87.4 vs 86.6 tok/s) and trimming prefill by only 5%.

### 4. Proxmox host resilience and control plane

- **Bandwidth shaper (`wan-cap`):** Replaced `fq_codel` with an `sfq` leaf after diagnosing a kernel `skb` leak under sustained multi-guest downloads.
- **Host sentinels:** `pve-mem-sentinel`, `pve-storage-sentinel`, hourly `nvme-headroom` thin-pool guard, and `gpu-card-guard` (preventing ComfyUI media jobs from launching on a card serving a live LLM).
- **Backups:** Client-side encrypted Proxmox Backup Server (PBS) over a dedicated 10GbE NAS link using `sshfs` mounts to avoid a Linux CIFS slab leak.
