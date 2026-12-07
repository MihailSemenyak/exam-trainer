"""Read track context over real MCP stdio and retain its responses as evidence."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main(track: str) -> None:
    params = StdioServerParameters(command=sys.executable,
        args=[str(ROOT / "harness/mcp_server.py")],
        env={**os.environ, "EXAM_TRACK": track, "PYTHONUTF8": "1"})
    responses = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            for name, arguments in [("list_documents", {}), ("project_status", {}),
                ("read_document", {"name": "brief"}),
                ("read_document", {"name": "instructions"})]:
                result = await session.call_tool(name, arguments)
                if result.isError:
                    raise RuntimeError(result)
                responses.append({"tool": name, "arguments": arguments,
                                  "content": [c.text for c in result.content if c.type == "text"]})
    target = ROOT / "docs/evidence" / f"{track}-mcp-context.json"
    target.write_text(json.dumps(responses, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(target)
    for response in responses:
        print(response["tool"], *response["content"], sep="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("track", choices=["setup", "vibe", "sdd"])
    asyncio.run(main(parser.parse_args().track))
