"""Generate the JSON Schemas of every data contract into ``schemas/`` (spec 11).

Run ``make schemas`` after changing a contract; ``--check`` fails when a file is out of date.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pydantic import BaseModel

from ukemi.config import UkemiConfig
from ukemi.contracts import (
    AnalysisFile,
    DisputeRecord,
    ExerciseFile,
    ResolutionRecord,
    ResultRecord,
    RunReport,
    SealContents,
    TombstoneRecord,
)

SCHEMAS: dict[str, type[BaseModel]] = {
    "analysis": AnalysisFile,
    "exercise": ExerciseFile,
    "seal": SealContents,
    "result-record": ResultRecord,
    "dispute-record": DisputeRecord,
    "resolution-record": ResolutionRecord,
    "tombstone-record": TombstoneRecord,
    "run-report": RunReport,
    "ukemi-config": UkemiConfig,
}
ROOT = Path(__file__).resolve().parents[1] / "schemas"


def render(model: type[BaseModel]) -> str:
    """Return the schema of ``model`` as stable, indented JSON."""
    return json.dumps(model.model_json_schema(mode="validation"), indent=2, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    """Write the schemas, or with ``--check`` report the stale ones."""
    check = "--check" in argv
    stale = []
    for name, model in SCHEMAS.items():
        path = ROOT / f"{name}.schema.json"
        text = render(model)
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(path.name)
        else:
            path.write_text(text, encoding="utf-8")
    if stale:
        print("out of date, run `make schemas`:", ", ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
