#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"

python_bin="$(command -v "${PYTHON:-python3}")"
"$python_bin" -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
python_bin="$("$python_bin" -c 'import sys; print(sys.executable)')"
mkdir -p build
stage="$(mktemp -d "$PWD/build/stage.XXXXXXXX")"
trap 'rm -rf "$stage"' EXIT
app="$stage/技能开关.app"
res="$app/Contents/Resources"
mkdir -p "$res/vendor/yaml" "$app/Contents/MacOS"

# Copy just PyYAML's portable Python files, without a version-specific binary.
"$python_bin" -m pip install --disable-pip-version-check --target "$stage/deps" --no-compile --no-deps -r requirements.txt
cp "$stage/deps/yaml/"*.py "$res/vendor/yaml/"
cp Resources/PyYAML-LICENSE "$res/vendor/"
cp Resources/settings.py Resources/catalog.py Resources/UpdateKey.txt "$res/"
cp Resources/Info.plist "$app/Contents/"
plutil -insert SkillSwitchPython -string "$python_bin" "$app/Contents/Info.plist"
xcrun swift Scripts/Icon.swift
iconutil -c icns build/Switch.iconset -o "$res/Switch.icns"
xcrun swiftc -parse-as-library -target "$(uname -m)-apple-macosx14.0" Sources/*.swift -o "$app/Contents/MacOS/SkillSwitch"
codesign --force --sign - "$app"
codesign --verify --strict "$app"
"$python_bin" -IB Tests/test_switch.py "$res"
rm -rf "build/技能开关.app"
mv "$app" build/
echo "Built build/技能开关.app"
