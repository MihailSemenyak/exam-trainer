"""Record a real, read-only Codex skill + MCP demonstration."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PROMPT = """Используй $exam-workflow в режиме setup. Это проверка подключения,
а не разработка. Прочитай Skill и AGENTS.md через MCP exam-harness:
read_document(name=skill) и read_document(name=instructions). Shell не используй:
в этой среде отдельный CLI имеет ограничение запуска shell-инструмента.
Через MCP exam-harness вызови list_documents, read_document с name=assignment,
read_document с name=brief и project_status. Не подменяй эти вызовы прямым чтением
документов: если MCP недоступен, явно сообщи об этом. Файлы не изменяй и другие
агентные сессии не запускай. В конце кратко перечисли фактические вызовы и укажи,
какие правила Skill применены к режиму setup. Не утверждай, что приложения готовы.
"""


def summarize(output: Path) -> dict:
    events = [json.loads(line) for line in (output / "events.jsonl").read_text(
        encoding="utf-8").splitlines() if line.strip()]
    calls = [e["item"] for e in events if e.get("type") == "item.completed"
             and e.get("item", {}).get("type") == "mcp_tool_call"]
    required = {("list_documents", None), ("project_status", None),
                ("read_document", "skill"), ("read_document", "instructions"),
                ("read_document", "assignment"), ("read_document", "brief")}
    completed = {(c["tool"], c.get("arguments", {}).get("name")) for c in calls
                 if c["server"] == "exam-harness" and c["status"] == "completed"
                 and not c.get("error") and not (c.get("result") or {}).get("isError")}
    shell_calls = sum(e.get("item", {}).get("type") == "command_execution"
                      for e in events if e.get("type") == "item.completed")
    finished = any(e.get("type") == "turn.completed" for e in events)
    return {
        "result": "PASS" if required <= completed and finished and shell_calls == 0 else "FAIL",
        "calls": [{key: c.get(key) for key in ["server", "tool", "arguments", "status", "error"]}
                  for c in calls],
        "shell_calls": shell_calls, "turn_completed": finished,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="codex-verification-mcp-skill",
                        choices=["codex-verification-mcp-skill"])
    args = parser.parse_args()
    output = ROOT / "docs/evidence/local" / args.label
    output.mkdir(parents=True, exist_ok=True)
    executable = shutil.which("codex.cmd") or shutil.which("codex")
    if not executable:
        raise SystemExit("Codex CLI not found")
    command = [executable, "exec", "--json", "--ephemeral", "-s", "read-only",
               "-C", str(ROOT), "-o", str(output / "final.txt")]
    for key, value in {
        "mcp_servers.exam-harness.command": sys.executable,
        "mcp_servers.exam-harness.args": [str(ROOT / "harness/mcp_server.py")],
        "mcp_servers.exam-harness.cwd": str(ROOT),
        "mcp_servers.exam-harness.env.EXAM_TRACK": "setup",
        "mcp_servers.exam-harness.env.PYTHONUTF8": "1",
    }.items():
        command.extend(["-c", f"{key}={json.dumps(value)}"])
    command.append("-")
    (output / "prompt.txt").write_text(PROMPT, encoding="utf-8")
    with (output / "events.jsonl").open("w", encoding="utf-8") as events, (
        output / "stderr.txt"
    ).open("w", encoding="utf-8") as errors:
        result = subprocess.run(command, input=PROMPT, encoding="utf-8",
                                stdout=events, stderr=errors, cwd=ROOT)
    print(f"Codex exit code: {result.returncode}; evidence: {output}")
    if result.returncode:
        return result.returncode
    summary = summarize(output)
    (ROOT / "docs/evidence/codex-mcp-calls.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(summary["result"])
    return int(summary["result"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
