"""Review and safely publish approved experiment outputs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from PIL import Image
from scheduler_core.io.manifest import Manifest, read_manifest
from scheduler_core.io.paths import check_chain

_ALLOWED = re.compile(
    r"(?:reports/e[1-5]-coverage\.json|plots/e[1-5](?:-[0-9]{3})?\.(?:png|svg))\Z"
)
_SVG_DOCTYPE = re.compile(
    rb'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1\.1//EN"\s+"http://www\.w3\.org/Graphics/SVG/1\.1/DTD/svg11\.dtd">'
)


def _safe_svg(data: bytes) -> None:
    clean = _SVG_DOCTYPE.sub(b"", data)
    if b"<!DOCTYPE" in clean.upper() or b"<!ENTITY" in clean.upper():
        raise ValueError("unsafe SVG declaration")
    no_prolog = re.sub(rb"^\s*<\?xml\s+[^?]*\?>", b"", clean, count=1)
    if b"<?" in no_prolog:
        raise ValueError("unsafe SVG processing instruction")
    root = ET.fromstring(clean)
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("not SVG")
    for element in root.iter():
        tag = element.tag.split("}")[-1].lower()
        if tag in {
            "script",
            "foreignobject",
            "iframe",
            "object",
            "embed",
            "animate",
            "animatetransform",
            "animatemotion",
            "set",
        }:
            raise ValueError("unsafe SVG element")
        for name, value in element.attrib.items():
            key = name.split("}")[-1].lower()
            if key.startswith("on") or (key == "href" and not value.startswith("#")):
                raise ValueError("unsafe SVG reference")
            if "\\" in value or re.search(r"url\(\s*['\"]?(?!#)", value, flags=re.I):
                raise ValueError("unsafe SVG URL")
        if (
            tag == "style"
            and element.text
            and (
                "\\" in element.text
                or re.search(r"@import|url\(\s*['\"]?(?!#)", element.text, re.I)
            )
        ):
            raise ValueError("unsafe SVG stylesheet")


def _validate_file(path: Path) -> bytes:
    data = path.read_bytes()
    if path.suffix == ".png":
        with Image.open(path) as image:
            if image.format != "PNG":
                raise ValueError("not PNG")
            image.verify()
    elif path.suffix == ".svg":
        _safe_svg(data)
    else:
        json.loads(data)
    return data


def prepare(run_dir: Path, repo: Path) -> tuple[Manifest, list[tuple[str, bytes]]]:
    """Validate source and return exact reviewable publication bytes."""
    check_chain(run_dir)
    check_chain(repo)
    manifest = read_manifest(run_dir)
    if manifest.status != "completed" or manifest.git.dirty:
        raise ValueError("run must be completed and clean")
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"], cwd=repo, check=True, capture_output=True, text=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        raise ValueError("git evidence unavailable") from None
    if status or head != manifest.git.commit:
        raise ValueError("current git must match the clean run commit")
    chosen = [value for value in manifest.outputs if _ALLOWED.fullmatch(value)]
    if (
        not chosen
        or not any(p.endswith(".png") for p in chosen)
        or not any(p.endswith(".svg") for p in chosen)
    ):
        raise ValueError("report and authentic plots required")
    for item in manifest.outputs:
        if item.startswith(("reports/", "plots/")) and not _ALLOWED.fullmatch(item):
            raise ValueError("unknown report output")
    items = [(item, _validate_file(run_dir / item)) for item in chosen]
    if not any(item.startswith("reports/") for item, _ in items):
        raise ValueError("missing report")
    return manifest, items


def publish(
    run_dir: Path, repo: Path, destination: Path, *, apply: bool = False, approved_by: str = ""
) -> list[str]:
    """Dry-run by default; apply is reserved for explicitly user-reviewed runs."""
    manifest, items = prepare(run_dir, repo)
    check_chain(destination)
    if destination.exists() and not destination.is_dir():
        raise ValueError("destination must be a directory")
    run_target = destination / manifest.run_id
    index = destination / "INDEX.md"
    check_chain(index)
    check_chain(run_target)
    if run_target.exists():
        raise ValueError("publication already exists")
    paths = [str(run_target / name) for name, _ in items]
    if not apply:
        return paths
    if not approved_by.strip() or any(ord(c) < 32 for c in approved_by):
        raise ValueError("reviewer name required")
    destination.mkdir(parents=True, exist_ok=True)
    check_chain(destination)
    lock = destination / ".publish.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    created: list[Path] = []
    try:
        check_chain(destination)
        check_chain(index)
        check_chain(run_target)
        if run_target.exists():
            raise ValueError("publication already exists")
        run_target.mkdir()
        for name, data in items:
            target = run_target / name
            target.parent.mkdir(parents=True, exist_ok=True)
            check_chain(target)
            with target.open("xb") as stream:
                created.append(target)
                stream.write(data)
        old = index.read_bytes() if index.exists() else b"# Results index\n"
        provenance = {
            "run_id": manifest.run_id,
            "commit": manifest.git.commit,
            "config_sha256": manifest.config_sha256,
            "command": manifest.command,
            "approved_by": approved_by,
            "files": [
                {
                    "source": name,
                    "destination": str(run_target / name),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
                for name, data in items
            ],
        }
        new = old + b"\n- " + json.dumps(provenance, ensure_ascii=False).encode("utf-8") + b"\n"
        with tempfile.NamedTemporaryFile(dir=destination, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(new)
        try:
            os.replace(temp, index)
        finally:
            temp.unlink(missing_ok=True)
    except BaseException:
        for target in reversed(created):
            target.unlink(missing_ok=True)
        for folder in (run_target / "reports", run_target / "plots", run_target):
            if folder.is_dir():
                folder.rmdir()
        raise
    finally:
        lock.unlink(missing_ok=True)
    return paths


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--approved-by", default="")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    try:
        for path in publish(
            args.run,
            repo,
            repo / "docs" / "results",
            apply=args.apply,
            approved_by=args.approved_by,
        ):
            print(path)
    except (ValueError, OSError) as exc:
        print(f"publication rejected: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
