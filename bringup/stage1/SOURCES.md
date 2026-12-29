# Sources and licences

What the published images were built from, how that is known, and which licences hold.

## Build 2 of 28 December 2026

Each zip carries its own record: `SOURCES.txt` names every project with its address and revision, and `changes.patch` holds every
change to them and the folder of this phone. Both images were built in the trees described below, with
[recovery_stage1.py](recovery_stage1.py) as it is here. Only the part of it that writes such lists was changed after the build. So
`external/se_omapi` is missing in OrangeFox's list there too, see below.

## The images of 23 December 2026

| | TWRP | OrangeFox |
| --- | --- | --- |
| File | `recovery.img` in `pdx256-twrp-experimental-20261223.zip` | `recovery.img` in `pdx256-orangefox-experimental-20261223.zip` |
| SHA-256 | `68dd49e12b71a98014bc9b5523e838527ab0e8c112b1a3ad7e6713d31651cca6` | `14948e15ad0e6c628a58f09f211420332cb1f424ff3ba07258914d166f1c41c5` |
| Recovery sources | [TeamWin](https://github.com/TeamWin/android_bootable_recovery), `android-14.1`, `426b747737e7ce9e9e17da5b4d2ba883f296aec7` | [OrangeFox](https://gitlab.com/OrangeFox/bootable/Recovery), `fox_14.1`, `1b01fbcbfa26fcc74443cfa78cc7bfd8b8bfdb77` |
| Name inside the image | `3.7.1_14-0-426b7477-dirty` | `2026-12-11 (1b01fbcbf)` |
| Android underneath | `android-14.0.0_r67`, build `AP2A.240905.003` | the same |

"dirty" in the first name means that the sources had local changes. They are the ones in this folder.

## The record

Both trees were read with `recovery_stage1.py sources` on 28 December 2026, on the computer that built the images, before
anything in the trees was changed for the next build:

| | TWRP | OrangeFox |
| --- | --- | --- |
| Address and revision of every project | [658 projects](revisions/build1-twrp.sources.txt) | [661 projects](revisions/build1-orangefox.sources.txt) |
| Every change to them, and the folder of this phone | [patch](revisions/build1-twrp.changes.patch) | [patch](revisions/build1-orangefox.changes.patch) |

These are the trees that the images came from:

- The revisions of both recoveries are the ones that the images name.
- The five device files that go into an image as they are lie in both images, byte for byte.
- The board file does not have the line that the tool of the release tag adds (see below). So no later tool had been there.

The changes come from two places:

- **This project:** the device folder, the display files, `fastboot/device/variables.cpp` and everything in `bootable/recovery`. Three of
  the changes to TeamWin's sources are in [teamwin-local.patch](teamwin-local.patch), the others in the tool. The tool does not
  use `vendorsetup.sh` in the OrangeFox folder. Its nine settings stand in the board file as well.
- **OrangeFox's download script:** eight files in `build/make`, `system/core/fs_mgr/liblp` and `vendor/twrp` of the OrangeFox tree.
  They have, line by line, the patches of
  [its commit of 10 December 2026](https://gitlab.com/OrangeFox/sync/-/tree/d13bd8f021bb3c5223fc354e9e623dd01619f380/patches).

Two more things about OrangeFox:

- Its ready-made programs come from [vendor/recovery](https://gitlab.com/OrangeFox/vendor/recovery). 58 files of the image are the
  files of the recorded commit, `magiskboot` and `bash` among them. `Files/fox_vendor_prebuilts_repos.txt` there says where they
  come from.
- The script also downloads `external/se_omapi`. It is not in the list, because the tool did not look for such folders yet.
  Nothing in the image comes from it: OrangeFox builds it in only with `TW_INCLUDE_OMAPI`, which is not set here.

To get a project as it was, take its line from the list:

```bash
git init recovery && cd recovery
git fetch --depth 1 https://github.com/TeamWin/android_bootable_recovery 426b747737e7ce9e9e17da5b4d2ba883f296aec7
git checkout FETCH_HEAD
```

The patch goes on with `git apply` in the top folder of a tree. [README.md](README.md) has the whole way to an image.

## Difference between the images and the tool

The images are a little older than the tool in the release tag
[Recoveries_1.0](https://github.com/TacitusVox/pdx256-twrp/tree/Recoveries_1.0). What the tool of that tag writes into the
trees differs from what the images were built from in this:

- The board file has one more line, `TW_NO_BATT_PERCENT := true`. It hides the battery level. The published OrangeFox still shows
  -1 %.
- For OrangeFox the tool also writes a file with settings for the packaging script. The image was built without it. As far as one
  can read in the script, that changes where it puts its own copies, not what is in the image.

Changes to the tool after that tag are not in the images of 23 December 2026.

An image that you build is not identical to a published one, byte for byte. The time of the build is in it.

## Nothing from Sony's firmware

The build takes no file from the firmware. To make sure, all 2711 different files in the two images were compared on
25 December 2026 with the 10019 files in a public dump of Sony's firmware 71.1.A.2.169 for this model, and with the 4060 files in
`vendor`, `odm`, `vendor_dlkm` and `system_dlkm` of this project's LineageOS package, which come from firmware 71.1.A.2.265. None
is the same.

## Licences

The texts are in the root of this repository: [GPL 2](../../COPYING-GPL-2), [GPL 3](../../COPYING-GPL-3),
[Apache 2.0](../../LICENSE-Apache-2.0).

**In this repository** everything is under **Apache 2.0**, the pages too, except:

| Files | Licence |
| --- | --- |
| [init.recovery.qcom.rc](device/sony/pdx256/init/init.recovery.qcom.rc) | BSD 3-clause, from a file of The Linux Foundation. The text is in it. The images were built before it was added |
| The text in [recovery_stage1.py](recovery_stage1.py) that goes into sources of TeamWin and OrangeFox | that of the changed files: mostly GPL 3 or later, but Apache 2.0 for `variables.cpp`, `graphics_drm.cpp` and `minuitwrp/resources.cpp`, and public domain for `rand.c` and `rand.h` |
| [teamwin-local.patch](teamwin-local.patch) | that of the changed files |
| The two patches in [revisions](revisions/) | that of the changed files. Their copy of `init.recovery.qcom.rc` is the old one, which names a wrong licence: the first line of this table holds |
| [../../src/kms528.py](../../src/kms528.py), [../../src/export_kms535.py](../../src/export_kms535.py) | GPL 3 or later |

**In the images.** The recovery itself is under GPL 3 or later. These programs in the images are under the GPL too, some under
version 2, some under version 3. Their source is the folder in the tree at the revision above:

| Programs | Folder in the tree |
| --- | --- |
| `recovery`, `twrp` | `bootable/recovery` |
| `exfat-fuse`, `mkexfatfs`, `fsck.exfat` | `bootable/recovery/exfat` |
| `mkfs.fat`, `fsck.fat`, `fatlabel` | `bootable/recovery/dosfstools` |
| `bash`, `nano` | `external/bash`, `external/nano` |
| `sgdisk` | `external/gptfdisk` |
| `mke2fs`, `e2fsck`, `resize2fs`, `tune2fs` | `external/e2fsprogs` |
| `make_f2fs`, `fsck.f2fs`, `sload_f2fs` | `external/f2fs-tools` |
| `resetprop` and its library | `external/magisk-prebuilt` |
| OrangeFox only: `magiskboot` and `bash` in `sbin` | ready-made, from `vendor/recovery` |

Most other programs come from Android and are under Apache 2.0. OrangeFox's `zip` in `sbin` is ready-made from `vendor/recovery`
too, and under the Info-ZIP licence. Fonts have licences of their own. The tool puts the free Inter Display in the place of
OrangeFox's Google Sans, Euclid Flex and Chococooky, whose licence texts do not allow passing them on. The image of 23 December
2026 was built before that.
