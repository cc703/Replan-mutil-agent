from pathlib import Path
from unittest.mock import patch

from experiments.calibration.s1_build import build


def test_dry_run_loads_registered_sources_without_creating_run(tmp_path: Path) -> None:
    source = Path("artifacts/runs/experiment/p8-calibration-s0/20261201-014417_4f3bacc_build")
    if not source.exists():
        return
    with patch("experiments.calibration.s1_build.ArtifactStore") as store:
        assert (
            build(source, Path("experiments/configs/calibration/s1_v1.yaml"), dry_run=True) is None
        )
        store.assert_not_called()
