#!/bin/sh
# Build CC-Gen-Ultimate for Linux: the app folder, the AppImage, and the .deb, in build/linux/.
#
# Run it in the container (scripts/linux/Dockerfile), whose Ubuntu 22.04 libraries are old enough for
# every distribution the app supports:
#   docker build -f scripts/linux/Dockerfile -t ccgen-linux .
#   docker run --rm --init -v "$PWD:/src" ccgen-linux sh scripts/linux/build.sh
set -eu
cd "$(dirname "$0")/../.."
files=scripts/linux/files
out=build/linux
name=CC-Gen-Ultimate
edition=cpu  # which PyTorch the container has
limit=2000000000  # GitHub refuses release files of 2 GiB or more (scripts/bundle.ps1 has the same number)
version=$(python3 scripts/read_meta.py | python3 -c 'import json, sys; print(json.load(sys.stdin)["Version"])')

if [ -e ccgen/config/update_staging.py ]; then
    echo "ccgen/config/update_staging.py is a local test file; delete it first." >&2
    exit 1
fi
rm -rf "$out"
mkdir -p "$out"
# Off the mounted folder, which is slow and keeps no permissions when it is a folder of Windows.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

python3 -m PyInstaller --noconfirm --clean --distpath "$work/dist" --workpath "$work/pyinstaller" \
    "scripts/linux/$name.spec"
app="$work/dist/$name"
strip --strip-unneeded "$app/_internal/libpython3.12.so.1.0"
# The licence of each library the build took from this system.
mkdir -p "$app/licenses/Linux"
for library in "$app"/_internal/lib*.so* "$app"/_internal/PySide6/lib*.so*; do
    [ -f "$library" ] || continue
    package=$(dpkg -S "*/$(basename "$library")" 2>/dev/null | head -n 1 | cut -d: -f1)
    if [ -n "$package" ]; then cp -L "/usr/share/doc/$package/copyright" "$app/licenses/Linux/$package.txt"; fi
done
cp LICENSE "$app/LICENSE.txt"
cp THIRD_PARTY_NOTICES.md "$app/"
# The updater reads which edition this is (app.py, _build_info).
printf '[build]\nedition = %s\n' "$edition" > "$app/build.ini"
python3 scripts/make_readme_html.py --repo-url https://github.com/ShahFaisalGfG/CC-Gen-Ultimate \
    --sibling LICENSE=LICENSE.txt --out-dir "$app/docs"

echo "Checking the build"
if find "$app" -xtype l | grep .; then echo "These links lead nowhere"; exit 1; fi
QT_QPA_PLATFORM=offscreen timeout 600 "$app/$name" --self-test "$work/self-test.txt" || { cat "$work/self-test.txt"; exit 1; }
cat "$work/self-test.txt"
[ "$("$app/ccgen" --version)" = "ccgen $version" ]
"$app/ccgen" skill show --json > /dev/null

icons() {  # icons <folder>: the app's icon in the sizes desktops look for
    for size in 16 24 32 48 256; do
        install -Dm644 "ccgen/assets/icons/Square44x44Logo.targetsize-$size.png" "$1/hicolor/${size}x$size/apps/ccgen.png"
    done
}

echo "Packing the AppImage"
appdir="$work/AppDir"
mv "$app" "$appdir"
install -m755 "$files/AppRun" "$appdir/AppRun"
install -m644 "$files/ccgen.desktop" "$appdir/ccgen.desktop"
install -m644 ccgen/assets/icons/Square44x44Logo.targetsize-256.png "$appdir/ccgen.png"
ln -s ccgen.png "$appdir/.DirIcon"
desktop-file-validate "$appdir/ccgen.desktop"
appimage="$out/${name}_${version}_${edition}_x86_64.AppImage"
mksquashfs "$appdir" "$work/app.squashfs" -root-owned -noappend -comp zstd -Xcompression-level 19 -quiet -no-progress
cat /opt/appimage-runtime "$work/app.squashfs" > "$appimage"
rm "$work/app.squashfs"
chmod 755 "$appimage"

echo "Packing the .deb"
deb="$work/deb"
mkdir -p "$deb/opt" "$deb/usr/bin" "$deb/DEBIAN"
rm "$appdir/AppRun" "$appdir/ccgen.desktop" "$appdir/ccgen.png" "$appdir/.DirIcon"
mv "$appdir" "$deb/opt/$name"
ln -s "/opt/$name/ccgen" "$deb/usr/bin/ccgen"
sed "s|^Exec=|Exec=/opt/$name/|" "$files/ccgen.desktop" > "$work/ccgen.desktop"
install -Dm644 "$work/ccgen.desktop" "$deb/usr/share/applications/ccgen.desktop"
install -Dm644 LICENSE "$deb/usr/share/doc/ccgen/copyright"
icons "$deb/usr/share/icons"
desktop-file-validate "$deb/usr/share/applications/ccgen.desktop"
sed -e "s/@VERSION@/$version/" -e "s/@SIZE@/$(du -sk "$deb/opt" | cut -f1)/" "$files/control" > "$deb/DEBIAN/control"
chmod -R u=rwX,go=rX "$deb"
dpkg-deb --root-owner-group -Zxz --build "$deb" "$out/ccgen_${version}_${edition}_amd64.deb"

ls -l "$out"
for file in "$out"/*; do
    if [ "$(stat -c %s "$file")" -ge "$limit" ]; then echo "$file is over the release file limit"; exit 1; fi
done
