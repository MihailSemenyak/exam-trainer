"""Read explicit user-confirmed review evidence, independently of automated tests."""
import json


def human_review_status(root):
    path = root / "docs/evidence/human-review.json"
    if not path.exists():
        return "PENDING"
    record = json.loads(path.read_text(encoding="utf-8"))
    assert record["status"] in {"PENDING", "COMPLETED"}
    if record["status"] == "COMPLETED":
        assert record["source"] == "user_message"
        assert record["reviewer"] and record["date"] and record["scope"]
        assert set(record["applications"]) == {"vibe", "sdd"}
        document = (root / "docs/human-review.md").read_text(encoding="utf-8")
        assert "**COMPLETED**" in document
        for field in ["reviewer", "date", "confirmation"]:
            assert record[field] in document
    return record["status"]
