import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from scheduler_core.io.artifacts import ArtifactStore
from scheduler_core.io.manifest import GitInfo
from tools.make_report import _safe_svg, publish


def setup_run(tmp_path: Path, *, grouped: bool = False) -> tuple[Path, Path, Path]:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "tracked").write_text("initial")
    subprocess.run(["git", "add", "tracked"], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-qm",
            "init",
        ],
        cwd=repo,
        check=True,
    )
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()
    run = ArtifactStore(tmp_path / "artifacts").new_run(
        "experiment", "sample", "test", config="name: test", git=GitInfo(commit=sha, dirty=False)
    )
    report = run.path("reports/e1-coverage.json")
    report.write_text("{}")
    fig, ax = plt.subplots()
    ax.plot([1, 2], [3, 4])
    outputs = ["reports/e1-coverage.json"]
    for suffix in ["-001", "-002"] if grouped else [""]:
        for extension in ("png", "svg"):
            name = f"plots/e1{suffix}.{extension}"
            fig.savefig(run.path(name))
            outputs.append(name)
    plt.close(fig)
    run.finish("completed", outputs=outputs)
    dest = tmp_path / "results"
    dest.mkdir()
    return run.dir, repo, dest


def test_dry_run_publish_and_no_overwrite(tmp_path: Path) -> None:
    run, repo, dest = setup_run(tmp_path)
    paths = publish(run, repo, dest)
    assert len(paths) == 3 and not list(dest.iterdir())
    assert publish(run, repo, dest, apply=True, approved_by="reviewer") == paths
    assert all(Path(p).is_file() for p in paths)
    assert run.name in (dest / "INDEX.md").read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        publish(run, repo, dest, apply=True, approved_by="reviewer")


def test_svg_script_and_external_reference_rejected() -> None:
    for content in (b"<script/>", b'<image href="https://example.com/a"/>', b'<path onload="x"/>'):
        with pytest.raises(ValueError):
            _safe_svg(b'<svg xmlns="http://www.w3.org/2000/svg">' + content + b"</svg>")


def test_dirty_git_rejected(tmp_path: Path) -> None:
    run, repo, dest = setup_run(tmp_path)
    (repo / "tracked").write_text("modified")
    with pytest.raises(ValueError):
        publish(run, repo, dest)


def test_index_failure_rolls_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run, repo, dest = setup_run(tmp_path)

    def fail_replace(*args: object) -> None:
        raise OSError("simulated index failure")

    monkeypatch.setattr("tools.make_report.os.replace", fail_replace)
    with pytest.raises(OSError):
        publish(run, repo, dest, apply=True, approved_by="reviewer")
    assert not list(dest.iterdir())


def test_grouped_matplotlib_figures_publish(tmp_path: Path) -> None:
    run, repo, dest = setup_run(tmp_path, grouped=True)
    paths = publish(run, repo, dest)
    assert len(paths) == 5
    assert publish(run, repo, dest, apply=True, approved_by="reviewer") == paths
    for path in paths:
        published = Path(path)
        relative = published.relative_to(dest / run.name)
        assert published.read_bytes() == (run / relative).read_bytes()


def test_figure_allowlist_rejects_unexpected_suffixes() -> None:
    from tools.make_report import _ALLOWED

    assert _ALLOWED.fullmatch("plots/e5-001.svg")
    for name in ("plots/e5-01.svg", "plots/e5-0001.svg", "plots/e6-001.svg", "plots/e1-x01.svg"):
        assert not _ALLOWED.fullmatch(name)
