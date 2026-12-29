# Stage 1: building TWRP and OrangeFox for the Xperia 1 VII

This folder turns an ordinary TeamWin tree (`android-14.1`) or an ordinary OrangeFox tree (`fox_14.1`) into a recovery image
for the Sony Xperia 1 VII XQ-FS72 (pdx256). The images on the [Releases page](https://github.com/TacitusVox/pdx256-twrp/releases)
were made this way. If you only want to use one, read [the front page](../../README.md) instead.

"Stage 1" means: the recovery starts, draws, writes and formats. It does not decrypt the internal storage and does not switch
slots.

| File | What it is for |
| --- | --- |
| [device/sony/pdx256](device/sony/pdx256/) | The three device files that have to be in the tree. The tool writes the others. |
| [teamwin-local.patch](teamwin-local.patch) | Three small changes to TeamWin's sources that the tool does not make |
| [local_manifests/guava.xml](local_manifests/guava.xml) | One project that TeamWin's manifest leaves out |
| [recovery_stage1.py](recovery_stage1.py) | The tool: puts in the device files and the source changes, builds, checks, takes back |
| [../../src](../../src/) | Makes the four display files from TeamWin's sources |
| [SOURCES.md](SOURCES.md), [revisions](revisions/) | What the published images were built from, and the licences |
| [NOTES.md](NOTES.md) | What was found out about this phone and why each change is there |
| [release_pkg.py](release_pkg.py) | Packs an image into a zip with flash scripts, sums and a README |

## What you need

- Linux on x86-64 and an ordinary user. The tool does not build as root.
- [What an Android build needs](https://source.android.com/docs/setup/start/requirements), and `git`, `patch`, Python 3.11 or
  later and Google's [repo](https://gerrit.googlesource.com/git-repo) tool.
- Disk space. The scripts used here asked for 85 GiB before the download of a tree and 20 GiB before a build. That was a safe
  margin, not a measured need.
- **No file of Sony's firmware.** The image takes nothing from it. The kernel and its modules come from the boot images of the
  slot it is started from. What you need from your own phone is a copy of its present recovery, as the way back. The
  [front page](../../README.md#save-the-present-recovery) says how to get it. If you like, the tool can also read that image and
  list how Sony's recovery starts USB and the display (`facts --stock FILE`).

The steps below follow what was done on one computer in December 2026. The TWRP steps were tried again on a stand-in tree, without
the download and without compiling. The OrangeFox steps were only read again. Nobody has yet gone through either of them from an
empty folder to a finished image. If you do, please report where they stop.

## 1. This repository and the display files

Everything goes into one folder, here `~/pdx256`.

```bash
mkdir -p ~/pdx256 && cd ~/pdx256
git clone https://github.com/TacitusVox/pdx256-twrp
git clone https://github.com/TeamWin/android_bootable_recovery teamwin-recovery
git -C teamwin-recovery checkout 426b747737e7ce9e9e17da5b4d2ba883f296aec7
python3 -I pdx256-twrp/src/export_kms535.py teamwin-recovery display
```

The last command prints four SHA-256 sums and `Wrote 4 files`. Both recoveries use these files, OrangeFox too.

The next steps use two small helpers. Enter them once in every new terminal:

```bash
s1() { python3 -I ~/pdx256/pdx256-twrp/bringup/stage1/recovery_stage1.py "$@"; }

revisions() {   # go to the commits of a list, in the tree of the present folder
  local folder url commit rest
  while read -r folder url commit rest; do
    case $folder in ''|'#'*) continue ;; esac
    [ "$(git -C "$folder" rev-parse HEAD)" = "$commit" ] && continue
    echo "$folder goes to $commit"
    git -C "$folder" cat-file -e "$commit^{commit}" 2>/dev/null ||
      git -C "$folder" fetch --depth 1 "$url" "$commit" || continue
    git -C "$folder" checkout --detach "$commit"
  done < "$1"
}
```

## 2a. TWRP

Download the tree:

```bash
mkdir -p ~/pdx256/twrp-14.1 && cd ~/pdx256/twrp-14.1
repo init --depth=1 -u https://github.com/minimal-manifest-twrp/platform_manifest_twrp_aosp.git -b twrp-14.1
repo sync -c -j4
mkdir -p .repo/local_manifests
cp ~/pdx256/pdx256-twrp/bringup/stage1/local_manifests/guava.xml .repo/local_manifests/
repo sync -c -j1 platform/external/guava
```

Thirty of its projects follow a branch and may have moved on. This goes to the commits that the published image was built from, and
prints nothing if all of them are there already:

```bash
revisions ~/pdx256/pdx256-twrp/bringup/stage1/revisions/build1-twrp.sources.txt
```

Bring in the device files and the patch, then let the tool do the rest:

```bash
mkdir -p device/sony
cp -r ~/pdx256/pdx256-twrp/bringup/stage1/device/sony/pdx256 device/sony/
git -C bootable/recovery apply ~/pdx256/pdx256-twrp/bringup/stage1/teamwin-local.patch
s1 apply --tree ~/pdx256/twrp-14.1 --display ~/pdx256/display/minuitwrp
s1 build --tree ~/pdx256/twrp-14.1
```

The result is `~/pdx256/pdx256-recovery-s1/twrp-s1-recovery.img`. Two files beside it have the same name with `.sources.txt` and
`.changes.patch` at the end. They hold the revision of every project and every change to them. Whoever gets the image from you
has to get these two as well.

## 2b. OrangeFox

OrangeFox has a script of its own that downloads the tree and changes parts of it. The version used here:

```bash
cd ~/pdx256
git clone https://gitlab.com/OrangeFox/sync.git orangefox-sync
cd orangefox-sync
git checkout d13bd8f021bb3c5223fc354e9e623dd01619f380
bash orangefox_sync.sh --branch 14.1 --ssh 0 --path ~/pdx256/orangefox-14.1
```

Go to the commits of the list. The script has changed files in `build/make`, `system/core` and `vendor/twrp`. If git refuses to
leave a commit there, put the changes aside with `git stash`, run `revisions` again and take them back with `git stash pop`.

```bash
cd ~/pdx256/orangefox-14.1
revisions ~/pdx256/pdx256-twrp/bringup/stage1/revisions/build1-orangefox.sources.txt
```

Then the device files and the tool. `teamwin-local.patch` is not for this tree.

```bash
mkdir -p device/sony
cp -r ~/pdx256/pdx256-twrp/bringup/stage1/device/sony/pdx256 device/sony/
s1 apply --tree ~/pdx256/orangefox-14.1 --display ~/pdx256/display/minuitwrp
s1 build --tree ~/pdx256/orangefox-14.1
```

The result is `~/pdx256/pdx256-fox-s1/fox-s1-recovery.img`, with the same two files beside it.

OrangeFox's sources bring fonts with licences of their own (`bootable/recovery/gui/theme/common/fonts`). The tool puts the free
Inter Display in the place of the five that may not be passed on. Look at the others before you publish an image.

## The tool

It finds out by itself which of the two trees it is in.

| Command | What it does |
| --- | --- |
| `facts` | Reads only. Writes a report about the tree. |
| `apply` | Saves every file it replaces, then puts in the new ones. It stops before the first change if it does not know the tree. |
| `build` | Builds the image and checks what is inside. It ends with `BUILD PASSED` or names what is wrong. An image that was there before stays, with `earlier-` before its name. |
| `check IMAGE` | Checks an image again. The images of 23 December 2026 fail the checks that were added since. |
| `sources` | Writes down the revision of every project in the tree and every change to it, without a build. |
| `state` | Shows for every file whether the original or the new one is in the tree. |
| `undo` | Puts the saved files back. |
| `testzip` | Writes a small zip that changes nothing, for a first try of Install and ADB sideload. |

Give `--tree FOLDER` with every command, as in the steps above. Without it the tool looks in `~/xperia-265/twrp-14.1`.
`python3 -I recovery_stage1.py --help` lists the options. Every change that the tool makes stands in it as text, with a comment
that gives the reason. In short:

- **Device files:** the board file, the partition tables, start-up scripts, a slot service that only reads.
- **Display:** the drawing goes through DRM/KMS on `/dev/dri/card0`, and the screen turns black when it is switched off.
- **Start-up:** SELinux enforcement is off, the processor is limited to 1.5 GHz, the log service gets the file it needs.
- **Fastboot mode:** the logical partitions of both slots are released when it starts, and missing battery data no longer stops
  `getvar all`.
- **Format Data** switches case folding on, as the phone's vendor partition asks.
- **OrangeFox:** its build settings, and a few corrections that its theme code and a library need for this display port and this
  compiler.

New in build 2 of 28 December 2026. The front page says [what of it was tried on the phone](../../README.md#new-in-build-2):

- The recovery waits for the storage before it starts. Without that, System and Vendor could be missing.
- Packages with a `payload.bin` are refused before anything is written.
- After a refused change of the slot the recovery stays with the running one.
- Super is no target for images any more, and Metadata cannot be ticked for wiping.
- "Erase all data" in Android leads to a format of the data.
- Format Data switches case folding on even if the vendor partition could not be read.
- The settings that the recovery takes from vendor are made by init, so that a zip may change them.
- The screen stays on while something is being installed.
- TWRP does not offer its app any more.
- OrangeFox does not offer "Flash current OrangeFox", "Install Recovery Ramdisk" and "Install Ramdisk" any more. Its Magisk page
  says that it is disabled.
- Five of OrangeFox's fonts are replaced with the free Inter Display.
- The version in the picture ends with the number of the build, `pdx256-2` in TWRP.

[NOTES.md](NOTES.md) has the reasons.

## Before you write your image to a phone

Read [the front page](../../README.md), above all "Never do these". Make the first start with the keys, and have the old recovery
ready on the computer. An image from another tree or another day is a new image: what was tried with the published ones says
little about it.

`release_pkg.py recovery IMAGE --out FOLDER` packs an image for other people, together with its sources and the licence texts.
It asks what was tried with this image on a phone and writes that into the README.txt of the zip. What is known from earlier builds
stands under `RECOVERIES` in it.

## Tests

```bash
python3 -I test_recovery_stage1.py
python3 -I test_release_pkg.py
```

Both end with `OK`. They work on stand-in trees and files and need neither a phone nor an Android tree. Some are skipped without a
C++ compiler or Python's `lz4` module, and two are always skipped here because they need a tool that this repository does not have.
