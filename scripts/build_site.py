"""Assemble the static web page into one folder that GitHub Pages (or any static host) can serve.

    python scripts/build_site.py [--out _site]

Copies web/, the chemsafe modules the page runs in the browser, and a summary of the published
evaluation results.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chemsafe.web import results_summary  # noqa: E402

# Modules the browser never needs: the CLI, the evaluation and the PubChem downloader.
SERVER_ONLY = {"cli.py", "evals.py", "gold.py", "pubchem.py"}


def build(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "web", out)
    package = out / "py" / "chemsafe"
    package.mkdir(parents=True)
    copied = []
    for module in sorted((ROOT / "src" / "chemsafe").glob("*.py")):
        if module.name not in SERVER_ONLY:
            shutil.copy2(module, package / module.name)
            copied.append(module.name)
    (out / "py" / "manifest.json").write_text(json.dumps(copied) + "\n")
    results = json.loads((ROOT / "evals" / "results" / "results.json").read_text(encoding="utf-8"))
    (out / "data" / "results-summary.json").write_text(json.dumps(results_summary(results), indent=1) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "_site"))
    args = parser.parse_args()
    build(Path(args.out))
    print(f"Site written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
