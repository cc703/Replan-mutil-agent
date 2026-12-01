import ast
import json
from pathlib import Path

import pytest

from experiments.calibration import s0_methods
from experiments.contracts import MethodResult
from tests.experiments.calibration.test_s0_methods import MARKER, WITNESS, certified_fixture


def test_method_module_does_not_import_construction_or_certification() -> None:
    path = Path(s0_methods.__file__)
    blocked = {
        "s0_construct",
        "s0_reference",
        "s0_calendar",
        "s0_schema",
        "s0_certify",
        "s0_events",
        "s0_audit",
    }
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[-1] not in blocked
        if isinstance(node, (ast.ImportFrom, ast.Import)):
            assert all(item.name.split(".")[-1] not in blocked for item in node.names)


def test_method_process_never_reads_witness_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, certified = certified_fixture(tmp_path, monkeypatch)
    original = Path.read_bytes

    def read(path: Path) -> bytes:
        if path.is_relative_to(certified / "certified"):
            pytest.fail("method attempted to read certification evidence")
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    monkeypatch.setattr(
        s0_methods, "execute_method", lambda *_args: MethodResult(status="no_plan", plan=None)
    )
    path = s0_methods.run_methods(store, certified)
    index = json.loads((path / "methods/index.json").read_bytes())
    assert len(index["rows"]) == 5
    for row in index["rows"]:
        content = (path / row["path"]).read_text(encoding="utf-8")
        assert MARKER not in content and WITNESS not in content
