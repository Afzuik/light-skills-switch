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
version="$(plutil -extract CFBundleShortVersionString raw "build/universal/技能开关.app/Contents/Info.plist")"
file="Light-Skills-Switch-$version-universal.dmg"
PYTHONPATH="$tools" "$py" "$tools/bin/dmgbuild" -s Scripts/dmg.py "Light Skills Switch" "build/$file"
cd build
hdiutil verify "$file"
if [[ "${1:-}" == "--sign" ]] || security find-generic-password -s io.github.afzuik.light-skills-switch.updates -a Ed25519-v1 >/dev/null 2>&1; then
    if [[ ! -x SignRelease || ../Scripts/SignRelease.swift -nt SignRelease ]]; then
        xcrun swiftc ../Scripts/SignRelease.swift -o SignRelease
    fi
    ./SignRelease "$file" "$(cat "universal/技能开关.app/Contents/Resources/UpdateKey.txt")"
else
    echo "本地测试包缺少更新签名，不能用于应用内更新。" >&2
    shasum -a 256 "$file" > "$file.sha256"
fi
shasum -a 256 -c "$file.sha256"
