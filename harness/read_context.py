"""Read track context over real MCP stdio and retain its responses as evidence."""

import argparse
import asyncio
import json
import os
import re
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main(track: str, label: str | None = None, documents: list[str] | None = None) -> None:
    params = StdioServerParameters(command=sys.executable,
        args=[str(ROOT / "harness/mcp_server.py")],
        env={**os.environ, "EXAM_TRACK": track, "PYTHONUTF8": "1"})
    responses = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            calls = [("list_documents", {}), ("project_status", {}),
                ("read_document", {"name": "brief"}),
                ("read_document", {"name": "instructions"})]
            calls.extend(("read_document", {"name": name}) for name in (documents or []))
            for name, arguments in calls:
                result = await session.call_tool(name, arguments)
                if result.isError:
                    raise RuntimeError(result)
                responses.append({"tool": name, "arguments": arguments,
                                  "content": [c.text for c in result.content if c.type == "text"]})
    suffix = f"-{label}" if label else ""
    target = ROOT / "docs/evidence" / f"{track}-mcp-context{suffix}.json"
    target.write_text(json.dumps(responses, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(target)
    for response in responses:
        print(response["tool"], *response["content"], sep="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("track", choices=["setup", "vibe", "sdd"])
    parser.add_argument("--label", help="Separate evidence snapshot, lowercase letters/digits/hyphens")
    parser.add_argument("--document", action="append", default=[], help="Additional MCP document ID")
    args = parser.parse_args()
    if args.label and not re.fullmatch(r"[a-z0-9-]+", args.label):
        parser.error("Invalid evidence label")
    asyncio.run(main(args.track, args.label, args.document))
