"""Land raw API payloads unchanged as ``{root}/{source}/{partition}.json``.

These files are the pipeline's receipts: the warehouse can be rebuilt from them without
calling an API again. Relanding a partition replaces its file atomically, so a crash never
leaves a half-written receipt.
"""

import json
import os
import re
from pathlib import Path
from typing import Any

_SAFE_NAME = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*")


def _path(root: Path, source: str, partition: str) -> Path:
    for name in (source, partition):
        if not _SAFE_NAME.fullmatch(name):
            raise ValueError(f"invalid raw store name {name!r}: use letters, digits, . _ -")
    return root / source / f"{partition}.json"


def land(root: Path, source: str, partition: str, payload: Any) -> Path:
    """Write ``payload`` as the partition's JSON file and return its path."""
    path = _path(root, source, partition)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return path


def read(root: Path, source: str, partition: str) -> Any:
    """Return the payload landed for this partition; ``FileNotFoundError`` if there is none."""
    return json.loads(_path(root, source, partition).read_text(encoding="utf-8"))
