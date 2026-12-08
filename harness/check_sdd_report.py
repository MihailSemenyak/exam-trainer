"""Check final SDD task states, evidence and local documentation links."""
import ast
import json
from pathlib import Path
import re

from human_review import human_review_status

ROOT = Path(__file__).resolve().parents[1]


def main():
    tasks = (ROOT / "sdd/specs/tasks.md").read_text(encoding="utf-8")
    states = re.findall(r"\| T-(\d+) \| (\w+) \|", tasks)
    assert len(states) == 17 and all(state == "DONE" for _, state in states)
    reports = [ROOT / f"docs/evidence/sdd-t{i:02}-report.md" for i in range(1, 18)]
    assert all(p.exists() for p in reports)
    docs = [ROOT / p for p in ["sdd/README.md", "docs/sdd-acceptance.md", "sdd/specs/tasks.md"]] + reports
    links = 0
    for path in docs:
        for target in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "#")):
                continue
            if (path.parent / target).resolve() == (ROOT / "docs/evidence/sdd-t17-docs.json").resolve():
                # This very check creates the referenced result only after all checks pass.
                continue
            assert (path.parent / target.split("#")[0]).exists(), (str(path), target)
            links += 1
    source_files = [ROOT / "sdd/manage.py", *ROOT.joinpath("harness").glob("check_sdd*.py")]
    for package in ["config", "learning", "assessment"]:
        source_files.extend(ROOT.joinpath("sdd", package).rglob("*.py"))
    for p in source_files:
        ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
    for name in ["sdd-t13-outage.json", "sdd-t14-browser.json", "sdd-t15-install.json", "sdd-t16-performance.json"]:
        evidence = json.loads((ROOT / "docs/evidence" / name).read_text(encoding="utf-8"))
        assert evidence["result"] == "PASS", name
    result = {"task": "T-17", "result": "PASS", "done_tasks": len(states),
              "reports": len(reports), "verified_local_links": links, "python_syntax": "PASS",
              "human_review": human_review_status(ROOT)}
    (ROOT / "docs/evidence/sdd-t17-docs.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
