# Proxmox and Bare-Metal GPU Serving

How to serve local LLMs, embeddings, speech, and diffusion models reliably from a single dedicated Proxmox LXC GPU node to multiple isolated containers.

## Hardware layout

- **Hypervisor:** Minisforum UM890 Pro running Proxmox VE.
- **GPUs:** Two 24 GB AMD RX 7900 XTX cards (48 GB total VRAM) passed exclusively to the inference container: Card A on OCuLink (PCIe 4.0 x4) and Card B on USB4. No other container mounts GPU devices, preventing silent VRAM contention.
- **Hot weight cache:** A dedicated USB4 SSD holds hot weights (165 GB+) and Python venv images. Direct reads measure **944 MB/s** against **107 MB/s** on network storage, cutting ComfyUI cold starts from 13+ minutes to ~2 minutes.

## Critical bare-metal fixes

### 1. Dynamic `/dev/kfd` major number across kernel upgrades

On Linux, `/dev/kfd` receives a dynamic major device number (often `511` or `235`). After any Proxmox kernel upgrade, verify `grep kfd /proc/devices` on the host and update the LXC `cgroup2` allow rule, or ROCm silently loses GPU visibility.

### 2. Fixing the 106 W ROCm dual-process idle bug

Running two ROCm services on the same AMD GPU (for example, an omni voice model alongside an embedding server) can pin GPU core utilization at 100% and **106 W** while completely idle due to hardware queue oversubscription.

Setting `GPU_MAX_HW_QUEUES=1` on the secondary service (see [configs/systemd-rocm-idle-fix.conf](../configs/systemd-rocm-idle-fix.conf)) drops idle draw to **9 W** with zero measurable latency impact (32-chunk embedding batch unchanged at 0.38 s).

### 3. Power caps for acoustic and thermal control

Decode on modern LLMs is memory-bandwidth bound, while prefill hits the compute/power wall. Capping a 32 GB Radeon AI PRO R9700 from 300 W stock down to 250 W lowered hotspot temperature from **92 C to 86 C** while keeping decode completely flat (87.4 vs 86.6 tok/s) and trimming prefill by only 5%.

## Engine and slot routing

- **Slot router (`llm-pool`):** Exposes a single OpenAI-compatible HTTP endpoint across containers, routing background subagents to idle slots while keeping interactive chat responsive.
- **Engine diversity:** Benchmark `llama.cpp` (`rdna-boosts` + DFlash2/MTP), `hipfire` (Rust RDNA kernels, `mq4r`), and `Nib` (ROCm 7.2.4 + sparse pages + DSpark MTP) per model family. Live dual-card inference runs **Qwen4-35B-A3B abliterated** (55.5B multimodal IQ4_XS across 48 GB VRAM); single-card MoE decode ranges from 155 to 259 tok/s and dense 27B coding hits 85 to 124 tok/s with 2,243 tok/s prefill.
- **Card guard:** A lightweight systemd guard prevents ComfyUI media jobs from starting on a card currently serving a live LLM.
