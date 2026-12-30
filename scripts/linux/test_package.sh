#!/bin/sh
# Install a package from build/linux on a clean system and use it as a person would: the window opens and
# closes, every job of the command line does its work, and removing the package leaves nothing of the program.
#
#   docker run --rm --init -v "$PWD:/src:ro" ubuntu:22.04 sh /src/scripts/linux/test_package.sh deb
#   docker run --rm --init -v "$PWD:/src:ro" fedora:43 sh /src/scripts/linux/test_package.sh appimage
#
# It installs programs and downloads about 1 GB of models, so it runs in a container only.
set -eu
kind=$1
packages=/src/build/linux
[ -e /.dockerenv ] || { echo "Run this in a container: it installs and removes the app." >&2; exit 1; }

fail() { echo "FAIL $1"; exit 1; }

if command -v apt-get > /dev/null; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq
    apt-get install -y -qq python3 xvfb xauth xdotool dbus > /dev/null
else
    # What a Fedora desktop has: the display's and the sound system's libraries.
    dnf install -y -q python3 xorg-x11-server-Xvfb xorg-x11-xauth xdotool dbus-daemon util-linux libglvnd-egl libglvnd-glx \
        libglvnd-opengl mesa-libgbm fontconfig freetype harfbuzz glib2 pulseaudio-libs alsa-lib libX11-xcb libwayland-client \
        libwayland-cursor libwayland-egl libva libgomp dejavu-sans-fonts > /dev/null
fi
useradd -m person

case $kind in
    deb)
        apt-get install -y -qq "$packages"/ccgen_*_amd64.deb > /dev/null
        [ "$(command -v ccgen)" = /usr/bin/ccgen ] || fail "the ccgen command isn't there"
        set -- /opt/CC-Gen-Ultimate/CC-Gen-Ultimate
        cli=/usr/bin/ccgen ;;
    appimage)
        # A container can't mount the AppImage, so it unpacks itself, once.
        cp "$packages"/*.AppImage /home/person/app.AppImage
        cd /home/person && ./app.AppImage --appimage-extract > /dev/null
        chown -R person: /home/person
        set -- /home/person/squashfs-root/AppRun
        cli="/home/person/squashfs-root/AppRun cli" ;;
    *) fail "deb or appimage, not $kind" ;;
esac
echo "PASS installed"

cat > /tmp/window.sh <<'WINDOW'
# The window appears within a minute and stays, a second start hands over to it, and asking it to end closes it.
log=$HOME/window.log
"$1" 2> "$log" & app=$!
window=
for _ in $(seq 60); do
    window=$(xdotool search --onlyvisible --name '^CC-Gen-Ultimate' 2> /dev/null | head -n 1) && [ -n "$window" ] && break
    kill -0 $app 2> /dev/null || break
    sleep 1
done
[ -n "$window" ] || { echo "FAIL no window"; cat "$log"; exit 1; }
sleep 10
kill -0 $app || { echo "FAIL the app ended by itself"; cat "$log"; exit 1; }
# A box that says why the app can't start is a window too, with the same name.
if ! grep -q "Window shown" "$log" || ! grep -q "The engines answer" "$log" || grep -E "Startup failed|stopped unexpectedly" "$log"; then
    echo "FAIL the app didn't start"; cat "$log"; exit 1
fi
echo "PASS the window opens: $(xdotool getwindowname "$window")"
timeout 60 "$1" || { echo "FAIL a second start doesn't hand over"; exit 1; }
echo "PASS a second start hands over to the first"
kill -TERM $app
status=0
wait $app || status=$?
[ $status = 0 ] || { echo "FAIL ended with $status"; cat "$log"; exit 1; }
sleep 3
left=$(pgrep -u "$(id -u)" -fa 'CC-Gen-Ultimate|squashfs-root' | grep -v window.sh || true)
[ -z "$left" ] || { echo "FAIL still running: $left"; exit 1; }
echo "PASS it closes when asked, with everything it started"
WINDOW
runuser -u person -- env HOME=/home/person dbus-run-session -- xvfb-run -a sh /tmp/window.sh "$1"

# shellcheck disable=SC2086  # the AppImage's command is two words
runuser -u person -- env HOME=/home/person python3 /src/scripts/test_as_user.py $cli

if [ "$kind" = deb ]; then
    apt-get remove -y -qq ccgen > /dev/null
    if [ -e /opt/CC-Gen-Ultimate ] || [ -e /usr/bin/ccgen ]; then fail "the package leaves files"; fi
    [ -d /home/person/.config/CC-Gen-Ultimate ] || fail "removing the package took the settings"
    echo "PASS removed, with the person's settings kept"
fi
