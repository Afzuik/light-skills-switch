#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
py="${PYTHON:-python3}"
test -x "build/universal/技能开关.app/Contents/MacOS/SkillBackend"
xcrun swift Scripts/InstallerBackground.swift
tiffutil -cathidpicheck build/install-1.tiff build/install-2.tiff -out build/install.tiff
tools="$(mktemp -d "$PWD/build/tools.XXXXXXXX")"
trap 'rm -rf "$tools"' EXIT
"$py" -m pip install --disable-pip-version-check --target "$tools" dmgbuild==2.0.0
file=Light-Skills-Switch-3.2.0-universal.dmg
PYTHONPATH="$tools" "$py" "$tools/bin/dmgbuild" -s Scripts/dmg.py "Light Skills Switch" "build/$file"
cd build
hdiutil verify "$file"
shasum -a 256 "$file" > "$file.sha256"
