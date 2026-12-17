#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
py="${PYTHON:-python3}"
version=3.14.11
pkg="build/python-$version-macos11.pkg"
mkdir -p build
if [[ ! -f "$pkg" ]]; then
    curl --fail --show-error --location --retry 2 "https://www.python.org/ftp/python/$version/${pkg##*/}" -o "$pkg.part"
    mv "$pkg.part" "$pkg"
fi
echo "ce89b7aaf6567e80fb08ff2e99626c5779ebf40cba81bcae477060a4b7eefbf9  $pkg" | shasum -a 256 -c -
pkgutil --check-signature "$pkg"
./build.sh
stage="$(mktemp -d "$PWD/build/package.XXXXXXXX")"
trap 'rm -rf "$stage"' EXIT
pkgutil --expand-full "$pkg" "$stage/extracted"
src="$stage/extracted/Python_Framework.pkg/Payload/Versions/3.14"
app="$stage/技能开关.app"
cp -R build/技能开关.app "$app"
contents="$app/Contents"
bin="$contents/MacOS"
rm -rf "$contents/_CodeSignature"
plutil -remove SkillSwitchPython "$contents/Info.plist"
"$py" Scripts/bundle.py "$src" "$contents"
xcrun clang -arch arm64 -arch x86_64 -mmacosx-version-min=14.0 -O2 \
    -I"$src/include/python3.14" Scripts/SkillBackend.c "$contents/Frameworks/libpython3.14.dylib" -o "$bin/SkillBackend"
codesign --force --sign - "$bin/SkillBackend"
for cpu in arm64 x86_64; do
    xcrun swiftc -parse-as-library -D BUNDLED_PYTHON -O -target "$cpu-apple-macosx14.0" Sources/SkillSwitch.swift -o "$stage/$cpu"
done
lipo -create "$stage/arm64" "$stage/x86_64" -output "$bin/SkillSwitch"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
mkdir -p "$stage/home"
echo '{}' | env -i HOME="$stage/home" "$bin/SkillBackend" | "$py" -c 'import sys,json; d=json.load(sys.stdin); assert d["items"]==[] and len(d["roots"])==6, d'
rm -rf build/universal
mkdir -p build/universal
mv "$app" build/universal/
