"""Build and independently audit an explicit ordered list of C3 shards."""

import argparse
import json
import time
from pathlib import Path
from typing import Any

from experiments.calibration.matrix_audit import _audit
from experiments.calibration.matrix_build import _build
from experiments.calibration.matrix_config import parse_config
from experiments.calibration.matrix_registry import select
from experiments.calibration.matrix_source_session import _SourceSession
from scheduler_core.io.artifacts import ArtifactStore


def _emit(value: dict[str, Any]) -> None:
    print(json.dumps(value, ensure_ascii=False), flush=True)


def run(sources: Path, configs: list[Path], *, root: Path = Path("artifacts")) -> list[Path]:
    """Build each nonoverlapping registered C3 config sequentially and audit it."""
    if not configs:
        raise ValueError("at least one C3 config required")
    captured: list[tuple[Path, bytes]] = []
    seen: set[str] = set()
    for path in configs:
        data = path.read_bytes()
        config = parse_config(data)
        if config["batch"] != "C3":
            raise ValueError("batch accepts only C3 configs")
        cells = {r["case_id"] for r in select("C3", config["scale"], config["first_seed"])}
        if seen & cells:
            raise ValueError("overlapping C3 configs")
        seen.update(cells)
        captured.append((path, data))

    started = time.perf_counter()
    session = _SourceSession(sources)
    source_seconds = time.perf_counter() - started
    _emit({"stage": "sources_audited", "wall_seconds": source_seconds})
    results: list[Path] = []
    current: Path | None = None
    try:
        for path, data in captured:
            current = None
            session.verify()
            if path.read_bytes() != data:
                raise ValueError(f"config changed: {path}")

            def on_start(run_path: Path) -> None:
                nonlocal current
                current = run_path
                _emit({"stage": "build_started", "config": str(path), "run": str(run_path)})

            start = time.perf_counter()
            coverage = _build(
                path, sources, root=root, session=session, config_bytes=data, on_start=on_start
            )
            assert coverage is not None
            build_seconds = time.perf_counter() - start
            session.verify()
            if path.read_bytes() != data:
                raise ValueError(f"config changed: {path}")
            start = time.perf_counter()
            report = _audit(root, coverage, session)
            session.verify()
            audit_seconds = time.perf_counter() - start
            _emit(
                {
                    "stage": "audited",
                    "run": str(coverage),
                    "audit": report,
                    "build_wall_seconds": build_seconds,
                    "audit_wall_seconds": audit_seconds,
                    "shared_source_wall_seconds": source_seconds,
                }
            )
            results.append(coverage)
        session.finish()
    except Exception as error:
        failure = ArtifactStore(root).new_run("experiment", "matrix-batch", "failure")
        failure.write_json(
            "failure.json",
            {
                "run": str(current) if current else None,
                "error_type": type(error).__name__,
                "message": str(error),
            },
        )
        failure.finish("failed", outputs=["failure.json"])
        _emit(
            {
                "stage": "failed",
                "run": str(current) if current else None,
                "failure_run": str(failure.dir),
                "error": str(error),
            }
        )
        raise
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path, action="append")
    parser.add_argument("--root", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    run(args.sources, args.config, root=args.root)


if __name__ == "__main__":
    main()
