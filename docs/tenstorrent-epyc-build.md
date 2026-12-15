# Open-Silicon Inference Build: Tenstorrent Blackhole p150a (Phase 0 to Phase 2)

Phased bare-metal open-silicon build scaling from a live single Tenstorrent Blackhole `p150a` (Phase 0, Dec 2026) to a dedicated AMD EPYC 7532 rack hosting `2x p150a` over 800G QSFP-DD mesh (Phase 1, Jan 2027) and `4x p150a` + 256 GB ECC (Phase 2).

## Live Phase 0: Single Blackhole `p150a` in Production (Dec 2026)

Since 2026-12-15, a single Tenstorrent Blackhole `p150a` (`32 GiB` GDDR6, 120 Tensix tiles) over TB5/USB4 serves all local LLM traffic (Hermes chat, OpenCode coding, and subagent workers) while the companion AMD RX 7900 XTX (`24 GiB`, OCuLink) stays unloaded for on-demand ComfyUI media and local tools.

### Measured Live Performance (`tt-lab-qwen4` `deef4b23a76e`)

| Metric | Measured Result |
|---|---|
| Model & image profile | `OpenUncensored/Qwen4-35B-A3B-Uncensored` (`0b86787a`), `fast` BFP4/BFP8 images (`v2-t120-e7-d62-h7-mtp`, 19.56 GiB) |
| Short decode (code / prose) | **134.9 tok/s** code / **110.2-117.5 tok/s** prose |
| Cold prefill (14K / 41K / 57K) | **3,398** / **3,309** / **3,135 tok/s** |
| Mid-context decode (14K / 57K) | **101.2** / **107.3 tok/s** (exact needle recall at 57K) |
| Prefix-cache hit (14.5K, 99.8% cached) | **0.21 s** TTFT, **135.7 tok/s** decode |
| Live overnight agent turns at 187K context | **102-107 tok/s** end-to-end incl. tool calls (`187,680 / 187,706` cached) |
| Max context window | **1,048,576 tokens (1M)** BFP8 KV (MTP speculative decoding active to **262,144**) |
| Concurrency | 1-slot FIFO (`max_queued: 8`), text-only |
| Reliability | **2,348+ live completions** across 13+ hours, **zero faults** |
| Clocks / Power / Temp | **1350 MHz** AICLK, **960 MHz** AXICLK, **54 W** idle / **60 W** load, **64.8 C**, 2,000 RPM |
| Firmware / Driver | FW `19.17.1.0` (M3 `0.33.1.0`), `tt-kmd 2.13.1-pre`, 1 GiB hugepage DMA persisted in GRUB |

### On-Chip and Host Memory Footprint

- **`p150a` GDDR6 (32 GiB):** `~31.4 GiB` total (`19.56 GiB` BFP4/BFP8 weights + MTP head, `11.24 GiB` BFP8 1M KV + 262K MTP buffers, `~0.6 GiB` across 5 on-chip prefix-cache slots).
- **Host RAM (36 GiB LXC cap):** `25.9 GiB` (`MemoryHigh=27G`, `MemoryMax=30G`, `SwapMax=0`) holding the `21.1 GB` resident int8 n-gram table and `4.0 GiB` host prefix cache (4 contexts, 53 snapshots).
- **Trade-off against RX 7900 XTX (`Strata-rdna3` + DFlash2):** The RX 7900 XTX peaks higher on short code bursts (243.5 tok/s at 256K context and ~327 W board power). The single `p150a` delivers 4x context depth (1M vs 256K), flat 102-107 tok/s at 187K context, and a 54-60 W thermal envelope on open silicon.
- **Accuracy vs speed note:** The `fast` image set (`19.56 GiB`, all-BFP4 routed experts + BFP4 LM head) enables 1M context and 5 prefix slots. Once Phase 1 adds a second card and 128 GB RAM, moving interactive coding to the calibrated `default` profile (`24.85 GiB`, BFP8 experts + BFP8 LM head) recovers KL/perplexity while keeping a second card for parallel traffic.

Reference systemd unit: [`configs/llm-card-b-tt-p150a.service`](../configs/llm-card-b-tt-p150a.service).

## Phased Build Roadmap (Phase 0 to Phase 2)

