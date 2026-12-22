"""Unit tests for GPU stats monitoring, UDP loop notifications, and Antigravity hooks."""
from __future__ import annotations

import json
import pathlib
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from retro18_display import encode_7seg_text, send_daemon_notification
from retro18_gpu import GpuStatsMonitor, format_gpu_stats_text
from install_antigravity_hook import install_hook

HOOK_SCRIPT = ROOT / "scripts" / "antigravity_notify_hook.py"


class TestGpuAndHooks(unittest.TestCase):
    def test_format_gpu_stats_text(self) -> None:
        cases = [
            ((0, 0), "G  0   0C"),
            ((1, 32), "G  1  32C"),
            ((42, 65), "G 42  65C"),
            ((99, 99), "G 99  99C"),
            ((100, 82), "G100  82C"),
            ((None, 50), "G --  --C"),
            ((50, None), "G --  --C"),
            ((None, None), "G --  --C"),
            ((-10, -150), "G  0 -99C"),
            ((150, 1500), "G100 999C"),
        ]
        for (pct, temp), expected in cases:
            with self.subTest(pct=pct, temp=temp):
                actual = format_gpu_stats_text(pct, temp)
                self.assertEqual(actual, expected)
                self.assertEqual(len(actual), 9)
                self.assertEqual(len(encode_7seg_text(actual)), 9)

    def test_gpu_stats_monitor_fallback_and_failure(self) -> None:
        with mock.patch("retro18_gpu.ctypes.WinDLL", side_effect=OSError("no nvml")):
            mon = GpuStatsMonitor()
            fake_ok = subprocess.CompletedProcess(
                args=["nvidia-smi"], returncode=0, stdout="42, 65\n", stderr=""
            )
            with mock.patch("retro18_gpu.subprocess.run", return_value=fake_ok) as run_mock:
                self.assertEqual(mon.sample(), (42, 65))
                run_mock.assert_called_once()

            with mock.patch("retro18_gpu.subprocess.run", side_effect=OSError("no nvidia-smi")):
                self.assertEqual(mon.sample(), (None, None))
            mon.close()

    def test_send_daemon_notification_loops_udp(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as srv:
            srv.bind(("127.0.0.1", 0))
            srv.settimeout(2.0)
            port = srv.getsockname()[1]

            self.assertTrue(send_daemon_notification("HELLO", port=port, loops=3))
            data, _ = srv.recvfrom(4096)
            self.assertEqual(
                json.loads(data.decode("utf-8")),
                {"cmd": "scroll", "text": "HELLO", "loops": 3},
            )

    def test_antigravity_notify_hook_subprocess(self) -> None:
        cases = [
            (
                {"hookEventName": "Stop", "terminationReason": "NO_TOOL_CALL"},
                {"cmd": "scroll", "text": "ANTIGRAVITY DONE - NEEDS ATTENTION", "loops": 3},
            ),
            (
                {"hookEventName": "Stop", "terminationReason": "ERROR", "error": "boom"},
                {"cmd": "scroll", "text": "AGY ERROR - NEEDS ATTENTION", "loops": 3},
            ),
            (
                {"hookEventName": "Stop", "terminationReason": "USER_CANCELED"},
                None,
            ),
            (
                {"hookEventName": "PreToolUse", "toolCall": {"name": "ask_question"}},
                {"cmd": "scroll", "text": "ANTIGRAVITY NEEDS INPUT", "loops": 3},
            ),
        ]

        for payload, expected_udp in cases:
            with self.subTest(payload=payload), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as srv:
                srv.bind(("127.0.0.1", 0))
                srv.settimeout(0.25)
                port = srv.getsockname()[1]

                proc = subprocess.run(
                    [sys.executable, str(HOOK_SCRIPT), "--port", str(port), "--loops", "3"],
                    input=json.dumps(payload),
                    capture_output=True,
                    text=True,
                    timeout=5.0,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(proc.stdout.strip()), {"decision": "allow"})

                if expected_udp is None:
                    with self.assertRaises(socket.timeout):
                        srv.recvfrom(4096)
                else:
                    data, _ = srv.recvfrom(4096)
                    self.assertEqual(json.loads(data.decode("utf-8")), expected_udp)

    def test_install_antigravity_hook_preserves_existing(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_path = pathlib.Path(tmpdir) / "hooks.json"
            existing = {
                "existing-hook": {
                    "SessionStart": [{"type": "command", "command": "echo hi"}]
                }
            }
            hooks_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")

            out_path = install_hook(hooks_path=hooks_path)
            self.assertEqual(out_path, hooks_path)

            merged = json.loads(hooks_path.read_text(encoding="utf-8"))
            self.assertEqual(merged["existing-hook"], existing["existing-hook"])
            self.assertIn("retro18-notify", merged)

            entry = merged["retro18-notify"]
            self.assertEqual(len(entry["Stop"]), 1)
            self.assertEqual(entry["Stop"][0]["type"], "command")
            self.assertEqual(entry["Stop"][0]["timeout"], 5)
            self.assertIn("--loops 3", entry["Stop"][0]["command"])

            self.assertEqual(len(entry["PreToolUse"]), 1)
            self.assertEqual(entry["PreToolUse"][0]["matcher"], "ask_question")
            self.assertEqual(entry["PreToolUse"][0]["hooks"][0]["type"], "command")
            self.assertEqual(entry["PreToolUse"][0]["hooks"][0]["timeout"], 5)


if __name__ == "__main__":
    unittest.main()
