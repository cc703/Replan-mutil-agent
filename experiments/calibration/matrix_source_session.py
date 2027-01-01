"""Private, invocation-scoped capture of four independently audited sources."""

import hashlib
import os
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

from experiments.calibration.s1_records import _decode
from scheduler_core.io.paths import _is_link, check_chain, inside, relative_path

_ARCHIVES = ("s0_cases", "s0_certified", "s1", "s2")


def _capture(directory: Path) -> dict[str, bytes]:
    """Capture every regular file, rejecting links and special filesystem entries."""
    check_chain(directory)
    result: dict[str, bytes] = {}

    def visit(current: Path) -> None:
        for entry in os.scandir(current):
            path = Path(entry.path)
            if _is_link(path):
                raise ValueError(f"link in source: {path}")
            inside(directory, path)
            if entry.is_dir(follow_symlinks=False):
                visit(path)
            elif entry.is_file(follow_symlinks=False):
                result[path.relative_to(directory).as_posix()] = path.read_bytes()
            else:
                raise ValueError(f"non-regular source entry: {path}")

    visit(directory)
    return result


@contextmanager
def _mirror(
    paths: dict[str, Path], files: dict[str, dict[str, bytes]]
) -> Iterator[dict[str, Path]]:
    """Recreate the captured archives under their original root-relative names."""
    temp_parent = Path("artifacts/tmp").absolute()
    check_chain(temp_parent)
    temp_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sourceproof-", dir=temp_parent) as directory:
        root = Path(directory) / "root"
        root.mkdir()
        mirrored = {"root": root}
        try:
            for key in _ARCHIVES:
                destination = root / paths[key].relative_to(paths["root"])
                mirrored[key] = destination
                destination.mkdir(parents=True, exist_ok=True)
                for name, data in files[key].items():
                    target = destination / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)
                    target.chmod(stat.S_IREAD)
            yield mirrored
        finally:
            for key in _ARCHIVES:
                if key in mirrored:
                    for path in mirrored[key].rglob("*"):
                        if path.is_file():
                            path.chmod(stat.S_IREAD | stat.S_IWRITE)


class _SourceSession:
    """Capture all bytes, audit a private mirror, and consume the same capture."""

    def __init__(self, source_file: Path) -> None:
        self._source_file: Path | None = source_file.absolute()
        check_chain(self._source_file)
        self._source_bytes: bytes | None = self._source_file.read_bytes()
        raw = yaml.safe_load(self._source_bytes)
        if not isinstance(raw, dict) or set(raw) != {"root", *_ARCHIVES}:
            raise ValueError("four explicit source paths and root required")
        self._initialize({key: Path(value).absolute() for key, value in raw.items()})

    @classmethod
    def from_paths(cls, paths: dict[str, Path]) -> "_SourceSession":
        """Independently capture and audit four sources without a sources YAML."""
        if set(paths) != {"root", *_ARCHIVES}:
            raise ValueError("four explicit source paths and root required")
        session = cls.__new__(cls)
        session._source_file = None
        session._source_bytes = None
        session._initialize({key: Path(value).absolute() for key, value in paths.items()})
        return session

    def _initialize(self, paths: dict[str, Path]) -> None:
        from experiments.calibration.matrix_records import _audit_sources

        for key in _ARCHIVES:
            inside(paths["root"], paths[key])
            paths[key].relative_to(paths["root"])
        self._bound: dict[Path, dict[str, bytes]] = {}
        self._paths = paths
        self._files = {key: _capture(paths[key]) for key in _ARCHIVES}
        with self.mirror_paths() as mirror:
            self._hashes = _audit_sources(mirror)

    @property
    def paths(self) -> dict[str, Path]:
        return self._paths.copy()

    @property
    def hashes(self) -> dict[str, Any]:
        return self._hashes.copy()

    def bind_coverage(self, path: Path, files: dict[str, bytes]) -> None:
        """Bind a shard or continuation ancestor for the remainder of this invocation."""
        hashes = {name: hashlib.sha256(raw).digest() for name, raw in files.items()}
        if self._bound.setdefault(path, hashes) != hashes:
            raise ValueError("coverage archive changed between reads")

    def finish(self) -> None:
        """Check earlier shards once more when the last shard has been consumed."""
        self.verify()
        for path in self._bound:
            self.bind_coverage(path, _capture(path))

    def verify(self) -> None:
        """Reject any change to the sources file, paths, inventories, or bytes."""
        if self._source_file is not None:
            check_chain(self._source_file)
            if self._source_file.read_bytes() != self._source_bytes:
                raise ValueError("sources file changed")
        for key in _ARCHIVES:
            inside(self._paths["root"], self._paths[key])
            if _capture(self._paths[key]) != self._files[key]:
                raise ValueError(f"source archive changed: {key}")

    @contextmanager
    def mirror_paths(self) -> Iterator[dict[str, Path]]:
        """Expose a checked temporary copy only for this context's duration."""
        self.verify()
        with _mirror(self._paths, self._files) as mirror:
            try:
                for key in _ARCHIVES:
                    if _capture(mirror[key]) != self._files[key]:
                        raise ValueError(f"source mirror changed: {key}")
                yield mirror.copy()
            finally:
                for key in _ARCHIVES:
                    if _capture(mirror[key]) != self._files[key]:
                        raise ValueError(f"source mirror changed: {key}")
                self.verify()

    def read(self, archive: str, name: str, sha: str | None = None) -> Any:
        """Decode a captured registered JSON file into a fresh object."""
        relative_path(name)
        raw = self._files[archive][name]
        if sha is not None and hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError(f"evidence hash mismatch: {name}")
        return _decode(raw)

    def indexes(self) -> dict[str, Any]:
        return deepcopy(
            {
                "s0_certified": self.read("s0_certified", "certified/index.json"),
                "s1": self.read("s1", "coverage/index.json"),
                "s2": self.read("s2", "coverage/index.json"),
            }
        )
