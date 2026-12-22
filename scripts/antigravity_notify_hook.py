from __future__ import annotations

import argparse
import json
import socket
import sys
from typing import Any


def resolve_message(payload: dict[str, Any], override: str | None = None) -> str | None:
    """Return notification text for the given hook payload, or None to skip."""
    if override:
        return override

    event_name = payload.get("hookEventName")
    if event_name == "Stop":
        reason = payload.get("terminationReason")
        if reason == "USER_CANCELED":
            return None
        if reason == "ERROR" or bool(payload.get("error")):
            return "AGY ERROR - NEEDS ATTENTION"
        return "ANTIGRAVITY DONE - NEEDS ATTENTION"

    if (
        event_name == "PreToolUse"
        and isinstance(payload.get("toolCall"), dict)
        and payload["toolCall"].get("name") == "ask_question"
    ):
        return "ANTIGRAVITY NEEDS INPUT"

    return "ANTIGRAVITY DONE - NEEDS ATTENTION"


def send_udp_scroll(message: str, loops: int = 3, port: int = 18818) -> None:
    """Best-effort UDP scroll command to the retro18 display daemon."""
    packet = json.dumps({"cmd": "scroll", "text": message, "loops": loops}).encode("utf-8")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.5)
            sock.sendto(packet, ("127.0.0.1", port))
    except OSError:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Antigravity hooks.json lifecycle hook.")
    parser.add_argument("--message", type=str, default=None, help="Optional str override for message.")
    parser.add_argument("--loops", type=int, default=3, help="Number of scroll loops (default: 3).")
    parser.add_argument("--port", type=int, default=18818, help="Daemon UDP port (default: 18818).")
    parser.add_argument("--dry-run", action="store_true", help="Do not send UDP notification.")
    args = parser.parse_args()

    payload: dict[str, Any] = {}
    if not sys.stdin.isatty():
        try:
            raw = sys.stdin.read().strip()
            if raw:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    payload = parsed
        except Exception:
            payload = {}

    message = resolve_message(payload, args.message)
    if message is not None and not args.dry_run:
        send_udp_scroll(message, loops=args.loops, port=args.port)

    print(json.dumps({"decision": "allow"}), flush=True)


if __name__ == "__main__":
    main()
