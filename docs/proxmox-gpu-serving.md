# Proxmox and Bare-Metal GPU Serving

How to serve local LLMs, embeddings, full-duplex voice, and diffusion models reliably from a single dedicated Proxmox LXC GPU node to multiple isolated containers.

## Live Dual-GPU Layout (Dec 2026)

- **Hypervisor:** Minisforum UM890 Pro running Proxmox VE.
- **GPUs:** Two 24 GB AMD RX 7900 XTX cards (48 GB total VRAM) passed exclusively to the inference container: Card A on OCuLink (PCIe 4.0 x4) and Card B on USB4. No other container mounts GPU devices, preventing silent VRAM contention.
- **Strict single-card / no-splitting rule:** Production workloads never split a single model across two cards over eGPU links. Each card runs an independent single-card replica of `Qwen4-35B-A3B-Heretic` with `V2-DenseOnly:1.5` baked into the dense trunk at `Q8_0` (0% refusal, zero runtime LoRA overhead) on ROCm 7.2.4 (`gfx1100`):
  - **Card A (OCuLink, `:8080`, Interactive and Vision):** `stew675/llama.cpp` `rdna-boosts` (`97fade1`) serving `Qwen4-35B-A3B-Heretic-SMX4_L-V2.gguf` + `mmproj-Qwen4-35B-A3B-Q8_0.gguf`, 256K unified context, 2 slots, `q8_0/q8_0` KV cache, no DRY/presence penalties (which mutated file paths and code identifiers). Measured live: **111-121 tok/s** short and **88.4 tok/s** at 65K. Dedicated to interactive Hermes orchestration, vision, and guarded overflow.
  - **Card B (USB4, `:8082` + `llm-pool :8085`, Coding and Worker Pool):** `nicejunjie/Strata-rdna3` (`5a2a4d3`, `q4_lite` + `STRATA_PREFILL_MMQ=ON`) serving `qwen4-heretic-v2-trunk40.gguf` + Heretic-distilled `qwen4-35b-a3b-dflash2-apex-bf16cb.pack` (`--spec 8 --draft-conf 0.35`, `block-input`) + elastic GPU vision (`strata-vision-hip`), 256K `int8` KV, 100% VRAM resident with 2 GiB host conversation cache. Measured live: **232-244 tok/s** code (74% draft acceptance), **135-142 tok/s** prose, **144.6 tok/s** at 115K, **5,342 tok/s** prefill at 115K, and **220.2 tok/s** 3-concurrent FIFO aggregate.
- **Hot weight cache:** A dedicated USB4 SSD holds hot weights (165 GB+) and Python venv images. Direct reads measure **944 MB/s** against **107 MB/s** on network storage, cutting ComfyUI cold starts from 13+ minutes to ~2 minutes.
- **Next-stage open-silicon build:** Dedicated AMD EPYC 7532 + Gigabyte MZ32-AR0 + 128 GB 8-channel ECC + **2x Tenstorrent Blackhole `p150a` (64 GB)** with 4x 800G QSFP-DD cross DACs (full BOM in [tenstorrent-epyc-build.md](tenstorrent-epyc-build.md)), plus an ordered **Mac Studio M5 Ultra 256 GB** (arriving Feb 2027, 192 GB usable MLX memory cap).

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
