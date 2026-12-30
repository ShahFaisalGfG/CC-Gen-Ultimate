# Development

This page covers running CC-Gen-Ultimate from source, running the tests and checks, building the installers, and contributing changes.

[Back to the README](../readme.md)

## Prerequisites

- Python 3.12+
- [Inno Setup 6](https://jrsoftware.org/isinfo.php) and Visual Studio Build Tools (for the Explorer context-menu DLL) - only needed to build installers

## Development Setup

```powershell
# 1. Clone the repository
git clone https://github.com/ShahFaisalGfG/CC-Gen-Ultimate.git
cd CC-Gen-Ultimate

# 2. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the GUI
python app.py

# ...or the command line (see docs/command-line.md)
python -m ccgen generate path\to\video.mp4 --formats srt,vtt
python -m ccgen --help
```

## Running Tests & Checks

```powershell
$env:QT_QPA_PLATFORM = "offscreen"; pytest tests/ -q
pyright ccgen/ app.py main.py server.py
cd ccgen/qml; pyside6-qmllint -I . -I components main.qml PreferencesWindow.qml ManageModelsWindow.qml components/*.qml pages/*.qml
```

GitHub's runs install the same `requirements.txt` with `-c constraints.txt`, the exact versions last tested, so a library released overnight can't fail them.

`python scripts/render_screenshots.py` renders every screen offscreen into `build/renders` with made-up files (`--theme`, `--size`, `--only`), and `--readme` refreshes the README's `screenshots/`.

## Building Installers

```powershell
pip install "pyinstaller>=6.17"
.\scripts\build.ps1                  # the system, user, and patch installers and the portable exe (standard NVIDIA edition)
.\scripts\build.ps1 -LegacyNvidia    # the same, plus the Legacy NVIDIA edition of each
.\scripts\build.ps1 -Gpu xpu         # the Intel GPU edition (-Gpu legacy builds only the Legacy one)
.\scripts\build_user_installer.ps1   # or just one of them (also takes -Gpu and -LegacyNvidia)
```

Each build first installs the PyTorch build for its GPU edition and the DirectML build of ONNX Runtime into the active environment (see `Install-GpuRuntime` in `scripts/bundle.ps1`): PyTorch 2.8.0 for CUDA 12.8 in the standard edition, 2.8.0 for Intel XPU in the Intel GPU edition, and 2.7.1 for CUDA 12.6 in the Legacy NVIDIA edition, the newest PyTorch that still runs Maxwell GPUs. With `-LegacyNvidia`, the Legacy edition is built first, so the environment ends on the other edition's PyTorch.

An installer that would pass GitHub's 2 GiB limit is compiled as a small exe with `-1.bin`, `-2.bin`, ... parts beside it. `scripts/bundle.ps1` tells from the size of the bundle, so an installer is compressed once.

The PyInstaller options live in `scripts/bundle.ps1`, shared by every build script and the release workflow. The installers' folder holds two executables sharing one `_internal` folder: `CC-Gen-Ultimate.exe` and the console `ccgen.exe` (`scripts/add_cli_exe.py` adds it to the spec), and each build checks that `ccgen --version` and `ccgen skill show` run. Every exe the build makes, the installers, and the Explorer extension `ccgen_shell.dll` carry CC-Gen-Ultimate's name as their product name and the version from `pyproject.toml`, as code signing requires. After bundling, each build runs the app with `--self-test`, which imports every engine, loads the native libraries, decodes a short audio clip, loads the dubbing voices' pronunciation data and dictionaries, starts the local API and the engine process, and compiles every QML screen. It also lists the GPUs each runtime can use. A module or DLL missing from the bundle stops the build with a report instead of reaching users. You can run the same check on any build yourself: `CC-Gen-Ultimate.exe --self-test report.txt`.

## Building for Linux

The Linux packages are built and tested in a container with Ubuntu 22.04's libraries, so they run on every distribution the app supports. With Docker, from the project's folder:

```bash
docker build -f scripts/linux/Dockerfile -t ccgen-linux .
docker run --rm --init -v "$PWD:/src" ccgen-linux sh scripts/linux/build.sh   # the AppImage and the .deb, in build/linux
docker run --rm --init -v "$PWD:/src" ccgen-linux sh scripts/linux/test.sh    # the tests, as an ordinary user
```

What differs between the systems is in `ccgen/system/` and in the services named `*_windows.py` and `*_linux.py`. `scripts/linux/CC-Gen-Ultimate.spec` lists what the Linux build collects and `scripts/bundle.ps1` what the Windows build does; `tests/test_build_lists.py` keeps them the same.

## Icons

Every icon size and `CCGenUltimate.ico` are drawn by `scripts/make_icons.py`; after changing it, run `python scripts/make_icons.py` to regenerate them.

## Contributing

Contributions of all kinds are welcome - bug reports, fixes, new features, translations, or just improving a sentence in the docs.

1. **Fork** the repository and clone your fork
2. Create a feature branch: `git checkout -b feature/your-feature`
3. Make your changes and ensure:
   - `pytest` passes
   - `pyright` passes on all edited Python files
   - `qmllint` passes on all edited `.qml` files
4. Commit with a clear message and open a **Pull Request** targeting the `dev` branch

For significant changes, please [open an issue](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/issues) first to discuss the approach.
