# bundle.ps1 - PyInstaller arguments and the bundle self-test, shared by every build script and
# the release workflow so local and CI builds package and verify exactly the same files.
# Dot-source it from the project root: . "$PSScriptRoot\bundle.ps1"

$SelfTestTimeoutSec = 300
# GitHub refuses release files of 2 GiB or more, so a larger installer is split into parts and a
# larger portable archive into volumes, each at most this size.
$ReleaseFileLimit = 2000000000
# What Inno Setup's LZMA2 leaves of the bundle (6.06 GB became 2.30 GB), to tell before compressing
# for an hour whether an installer will pass the limit.
$CompressedShare = 0.38

# One installer can carry only one PyTorch build, and each GPU family needs its own, so every
# build targets one:
#   cuda   - NVIDIA, the main release. 2.8.0 on CUDA 12.8 carries code for sm_61 to sm_120:
#            GeForce GTX 10 series cards up to RTX 50.
#   legacy - older NVIDIA GPUs. 2.7.1 on CUDA 12.6 is the newest PyTorch that still carries
#            Maxwell code (sm_50 to sm_90): GTX 750 and 900 series and GeForce 940MX cards, up
#            to RTX 40, but not RTX 50. PyTorch 2.8 removed Maxwell from every CUDA build.
#   xpu    - Intel Arc and Core Ultra graphics.
# Speech recognition and voice cloning use PyTorch; Piper and Kokoro voices run through
# DirectML in every build, which reaches any DirectX 12 GPU (NVIDIA, AMD, or Intel).
# Every version stays within the torch<2.9 pin in requirements.txt.
#
# Each pin carries its local version label. That matters: pip treats any installed wheel of a
# version as satisfying "torch==<version>" and only swaps it for a label that sorts higher, so
# an NVIDIA build made after an Intel build would otherwise keep the +xpu wheel.
$TorchPin = @{
    cuda   = "2.8.0+cu128"
    legacy = "2.7.1+cu126"
    xpu    = "2.8.0+xpu"
}
$TorchIndex = @{
    cuda   = "https://download.pytorch.org/whl/cu128"
    legacy = "https://download.pytorch.org/whl/cu126"
    xpu    = "https://download.pytorch.org/whl/xpu"
}
# Appended to installer and portable file names; the main NVIDIA build keeps the plain names.
$GpuSuffix = @{
    cuda   = ""
    legacy = "_nvidia_legacy"
    xpu    = "_intel_gpu"
}

function Install-GpuRuntime {
    <#
    .SYNOPSIS
        Installs the PyTorch build for one GPU family and the DirectML build of ONNX Runtime.
    .DESCRIPTION
        Run after `pip install -r requirements.txt`. onnxruntime-directml ships the same
        `onnxruntime` module as the CPU package that faster-whisper and kokoro-onnx depend on, so
        the CPU package is removed first and DirectML installed without dependencies. It is installed
        again even when it is there: removing the CPU package takes away files that both hold.
    #>
    param([Parameter(Mandatory)] [ValidateSet("cuda", "xpu", "legacy")] [string]$Gpu)

    $Pin = $TorchPin[$Gpu]
    python -m pip install --upgrade "torch==$Pin" "torchaudio==$Pin" --index-url $TorchIndex[$Gpu]
    if ($LASTEXITCODE -ne 0) { throw "Installing the $Gpu build of PyTorch failed (exit $LASTEXITCODE)" }
    python -m pip uninstall --yes onnxruntime
    python -m pip install --no-deps --force-reinstall "onnxruntime-directml>=1.20"
    if ($LASTEXITCODE -ne 0) { throw "Installing onnxruntime-directml failed (exit $LASTEXITCODE)" }
}

