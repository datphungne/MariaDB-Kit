"""Persist passed exercise IDs in /workspace/answers/progress.json."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANSWERS_ROOT = Path(os.environ.get("MARIADB_ANSWERS_DIR", str(ROOT / "answers")))
PROGRESS_FILE = ANSWERS_ROOT / "progress.json"


def lab_answers_dir(lab_id: int) -> Path:
    d = ANSWERS_ROOT / f"lab{lab_id:02d}" / "answers"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load() -> list[str]:
    if not PROGRESS_FILE.exists():
        return []
    try:
        data = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
        passed = data.get("passed", [])
        return sorted({str(x) for x in passed})
    except (OSError, ValueError, TypeError):
        return []


def record_results(results: list[dict]) -> list[str]:
    current = set(load())
    for item in results:
        if item.get("status") == "PASS":
            current.add(str(item["id"]))
    ordered = sorted(current)
    ANSWERS_ROOT.mkdir(parents=True, exist_ok=True)
    PROGRESS_FILE.write_text(json.dumps({"passed": ordered}, indent=2), encoding="utf-8")
    return ordered
