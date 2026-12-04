from pathlib import Path

import pytest

from cfengine_cli.release.plan import PlannedFile
from cfengine_cli.release.update_repo import RepoFile, plan_repo, update_repos
from cfengine_cli.utils import UserError

BUILD = Path("/build")
RELEASE = Path("/output/release")
REPO = Path("/output/repo")


def _planned(label: str | None, name: str, debug: bool = False) -> PlannedFile:
    return PlannedFile(
        source=BUILD / str(label) / name,
        destination=None if debug else RELEASE / name,
        url="url",
        section="Section",
        title="Title",
        arch="x86_64",
        classexpr="any",
        package=label,
    )


def test_plan_repo() -> None:
    deb = "cfengine-community_3.30.0-1.debian12_amd64.deb"
    rpm8 = "cfengine-community-3.30.0-1.el8.x86_64.rpm"
    rpm9 = "cfengine-community-3.30.0-1.el9.aarch64.rpm"
    planned = [
        _planned("PACKAGES_x86_64_linux_debian_12", deb),
        _planned("PACKAGES_x86_64_linux_redhat_8", rpm8),
        _planned("PACKAGES_arm_64_linux_redhat_9", rpm9),
        # Not in the repos: a newer Debian, Ubuntu, and assets
        _planned(
            "PACKAGES_x86_64_linux_debian_13",
            "cfengine-community_3.30.0-1.debian13_amd64.deb",
        ),
        _planned(
            "PACKAGES_x86_64_linux_ubuntu_24",
            "cfengine-community_3.30.0-1.ubuntu24_amd64.deb",
        ),
        _planned(None, "cfengine-masterfiles-3.30.0.tar.gz"),
    ]
    # The signed copies in the release dir
    assert plan_repo(planned, "/output") == [
        RepoFile(RELEASE / deb, REPO / "apt/packages/pool/main/C" / deb),
        RepoFile(RELEASE / rpm8, REPO / "yum/x86_64" / rpm8),
        RepoFile(RELEASE / rpm9, REPO / "yum/aarch64" / rpm9),
    ]


def test_plan_repo_debug() -> None:
    # Debug releases publish nothing, so there is nothing for the repos
    planned = [_planned("PACKAGES_x86_64_linux_debian_12", "a.deb", debug=True)]
    with pytest.raises(UserError, match="No Debian packages"):
        _ = plan_repo(planned, "/output")


def test_plan_repo_no_rpms() -> None:
    planned = [_planned("PACKAGES_x86_64_linux_debian_12", "a.deb")]
    with pytest.raises(UserError, match="No Red Hat packages"):
        _ = plan_repo(planned, "/output")


def test_update_repos_missing_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    _ = (tmp_path / "a.deb").write_text("deb")
    files = [RepoFile(tmp_path / "a.deb", tmp_path / "repo" / "a.deb")]
    with pytest.raises(UserError, match="Repository tools not found"):
        update_repos(files, str(tmp_path), dry_run=True)


def test_update_repos_not_released(tmp_path: Path) -> None:
    rpm = RELEASE / "cfengine-community-3.30.0-1.el9.x86_64.rpm"
    files = [RepoFile(rpm, tmp_path / "repo" / rpm.name)]
    with pytest.raises(UserError, match="run cfengine dev release first"):
        update_repos(files, str(tmp_path), dry_run=True)
