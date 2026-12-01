from pathlib import Path

import pytest

from experiments.calibration.s1_config import cell_id, parse_config, preregistered
from experiments.calibration.s1_records import read_evidence, sha256_file
from scheduler_core.io import ArtifactStore
from scheduler_core.io.errors import UnsafePathError
from scheduler_core.io.manifest import GitInfo

CONFIG = Path(__file__).resolve().parents[3] / "experiments/configs/calibration/s1_v1.yaml"


def test_preregistered_s1_cells() -> None:
    keys = preregistered(parse_config(CONFIG.read_bytes()))
    assert keys[0] == ("S", 0, 80)
    assert keys[-1] == ("L", 2, 95)
    assert len({cell_id(*key) for key in keys}) == 18


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (b"80, 95", b"80, 90"),
        (b"tolerance_points: 1", b"tolerance_points: 3"),
        (b"workers: 8", b"workers: 2"),
    ],
)
def test_reject_changes_to_registered_inputs(before: bytes, after: bytes) -> None:
    with pytest.raises(ValueError, match="preregistered"):
        parse_config(CONFIG.read_bytes().replace(before, after))


def test_read_requires_path_registration_and_raw_hash(tmp_path: Path) -> None:
    run = ArtifactStore(tmp_path).new_run(
        "experiment", "s1-evidence-test", "source", git=GitInfo(commit="a" * 40, dirty=False)
    )
    registered = run.write_json("records/cell.json", {"case": "s-0-u80"})
    hidden = run.write_json("records/extra.json", {"case": "unregistered"})
    run.finish("completed", outputs=["records/cell.json"])
    assert read_evidence(run, "records/cell.json", sha256_file(registered)) == {"case": "s-0-u80"}
    with pytest.raises(ValueError, match="hash mismatch"):
        read_evidence(run, "records/cell.json", "a" * 64)
    with pytest.raises(ValueError, match="unregistered"):
        read_evidence(run, "records/extra.json", sha256_file(hidden))
    with pytest.raises(UnsafePathError):
        read_evidence(run, "../cell.json", sha256_file(registered))
