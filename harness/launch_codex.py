"""Launch an interactive Codex session with an explicit MCP track."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("track", choices=["setup", "vibe", "sdd"])
    parser.add_argument("--model", help="Exact model ID available in your Codex account")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    executable = shutil.which("codex.cmd") or shutil.which("codex")
    if not executable:
        parser.error("Codex CLI is not on PATH")
    overrides = {
        "mcp_servers.exam-harness.command": sys.executable,
        "mcp_servers.exam-harness.args": [str(ROOT / "harness/mcp_server.py")],
        "mcp_servers.exam-harness.cwd": str(ROOT),
        "mcp_servers.exam-harness.env.EXAM_TRACK": args.track,
        "mcp_servers.exam-harness.env.PYTHONUTF8": "1",
    }
    cwd = ROOT if args.track == "setup" else ROOT / args.track
    command = [executable, "-C", str(cwd)]
    for key, value in overrides.items():
        command.extend(["-c", f"{key}={json.dumps(value)}"])
    if args.model:
        command.extend(["--model", args.model])
    command.append(
        "Используй $exam-workflow. Режим: " + args.track + ". "
        "Вызови list_documents и project_status MCP exam-harness. "
        "Покажи фактический статус и ожидай следующего задания; не меняй файлы."
    )
    if args.dry_run:
        print(json.dumps({"cwd": str(cwd), "command": command}, ensure_ascii=False, indent=2))
        return 0
    return subprocess.call(command, cwd=cwd)


if __name__ == "__main__":
    raise SystemExit(main())

