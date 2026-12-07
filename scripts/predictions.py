"""Track verifiable predictions in knowledge/predictions.jsonl.

Usage:
  python scripts/predictions.py pending
  python scripts/predictions.py add reports/<id>.json
  python scripts/predictions.py resolve <report_id> <target> <correct|wrong|unclear> <note>
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "knowledge" / "predictions.jsonl"
RESULTS = ("correct", "wrong", "unclear")


def load(path: Path) -> list:
    path = Path(path)
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _save(path: Path, rows: list) -> None:
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    Path(path).write_text(text, encoding="utf-8")


def add(path: Path, report_id: str, items: list) -> None:
    rows = load(path)
    if any(r.get("report_id") == report_id for r in rows):
        return
    for item in items:
        rows.append({**item, "report_id": report_id, "status": "pending", "note": ""})
    _save(path, rows)


def pending(path: Path) -> list:
    return [r for r in load(path) if r.get("status") == "pending"]


def resolve(path: Path, report_id: str, target: str, result: str, note: str) -> None:
    if result not in RESULTS:
        raise ValueError(f"result must be one of {RESULTS}, got {result!r}")
    rows = load(path)
    for r in rows:
        if r.get("report_id") == report_id and r.get("target") == target and r.get("status") == "pending":
            r["status"], r["note"] = result, note
            _save(path, rows)
            return
    raise KeyError(f"no pending prediction for {report_id} / {target}")


def main(argv) -> int:
    if len(argv) < 2 or argv[1] not in ("pending", "add", "resolve"):
        print(__doc__, file=sys.stderr)
        return 2
    cmd = argv[1]
    if cmd == "pending":
        for r in pending(DEFAULT_PATH):
            print(json.dumps(r, ensure_ascii=False))
    elif cmd == "add":
        report = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
        items = report.get("predictions", [])
        add(DEFAULT_PATH, report["id"], items)
        print(f"added {len(items)} prediction(s) from {report['id']}")
    else:
        if len(argv) < 6:
            print(__doc__, file=sys.stderr)
            return 2
        resolve(DEFAULT_PATH, argv[2], argv[3], argv[4], " ".join(argv[5:]))
        print(f"resolved {argv[2]} / {argv[3]} -> {argv[4]}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
