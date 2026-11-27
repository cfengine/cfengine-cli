# Release end-to-end test

`e2e.sh` tests `cfengine dev release` and `cfengine dev update-repo` with the
real packaging and signing tools. It recreates published community and
enterprise releases from small fake packages, and compares the release data
with the published one. It also checks a master nightly. CI runs it
as its own job, see `.github/workflows/make-check.yml`.

```bash
uv run bash tests/release/e2e.sh
```

It needs gpg, rpm, rpmbuild, rpmsign, debsigs, apt-ftparchive and
createrepo_c. It uses its own gpg key, never a real keyring.

## Expected warnings

The test prints warnings that are not errors:

- `gpg: WARNING: running with faked system time`: signing uses the build
  time of the package, so it is reproducible.
- `warning: Could not set GPG_TTY to stdin`: rpmsign prints this when
  stdin is not a terminal, e.g. in CI.

## Data

The files in `data/` are release data from
`https://cfengine-package-repos.s3.amazonaws.com/release-data/`, named
`<project>-<version>.expected.json` and `<project>-releases.expected.json`.
`cfengine format` skips `.expected.json` files, and prettier skips them by
`.prettierignore`, to keep the published format.
