"""Read immutable, independently validated constructive baseline catalogs."""

import hashlib
import json
from pathlib import Path
from typing import Any, cast

from scheduler_core.validate import validate
from .feasible_contracts import (
    BaselineResult,
    BaselineSettings,
    EventBundle,
    fingerprint as fingerprint,
    fingerprint_key,
    plan_identity,
)


def key(values: dict[str, Any]) -> str:
    return fingerprint_key(values)


def _index(root: Path) -> dict[str, Any]:
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if manifest["status"] != "completed":
        raise ValueError("catalog run is not completed")
    data = (root / "catalog.json").read_bytes()
    index = json.loads(data)
    if hashlib.sha256(data).hexdigest() != (root / "catalog.sha256").read_text().strip():
        raise ValueError("catalog index hash mismatch")
    return cast(dict[str, Any], index)


def load_baseline(
    catalog_path: str | Path,
    scale: str,
    utilization: float,
    tightness: float,
    seed: int,
    settings: BaselineSettings,
    decimals: int,
    event_search_limit: int,
) -> tuple[BaselineResult, dict[str, EventBundle]]:
    """Load a cell, verify its fingerprint, content hash and independent validation."""
    root = Path(catalog_path).resolve(strict=True)
    expected = fingerprint(
        scale, utilization, tightness, seed, settings, decimals, event_search_limit
    )
    index = _index(root)
    legacy_expected = {**expected, "scale": scale}
    record = index.get(key(expected)) or index[key(legacy_expected)]
    path = (root / record["path"]).resolve(strict=True)
    if not path.is_relative_to(root) or path == root:
        raise ValueError("catalog path escapes root")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != record["sha256"]:
        raise ValueError("catalog cell hash mismatch")
    payload = json.loads(data)
    if payload["fingerprint"] not in (expected, legacy_expected):
        raise ValueError("catalog fingerprint mismatch")
    result = BaselineResult.model_validate(payload["baseline"])
    version = result.metadata.get("plan_identity_version")
    if "plan_identity_version" not in result.metadata:
        if "identity_inputs" in result.metadata or (
            result.base is not None and result.base.id.startswith("constructive_v1.plan_v2.")
        ):
            raise ValueError("v2 plan is missing identity metadata")
    elif version == 2 and type(version) is int:
        identity = result.metadata.get("identity_inputs")
        attempt = result.metadata.get("attempt")
        if (
            not isinstance(identity, dict)
            or identity != expected
            or type(result.metadata.get("stream_version")) is not int
            or result.metadata.get("stream_version") != 1
            or (
                result.base is not None
                and (
                    type(attempt) is not int
                    or not 0 <= attempt < settings.max_attempts
                    or result.base.id != plan_identity(expected, attempt)
                )
            )
            or (result.base is None and attempt is not None)
        ):
            raise ValueError("v2 plan identity mismatch")
    else:
        raise ValueError("unsupported plan identity version")
    bundles = {
        name: EventBundle.model_validate(value) for name, value in payload["bundles"].items()
    }
    if (
        result.instance is not None
        and result.base is not None
        and not validate(result.instance, result.base).passed
    ):
        raise ValueError("catalog baseline fails independent validation")
    return result, bundles
