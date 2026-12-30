# CC-Gen-Ultimate.spec - the Linux build: the window and the command line (ccgen) in one folder.
#
# Both share _internal, so the models' libraries are there once. Run it through scripts/linux/build.sh.
# What is collected is the Windows build's list (scripts/bundle.ps1); tests/test_build_lists.py keeps
# the two the same.

import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, copy_metadata

ROOT = Path(SPECPATH).parent.parent  # noqa: F821 - PyInstaller's own name

# What a distribution must supply itself. The graphics driver, the fonts' settings, and the sound
# system are the PC's own, and a driver newer than this build needs the PC's newer C++ library
# (AppImage's excludelist says the same).
SYSTEM_LIBRARIES = re.compile(
    r"lib(stdc\+\+|gcc_s|GL|EGL|GLX|OpenGL|GLdispatch|GLESv2|glapi|drm|gbm|va|va-drm|va-x11|vdpau|X11|X11-xcb|xcb"
    r"|wayland-client|asound|pulse|pulsecommon.*|jack|pipewire-.*|fontconfig|freetype|harfbuzz|expat|z|com_err"
    r"|glib-2\.0|gthread-2\.0|gio-2\.0|gobject-2\.0|gmodule-2\.0|dbus-1|systemd|udev|selinux|mount|blkid|uuid)(-[\d.]+)?\.so(\.\d+)*")
# What only the sound system's own library uses, and Qt's parts for a PC without a desktop, for an
# on-screen keyboard, and for PDF pictures.
UNUSED = re.compile(
    r".*/plugins/(egldeviceintegrations/.*|generic/.*|platforms/libq(eglfs|linuxfb|minimal|minimalegl|vkkhrdisplay|vnc)\.so"
    r"|imageformats/libqpdf\.so|platforminputcontexts/libqtvirtualkeyboardplugin\.so)"
    r"|(.*/)?lib(Qt6(Pdf|VirtualKeyboard\w*|EglFS\w*|EglFsKms\w*)|sndfile|vorbis|vorbisenc|ogg|FLAC|opus|mp3lame|mpg123|asyncns|gcrypt"
    r"|gpg-error|apparmor|cap)\.so(\.\d+)*")
# Windows' side of the modules that have one per system.
OTHER_SYSTEM = [
    "ccgen.services.update_windows", "ccgen.system.channel_windows", "ccgen.system.desktop_windows", "ccgen.system.windows",
]
# Python's parts for typing in a terminal, which Windows' Python doesn't have either.
NOT_USED = ["readline", "curses", "_curses"]
# Libraries, data, and modules these packages load by path or by name.
COLLECT_ALL = ["llama_cpp", "piper_tts", "kokoro_onnx", "espeakng_loader", "fugashi", "mecab_ko"]
COLLECT_DATA = ["indic_transliteration", "faster_whisper", "unidic_lite", "mecab_ko_dic", "cutlet", "pypinyin",
                "spacy_pkuseg", "ko_speech_tools"]
# Packages whose installed version others check as they are imported.
COPY_METADATA = ["coqui-tts", "torch", "torchaudio"]

datas = [(str(ROOT / "ccgen" / "qml"), "ccgen/qml"), (str(ROOT / "ccgen" / "assets"), "ccgen/assets"),
         (str(ROOT / "LICENSE"), "."), (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
         (str(ROOT / "skills" / "ccgen"), "skills/ccgen")]
# ZONOS3-Mini's program, downloaded with its model, needs it, and not every PC has it.
binaries = [("/usr/lib/x86_64-linux-gnu/libgomp.so.1", ".")]
hidden = []
for package in COLLECT_ALL:
    found = collect_all(package)
    datas += found[0]
    binaries += found[1]
    hidden += found[2]
for package in COLLECT_DATA:
    datas += collect_data_files(package)
for package in COPY_METADATA:
    datas += copy_metadata(package)


def analysis(script):
    """What one program needs, without the libraries every distribution has."""
    found = Analysis([str(ROOT / script)], pathex=[str(ROOT)], datas=datas, binaries=binaries,  # noqa: F821
                     hiddenimports=hidden, hookspath=[str(ROOT / "hooks")], excludes=[*OTHER_SYSTEM, *NOT_USED],
                     runtime_hooks=[str(ROOT / "hooks" / "pyi_rth_certificates.py")])
    # The links to the libraries are among the data.
    found.binaries, found.datas = (
        [entry for entry in entries if not SYSTEM_LIBRARIES.fullmatch(Path(entry[0]).name) and not UNUSED.fullmatch(entry[0])]
        for entries in (found.binaries, found.datas))
    return found


NAME = "CC-Gen-Ultimate"
parts = [(NAME, analysis("app.py")), ("ccgen", analysis("main.py"))]
programs = [EXE(PYZ(found.pure), found.scripts, [], exclude_binaries=True, name=name, strip=False, upx=False)  # noqa: F821
            for name, found in parts]
COLLECT(*programs, *(part for _name, found in parts for part in (found.binaries, found.datas)),  # noqa: F821
        name=NAME, strip=False, upx=False)