function New-VersionFile {
    <#
    .SYNOPSIS
        Writes an exe's version details for PyInstaller and returns the file's path.
    .DESCRIPTION
        Every exe the build makes carries the app's name as its product name and the version from
        pyproject.toml (read_meta.py writes them), which code signing requires; the description
        names the exe in Task Manager and in its Properties (the app's name unless given). It needs
        nothing but this file, as the release workflow loads only bundle.ps1.
    #>
    param(
        [Parameter(Mandatory)] [string]$Exe,
        [string]$Description = ""
    )
    $root = Split-Path -Parent $PSScriptRoot
    $path = "$root\build\pyinstaller\$Exe.version.txt"
    $describe = if ($Description) { @("--description", $Description) } else { @() }
    python (Join-Path $PSScriptRoot "read_meta.py") --version-file $path --exe $Exe @describe
    if ($LASTEXITCODE -ne 0) { throw "Could not write the version details of $Exe.exe (exit $LASTEXITCODE)" }
    return $path
}

function Get-SpecArgs {
    <#
    .SYNOPSIS
        Returns the PyInstaller options that describe the app's bundle (for pyinstaller or pyi-makespec).
    #>
    param(
        [Parameter(Mandatory)] [string]$Name,
        [Parameter(Mandatory)] [ValidateSet("onedir", "onefile")] [string]$Mode
    )
    $root = Split-Path -Parent $PSScriptRoot
    return @(
        "--name",      $Name,
        "--windowed",
        "--$Mode",
        "--icon",      "$root\ccgen\assets\icons\CCGenUltimate.ico",
        "--version-file", (New-VersionFile -Exe $Name),
        # hooks\hook-PySide6.QtQml.py leaves out Qt WebEngine (about 200 MB the app never uses);
        # hooks\hook-TTS.py ships coqui-tts with its source files, which TorchScript reads.
        "--additional-hooks-dir", "$root\hooks",
        # Linux's side of the modules that have one per system (tests\test_build_lists.py keeps this complete).
        "--exclude-module", "ccgen.services.update_linux",
        "--exclude-module", "ccgen.system.channel_linux",
        "--exclude-module", "ccgen.system.desktop_linux",
        "--exclude-module", "ccgen.system.dialogs_linux",
        "--exclude-module", "ccgen.system.notices_linux",
        "--exclude-module", "ccgen.system.linux",
        "--add-data",  "$root\ccgen\qml;ccgen\qml",
        "--add-data",  "$root\ccgen\assets;ccgen\assets",
        # The licence texts travel with the app, as the bundled GPL components require.
        "--add-data",  "$root\LICENSE;.",
        "--add-data",  "$root\THIRD_PARTY_NOTICES.md;.",
        # The Agent Skill, which `ccgen skill install` copies from the bundle.
        "--add-data",  "$root\skills\ccgen;skills\ccgen",
        # Non-code data files these packages read via relative paths at runtime -
        # PyInstaller only traces Python imports, so these need to be listed explicitly.
        "--collect-data", "indic_transliteration",
        "--collect-data", "faster_whisper",
        # Hy-MT2 translation: llama.cpp's DLLs, which llama_cpp loads by path.
        "--collect-all",  "llama_cpp",
        # Dubbing: Piper's and Kokoro's eSpeak libraries and phoneme data, and the dictionaries
        # XTTS reads Japanese, Chinese, and Korean text with (hooks\hook-TTS.py collects XTTS).
        "--collect-all",  "piper_tts",
        "--collect-all",  "kokoro_onnx",
        "--collect-all",  "espeakng_loader",
        "--collect-all",  "fugashi",
        "--collect-all",  "mecab_ko",
        "--collect-data", "unidic_lite",
        "--collect-data", "mecab_ko_dic",
        "--collect-data", "cutlet",
        "--collect-data", "pypinyin",
        "--collect-data", "spacy_pkuseg",
        "--collect-data", "ko_speech_tools",
        # coqui-tts and transformers check these packages' installed versions at import time.
        "--copy-metadata", "coqui-tts",
        "--copy-metadata", "torch",
        "--copy-metadata", "torchaudio",
        "--specpath",  $root,
        "$root\app.py"
    )
}

function Get-PyInstallerArgs {
    <#
    .SYNOPSIS
        Returns the PyInstaller arguments for a one-file (portable) build. The onedir build the
        installers use goes through Invoke-OnedirBuild, which adds the ccgen command line.
    #>
    param(
        [Parameter(Mandatory)] [string]$Name,
        [Parameter(Mandatory)] [ValidateSet("onedir", "onefile")] [string]$Mode,
        [Parameter(Mandatory)] [string]$DistPath
    )
    return @(Get-SpecArgs -Name $Name -Mode $Mode) + @(
        "--distpath",  $DistPath,
        "--workpath",  "build\pyinstaller",
        "--noconfirm",
        "--clean"
    )
}

function Invoke-OnedirBuild {
    <#
    .SYNOPSIS
        Builds the onedir bundle (dist\<Name>\) with two executables sharing _internal: the app and
        the console command line ccgen.exe.
    .DESCRIPTION
        pyi-makespec writes the app's spec from Get-SpecArgs; scripts\add_cli_exe.py adds ccgen.exe
        (main.py as a console exe) to its COLLECT; PyInstaller then builds both. The one-file
        portable build has no ccgen: a second one-file exe would carry the whole ML stack again.
    #>
    param(
        [Parameter(Mandatory)] [string]$Name,
        [Parameter(Mandatory)] [string]$DistPath
    )
    $root = Split-Path -Parent $PSScriptRoot
    $spec = Join-Path $root "$Name.spec"
    $specArgs = Get-SpecArgs -Name $Name -Mode onedir
    pyi-makespec @specArgs | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "pyi-makespec failed (exit $LASTEXITCODE)" }
    $cliVersion = New-VersionFile -Exe "ccgen" -Description "$Name command line"
    python (Join-Path $PSScriptRoot "add_cli_exe.py") $spec --script "$root\main.py" --version-file $cliVersion
    if ($LASTEXITCODE -ne 0) { throw "Adding ccgen.exe to the spec failed (exit $LASTEXITCODE)" }
    pyinstaller $spec --distpath $DistPath --workpath "build\pyinstaller" --noconfirm --clean | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed (exit $LASTEXITCODE)" }
}

