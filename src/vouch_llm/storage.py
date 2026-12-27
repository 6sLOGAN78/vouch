"""Local JSON persistence for the Linux demo processes."""

import fcntl
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from .client import ModelError, Object


@contextmanager
def locked(path: Path) -> Iterator[None]:
    # Lock the stable directory inode. Replacing the JSON file changes its inode.
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, ArithmeticError):
        raise ModelError("storage") from None


def read(path: Path) -> Object:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ModelError("storage")
    return data


def write(path: Path, data: Object) -> None:
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete_on_close=False) as tmp:
        json.dump(data, tmp, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        tmp.write("\n")
        tmp.flush()
        os.fsync(tmp.fileno())
        tmp.close()
        os.replace(tmp.name, path)
