# Stage 1: TeamWin and OrangeFox that start from `recovery_b`

One tool, [recovery_stage1.py](recovery_stage1.py), turns a stock TeamWin 14.1 or OrangeFox `fox_14.1` tree with this project's device folder into a recovery image that starts on the XQ-FS72 from its dedicated recovery partition. It finds out by itself which of the two trees it is in. **Experimental: one phone, one firmware, no decryption of the internal storage.**

The image has no kernel. It runs on the boot images of its slot, and was only run on a slot that holds this project's LineageOS build (kernel 6.6.127). It was not run on Sony's boot images.

## Results on the handset, 23 December 2026

| | TeamWin 3.7.1 | OrangeFox R12.0 |
| --- | --- | --- |
| Starts, screen, touch | yes | yes |
| Screen off and on | yes | not tested |
| ADB | yes | yes |
| SD card (exFAT) | yes | yes |
| Fastboot mode: reads, writes, logical partitions | yes | reads and writes |
| Install a zip from the menu, ADB sideload | yes | not tested |
| Format Data, and Android starts on the result | yes | not tested |
| Decryption of `/data` | no | no |
| Battery level, clock | no | no |
| Slot switching, A/B ROM zips from recovery | no | no |
| MTP, USB storage | no | no |

The board sensors read 20–30 °C higher in recovery than in Android, so the build limits the processor to 1.5 GHz. The cause is open.

## What the tool changes

Every change is in the tool as text, with the SHA-256 of the file it expects before and after. `apply` refuses a tree it does not recognise and `undo` puts the saved files back byte for byte.

- Device files: board file, `device.mk`, the two `init.recovery.*.rc`, a start-up script that limits the processor, and the storage settings of the vendor partition through `libresetprop`.
- Display: the KMS port of [the earlier work](../../src/kms526.py), plus a black frame when the screen is switched off.
- Start-up: SELinux enforcement off at `early-init` (the vendor's policy is not in the image), the bootstrap linker path, `task_profiles.json` for the log service.
- Fastboot mode: logical partitions of both slots are released on entry so that `super` can be read and resized; the slot service is read-only; battery variables answer with a plain text instead of hanging.
- OrangeFox only: its nine build settings, a pixel-format function its pinned display code lacks, three `sizeof` corrections in the theme code, prototypes for two functions of the bundled AES library, and a settings file for its packaging script.

## Build

Linux, the synced tree (`~/xperia-265/twrp-14.1` or an OrangeFox tree named with `--tree`), about 20 GiB free.

~~~bash
python3 -I recovery_stage1.py facts      # reads only: what the tree holds
python3 -I recovery_stage1.py apply
python3 -I recovery_stage1.py build      # ends with 25 checks of the image
python3 -I recovery_stage1.py undo       # the tree as it was
~~~

Write the image with `fastboot flash recovery_b <image>` from the bootloader's fastboot mode. [release_pkg.py](release_pkg.py) packs an image with flash scripts and a README that lists what was tested:

~~~bash
python3 -I release_pkg.py recovery <image> --name twrp
~~~

## Tests

~~~bash
python3 -I test_recovery_stage1.py
python3 -I test_release_pkg.py
~~~

55 and 7 tests on stand-in trees and files. No phone and no Android tree is needed. Two tests compile the small C++ files beside them and are skipped without a compiler. Four tests of the packing tool need a file of the LineageOS repository and are skipped here.

[NOTES.md](NOTES.md) is the engineering record of every run on the phone, in order, including what failed.

Device files are Apache-2.0. The changes to TeamWin and OrangeFox sources are GPL-3.0, as in the parent folder.
