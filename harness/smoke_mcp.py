"""Exercise real stdio handshakes and read tools in all three tracks."""

import asyncio
import json
import os
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def check_track(track: str) -> dict:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "harness/mcp_server.py")],
        env={**os.environ, "EXAM_TRACK": track, "PYTHONUTF8": "1"},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            tools = await session.list_tools()
            assert {t.name for t in tools.tools} == {
                "list_documents", "read_document", "project_status"
            }
            for name in ["list_documents", "project_status"]:
                response = await session.call_tool(name, {})
                assert not response.isError, response
            brief = await session.call_tool("read_document", {"name": "brief"})
            assert not brief.isError
            assert "Экзаменатор" in brief.content[0].text
            for forbidden in ["../../.env", "AGENTS.md", "C:/Windows/win.ini"]:
                response = await session.call_tool("read_document", {"name": forbidden})
                assert response.isError, "Arbitrary path accepted"
            if track == "sdd":
                for forbidden in ["report", "setup", "vibe"]:
                    response = await session.call_tool("read_document", {"name": forbidden})
                    assert response.isError, "Cross-track document accepted"
            return {"track": track, "server": initialized.serverInfo.name,
                    "tools": [t.name for t in tools.tools], "result": "PASS"}


async def main() -> None:
    results = []
    for track in ["setup", "vibe", "sdd"]:
        results.append(await asyncio.wait_for(check_track(track), timeout=30))
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())

