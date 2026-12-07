"""Create a local implementation .env with generated secrets, without overwriting."""

import argparse
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("track", choices=["vibe", "sdd"])
    args = parser.parse_args()
    target = ROOT / args.track / ".env"
    if target.exists():
        print("Existing .env preserved")
    else:
        example = (target.parent / ".env.example").read_text(encoding="utf-8")
        content = example.replace("replace-with-a-random-secret", secrets.token_urlsafe(64))
        content = content.replace("replace-with-a-random-password", secrets.token_urlsafe(32))
        with target.open("x", encoding="utf-8") as stream:
            stream.write(content)
        print("Local .env created; secret values not printed")
