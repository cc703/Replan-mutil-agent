"""Read and audit the four explicit reconstructed source archives."""

from pathlib import Path
from typing import Any
import yaml
from experiments.calibration.s0_audit import audit_build, audit_certification, read_json
from experiments.calibration.s0_audit_cases import check_cases
from experiments.calibration.s1_audit import audit as audit_s1
from experiments.calibration.s2_audit import audit as audit_s2
from experiments.calibration.s1_records import sha256_file


def load_sources(path: Path) -> tuple[dict[str, Path], dict[str, Any]]:
    """Fully audit the four archives and bind their literal manifest hashes."""
    raw = yaml.safe_load(path.read_bytes())
    if not isinstance(raw, dict) or set(raw) != {"root", "s0_cases", "s0_certified", "s1", "s2"}:
        raise ValueError("four explicit source paths and root required")
    paths = {key: Path(value).absolute() for key, value in raw.items()}
    root = paths["root"]
    for key in ("s0_cases", "s0_certified", "s1", "s2"):
        paths[key].relative_to(root)
    return paths, _audit_sources(paths)


def _audit_sources(paths: dict[str, Path]) -> dict[str, Any]:
    """Audit the archives at the supplied internal root-relative locations."""
    root = paths["root"]
    s0, cert, s1, s2 = (paths[k] for k in ("s0_cases", "s0_certified", "s1", "s2"))
    audit_build(root, s0)
    records = check_cases(s0, read_json(s0, "cases/index.json"))
    audit_certification(root, s0, cert, records)
    audit_s1(root, s0, s1)
    audit_s2(root, s0, s1, s2)
    hashes = {
        key: sha256_file(paths[key] / "manifest.json")
        for key in ("s0_cases", "s0_certified", "s1", "s2")
    }
    return hashes
