"""JSON payloads and all-or-nothing directory writes."""
from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path
from typing import Mapping

import pandas as pd

from .reducer import Refusal


def to_payload(frame: pd.DataFrame) -> dict:
    """Column names, dtypes and cells. The index is deliberately not recorded."""
    return {"dtypes": {c: str(t) for c, t in frame.dtypes.items()},
            "rows": [dict(zip(frame.columns, row)) for row in
                     zip(*(frame[c].tolist() for c in frame.columns))]}


def from_payload(payload: Mapping) -> pd.DataFrame:
    dtypes = payload["dtypes"]
    return pd.DataFrame({c: pd.Series([row[c] for row in payload["rows"]], dtype=t)
                         for c, t in dtypes.items()}, columns=list(dtypes))


def require_absent(destination: Path) -> None:
    if os.path.lexists(destination):
        raise Refusal("destination-exists", "choose a new directory, nothing was written")


def write_new_directory(destination: Path, files: Mapping[str, str]) -> None:
    """Write everything to a hidden sibling, then rename. Never touch an existing path."""
    destination = Path(destination)
    require_absent(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.parent / f".rowwitness-partial-{uuid.uuid4().hex}"
    partial.mkdir()
    try:
        for name, text in files.items():
            (partial / name).write_text(text, encoding="utf-8", newline="\n")
        partial.rename(destination)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
