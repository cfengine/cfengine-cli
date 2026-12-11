from dataclasses import dataclass
from pathlib import Path

from cfengine_cli.release.platforms import in_project
from cfengine_cli.utils import UserError

LABEL_PREFIX = "PACKAGES_"
TARBALLS_DIR = "tarballs"
VAGRANT_DIR = "vagrant"
LABELS_FILE = "labels.txt"
SHA256SUMS = "sha256sums.txt"
# .tar.gz also covers .pkg.tar.gz
PACKAGE_SUFFIXES = (".deb", ".rpm", ".msi", ".tar.gz")


@dataclass
class PackageDir:
    packages: list[Path]
    sha256sums: Path


@dataclass
class Build:
    labels: dict[str, PackageDir]
    tarballs: PackageDir
    # The Vagrant quickstart. Only enterprise builds have it.
    vagrant: PackageDir | None
    # Name of the build dir, e.g. jenkins-master-nightly-pipeline-123.
    # Nightlies link to the packages under it on buildcache.
    name: str


def _read_package_dir(directory: Path) -> PackageDir:
    packages = sorted(
        path
        for path in directory.iterdir()
        if path.is_file() and path.name.endswith(PACKAGE_SUFFIXES)
    )
    if not packages:
        raise UserError(f"No packages in '{directory}'")

    sha256sums = directory / SHA256SUMS
    if not sha256sums.is_file():
        raise UserError(f"No {SHA256SUMS} in '{directory}'")

    return PackageDir(packages, sha256sums)


def _read_expected_labels(path: Path, project: str) -> set[str]:
    """Read the labels a build was meant to have from its labels.txt.

    It is build-scripts/labels.txt from buildscripts, uploaded by the
    build-in-container Jenkinsfile without changing it. Like the Jenkinsfile,
    take the lines that start with PACKAGES_. For community, drop the hub and
    Windows labels.
    """
    if not path.is_file():
        raise UserError(f"No {LABELS_FILE} in '{path.parent}'")
    lines = (line.strip() for line in path.read_text().splitlines())
    return {
        line
        for line in lines
        if line.startswith(LABEL_PREFIX) and in_project(line, project)
    }


def _check_labels(found: set[str], expected: set[str]) -> None:
    """Refuse a build unless it has packages for exactly the expected labels.

    A build whose labels are still uploading, or failed to build, must not be
    released with the packages it has so far.
    """
    problems: list[str] = []
    missing = sorted(expected - found)
    if missing:
        problems.append(f"Missing labels: {', '.join(missing)}")
    unexpected = sorted(found - expected)
    if unexpected:
        problems.append(f"Labels not in {LABELS_FILE}: {', '.join(unexpected)}")
    if problems:
        raise UserError("Incomplete build. " + ". ".join(problems))


def read_build(build_dir: str, project: str) -> Build:
    """Read a build-in-container output directory.

    It has one subdirectory per label (e.g. PACKAGES_x86_64_linux_debian_12)
    a tarballs subdirectory, vagrant subdirectory (optional), and labels.txt
    with the labels it should have. Refuses the build unless it has every
    label the project should have, and no other.
    """
    labels: dict[str, PackageDir] = {}
    tarballs: PackageDir | None = None
    vagrant: PackageDir | None = None

    for entry in sorted(Path(build_dir).iterdir()):
        if entry.is_dir() and entry.name.startswith(LABEL_PREFIX):
            labels[entry.name] = _read_package_dir(entry)
        elif entry.is_dir() and entry.name == TARBALLS_DIR:
            tarballs = _read_package_dir(entry)
        elif entry.is_dir() and entry.name == VAGRANT_DIR:
            vagrant = _read_package_dir(entry)
        elif entry.is_file() and entry.name == LABELS_FILE:
            pass  # Read below, also when it is missing
        else:
            raise UserError(f"Unexpected '{entry}' in build")

    if not labels:
        raise UserError(f"No {LABEL_PREFIX}* directories in '{build_dir}'")
    if tarballs is None:
        raise UserError(f"No {TARBALLS_DIR} directory in '{build_dir}'")
    expected = _read_expected_labels(Path(build_dir) / LABELS_FILE, project)
    _check_labels(set(labels), expected)
    return Build(labels, tarballs, vagrant, Path(build_dir).resolve().name)
