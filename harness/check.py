"""Run real checks, failing explicitly when an application is not present."""

import argparse
import importlib.metadata
import shutil
import subprocess
import sys
from pathlib import Path

from check_docker import docker_environment, docker_executable

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("track", choices=["setup", "vibe", "sdd"])
    args = parser.parse_args()
    if args.track == "setup":
        required = ["AGENTS.md", ".agents/skills/exam-workflow/SKILL.md",
                    "harness/mcp_server.py", ".codex/config.toml"]
        missing = [p for p in required if not (ROOT / p).is_file()]
        try:
            print("MCP SDK:", importlib.metadata.version("mcp"))
        except importlib.metadata.PackageNotFoundError:
            missing.append("installed mcp SDK")
        for executable in ["git", "codex.cmd" if sys.platform == "win32" else "codex"]:
            if not shutil.which(executable):
                missing.append(executable)
        try:
            print("Docker:", docker_executable())
        except SystemExit:
            print("Docker: NOT FOUND (application stage blocked)")
        print("BLOCKED: " + ", ".join(missing) if missing else "PASS: setup files and tools available")
        return int(bool(missing))
    app = ROOT / args.track
    if not (app / "manage.py").is_file():
        print(f"BLOCKED: {args.track}/manage.py not created")
        return 2
    try:
        docker = docker_executable()
    except SystemExit:
        print("BLOCKED: Docker not found")
        return 2
    for cmd in [[docker, "compose", "config", "--quiet"], *[
        [docker, "compose", "exec", "-T", "web", "python", "manage.py", *arguments]
        for arguments in [["check"], ["makemigrations", "--check", "--dry-run"], ["test", "--noinput"]]
    ]]:
        print("RUN:", " ".join(cmd), flush=True)
        result = subprocess.run(cmd, cwd=app, env=docker_environment(docker))
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

