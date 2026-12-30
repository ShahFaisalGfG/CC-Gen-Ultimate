"""Each build leaves out the other system's modules, and both collect the same libraries.

PyInstaller reads every import whichever system it is under, so without these lists the Windows build
would carry Linux's side and the Linux build Windows', whose libraries can't load there.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = (ROOT / "scripts" / "bundle.ps1").read_text(encoding="utf-8")
SPEC = (ROOT / "scripts" / "linux" / "CC-Gen-Ultimate.spec").read_text(encoding="utf-8")


def _modules_of(system: str) -> set[str]:
    """The modules that start with the assert naming their system."""
    line = f'assert sys.platform {"==" if system == "windows" else "!="} "win32"'
    return {".".join(path.relative_to(ROOT).with_suffix("").parts) for path in (ROOT / "ccgen").rglob("*.py")
            if any(text.startswith(line) for text in path.read_text(encoding="utf-8").splitlines())}


def _in_bundle(option: str) -> set[str]:
    return set(re.findall(rf'"{option}",\s+"([^"]+)"', BUNDLE))


def _in_spec(name: str) -> set[str]:
    found = re.search(rf"^{name} = \[(.*?)\]", SPEC, re.S | re.M)
    assert found, f"{name} is not in the spec"
    return set(re.findall(r'"([^"]+)"', found[1]))


def test_each_build_leaves_out_the_other_systems_modules() -> None:
    assert _in_spec("OTHER_SYSTEM") == _modules_of("windows") != set()
    assert _in_bundle("--exclude-module") == _modules_of("linux") != set()


def test_both_builds_collect_the_same_packages() -> None:
    assert _in_spec("COLLECT_ALL") == _in_bundle("--collect-all") != set()
    assert _in_spec("COLLECT_DATA") == _in_bundle("--collect-data") != set()
    assert _in_spec("COPY_METADATA") == _in_bundle("--copy-metadata") != set()
