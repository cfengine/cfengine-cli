"""Write a releases.json as it was before a release.

Usage: drop_release.py RELEASES VERSION OUTPUT

Writes RELEASES to OUTPUT, without the entry of VERSION. VERSION is the
version under test, not necessarily the latest. The rest is kept as published,
also the latest flags. The test then releases VERSION again, which adds it
back and recomputes the flags, and compares the result with RELEASES.
"""

import json
import sys
from pathlib import Path
from typing import cast

from cfengine_cli.release.metadata import ReleasesData


def main(releases: str, version: str, output: str) -> None:
    data = cast(ReleasesData, json.loads(Path(releases).read_text()))
    data["releases"] = [r for r in data["releases"] if r["version"] != version]
    _ = Path(output).write_text(json.dumps(data))


if __name__ == "__main__":
    main(*sys.argv[1:])
