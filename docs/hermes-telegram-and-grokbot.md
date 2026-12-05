# Hermes, Telegram, and Grokbot Voice-to-Agent

Patterns for running always-on personal and team AI agents across Telegram, voice, and persistent coding sessions without brittle hacks.

## 1. One reactive Telegram agent and an independent fallback

Consolidate reactive chat onto a single Hermes gateway backed by local GPU inference (`$0/tok`) with automatic OpenRouter failover. Keep a second, completely independent bot wired directly to a cloud coding subscription as an out-of-band fallback if local inference or the primary gateway goes down.

## 2. Upgrade-safe hardening (never patch inside the package)

In-package edits to agent libraries silently revert on the next `pip` or CLI upgrade. Keep all operational hardening in two persistent places:

- **Config level:** Context window limits, `enable_thinking: false` kwargs for Qwen-family models (preventing empty replies when thinking burns `max_tokens`), and explicit provider failover order.
- **User plugins and watchdogs:** Custom tool plugins (such as `duy-files` RAG prefetch and `web-crawl4ai` local search) plus external 2-minute cron watchdogs (`circuit-breaker` for runaway loops and `queue-guard` for wedged chat turns).

## 3. Persistent Hermes-to-coding-agent bridge

Rather than spawning ephemeral one-off shells, maintain a named `tmux` session (`agentsync`) started on reboot. Hermes relays complex multi-file coding or infrastructure tasks into the persistent session via a thin bridge script, allowing a human to attach directly to the live session at any time to inspect or take over.

## 4. Voice-to-agent orchestration (Grokbot over MCP)

For hands-free work, pair a fast voice interface (Grokbot or local LFM3-Omni at 0.18 s first audio) with a remote MCP server that can read project state, query the session map, and spawn or reply to async coding-agent tasks.

Two guardrails keep voice orchestration safe:
- **Read-back confirmation:** For any destructive or external action (sending messages, modifying production routes), the voice agent reads back the exact action and waits for explicit spoken confirmation.
- **No proactive spam:** Scheduled background jobs may only ask short capture questions that log user replies (`--no-agent --script`), never unsolicited status essays.
