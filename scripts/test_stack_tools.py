import os
import tempfile
import unittest
from pathlib import Path

from bench_llama_depth import BenchSample, build_filler_prompt, format_markdown
from gpu_pool_router import GpuPoolRouter
from hermes_agy_bridge import HermesOrchestrator, InboundEvent
from mcp_security import compute_s256_challenge, is_path_allowed, verify_pkce_s256
from vm_mcp_server import Principal, VmMcpServer


class SovereignStackTests(unittest.TestCase):
    def test_bench_markdown_and_prompt_scaling(self) -> None:
        p_short = build_filler_prompt(64)
        p_deep = build_filler_prompt(18000)
        self.assertGreater(len(p_deep), 50000)
        self.assertLess(len(p_short), 200)
        md = format_markdown([BenchSample("115K", 115000, 128, 42.3, 43.9, 2718.0, 80.5)])
        self.assertIn("| 115K | 115000 | 128 | 42.300 | 2718.0 | 80.5 |", md)

    def test_gpu_pool_least_loaded_and_circuit_breaker(self) -> None:
        router = GpuPoolRouter([("card-a", "http://127.0.0.1:8080", 2), ("card-b", "http://127.0.0.1:8082", 3)], failure_threshold=2, cooldown_seconds=30.0)
        w1 = router.acquire(now=100.0)
        self.assertIsNotNone(w1)
        router.release(w1.name, ok=False, now=101.0)
        w2 = router.acquire(now=102.0)
        # Least-loaded picks the other card first
        self.assertNotEqual(w1.name, w2.name)
        router.release(w2.name, ok=True, now=103.0)

        # Trip circuit breaker on card-a
        r2 = GpuPoolRouter([("card-a", "http://127.0.0.1:8080", 1)], failure_threshold=2, cooldown_seconds=30.0)
        for t in (10.0, 11.0):
            w = r2.acquire(now=t)
            self.assertIsNotNone(w)
            r2.release("card-a", ok=False, now=t)
        self.assertIsNone(r2.acquire(now=20.0))
        self.assertIsNotNone(r2.acquire(now=42.0))

    def test_pkce_s256_and_realpath_secret_guard(self) -> None:
        verifier = "a" * 64
        challenge = compute_s256_challenge(verifier)
        self.assertTrue(verify_pkce_s256(verifier, challenge))
        self.assertFalse(verify_pkce_s256("b" * 64, challenge))
        self.assertFalse(verify_pkce_s256("short", challenge))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            safe = root / "readme.md"
            safe.write_text("ok")
            env_file = root / ".env"
            env_file.write_text("SECRET=1")
            outside = Path(tmp) / "outside.txt"
            outside.write_text("nope")
            link_to_outside = root / "escape.txt"
            os.symlink(outside, link_to_outside)

            self.assertEqual(is_path_allowed(safe, [root])[0], True)
            self.assertEqual(is_path_allowed(env_file, [root])[0], False)
            self.assertEqual(is_path_allowed(link_to_outside, [root])[0], False)

    def test_vm_mcp_server_scopes_and_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vm"
            root.mkdir()
            note = root / "handoff.md"
            note.write_text("initial")
            srv = VmMcpServer(
                vm_name="dev-vm",
                public_origin="https://mcp.example.com",
                allowed_roots=[root],
                tokens={
                    "tok-ro": Principal("teammate-claude", frozenset({"vm:read"})),
                    "tok-rw": Principal("owner-grokbot", frozenset({"vm:read", "vm:write"})),
                },
            )
            meta = srv.protected_resource_metadata()
            self.assertEqual(meta["resource"], "https://mcp.example.com/mcp")
            ro = srv.authenticate("Bearer tok-ro")
            rw = srv.authenticate("Bearer tok-rw")
            self.assertIsNotNone(ro)
            self.assertIsNotNone(rw)
            # Read-only cannot append
            deny = srv.handle_jsonrpc({"id": 1, "method": "tools/call", "params": {"name": "append_note", "arguments": {"path": str(note), "text": "x"}}}, ro)
            self.assertIn("error", deny)
            # Write-scoped principal can append
            ok = srv.handle_jsonrpc({"id": 2, "method": "tools/call", "params": {"name": "append_note", "arguments": {"path": str(note), "text": "shipped"}}}, rw)
            self.assertIn("result", ok)
            self.assertIn("shipped", note.read_text())

    def test_hermes_orchestrator_channel_policy_and_routing(self) -> None:
        orch = HermesOrchestrator(vm_id="vm-a", allowed_telegram_senders={"u1"}, allowed_slack_channels={"C-TEAM"})
        # Cross-VM denied
        self.assertEqual(orch.route(InboundEvent("telegram", "vm-b", "u1", "dm", True, "hi")).target, "denied")
        # Slack DM denied
        self.assertEqual(orch.route(InboundEvent("slack", "vm-a", "u2", "D123", True, "hi")).target, "denied")
        # Slack team channel coding task -> Antigravity
        dec = orch.route(InboundEvent("slack", "vm-a", "u2", "C-TEAM", False, "/agy refactor mcp auth"))
        self.assertEqual(dec.target, "antigravity")
        self.assertEqual(dec.handoff_payload["prompt"], "refactor mcp auth")
        # Telegram research -> Card B pool
        self.assertEqual(orch.route(InboundEvent("telegram", "vm-a", "u1", "dm", True, "batch compare models")).target, "local_card_b_pool")
        # Telegram chat -> Card A
        self.assertEqual(orch.route(InboundEvent("telegram", "vm-a", "u1", "dm", True, "status")).target, "local_card_a")


if __name__ == "__main__":
    unittest.main()
