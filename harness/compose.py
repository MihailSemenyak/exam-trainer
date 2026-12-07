"""Run Docker Compose for one implementation with the installed Docker PATH."""

import argparse
from pathlib import Path
import subprocess
from check_docker import docker_environment, docker_executable

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("track", choices=["vibe", "sdd"])
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.command:
        parser.error("Pass a Compose subcommand, e.g. vibe ps")
    docker = docker_executable()
    raise SystemExit(subprocess.call([docker, "compose", *args.command],
        cwd=ROOT / args.track, env=docker_environment(docker)))
