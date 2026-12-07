# Local LLM inference levers and speculative decoding catalogue

Added 2026-11-22. Part 1 is what the fleet measured on its own cards (7900 XTX gfx1100, R9700 gfx1201,
ROCm 7.2). Part 2 is a catalogue from an outside chat session the operator pasted on 2026-11-22; nobody here has
checked its figures, so treat them as claims until a bench on our cards says otherwise.

How the levers stack: quantisation makes the model fit, an MoE keeps the active weights per token small,
speculation attacks the one-token-at-a-time decode, and kernels plus memory placement decide how much of
the card's bandwidth each token actually uses. The stack matters more than any single lever, and a lever
that helps one model can hurt the next one.

## Part 1. What we measured

Decode speed on a 24 GB card is set by bytes read per token. That is why the Qwen3.6-35B-A3B MoE (3B active)
runs at 252-259 tok/s on hipfire mq4r while the dense Qwen3.8-27B runs at 85-124 on the same card
(2026-11-08, `pve:/root/work/hipfire35-2026-11-08/REPORT.md`).

| Lever | Verdict here | Evidence |
|---|---|---|
| Quantisation, Q4 floor | Kept. the operator's floor is Q4; mq4r (hipfire `mq4g256 --uniform --no-q8-router`) is the speed recipe for the 35B, 18 GB, 262k context fits in 19 GB. | 2026-11-08 bench |
| Ternary 1.75 bpw (Bonsai 2 27B) | Rejected. 34 tok/s, 31% of bandwidth; ROCm low-bit kernels are about half as efficient as CUDA's. Smaller files do not help if the kernel is slow. | 2026-09-18 trial |
| MTP on a dense model | Kept on the 27B (llama.cpp MTP 3 + n-gram: about 140 tok/s chat, 535 on copy-heavy code edits). MTP 4 and adaptive n-max 9 were slower. | 2026-10-18/19 card A benches |
| MTP on the 35B MoE | Rejected. MTP K=3 on hipfire: chat 145 vs 259 without. hipfire leaves it off for `qwen3_5_moe`. Card A runs `--spec off`. | 2026-11-08 bench |
| N-gram / prompt lookup | Helps only on replies that copy the prompt (code edits). On hipfire 0.4.7 it broke at depth. 🔴 llama.cpp ngram-mod remembers earlier replies, so a repeated prompt inflates its score: bench with unique prompts. | 2026-11-06, 2026-11-21 lever bench `/root/work/hipfire-levers-2026-11-21/` |
| DFlash drafter | Not adopted. hipfire: code edits 324 tok/s but chat 68; hipfire serve will not pair a drafter with a local model. llama.cpp DFlash2 on Bonsai tied short decode only. `z-lab/Qwen3.6-35B-A3B-DFlash` is still untested on llama.cpp. | 2026-11-06, 2026-11-08 |
| Kernel builds | rdna-boosts llama.cpp build kept for llama.cpp work; rocWMMA build gave +8-13% deep decode only. hipfire 0.4.7 vs 0.4.5: prefill equal, decode +1-11%. On Qwen4-35B-A3B-Heretic-IQ4_XS (2026-12-07, `stew675/llama.cpp` `rdna-boosts` `97fade1`): plain decode doubled vs mainline (99.8 vs 49.6 tok/s on Card B; 132.1 tok/s on Card A), deep 115K decode jumped +56% to +69% (80.3 A / 80.5 B `q8_0` KV vs 51.5 / 47.7 mainline+DFlash2), and ~1.6-3 GiB VRAM freed. MTP `n_max=2` pushed Card B short code to 124.5-128.0 tok/s on `q4_0` KV but OOMed with vision (Card A) or `q8_0` KV (Card B). DFlash2 `n_max=3` was slower than plain at depth (57 vs 75-80 tok/s). Both cards run plain `rdna-boosts` (A: 320K `q4_0`+vision, B: 256K `q8_0`). | 2026-10-18, 2026-11-06, 2026-11-21, 2026-12-07 `/root/work/qwen4-rdna-boosts-2026-12-07/` |
| Vulkan instead of ROCm | Rejected. Decode +13%, prefill about 20 tok/s against 300-770 on ROCm (hybrid GatedDeltaNet ops). | 2026-10-08 |
| Prefill batch `-b 2048 -ub 512` | Kept on MoE: prefill +32% text, +49% image. It made dense 27B summaries worse, so test per model. | 2026-10-31, gpu README "LLM speed levers" |
| KV cache q8 / q4_0 | q8 KV on hipfire (quality), q4_0 on llama.cpp. q8 KV on llama.cpp gave no gain. fwht3 KV on hipfire was slower at depth. | 2026-10-18, 2026-11-06 |
| Multi-slot / batching | Rejected for Hermes. hipfire multi-slot dropped chat to 73 and edits to 29. One conversation per card keeps its prompt cache; round-robin re-reads whole chats. | 2026-11-06, hermes-lanes README |
| Inkling 2 Mini forks (2026-11-22, card B USB4, uncensored AD-Q4_K) | Stock llama.cpp afe77e1: 18.5 tok/s decode, 256k only at `-ub 64` (a dense relative-position mask, context x batch x heads, fills the card; the KV cache is 13 KB/token). GodGMN `inkling-rdna3` cb0e469: 37 tok/s, prefill 1,300, 512k with KV q8/q4 (768k q4/q4). apollosenvy turboquant c26f094: 43 tok/s, prefill 820, 384k with turbo3 KV. Forks are tuned for IQ4_NL: apollosenvy + IQ4_NL 67 tok/s, + uncensored LoRA 41. Builds in GPU-HOST `/mnt/t7-hot/llama-builds/`, script `/root/ink2.sh`. | 2026-11-22 |
| Splitting a model across cards | Not allowed. the operator's rule: one model per 24 GB card. | feedback |
| RAM/NVMe expert offload | Not used. Every inference job runs on the GPUs, never on the CPU. | feedback |

