"""Install or update the retro18-notify lifecycle hook in ~/.gemini/config/hooks.json."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Any


def install_hook(
    hooks_path: pathlib.Path | None = None,
    python_exe: str | None = None,
    hook_script: pathlib.Path | None = None,
) -> pathlib.Path:
    """Merge the `retro18-notify` Stop and PreToolUse entries into `hooks_path`."""
    if hooks_path is None:
        hooks_path = pathlib.Path.home() / ".gemini" / "config" / "hooks.json"
    hooks_path.parent.mkdir(parents=True, exist_ok=True)
    if python_exe is None:
        python_exe = sys.executable
    if hook_script is None:
        hook_script = pathlib.Path(__file__).resolve().parent / "antigravity_notify_hook.py"

    data: dict[str, Any] = {}
    if hooks_path.exists():
        raw = hooks_path.read_text(encoding="utf-8").strip()
        if raw:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError(f"Expected JSON object in {hooks_path}, got {type(parsed).__name__}")
            data.update(parsed)

    cmd = f'"{python_exe}" "{hook_script}" --loops 3'
    data["retro18-notify"] = {
        "Stop": [{"type": "command", "command": cmd, "timeout": 5}],
        "PreToolUse": [
            {
                "matcher": "ask_question",
                "hooks": [{"type": "command", "command": cmd, "timeout": 5}],
            }
        ],
    }

    hooks_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return hooks_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Install retro18-notify hook into Antigravity hooks.json.")
    parser.add_argument("--hooks-path", type=pathlib.Path, default=None, help="Path to hooks.json")
    args = parser.parse_args()
    updated_hooks_path = install_hook(hooks_path=args.hooks_path)
    print(f"Installed retro18-notify hook in: {updated_hooks_path}")


if __name__ == "__main__":
    main()