function Test-CliBundle {
    <#
    .SYNOPSIS
        Runs the built ccgen.exe with --version and `skill show --json`; returns $true when both work.
    #>
    param([Parameter(Mandatory)] [string]$ExePath)
    if (-not (Test-Path $ExePath)) {
        Write-Host "   $ExePath is missing" -ForegroundColor Red
        return $false
    }
    $version = & $ExePath --version 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Host "   ccgen --version failed (exit $LASTEXITCODE): $version" -ForegroundColor Red
        return $false
    }
    Write-Host "   $version"
    $skill = & $ExePath skill show --json 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0 -or -not $skill.Contains('"SKILL.md"')) {
        Write-Host "   ccgen skill show failed (exit $LASTEXITCODE)" -ForegroundColor Red
        return $false
    }
    Write-Host "   ccgen skill show: the skill is bundled"
    return $true
}

function Write-BuildInfo {
    <#
    .SYNOPSIS
        Writes build.ini (GPU edition and runtime fingerprint) next to the bundle's exe.
    .DESCRIPTION
        Run after ccgen_shell.dll is copied in, since the DLL is part of the runtime. The in-app
        updater reads build.ini to pick its edition's files and, when the runtime matches, the
        small patch installer. See scripts\runtime_id.py.
    #>
    param(
        [Parameter(Mandatory)] [string]$BundleDir,
        [Parameter(Mandatory)] [ValidateSet("cuda", "xpu", "legacy", "cpu")] [string]$Gpu,
        [string]$ExeName = "CC-Gen-Ultimate.exe"
    )
    python "$PSScriptRoot\runtime_id.py" $BundleDir --edition $Gpu --exe $ExeName
    if ($LASTEXITCODE -ne 0) { throw "runtime_id.py failed (exit $LASTEXITCODE)" }
}

