"""Sanitized reference bridge: Hermes gateway routing Telegram/Slack messages to local LLM slots or Antigravity/Claude Code.

Illustrates three production orchestration rules:
1. Per-VM bot/channel isolation (Telegram DM allowlist; Slack restricted to team agent channels, never DMs).
2. Tiered routing: fast lookups stay on local Card A/B Qwen4 slots; heavy multi-file coding delegates to Antigravity/Claude Code.
3. Structured handoff envelopes so parent and coding agents share durable state without polling loops.
"""
from __future__ import annotations

import dataclasses
import json
import time
import urllib.request
from typing import Any


@dataclasses.dataclass(frozen=True)
class InboundEvent:
    channel: str          # "telegram" | "slack"
    vm_id: str
    sender_id: str
    room_id: str
    is_dm: bool
    text: str


@dataclasses.dataclass(frozen=True)
class RouteDecision:
    target: str           # "local_card_a" | "local_card_b_pool" | "antigravity" | "denied"
    reason: str
    handoff_payload: dict[str, Any] | None = None


CODING_PREFIXES = ("/code", "/build", "/agy", "/fix", "/refactor")


class HermesOrchestrator:
    def __init__(
        self,
        vm_id: str,
        allowed_telegram_senders: set[str],
        allowed_slack_channels: set[str],
        agy_api_url: str = "http://127.0.0.1:41863/conversations",
    ) -> None:
        self.vm_id = vm_id
        self.allowed_telegram_senders = allowed_telegram_senders
        self.allowed_slack_channels = allowed_slack_channels
        self.agy_api_url = agy_api_url

    def route(self, event: InboundEvent) -> RouteDecision:
        if event.vm_id != self.vm_id:
            return RouteDecision("denied", f"Cross-VM message rejected ({event.vm_id} != {self.vm_id})")

        if event.channel == "telegram":
            if event.sender_id not in self.allowed_telegram_senders:
                return RouteDecision("denied", "Telegram sender not on VM allowlist")
        elif event.channel == "slack":
            if event.is_dm:
                return RouteDecision("denied", "Slack DMs are disabled by policy; use team agent channel")
            if event.room_id not in self.allowed_slack_channels:
                return RouteDecision("denied", f"Slack channel {event.room_id} not on allowlist")
        else:
            return RouteDecision("denied", f"Unsupported channel: {event.channel}")

        lowered = event.text.strip().lower()
        if lowered.startswith(CODING_PREFIXES):
            prompt = event.text.strip().split(" ", 1)[-1]
            return RouteDecision(
                target="antigravity",
                reason="Multi-file engineering task delegated to Antigravity conversation API",
                handoff_payload={
                    "vm_id": self.vm_id,
                    "origin_channel": event.channel,
                    "origin_room": event.room_id,
                    "prompt": prompt,
                    "created_at": int(time.time()),
                },
            )

        if "research" in lowered or "batch" in lowered or "compare" in lowered:
            return RouteDecision("local_card_b_pool", "Parallel worker task routed to Card B 3-slot llm-pool")

        return RouteDecision("local_card_a", "Interactive request routed to Card A 320K Qwen4 orchestrator")

    def dispatch_to_antigravity(self, handoff: dict[str, Any], timeout: float = 15.0) -> dict[str, Any]:
        body = json.dumps({"initial_prompt": handoff["prompt"], "metadata": handoff}).encode("utf-8")
        req = urllib.request.Request(
            self.agy_api_url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
