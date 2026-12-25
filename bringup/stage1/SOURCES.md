# Sources and licences

What the two published images were built from, how that is known, and what is still missing.

## The images of 23 December 2026

| | TWRP | OrangeFox |
| --- | --- | --- |
| File | `recovery.img` in `pdx256-twrp-experimental-20261223.zip` | `recovery.img` in `pdx256-orangefox-experimental-20261223.zip` |
| SHA-256 | `68dd49e12b71a98014bc9b5523e838527ab0e8c112b1a3ad7e6713d31651cca6` | `14948e15ad0e6c628a58f09f211420332cb1f424ff3ba07258914d166f1c41c5` |
| Recovery sources | [TeamWin](https://github.com/TeamWin/android_bootable_recovery), `android-14.1`, `426b747737e7ce9e9e17da5b4d2ba883f296aec7` | [OrangeFox](https://gitlab.com/OrangeFox/bootable/Recovery), `fox_14.1`, `1b01fbcbfa26fcc74443cfa78cc7bfd8b8bfdb77` |
| Name inside the image | `3.7.1_14-0-426b7477-dirty` | `2026-12-11 (1b01fbcbf)` |
| Android underneath | `android-14.0.0_r67`, build `AP2A.240905.003` | the same |

"dirty" in the first name means that the sources had local changes. They are the ones in this folder.

## Known

- **Both recovery revisions.** The images name them, and they were read in the trees as well.
- **OrangeFox's packaging,** [vendor/recovery](https://gitlab.com/OrangeFox/vendor/recovery), branch `main`, commit
  `1998cfcaca9bb247ea20d587e565676faa281de9`. It was recorded on the computer that built the image, and 58 files of the image are
  the files of this commit, `magiskboot` and `bash` among them. Its file `Files/fox_vendor_prebuilts_repos.txt` says where its
  ready-made programs come from.
- **The projects at a fixed tag.** 627 of the 657 projects of the TeamWin tree and 626 of the 656 projects of OrangeFox's
  manifest are fixed at `android-14.0.0_r67` by the manifests themselves:
  [twrp-14.1](https://github.com/minimal-manifest-twrp/platform_manifest_twrp_aosp/tree/twrp-14.1) (commit
  `cb31ddec08f495d3f70631b22140642d0045ba0d`) and [twrp-14](https://github.com/nebrassy/platform_manifest_twrp_aosp/tree/twrp-14)
  (commit `49f2d6950edd2dc87c213636a8a680ca5c97e52c`). For TeamWin, `external/guava` was
  [added](local_manifests/guava.xml) at the same tag.
- **What this project changed.** The device files, [teamwin-local.patch](teamwin-local.patch), the display files and everything in
  [recovery_stage1.py](recovery_stage1.py).

## Concluded, not recorded

The other projects follow a branch. Their commits are in [revisions/teamwin.txt](revisions/teamwin.txt) and
[revisions/orangefox.txt](revisions/orangefox.txt). They were read from the public servers on 25 December 2026. The trees were
downloaded around 20 December 2026, and every commit in the lists is older than that. So the download should have brought exactly
these. Nobody has compared the lists with the trees yet.

## Not known here

- The lists that `repo manifest -r` writes from the two trees themselves. Only they can confirm the conclusion above.
- Whether a project other than `bootable/recovery` has local changes in one of the trees.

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

**In this repository**

| Files | Licence |
| --- | --- |
| [device/](device/) without the start file below, [recovery_stage1.py](recovery_stage1.py), its test, the two `*_harness.cpp` files | Apache 2.0 |
| [init.recovery.qcom.rc](device/sony/pdx256/init/init.recovery.qcom.rc) | BSD 3-clause, from a file of The Linux Foundation. The text is in it. The images were built before it was added |
| The text in [recovery_stage1.py](recovery_stage1.py) that goes into sources of TeamWin and OrangeFox | GPL 3 or later, like those sources |
| [teamwin-local.patch](teamwin-local.patch) | that of the changed files |
| [../../src/kms526.py](../../src/kms526.py), [../../src/native/graphics.cpp](../../src/native/graphics.cpp) | Apache 2.0 |
| [../../src/kms528.py](../../src/kms528.py), [../../src/export_kms535.py](../../src/export_kms535.py) | GPL 3 or later |
| [release_pkg.py](release_pkg.py) and its test | not named yet |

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
too, and under the Info-ZIP licence. Fonts have licences of their own.
