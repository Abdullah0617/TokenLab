"""Hash and freeze independently supplied replay cases before acceptance."""
import argparse
import hashlib
import json
from pathlib import Path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(fixtures: Path, grades: Path, output: Path):
    cases = []
    identifiers = set()
    for path in sorted(fixtures.glob("*.json")):
        identifier = path.stem
        grade_path = grades / path.name
        fixture = json.loads(path.read_text(encoding="utf-8"))
        grade = json.loads(grade_path.read_text(encoding="utf-8"))
        if identifier in identifiers or fixture["repo"] != grade["repo"]:
            raise ValueError("duplicate or mismatched fixture identity")
        identifiers.add(identifier)
        if "runs" not in fixture or "expected" not in grade:
            raise ValueError("invalid replay fixture or grading contract")
        cases.append({"id": identifier, "fixture_sha256": digest(path),
                      "grade_sha256": digest(grade_path)})
    if len(cases) < 35:
        raise ValueError("at least 35 independently held-out cases are required")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump({"cases": cases, "fixture_count": len(cases)}, stream, indent=2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("grades", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    freeze(args.fixtures, args.grades, args.manifest)


if __name__ == "__main__":
    main()
