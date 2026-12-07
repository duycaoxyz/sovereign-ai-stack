# Hermes Gateway: Instructing Antigravity, Telegram, and Slack

This architecture splits always-on chat/triage from heavy multi-file software engineering across two dedicated local RX 7900 XTX GPUs and a persistent MCP orchestrator.

## 1. Topology

```
Telegram (per-VM bot) ──┐
                        ├──► Hermes Gateway (PM2, local Card A 320K Qwen4)
Slack (team channel)  ──┘        │
                                 ├──► Local Card B 3-slot llm-pool (:8085)
                                 │      (parallel research & subagent workers)
                                 │
                                 └──► orchestration/agy-orchestrator.mjs (MCP)
                                        └──► Antigravity (agy) persistent named channels
                                               (multi-file coding, builds, deploys, QA)
```

## 2. How Hermes Instructs Antigravity (`agy-orchestrator.mjs`)

Instead of spawning throwaway one-shot coding processes that lose context between turns, Hermes calls `orchestration/agy-orchestrator.mjs` over MCP:

- **Persistent named channels:** Each workstream (for example `infra`, `web`, `data`) maps to a durable Antigravity conversation ID stored in local state. Follow-up prompts resume the exact channel with full prior context.
- **Single-writer lock:** Each channel holds a lock so concurrent Telegram or Slack messages cannot interleave edits on the same repository.
- **Core MCP tools exposed to Hermes:**
  - `agy_ask(channel, prompt)` — sends an engineering task to a named Antigravity channel and returns the structured result.
  - `agy_channels()` — lists active channels, working directories, and lock state.
  - `vm_brief()` / `vm_search(query)` — queries the local FTS5 VM navigation index so Hermes locates exact files before delegating.

A clean Python reference of the message-routing and allowlist logic lives in `scripts/hermes_agy_bridge.py`.

## 3. Connecting Hermes to Telegram and Slack Safely

- **Per-VM Telegram bot isolation:** Every isolated VM runs its own Telegram bot token and sender allowlist. Bots are never shared across VMs, preventing cross-entity data leakage.
- **Slack channel scoping:** Hermes connects only to designated team agent channels (never Slack DMs) so every automated action is visible to the team and auditable.
- **No unsolicited proactive crons:** Scheduled jobs run as silent capture or hygiene checks; notifications fire only on threshold breaches or explicit user requests.
- **Zero contention with coding workers:** Card A (`:8080`, 320K unified context + vision) stays dedicated to Hermes interactive chat and orchestration, while Card B (`:8082` / `llm-pool :8085`, 256K 3-slot `q8_0` KV) absorbs `opencode` coding sessions and parallel `delegate_task` subagents.
