"""vram_first - keep generative models in VRAM on GPU-HOST's ComfyUI (both cards).

ComfyUI keeps the last job's models on the card. When the next job is a different kind (SeedVR2
upscale, then Wan video), the new model no longer fits and ComfyUI "loads partially", parking
gigabytes of weights in system RAM. Wan on both cards that way filled GPU-HOST's 40 GB and hung the box
(2026-10-05 14:11 and 17:54). the operator's rule: all generative inference runs in VRAM.

This node clears the card whenever a prompt's set of node types differs from the previous prompt's.
The same kind of job back to back (picker renders, a batch of stills) keeps its models warm.

Source: pve:/root/fleet-standard/gpu/server/comfy-vram-first.py. Installed on GPU-HOST as
/root/t7/comfyui/custom_nodes/vram_first.py (shared by :8188 card A and :8190 card B). Added 2026-10-05.
"""
import gc
import logging

import torch

import comfy.model_management as mm
import execution

_last = {"sig": None}
_orig = execution.PromptExecutor.execute_async


async def _execute_async(self, prompt, prompt_id, extra_data={}, execute_outputs=[]):
    try:
        sig = frozenset(str(n.get("class_type", "")) for n in prompt.values() if isinstance(n, dict))
        if _last["sig"] is not None and sig != _last["sig"]:
            names = ", ".join(type(getattr(m.model, "model", m.model)).__name__ for m in mm.current_loaded_models)
            before = torch.cuda.memory_reserved() >> 20
            mm.unload_all_models()
            # 2026-11-20: also drop the executor's cache. With --cache-ram the loader outputs stay
            # cached, so unloaded weights only moved to system RAM and stayed there (Wan weights from
            # 16 Nov were still held when a Qwen still ran on 20 Nov and pve ran out of memory).
            # Same call ComfyUI's own /free {"free_memory": true} makes.
            if hasattr(self, "reset"):
                self.reset()
            gc.collect()
            mm.soft_empty_cache(True)
            logging.info(f"[vram_first] different job kind: cleared the card and the RAM cache ({names or 'no tracked models'}; "
                         f"torch reserved {before} -> {torch.cuda.memory_reserved() >> 20} MiB)")
        else:
            logging.info(f"[vram_first] same job kind as last time ({len(sig)} node types): models kept")
        _last["sig"] = sig
    except Exception as e:  # never block a job over this
        logging.warning(f"[vram_first] skipped: {e}")
    return await _orig(self, prompt, prompt_id, extra_data, execute_outputs)


execution.PromptExecutor.execute_async = _execute_async
logging.info("[vram_first] active: the card is cleared between different kinds of job")

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}
