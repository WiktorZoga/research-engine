#!/bin/sh
set -eu
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")/../dashboard-assets" && pwd)
destination=${1:-"${XDG_DATA_HOME:-"$HOME/.local/share"}/rengine/dashboard"}
mkdir -p "$destination"
cp "$source_dir/package.json" "$source_dir/package-lock.json" "$destination/"
npm ci --omit=dev --ignore-scripts --no-audit --no-fund --prefix "$destination"
