"""Final evidence audit; never treats missing human review as completed."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

from human_review import human_review_status

ROOT = Path(__file__).resolve().parents[1]


def main():
    def read(name):
        return (ROOT / name).read_text(encoding="utf-8")

    fresh_browser_logs = True
    for track, count in [("sdd", 121), ("vibe", 22)]:
        log = read(f"docs/evidence/final-{track}-tests.log")
        assert re.search(rf"Ran {count} tests.*\n\s*\nOK", log), track
        assert "No changes detected" in log and "0 silenced" in log
        browser_path = ROOT / f"docs/evidence/local/final-{track}-browser.log"
        if browser_path.exists():
            assert '"result": "PASS"' in browser_path.read_text(encoding="utf-8"), f"Fresh {track} browser run not PASS"
        else:
            fresh_browser_logs = False  # A clean checkout contains public evidence, not private run logs.
        public_browser = "sdd-t14-browser.json" if track == "sdd" else "vibe-browser.json"
        assert json.loads(read("docs/evidence/" + public_browser))["result"] == "PASS"
    for name in ["docs/evidence/comparison-queries.json", "docs/evidence/sdd-t17-docs.json",
                 "docs/evidence/sdd-t13-outage.json", "docs/evidence/sdd-t15-install.json",
                 "docs/evidence/sdd-t16-performance.json"]:
        assert json.loads(read(name))["result"] == "PASS", name
    tasks = re.findall(r"\| T-(\d+) \| (\w+) \|", read("sdd/specs/tasks.md"))
    assert len(tasks) == 17 and all(status == "DONE" for _, status in tasks)
    review_status = human_review_status(ROOT)
    assert "Точный ID текущей модели" in read("docs/final-report.md")
    for directory in ["vibe", "sdd"]:
        for name in ["manage.py", "requirements.txt", "compose.yaml", "README.md", "AGENTS.md", ".env.example"]:
            assert (ROOT / directory / name).exists()
    for name in [".agents/skills/exam-workflow/SKILL.md", "AGENTS.md", "harness/mcp_server.py",
                 "harness/launch_codex.py", "docs/evidence/codex-verification.md"]:
        assert (ROOT / name).exists()
    secret_files = subprocess.check_output(["git", "ls-files", "--", "*.env", "**/.env"], cwd=ROOT, text=True)
    assert not secret_files.strip(), "Secret environment file tracked"
    subprocess.run(["git", "diff", "--check"], cwd=ROOT, check=True, capture_output=True)
    for first, last in [("4f14faa", "3e76d95"), ("3e76d95", "e551ee2"), ("e551ee2", "0f96a8f"), ("0f96a8f", "sdd-v1")]:
        subprocess.run(["git", "merge-base", "--is-ancestor", first, last], cwd=ROOT, check=True)
    evidence = []
    for name in ["final-sdd-tests.log", "final-vibe-tests.log", "vibe-browser.json",
                 "sdd-t14-browser.json", "comparison-queries.json", "sdd-t17-docs.json",
                 *(["human-review.json"] if review_status == "COMPLETED" else [])]:
        p = ROOT / "docs/evidence" / name
        evidence.append({"path": f"docs/evidence/{name}", "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                         "modified_utc": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat()})
    docs = ["README.md", "docs/final-report.md", "docs/comparison.md", "docs/human-review.md", "docs/sdd-acceptance.md"]
    for name in docs:
        p = ROOT / name
        for link in re.findall(r"\]\(([^)]+)\)", read(name)):
            if not link.startswith(("http://", "https://", "#")):
                assert (p.parent / link.split("#")[0]).exists(), (name, link)
    result = {"checked_at_utc": datetime.now(timezone.utc).isoformat(),
              "result": "PASS" if review_status == "COMPLETED" else "TECHNICAL_PASS_HUMAN_REVIEW_PENDING", "sdd_tests": 121, "vibe_tests": 22,
              "sdd_tasks_done": 17, "browser_evidence": "PASS", "fresh_browser_logs_available": fresh_browser_logs, "comparison": "DONE",
              "spec_plan_tasks_before_code": "PASS", "tracked_secret_env": False,
              "human_review": review_status, "evidence": evidence}
    (ROOT / "docs/evidence/compliance-review.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "evidence"}, indent=2))


if __name__ == "__main__":
    main()
