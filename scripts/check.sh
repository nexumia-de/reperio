#!/usr/bin/env bash
# The test and lint steps of this app's CI, in one command: run it before
# every push. The test job of .github/workflows/ci.yml calls it, so
# both run the same.
#
# Usage: scripts/check.sh [PYTEST-ARGUMENT...]
#
# Installs missing apt packages and fetches phosh-toolkit at the commit
# the Flatpak manifest pins into .phosh-toolkit/ (ignored by Git), so the
# tests run against the code the app ships, not the toolkit's main.
# pytest and the runtime dependencies come from requirements*.txt into
# .check-venv/ (ignored too). The tests against a real FMD Server need a
# running Docker daemon and the image; without them they are skipped and
# listed at the end, while in CI they fail.
# Copied from phosh-toolkit's examples/check.sh; what differs per app is
# "packages" and the lines from "Python" on.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

packages=(
  python3-venv python3-gi gir1.2-gtk-4.0 gir1.2-adw-1
  gir1.2-soup-3.0 gir1.2-secret-1 glib-networking
  xvfb xauth dbus xdg-dbus-proxy appstream desktop-file-utils
)

toolkit=.phosh-toolkit
manifest=$(echo de.nexumia.*.yml)
pin() { sed -n "/- name: phosh-toolkit/,/commit:/s/^ *$1: *//p" "$manifest"; }
url=$(pin url)
commit=$(pin commit)
if [[ ! $commit =~ ^[0-9a-f]{40}$ ]]; then
  echo "check: no phosh-toolkit commit in $manifest" >&2
  exit 1
fi
# A Git hook in a linked worktree inherits GIT_DIR, which wins over "git -C".
# shellcheck disable=SC2046  # a list of names
unset $(git rev-parse --local-env-vars)
# One run at a time prepares the checkout, under a lock on its folder.
mkdir -p "$toolkit"
exec 9<"$toolkit"
flock 9
# A repository of its own first: without a complete one, "git -C" would
# act on the app's.
git rev-parse --resolve-git-dir "$toolkit/.git" >/dev/null 2>&1 ||
  git init -q "$toolkit"
git -C "$toolkit" cat-file -e "$commit^{commit}" 2>/dev/null ||
  git -C "$toolkit" fetch -q --depth 1 "$url" "$commit"
# Only when needed: another run may be testing with these files.
if [[ $(git -C "$toolkit" rev-parse -q --verify HEAD) != "$commit" ||
      -n $(git -C "$toolkit" status --porcelain) ]]; then
  git -C "$toolkit" checkout -q --force --detach "$commit"
fi
exec 9<&-

# One run at a time: a second "apt-get update" fails at apt's lock instead of
# waiting. "-o" keeps the lock from services the packages start.
flock -o "$toolkit" "$toolkit/scripts/apt-install.sh" "${packages[@]}"

# Python
# PyGObject comes from apt and belongs to the distribution's Python; the
# cloud hosts point python3 at another one.
python=/usr/bin/$(sed -n 's/^default-version = //p' /usr/share/python3/debian_defaults)
venv=.check-venv
# One run at a time here too: "--clear" empties the folder, but keeps it.
mkdir -p "$venv"
exec 9<"$venv"
flock 9
# Made again when it does not work: pip is missing after an interrupted run and
# does not start in a moved checkout; a new system Python leaves the old one.
if [[ ! $venv/bin/python -ef $python ]] || ! "$venv/bin/pip" --version >/dev/null 2>&1; then
  "$python" -m venv --clear --system-site-packages "$venv"
fi
"$venv/bin/pip" install -q --no-input --disable-pip-version-check \
  -r requirements.txt -r requirements-dev.txt
exec 9<&-

# Checks
"$toolkit/scripts/precheck.sh"
# The FMD Server image, pinned by digest. Without it tests/fmd_server.py
# skips its tests, but never in CI.
image=$(sed -n 's/^FROM //p' tests/fmd-server/Dockerfile)
if [[ -n ${CI:-} ]]; then
  docker pull -q "$image"
elif docker info >/dev/null 2>&1; then
  docker pull -q "$image" || echo "check: no FMD Server image, its tests will not run" >&2
fi
# In a session of their own: with the real runtime directory a document portal
# started by the tests works on the mount of the user's own session.
PYTHONPATH=$toolkit/lib PHOSH_TOOLKIT_TEST_KEYRING=memory \
  "$toolkit/scripts/test-session.sh" "$venv/bin/python" -m pytest -v "$@"
echo "check: passed."
