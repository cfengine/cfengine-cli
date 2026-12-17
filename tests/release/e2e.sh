#!/usr/bin/env bash
# End-to-end test of cfengine dev release and update-repo, with real tools.
#
# Recreates published community and enterprise releases from fake packages,
# and compares the release data with the published one. Needs gpg, rpm,
# rpmbuild, rpmsign, debsigs, apt-ftparchive and createrepo_c, so CI runs it as
# its own job. Run from the repo root, with cfengine in PATH, e.g. via uv run.

set -euo pipefail

TESTS="$(pwd)/tests/release"
DATA="$TESTS/data"
# The build time of the packages, as build-in-container sets it
export SOURCE_DATE_EPOCH=1700000000

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# A test key, so a real keyring is never used. Created before the build time,
# as gpg refuses to make signatures older than the key.
export GNUPGHOME="$WORK/gnupg"
mkdir -m 700 "$GNUPGHOME"
gpg --batch --quiet --faked-system-time 1600000000 --passphrase '' \
    --quick-gen-key "Test <contact@northern.tech>" rsa3072 sign never

echo "Building a small .deb, and an .rpm per RHEL version"
mkdir -p "$WORK/deb/DEBIAN" "$WORK/rpm/SPECS"
cat >"$WORK/deb/DEBIAN/control" <<'EOF'
Package: probe
Version: 1.0
Architecture: all
Maintainer: Test <test@example.invalid>
Description: Test package
EOF
dpkg-deb --root-owner-group --build "$WORK/deb" "$WORK/probe.deb" >/dev/null
cat >"$WORK/rpm/SPECS/probe.spec" <<'EOF'
Name: probe
Version: 1.0
Release: 1%{?dist}
Summary: Test package
License: MIT
BuildArch: noarch
%description
Test package
%files
EOF
# Its own rpm database, also used to verify signatures below. Debian hosts
# have no system one.
rpm --dbpath "$WORK/rpmdb" --initdb
# One per RHEL version, so the copies in a YUM repo are distinct packages
for dist in el7 el8 el9 el10; do
    rpmbuild --quiet -bb --define "_topdir $WORK/rpm" --define "_dbpath $WORK/rpmdb" \
        --define "use_source_date_epoch_as_buildtime 1" --define "dist .$dist" \
        "$WORK/rpm/SPECS/probe.spec"
done
RPMS="$WORK/rpm/RPMS/noarch"

gpg --armor --export contact@northern.tech >"$WORK/key.asc"
rpm --dbpath "$WORK/rpmdb" --import "$WORK/key.asc"

# A "published" releases.json as before the release, in OUTPUT.published.
# cfengine dev release fetches it from there instead of from S3.
new_output() {
    local project="$1" version="$2" output="$3"
    mkdir -p "$output" "$output.published/$project"
    python3 "$TESTS/drop_release.py" "$DATA/$project-releases.expected.json" \
        "$version" "$output.published/$project/releases.json"
}

release() {
    local project="$1" version="$2" output="$3"
    cfengine dev release --project "$project" --version "$version" \
        --build "$WORK/build-$project-$version" --output "$output" \
        --release-data-url "file://$output.published"
}

update_repo() {
    local version="$1" output="$2"
    cfengine dev update-repo --version "$version" \
        --build "$WORK/build-community-$version" --output "$output"
}

test_release() {
    local project="$1" version="$2"
    local out="$WORK/out-$project-$version"

    echo "== $project $version"
    echo "Generating the build"
    python3 "$TESTS/make_build.py" "$DATA/$project-$version.expected.json" \
        "$WORK/probe.deb" "$RPMS" "$WORK/build-$project-$version"

    new_output "$project" "$version" "$out"
    release "$project" "$version" "$out"
    if [ "$project" = community ]; then
        update_repo "$version" "$out"
    fi

    echo "Comparing the release data with the published one"
    python3 "$TESTS/compare.py" "$DATA/$project-$version.expected.json" \
        "$out/release-data/$project/$version.json" "$version"
    python3 "$TESTS/compare.py" "$DATA/$project-releases.expected.json" \
        "$out/release-data/$project/releases.json" "$version"

    echo "Verifying the package signatures"
    find "$out/release" -name '*.rpm' | while read -r rpm; do
        rpm --dbpath "$WORK/rpmdb" -K "$rpm" | grep -q "signatures OK"
    done
    find "$out/release" -name '*.deb' | while read -r deb; do
        debsigs --verify "$deb" >/dev/null
    done

    echo "Checking that no temporary files are left"
    if find "$out" -maxdepth 1 -name '.tmp-*' | grep -q .; then
        echo "Temporary files left in $out" >&2
        exit 1
    fi

    echo "Checking that signing is reproducible"
    new_output "$project" "$version" "$WORK/again-$project-$version"
    release "$project" "$version" "$WORK/again-$project-$version" >/dev/null
    diff -r "$out/release" "$WORK/again-$project-$version/release"
}

test_repo() {
    local version="$1"
    local out="$WORK/out-community-$version"

    echo "== community $version repositories"
    echo "Verifying the repository signatures"
    find "$out/repo" -name '*.rpm' | while read -r rpm; do
        rpm --dbpath "$WORK/rpmdb" -K "$rpm" | grep -q "signatures OK"
    done
    find "$out/repo" -name '*.deb' | while read -r deb; do
        debsigs --verify "$deb" >/dev/null
    done
    local stable="$out/repo/apt/packages/dists/stable"
    gpg --verify "$stable/Release.gpg" "$stable/Release" 2>/dev/null
    gpg --verify "$stable/InRelease" 2>/dev/null
    for repomd in "$out"/repo/yum/*/repodata/repomd.xml; do
        gpg --verify "$repomd.asc" "$repomd" 2>/dev/null
    done
}

test_nightly() {
    local out="$WORK/out-nightly"

    echo "== community master nightly"
    new_output community master "$out"
    # Any build will do, the version alone makes it a nightly
    cfengine dev release --project community --version master \
        --build "$WORK/build-community-3.29.0" --output "$out" \
        --release-data-url "file://$out.published"

    echo "Checking that nothing is copied"
    if [ -e "$out/release" ]; then
        echo "Nightly copied files to $out/release" >&2
        exit 1
    fi

    echo "Checking the release data"
    python3 "$TESTS/check_nightly.py" "$out/release-data/community" \
        build-community-3.29.0
}

# A non-LTS minor release, the latest
test_release community 3.29.0
test_repo 3.29.0
test_release enterprise 3.29.0
# An LTS patch release on an older branch, so not the latest
test_release community 3.27.3
# Uses the community 3.29.0 build from above
test_nightly

echo "All release end-to-end tests passed"
