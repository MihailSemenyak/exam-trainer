"""Read-only project MCP. Each process exposes only one development track."""

import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP

ROOT = Path(__file__).resolve().parents[1]
TRACK = os.environ.get("EXAM_TRACK", "setup")
if TRACK not in {"setup", "vibe", "sdd"}:
    raise ValueError("EXAM_TRACK must be setup, vibe or sdd")

COMMON = {
    "assignment": "docs/assignment.md",
    "brief": "docs/product-brief.md",
}
DOCUMENTS = {
    "setup": {
        "setup": "docs/agent-setup.md",
        "instructions": "AGENTS.md",
        "skill": ".agents/skills/exam-workflow/SKILL.md",
    },
    "vibe": {"instructions": "vibe/AGENTS.md", "report": "docs/vibe-report.md"},
    "sdd": {
        "instructions": "sdd/AGENTS.md",
        "spec": "sdd/specs/spec.md",
        "plan": "sdd/specs/plan.md",
        "tasks": "sdd/specs/tasks.md",
    },
}
ALLOWED = COMMON | DOCUMENTS[TRACK]
MAX_BYTES = 128 * 1024
mcp = FastMCP("exam-harness")
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}


def document_path(name: str) -> Path:
    if name not in ALLOWED:
        raise ValueError("Unknown document for this track")
    expected = ROOT / ALLOWED[name]
    path = expected.resolve()
    # No symlink/junction redirection, including links between tracks.
    if path != expected or not path.is_relative_to(ROOT):
        raise ValueError("Document resolves outside its allowlisted location")
    return path


@mcp.tool(annotations=READ_ONLY)
def list_documents() -> dict:
    """List document identifiers available in the server's fixed track."""
    return {"track": TRACK, "documents": [
        {"id": name, "path": relative, "exists": document_path(name).is_file()}
        for name, relative in ALLOWED.items()
    ]}


@mcp.tool(annotations=READ_ONLY)
def read_document(name: str) -> str:
    """Read an allowlisted document by ID (not an arbitrary filesystem path)."""
    path = document_path(name)
    if not path.is_file():
        raise ValueError(f"Document not created yet: {name}")
    with path.open("rb") as stream:
        content = stream.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ValueError("Document exceeds 128 KiB")
    return content.decode("utf-8-sig")


@mcp.tool(annotations=READ_ONLY)
def project_status() -> dict:
    """Report artifact presence, never infer test success or task completion."""
    result = {"track": TRACK, "documents": {
        name: document_path(name).is_file() for name in ALLOWED
    }}
    if TRACK in {"vibe", "sdd"}:
        result["implementation_present"] = (ROOT / TRACK / "manage.py").is_file()
    return result


if __name__ == "__main__":
    mcp.run(transport="stdio")

