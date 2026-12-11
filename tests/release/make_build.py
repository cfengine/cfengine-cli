"""Generate a fake build-in-container output from a published release document.

Usage: make_build.py DOCUMENT DEB RPMS OUTPUT_DIR

Every artifact becomes a file named as in its URL, in the directory the build
has it in. .deb files are copies of DEB, and .rpm files of the rpm in RPMS with
the same elN tag. They are small real packages, so they can be signed. Other
files are a few fake bytes.
"""

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import cast

from cfengine_cli.release.metadata import Artifact, VersionDocument


def _build_dir(artifact: Artifact) -> str:
    """Return the build directory of an artifact."""
    title = artifact["Title"]
    if title in (
        "Source code tarball",
        "Masterfiles source tarball",
        "Masterfiles ready-to-install tarball",
    ):
        return "tarballs"
    if title == "Linux binary tarball (unsupported)":
        return "PACKAGES_x86_64_linux_redhat_7"
    if title == "Vagrant Environment":
        return "vagrant"
    package = artifact.get("package")
    if package is None:
        sys.exit(f"No package for '{title}'")
    return package


def _build_name(artifact: Artifact) -> str:
    """Return the file name in the build."""
    name = artifact["URL"].rsplit("/", 1)[-1]
    if artifact["Title"] == "Source code tarball":
        # Published as cfengine-community-3.29.0.tar.gz, built as cfengine-3.29.0.tar.gz
        return name.replace("cfengine-community-", "cfengine-", 1)
    return name


def _rpm(rpms: Path, name: str) -> Path:
    """Return the fake rpm with the same elN tag as name."""
    match = re.search(r"\.(el\d+)\.", name)
    if not match:
        sys.exit(f"No elN tag in '{name}'")
    rpm = rpms / f"probe-1.0-1.{match.group(1)}.noarch.rpm"
    if not rpm.exists():
        sys.exit(f"No fake rpm for '{name}': '{rpm}'")
    return rpm


def main(document: str, deb: str, rpms: str, output_dir: str) -> None:
    data = cast(VersionDocument, json.loads(Path(document).read_text()))
    output = Path(output_dir)
    for artifacts in data.get("artifacts", {}).values():
        for artifact in artifacts:
            name = _build_name(artifact)
            path = output / _build_dir(artifact) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix == ".deb":
                content = Path(deb).read_bytes()
            elif path.suffix == ".rpm":
                content = _rpm(Path(rpms), name).read_bytes()
            else:
                content = f"fake {name}\n".encode()
            _ = path.write_bytes(content)

    for directory in output.iterdir():
        lines = [
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
            for path in sorted(directory.iterdir())
        ]
        _ = (directory / "sha256sums.txt").write_text("".join(lines))

    # As the build-in-container Jenkinsfile uploads it: the labels the build
    # should have, with packages in the build
    labels = sorted(d.name for d in output.iterdir() if d.name.startswith("PACKAGES_"))
    _ = (output / "labels.txt").write_text("\n".join(labels) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
