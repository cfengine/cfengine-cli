"""Check the release data of a community master nightly.

Usage: check_nightly.py RELEASE_DATA_DIR BUILD_NAME

RELEASE_DATA_DIR is release-data/community in the output dir. BUILD_NAME is
the build the nightly was released from.
"""

import json
import sys
from pathlib import Path
from typing import cast

from cfengine_cli.release.metadata import ReleasesData, VersionDocument

BUILDCACHE = "http://buildcache.cfengine.com/packages/build-in-container"


def main(release_data_dir: str, build_name: str) -> None:
    directory = Path(release_data_dir)
    document = cast(
        VersionDocument, json.loads((directory / "master.json").read_text())
    )
    assert "nightly_release_date" in document
    # Community master is in lts_branches, so it has no non-LTS note
    assert "note" not in document
    # Nightlies link to the build on buildcache
    for artifacts in document.get("artifacts", {}).values():
        for artifact in artifacts:
            assert artifact["URL"].startswith(f"{BUILDCACHE}/{build_name}/")

    data = cast(ReleasesData, json.loads((directory / "releases.json").read_text()))
    releases = data["releases"]
    master = next(r for r in releases if r["version"] == "master")
    assert master.get("debug") is True
    assert master.get("release_date") == "nightly"
    assert master.get("lts_branch") == "nightly-master"
    # Nightlies never become the latest release
    assert next(r for r in releases if r.get("latest"))["version"] == "3.29.0"


if __name__ == "__main__":
    main(*sys.argv[1:])