Bench rules that bit us:
- Check decode by wall clock. The hipfire stream figure once showed a dense 27B at 175 tok/s, which 960 GB/s
  cannot do; wall clock was about 82.
- Pass `--max-seq` to hipfire for a file path, or it caps context at 32768.
- Compare first runs or unique prompts (n-gram caches earlier answers).
- Depth matters: the 35B drops from 259 tok/s at short context to 172 at 32k and 97 at 100k.

## Part 2. Catalogue from the 2026-11-22 chat (not checked)

Core levers named in that session: quantisation (FP16/BF16 down to Q8, Q5, Q4_K_M, IQ formats), MTP heads,
n-gram speculation, "Strata" (described as a tiered engine: VRAM hot path, RAM cold experts, NVMe n-gram
tables; we have not found or tested it), and kernel work (FlashAttention, fused MoE kernels, paged or
quantised attention, CUDA/HIP graphs).

System levers: MoE, KV cache work (GQA/MQA, quantised KV, prefix caching), continuous batching, hot/cold expert
placement and offload, and engine choice (llama.cpp, MLX, vLLM, SGLang, hipfire here).

Speculative decoding family, in the order the field developed:
1. Draft model and target model: vanilla speculative decoding / speculative sampling.
2. Extra heads on the target: Medusa (heads plus tree attention), native MTP heads trained into the model
   (DeepSeek, GLM, Gemma and Qwen variants).
3. Feature-level drafting: EAGLE, EAGLE-2 (dynamic draft trees), EAGLE-3 (multi-layer feature fusion and
   training-time test; the chat called it the long-time production baseline).
4. Lookup with no training: n-gram / prompt lookup decoding, suffix decoding, REST (retrieval-based),
   lookahead decoding.
5. Trees of candidates: SpecInfer (several small drafters build a tree), tree attention in Medusa and EAGLE.
6. Block and diffusion drafting: DFlash (a block diffusion drafter, typically 16 tokens in one forward pass
   conditioned on target hidden states; claimed up to about 6x lossless, above EAGLE-3), DFlash 2
   (convolution plus path selector), DSpark (parallel backbone plus a sequential Markov head with
   confidence-scheduled verification; the chat claimed DeepSeek uses it in production at 60-85% faster
   per-user generation than MTP-1).
7. Self-speculative and hybrid: early exit and layer skipping, cascaded drafts, phrase-level drafting,
   adaptive or confidence-scheduled verification length, opt-in lossy verification.

Before adopting anything from Part 2, bench it on our cards against the current card A setup with unique
prompts and wall-clock decode, and record the result in Part 1.
