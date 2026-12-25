"""Produce a readable report from the frozen acceptance results."""
import argparse
import json
from pathlib import Path

from .acceptance import decision
from .audit import audit


def render(directory: Path) -> str:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    rows = [json.loads(path.read_text(encoding="utf-8"))
            for path in directory.glob("*/summary.json")]
    result = decision(rows, manifest)
    findings = audit(directory)
    lines = [
        "# TokenLab acceptance results", "",
        f"Executions recorded: {len(rows)} / {result['expected_executions']}.",
        f"Decision: {result['decision']}.",
        f"Trace audit flags: {len(findings)}.", "",
        "## Observed totals", "",
        "| Arm | Runs | Raw tokens | Mean score | Median seconds | Evidence retrieval |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for arm, stats in sorted(result["arms"].items()):
        lines.append(
            f"| {arm} | {stats['runs']} | {stats['observed_tokens']} | "
            f"{stats['mean_score']} | {stats['median_elapsed_seconds']:.2f} | "
            f"{stats['evidence_retrieval_rate']:.1%} |"
        )
    lines.extend(["", "## Paired comparisons", ""])
    for key in ("h1", "h2"):
        if key in result:
            lines.extend([f"### {key.upper()}", "", "~~~json",
                          json.dumps(result[key], indent=2), "~~~", ""])
    lines.extend([
        "## Limitations", "",
        "The study uses synthetic replay fixtures. Scores from the literal evidence "
        "checker require independent review. Shared subscription quota cannot be "
        "attributed exactly to individual arms. The cost or quota comparison remains "
        "unevaluated unless supported by separate measurements.", "",
        "See the protocol amendments for isolation and freeze-order limitations.",
    ])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(render(args.results), encoding="utf-8")


if __name__ == "__main__":
    main()
