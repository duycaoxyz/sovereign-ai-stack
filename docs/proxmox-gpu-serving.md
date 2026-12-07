# Proxmox and Bare-Metal GPU Serving

How to serve local LLMs, embeddings, full-duplex voice, and diffusion models reliably from a single dedicated Proxmox LXC GPU node to multiple isolated containers.

## Hardware layout and single-card policy

- **Hypervisor:** Minisforum UM890 Pro running Proxmox VE.
- **GPUs:** Two 24 GB AMD RX 7900 XTX cards (48 GB total VRAM) passed exclusively to the inference container: Card A on OCuLink (PCIe 4.0 x4) and Card B on USB4. No other container mounts GPU devices, preventing silent VRAM contention.
- **Strict single-card / no-splitting rule:** Production workloads never split a single model across two cards over eGPU links. Instead, each card runs an independent single-card replica of `Qwen4-35B-A3B-Heretic-IQ4_XS.gguf` (35B total / 3B active MoE) on `stew675/llama.cpp` `rdna-boosts` (commit `97fade1`, ROCm 7.2.4 `gfx1100`):
  - **Card A (OCuLink, `:8080` — Interactive & Vision):** 320K unified context (`-c 327680`), 2 slots, `q4_0` KV cache + vision (`mmproj`), measuring **132 tok/s** short, **108 tok/s** at 65K, **80 tok/s** at 115K, and **165.5 tok/s** 2-slot aggregate. Dedicated to interactive Hermes main chat, 320K orchestration, and vision.
  - **Card B (USB4, `:8082` + `llm-pool :8085` — Coding & Worker Pool):** 256K unified context (`-c 262144`), 3 slots, `q8_0` KV cache, `-ub 1024`, no vision, measuring **98-100 tok/s** short, **87 tok/s** at 65K, **80.5 tok/s** at 115K, and **2,618-2,718 tok/s** prefill. Dedicated to local `opencode` coding agents and parallel Hermes `delegate_task` subagents with zero interactive contention.
- **Empirical deep-context finding:** Plain `rdna-boosts` beat mainline `llama.cpp` + DFlash2 speculative decoding at deep context (**80 tok/s vs 48-51 tok/s at 115K**) and prose consistency while freeing 1 to 2 GiB VRAM.
- **Hot weight cache:** A dedicated USB4 SSD holds hot weights (165 GB+) and Python venv images. Direct reads measure **944 MB/s** against **107 MB/s** on network storage, cutting ComfyUI cold starts from 13+ minutes to ~2 minutes.
- **Hardware roadmap:** Expanding with **4x Tenstorrent Blackhole p150a (128 GB)** for disaggregated prefill/sovereign alternatives plus an ordered **Mac Studio M5 Ultra 256 GB** (arriving Feb 2027, 192 GB usable memory cap for large local MLX builds).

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

### 4. Proxmox host (`pve`) resilience and control plane

- **Bandwidth shaper (`wan-cap`):** Replaced `fq_codel` with an `sfq` leaf after diagnosing a kernel `skb` leak under sustained multi-guest downloads.
- **Host sentinels:** `pve-mem-sentinel`, `pve-storage-sentinel`, hourly `nvme-headroom` thin-pool guard, and `gpu-card-guard` (preventing ComfyUI media jobs from launching on a card serving a live LLM).
- **Backups:** Client-side encrypted Proxmox Backup Server (PBS) over a dedicated 10GbE NAS link using `sshfs` mounts to avoid a Linux CIFS slab leak.
