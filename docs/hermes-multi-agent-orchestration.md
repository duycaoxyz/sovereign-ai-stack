# Hermes Multi-Channel Orchestration (Telegram, Slack & Antigravity)

How each isolated VM runs an always-on **Hermes** gateway on local GPUs, connects to Telegram and Slack under strict per-VM boundaries, and delegates heavy engineering tasks to **Antigravity (`agy`)**, **Claude Code**, or local **`opencode`** workers.

## Architecture

```
Telegram (per-VM bot)  ──┐
Slack (team channel)   ──┼──▶ Hermes Gateway (PM2, Card A :8080 320K Qwen4)
Voice / Grokbot        ──┘       │
                                 ├── Fast chat / vision ──▶ Card A (llama-inkling-a, 132 tok/s)
                                 ├── Parallel subagents ──▶ Card B 3-slot llm-pool (:8085) + opencode
                                 └── Heavy repo edits   ──▶ Antigravity HTTP API / Claude Code session
```

## Channel Rules

1. **Telegram (1:1 per-VM bot isolation):**
   - Each VM owns its own bot token and sender allowlist. A VM never reuses another VM's bot or chat credentials.
   - Replies identify the originating session and VM so concurrent runs stay traceable.
2. **Slack (team agent channels only, never DMs):**
   - Team VMs connect Hermes to a designated `#team-agent` channel for shared visibility across teammates.
   - Direct-message replies are blocked by policy (`scripts/hermes_agy_bridge.py`) so no private DM leaks cross-context.
3. **Delegation to Antigravity (`agy`) & Claude Code:**
   - Hermes handles triage, memory lookup, and fast tool calls on Card A (320K unified context).
   - When a task requires multi-file code edits, Playwright QA, or complex git workflows, Hermes hands off a structured payload to Antigravity's local HTTP conversation API (or writes a handoff note and spawns a Claude Code session in the target initiative folder).
   - Both agents read the same generated `session-map.md` (synced every 15 minutes from Notion/AFFiNE) and append-only `agent-sync.md` so work never collides.

## Reference Code

- Routing and channel-policy enforcement: [`scripts/hermes_agy_bridge.py`](../scripts/hermes_agy_bridge.py)
- Multi-slot Card B load balancer: [`scripts/gpu_pool_router.py`](../scripts/gpu_pool_router.py)
- Example local routing config: [`configs/hermes-local-routing.example.yaml`](../configs/hermes-local-routing.example.yaml)
