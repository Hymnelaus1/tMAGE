#!/usr/bin/env bash
# Local version checkpoint: code, knowledge, local configuration and circuit inputs.
set -euo pipefail
umask 077
label=${1:?Usage: backup_version.sh VERSION}
[[ $label =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || exit 2
root=${TMAGE_VERSION_SOURCE:-$(cd "$(dirname "$0")/.." && pwd)}
dest="$HOME/tmage-version-backups"
mkdir -p "$dest"
stage=$(mktemp -d "$dest/.checkpoint.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
name="$(date -u +%Y%m%dT%H%M%S%NZ)-$label"
tar -C "$root" --exclude='./.git' --exclude='./runs' --exclude='./logs' --exclude='./batch' --exclude='./bench' --exclude='./work' --exclude='__pycache__' --exclude='*.pyc' -czf "$stage/project.tar.gz" .
tar -tzf "$stage/project.tar.gz" >/dev/null
(cd "$stage" && sha256sum project.tar.gz > SHA256SUMS && sha256sum -c SHA256SUMS >/dev/null)
mv -T "$stage" "$dest/$name"
echo "$dest/$name"