function New-OfflineReadme {
    <#
    .SYNOPSIS
        Renders README.md and the docs pages it links to as build\docs\*.html, the offline
        documentation the installers ship.
    .DESCRIPTION
        scripts\make_readme_html.py embeds the pages' images and the app's theme colours, so the
        pages work offline. It fails on a missing image or a link to a heading or file that isn't there.
    #>
    Write-Host "   Rendering : build\docs\*.html" -ForegroundColor DarkGray
    python (Join-Path $PSScriptRoot "make_readme_html.py") `
        --repo-url "https://github.com/ShahFaisalGfG/CC-Gen-Ultimate" | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "make_readme_html.py failed (exit $LASTEXITCODE)" }
}

function Invoke-InstallerBuild {
    <#
    .SYNOPSIS
        Compiles an installer script and returns its files: the exe, then any -N.bin parts in order.
    .DESCRIPTION
        An installer that would pass $ReleaseFileLimit is compiled with Inno Setup's disk spanning
        (SplitInstaller), which leaves a small exe and data parts under the limit; the parts must sit
        next to the exe when it runs. The size of the bundle tells which way to compile, and an
        installer that came out over the limit all the same is compiled again in parts. The app
        metadata comes from pyproject.toml. The offline readme (New-OfflineReadme) is rendered first.
    #>
    param(
        [Parameter(Mandatory)] [string]$Iscc,
        [Parameter(Mandatory)] [string]$IssFile,
        [Parameter(Mandatory)] [psobject]$Meta,
        [string]$Suffix = "",
        [string]$OutputDir = "build\installer",
        [string]$Compression = "lzma2/ultra64"
    )
    $OutputDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDir)
    $defines = @(
        "/DMyAppName=$($Meta.AppName)",
        "/DMyAppVersion=$($Meta.Version)",
        "/DMyAppPublisher=$($Meta.Publisher)",
        "/DMyAppURL=$($Meta.Url)",
        "/DMyGpuSuffix=$Suffix",
        "/DMyCompression=$Compression",
        "/O$OutputDir"
    )
    $script = [IO.Path]::GetFileNameWithoutExtension($IssFile) -replace '^ccgenultimate_', ''
    $base = Join-Path $OutputDir "$($Meta.AppName)_$($Meta.Version)${Suffix}_$script"
    Get-ChildItem "$base-*.bin" -ErrorAction SilentlyContinue | Remove-Item -Force
    New-OfflineReadme
    $bundle = (Get-ChildItem "dist\$($Meta.AppName)" -Recurse -File | Measure-Object Length -Sum).Sum
    $inParts = $script -ne "patch_installer" -and $bundle * $CompressedShare -ge $ReleaseFileLimit
    do {
        Write-Host "   Compiling : $IssFile$(if ($inParts) { ' (in parts)' })" -ForegroundColor DarkGray
        $split = @(if ($inParts) { "/DSplitInstaller=1" })
        & $Iscc @defines @split $IssFile | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed for '$IssFile' (exit $LASTEXITCODE)" }
        $again = -not $inParts -and (Get-Item "$base.exe").Length -ge $ReleaseFileLimit
        if ($again) {
            Write-Host "   Over the release file limit; compiling again in parts" -ForegroundColor DarkGray
            $inParts = $true
        }
    } while ($again)
    $parts = Get-ChildItem "$base-*.bin" -ErrorAction SilentlyContinue |
        Sort-Object { [int]($_.BaseName -replace '^.*-(\d+)$', '$1') } | ForEach-Object { $_.FullName }
    return @((Resolve-Path "$base.exe").Path) + @($parts)
}

function Split-ReleaseFile {
    <#
    .SYNOPSIS
        Splits a file at or above $ReleaseFileLimit into <name>.001, .002, ... and returns the files.
    .DESCRIPTION
        A .7z split this way is a multi-volume archive: 7-Zip opens <name>.7z.001 with the rest
        beside it. A smaller file is returned as it is.
    #>
    param([Parameter(Mandatory)] [string]$Path)
    $file = Get-Item $Path
    if ($file.Length -lt $ReleaseFileLimit) { return @($file.FullName) }
    $volumes = @()
    $buffer = New-Object byte[] (16MB)
    $source = [IO.File]::OpenRead($file.FullName)
    try {
        $index = 0
        while ($source.Position -lt $source.Length) {
            $index++
            $volume = "{0}.{1:D3}" -f $file.FullName, $index
            $target = [IO.File]::Create($volume)
            try {
                $written = 0L
                while ($written -lt $ReleaseFileLimit) {
                    $read = $source.Read($buffer, 0, [math]::Min($buffer.Length, $ReleaseFileLimit - $written))
                    if ($read -le 0) { break }
                    $target.Write($buffer, 0, $read)
                    $written += $read
                }
            } finally {
                $target.Dispose()
            }
            $volumes += $volume
        }
    } finally {
        $source.Dispose()
    }
    Remove-Item $file.FullName -Force
    return $volumes
}

function Test-Bundle {
    <#
    .SYNOPSIS
        Runs a built exe with --self-test, prints its report, and returns $true when every check passed.
    .DESCRIPTION
        The exe is a --windowed build with no console, so the report is read from a file. A build
        that hangs (for example on a startup error dialog) is stopped after $SelfTestTimeoutSec.
    #>
    param([Parameter(Mandatory)] [string]$ExePath)

    $report = Join-Path ([IO.Path]::GetTempPath()) "ccgen_self_test_$PID.txt"
    Remove-Item $report -Force -ErrorAction SilentlyContinue
    $proc = Start-Process -FilePath $ExePath -ArgumentList "--self-test", "`"$report`"" -PassThru
    $null = $proc.Handle  # cache the handle so ExitCode is available after WaitForExit
    if (-not $proc.WaitForExit($SelfTestTimeoutSec * 1000)) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        Write-Host "   Self-test did not finish within $SelfTestTimeoutSec s" -ForegroundColor Red
        return $false
    }
    if (Test-Path $report) {
        Get-Content $report | ForEach-Object { Write-Host "   $_" }
        Remove-Item $report -Force
    } else {
        Write-Host "   The self-test wrote no report (exit $($proc.ExitCode))" -ForegroundColor Red
    }
    return $proc.ExitCode -eq 0
}