| Phase | Hardware | RAM & Interconnect | Target Workloads |
|---|---|---|---|
| **Phase 0 (Live, Dec 2026)** | `1x Blackhole p150a` (32 GiB) + idle RX 7900 XTX (24 GiB) | 36 GiB LXC RAM, TB5/USB4 | Sole local LLM (`Qwen4-35B-A3B` at 1M ctx, 134.9 tok/s code, 54-60 W). Single-card alternatives include `Inkling-2-Mini` (tool-use/search specialist), `Qwen3.8-27B` VLM, and on-demand STT/TTS/OCR. |
| **Phase 1 (Jan 2027)** | `2x Blackhole p150a` (64 GiB) on EPYC 7532 rack | 128 GB 8-channel DDR4-3200 ECC, 4x 800G QSFP-DD cross DACs | Removes the 36 GB RAM cap and FIFO bottleneck. **Mode A (2 independent cards):** Card 1 `Qwen4-35B-A3B` (`default` BFP8-expert profile) for coding/terminal loops + Card 2 `Inkling-2-Mini` (or second `Qwen4`) for parallel Hermes tool-use/search. **Mode B (QSFP `TP=2`):** `Qwen4` full-FP8 experts, `Inkling-2-Mini` TP=2 (99-132 tok/s), `Qwen3-Coder-Next` (80B MoE), `GLM-4.5-Air` (106B MoE), `Gemma-4-31B-it`. |
| **Phase 2 (2027)** | `4x Blackhole p150a` (128 GiB, QuietBox 2 class) | 256 GB DDR4 ECC, 2x2 QSFP mesh | Unlocks 120B-125B all-in-VRAM MoEs (`gpt-oss-120b`, `Qwen3.8-Flash-Next` 125B VLM, `Ornith-1.5-122B` VLM, `Nemotron-3.5-Super-VL-120B`, `Mistral-Small-4-119B`, `GLM-5.3-Flash`) and 220B-397B hybrid VRAM+RAM MoEs (`MiniMax-M2.7` 230B, `Hy4-flash` 220B, `Inkling-Small` 276B, `Ornith-1.5-397B`, `DeepSeek-V4.1-Flash` hybrid). |

## Dedicated Rack Bill of Materials (Ordered Dec 2026, Phase 1 Bring-Up Jan 2027)

| Subsystem | Component | Role and Sizing Rationale |
|---|---|---|
| Accelerators | **2x Tenstorrent Blackhole `p150a`** (32 GiB GDDR6 each, 64 GiB total; expanding to 4x in Phase 2) | Open-silicon inference on `tt-lab-qwen4`, `TT-Metalium`, and `tt-vllm`. |
| Mesh Interconnect | **4x FS Inc. QSFP-DD 800G 0.5m Cross DAC** (32AWG) | Direct low-latency chip-to-chip Ethernet mesh between Blackhole cards (no switch overhead). |
| Motherboard | **Gigabyte MZ32-AR0** (AMD EPYC 7001/7002/7003 SP3, 16 DIMM, 4x PCIe x16) | Server BMC/IPMI management and PCIe 4.0 lane layout sized for 4 accelerators. |
| CPU | **AMD EPYC 7532** (32 cores / 64 threads, 256 MB L3, 128 PCIe 4.0 lanes) | Unthrottled PCIe 4.0 x16 per card plus CPU headroom for tokenization, prefix caches, and RAG indexing. |
| Memory | **Micron 128 GB DDR4-3200 ECC** (8x16 GB `PC4-3200AA-RE2-12`, expanding to 256 GB in Phase 2) | Populates all 8 EPYC memory channels for full host memory bandwidth and ECC reliability. |
| Storage | **Corsair MP600 Elite 2 TB** M.2 PCIe Gen4 x4 NVMe SSD (with heatsink) | Local weight staging for BF16 checkpoints, converted BFP4/BFP8 images, and n-gram tables. |
| Power | **2x Thermaltake Toughpower GT 1200W** 80+ Gold ATX 3.1 + 24-pin Dual PSU Sync Adapter | 2,400 W combined headroom sized for 2x `p150a` in Phase 1 and 4x cards in Phase 2. |
| Chassis & Cooling | **Kingwin 8-GPU Open-Air Aluminum Frame**, **4x Glotrends 300mm PCIe 4.0 x16 Risers**, **Arctic Freezer 4U-M Rev. 2 (SP3)**, **5x Arctic P12 Pro PST** 120mm PWM fans | High-airflow open-frame layout for blower-style accelerators with independent power/reset switch. |

## Phase 1 Bring-Up Checklist (Jan 2027)

1. **Pre-POST BMC and BIOS check:** Verify Gigabyte MZ32-AR0 BIOS revision over IPMI/BMC for EPYC 7532 (Rome), enable Above 4G Decoding, SR-IOV, ReBAR/IOMMU, and persist 1 GiB hugepages in GRUB.
2. **Power isolation:** Feed motherboard, CPU, and Card 0 from PSU 1, and Card 1 (plus Phase 2 Cards 2-3) from PSU 2 via the 24-pin sync starter. Keep rails isolated per card.
3. **PCIe and mesh validation:** Confirm PCIe 4.0 x16 link width on both risers (`lspci -vv`), match `tt-kmd` and firmware (`19.17.1.0+`), and verify 800G QSFP-DD mesh training across all 4 cross DAC cables.
4. **Dual-card vs `TP=2` sweeps:** Benchmark independent 2-card serving (`Qwen4` BFP8-expert `default` + `Inkling-2-Mini`) against QSFP `TP=2` full-FP8 `Qwen4` and 80B-106B MoEs.
