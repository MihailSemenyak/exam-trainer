"""Verify Linux containers, Compose, PostgreSQL and Valkey, then remove test services."""

import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def docker_executable() -> str:
    found = shutil.which("docker")
    if found:
        return found
    for location in [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/DockerDesktop/resources/bin/docker.exe",
        Path.home() / "AppData/Local/Programs/DockerDesktop/resources/bin/docker.exe",
        Path("C:/Program Files/Docker/Docker/resources/bin/docker.exe"),
    ]:
        if location.is_file():
            return str(location)
    raise SystemExit("BLOCKED: Docker CLI not found")


def docker_environment(docker: str) -> dict[str, str]:
    # An already-open Codex process retains PATH from before the installation.
    # Keep the installed credential helper discoverable without changing auth settings.
    return {**os.environ, "PATH": str(Path(docker).parent) + os.pathsep + os.environ.get("PATH", "")}


def main() -> None:
    docker = docker_executable()

    def run(arguments: list[str], timeout: int = 180) -> str:
        print("RUN:", " ".join(arguments), flush=True)
        result = subprocess.run([docker, *arguments], cwd=ROOT, timeout=timeout,
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                env=docker_environment(docker))
        print(result.stdout, end="", flush=True)
        if result.stderr:
            print(result.stderr, end="", flush=True)
        result.check_returncode()
        return result.stdout.strip()

    run(["version"])
    run(["compose", "version"])
    if run(["info", "--format", "{{.OSType}}"], timeout=30) != "linux":
        raise SystemExit("BLOCKED: Linux container engine required")
    run(["run", "--rm", "hello-world"], timeout=180)
    compose = ["compose", "-p", "exam-harness-smoke", "-f", str(ROOT / "harness/compose.smoke.yaml")]
    run([*compose, "config", "--quiet"])
    try:
        run([*compose, "up", "-d", "--wait", "--wait-timeout", "90"], timeout=600)
        value = run([*compose, "exec", "-T", "db", "psql", "-U", "smoke", "-d", "smoke",
                     "-tAc", "SELECT 1"])
        if value != "1":
            raise RuntimeError("Unexpected PostgreSQL response")
        if run([*compose, "exec", "-T", "cache", "valkey-cli", "PING"]) != "PONG":
            raise RuntimeError("Unexpected Valkey PING response")
        run([*compose, "exec", "-T", "cache", "valkey-cli", "SET", "exam:smoke", "verified", "EX", "60"])
        if run([*compose, "exec", "-T", "cache", "valkey-cli", "GET", "exam:smoke"]) != "verified":
            raise RuntimeError("Unexpected cached value")
    finally:
        run([*compose, "down"], timeout=90)
    print("PASS: Docker, Compose, PostgreSQL and Valkey")


if __name__ == "__main__":
    main()
