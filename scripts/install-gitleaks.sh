#!/usr/bin/env bash
# Install the pinned gitleaks release after checking its SHA-256 (spec 12.1, SEC-12).
# Usage: scripts/install-gitleaks.sh <destination directory>   (Linux x86-64)
set -euo pipefail

version="8.30.1"
sha256="551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"
dest="${1:?usage: install-gitleaks.sh <destination directory>}"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
archive="gitleaks_${version}_linux_x64.tar.gz"
curl -sSfL -o "$work/$archive" \
  "https://github.com/gitleaks/gitleaks/releases/download/v${version}/${archive}"
echo "${sha256}  $work/$archive" | sha256sum --check --strict --quiet
tar -xzf "$work/$archive" -C "$work" gitleaks
install -m 0755 "$work/gitleaks" "$dest/gitleaks"
"$dest/gitleaks" version
