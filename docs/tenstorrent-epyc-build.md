# Open-Silicon Bare-Metal Server: AMD EPYC 7532 + 2x Tenstorrent Blackhole p150a

Dedicated bare-metal inference node built from parts to run open-weight LLMs on an open-source hardware and software stack (Tenstorrent `TT-Metalium`, `TT-NN`, and `tt-vllm`) without proprietary CUDA lock-in.

## Why Build a Dedicated Open-Silicon Node

Running local models on consumer eGPU links (OCuLink and USB4) proved the operational value of owned compute, scaling from a single Radeon R9700 eGPU up to dual RX 7900 XTX cards hitting 243.5 tok/s on `Qwen4-35B-A3B` (`Strata-rdna3` + DFlash2). However, eGPU links cap host-to-device bandwidth and prevent direct chip-to-chip fabric scaling.

Tenstorrent Blackhole `p150a` cards expose native 800G Ethernet mesh ports (`QSFP-DD`) and an open-source kernel compiler stack (`TT-Metalium`). Pairing two `p150a` cards on an AMD EPYC SP3 host gives full PCIe 4.0 x16 lanes per accelerator, direct 800G cross-card mesh interconnect, and clean headroom to expand to a 4-card mesh without replacing the motherboard or power rails.

## Hardware Bill of Materials (Ordered Dec 2026)

| Subsystem | Component | Role and Sizing Rationale |
|---|---|---|
| Accelerators | **2x Tenstorrent Blackhole `p150a`** (32 GB GDDR6 each, 64 GB total) | Open-silicon inference and disaggregated prefill/decode on `TT-Metalium` / `tt-vllm`. |
| Mesh Interconnect | **4x FS Inc. QSFP-DD 800G 0.5m Cross DAC** (32AWG) | Direct low-latency chip-to-chip Ethernet mesh between Blackhole cards (no switch overhead). |
| Motherboard | **Gigabyte MZ32-AR0** (AMD EPYC 7001/7002/7003 SP3, 16 DIMM, 4x PCIe x16) | Full server BMC/IPMI management and PCIe 4.0 lane layout sized for up to 4 accelerators. |
| CPU | **AMD EPYC 7532** (32 cores / 64 threads, 256 MB L3, 128 PCIe 4.0 lanes) | Unthrottled PCIe 4.0 x16 per card plus ample CPU headroom for tokenization, RAG indexing, and host preprocessing. |
| Memory | **Micron 128 GB DDR4-3200 ECC** (8x16 GB `PC4-3200AA-RE2-12`) | Populates all 8 EPYC memory channels for full host memory bandwidth and ECC reliability. |
| Storage | **Corsair MP600 Elite 2 TB** M.2 PCIe Gen4 x4 NVMe SSD (with heatsink) | Fast local weight staging (eliminates network-mount cold-start bottlenecks). |
| Power | **2x Thermaltake Toughpower GT 1200W** 80+ Gold ATX 3.1 + 24-pin Dual PSU Sync Adapter | 2,400 W combined headroom with matched rails for 2x `p150a` now and 4x cards later. |
| Chassis & Cooling | **Kingwin 8-GPU Open-Air Aluminum Frame**, **4x Glotrends 300mm PCIe 4.0 x16 Risers**, **Arctic Freezer 4U-M Rev. 2 (SP3)**, **5x Arctic P12 Pro PST** 120mm PWM fans | High-airflow open-frame layout for blower-style accelerators with independent external power/reset switch. |

## Bring-Up and Verification Plan (Q1 2027)

1. **Pre-POST BMC and BIOS check:** Verify Gigabyte MZ32-AR0 BIOS revision over IPMI/BMC for EPYC 7532 (Rome) compatibility, enable Above 4G Decoding, SR-IOV, and ReBAR/IOMMU before seating risers.
2. **Power isolation:** Feed motherboard, CPU, and Card 0 from PSU 1, and Card 1 (plus future Cards 2-3) from PSU 2 via the 24-pin sync starter. Never mix rails across PSUs on a single accelerator.
3. **PCIe and mesh validation:** Verify PCIe 4.0 x16 link width on both risers (`lspci -vv`), install `tt-kmd` and `tt-smi`, confirm firmware levels, and verify 800G QSFP-DD mesh link training across all 4 cross DAC cables.
4. **Inference benchmarking:** Run reproducible `tt-vllm` / `TT-Metalium` sweeps measuring short-context decode, 65K/115K context depth, prefill throughput, and wall power per token against the dual RX 7900 XTX (`Strata-rdna3`) baseline.
