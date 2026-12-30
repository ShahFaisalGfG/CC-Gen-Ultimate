# CC-Gen-Ultimate on Linux

What is different on Linux: which package to take, what runs on the processor, and where the files are. Everything else in the [README](../readme.md) applies as written.

[Back to the README](../readme.md)

## Install

The app needs a 64-bit Intel or AMD PC with a distribution from 2022 or later (glibc 2.35), such as Ubuntu 22.04, Debian 12, or Fedora 36. It uses the system's video library `libva`, which desktops come with; the `.deb` installs it when it is missing.

| Package | Best for |
|---|---|
| `ccgen_<version>_cpu_amd64.deb` | Ubuntu, Debian, Linux Mint, and others that use `apt`. Adds the app to the menu and the `ccgen` command |
| `CC-Gen-Ultimate_<version>_cpu_x86_64.AppImage` | Every other distribution, or trying the app without installing it |

```bash
sudo apt install ./ccgen_<version>_cpu_amd64.deb
```

```bash
chmod +x CC-Gen-Ultimate_<version>_cpu_x86_64.AppImage
./CC-Gen-Ultimate_<version>_cpu_x86_64.AppImage
```

Both check once a day for a new version. The AppImage downloads it, checks its signature, and replaces itself when you close the app. The `.deb` shows a link to it, and you install it as you did the first one.

## What runs where

These packages do everything on the processor, with every model and voice of the Windows app. The performance profile chooses models that fit it.

ZONOS3-Mini speaks through a program of llama.cpp that is downloaded with its model.

## The command line

The `.deb` adds the `ccgen` command. With the AppImage, put `cli` first:

```bash
./CC-Gen-Ultimate_<version>_cpu_x86_64.AppImage cli generate talk.mp4
```

A link to the AppImage that is named `ccgen` works as the command too:

```bash
ln -s ~/Apps/CC-Gen-Ultimate_<version>_cpu_x86_64.AppImage ~/.local/bin/ccgen
```

## Where things are

| Folder | What is in it |
|---|---|
| `~/.config/CC-Gen-Ultimate` | Settings, saved workflows, and logs |
| `~/.local/share/CC-Gen-Ultimate` | Projects, the voices you saved, stock voices, translation models, and update downloads |
| `~/.cache/huggingface` and `~/.local/share/argos-translate` | Every other model, in the caches other programs can share |

`XDG_CONFIG_HOME` and `XDG_DATA_HOME` move the first two. Removing the package leaves these folders.
