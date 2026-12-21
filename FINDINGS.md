# Xperia 1 VII recovery port

**Hardware results through R5.34. R5.35 has passed static checks on the host and awaits a phone test.**

This experimental port targets the Sony Xperia 1 VII XQ-FS72 on firmware 71.1.A.2.265, slot A. The recovery sources come from TeamWin’s Android 14.1 branch. The hardware results cover one handset using the project’s R2 kernel. Other firmware, kernels, device variants and slot B remain untested.

The strongest result so far is a working TeamWin portrait menu on the built-in display. A separate, restricted trial also ran two signed update packages from removable storage and verified the resulting files after returning to Android. R5.35 brings the upstream startup sequence and general ZIP installer together for the first time on this port.

## From a recovery image to a visible frame

**R5.1 through R5.7** established the build and return procedure. The R5.1f donor is a 100 MiB Android boot image with a version 4 header, no embedded kernel and a legacy LZ4 ramdisk. Its default init script is `/system/etc/init/hw/init.rc`. Following its imports resolves both the Qualcomm setup and the recovery service. Looking only for `/init.rc` produced a false alarm. The lab viewer was built separately while the original Sony recovery, native fastboot entry and Android return were checked.

**R5.8 through R5.15** produced repeated attempts in which the firmware logo stayed visible. Android returned, and the stock recovery restoration path worked in testing. Elapsed time and USB disconnects alone could not establish which recovery code ran. A retained kernel log matched an earlier modem incident byte for byte. It could not explain a later recovery stall.

**R5.16 isolated a display labeling problem.** Sony Android exposed a connected DSI panel through `/dev/dri/card0` and no legacy framebuffer node. The recovery ramdisk lacked the specific `graphics_device` label for that DRM node. Adding the label in `vendor_file_contexts` while keeping the viewer executable and compiled policy unchanged produced the first recognizable test frame. R5.17 then passed three touch targets using the built-in I²C digitizer. The input probe identifies the device by capabilities and checks the 1080 by 2340 coordinate range.

Source pointers include `display516.py`, `native/graphics.cpp` and `native/touch.cpp`.

## Rendering and partition access

R5.18 showed only the firmware logo with the original TeamWin display path. R5.19 reached its own startup display and reported a loader error. R5.20 brought up restricted navigation with a static renderer. These outcomes separate the ability to scan out a frame from the ability to start the complete application.

| Release | Hardware observation | Scope |
| --- | --- | --- |
| R5.21 | Six logical partition metadata copies agreed. Fourteen samples matched. | Selected blocks from seven slot A logical partitions |
| R5.22 | Seven roots and one subdirectory per root were readable. | Filesystem inspection without mounting |
| R5.23 | Five mounts completed. Reading the root of `system_dlkm` failed with a permission error. | The seventh partition had yet to run |
| R5.24 and R5.25 | All seven mount and release checks completed. | Private device mappings and read-only ext4 mounts with journal replay disabled |
| R5.26 through R5.28 | The first linked preview aborted. The revised preview showed both selected controls. | TeamWin widgets with a CPU renderer and Xperia KMS output |
| R5.29 | All seven partitions were released and a cached subfolder was visible. | Adapted TeamWin partition manager and a restricted mount backend |

The R5.24 policy change granted the recovery domain directory read, search, open and attribute access for `system_dlkm_file`. The seven partitions were `system`, `system_ext`, `product`, `vendor`, `vendor_dlkm`, `system_dlkm` and `odm`. Comparing sampled blocks across boots can detect some changes. It cannot certify the contents of entire partitions.

The graphics port keeps the TeamWin surface and widget interfaces. It rasterizes into a CPU canvas and presents frames through DRM/KMS. The R5.27 abort produced no saved stack trace establishing its exact cause.

See `native/lp.cpp`, `native/mount523.cpp`, `policy524.py`, `kms528.py`, `pm529.py` and `backend529.py`.

## Installer and menu evidence

- **R5.30** ran an API 3 test updater in temporary memory. The operator saw result 7300 for verification and cleanup.
- **R5.31 and R5.32** combined the removable storage tests. Result 7400 and the Android readback confirmed the expected files on a spare exFAT card. The compression preference was off, so the combined report left the overall pass flag false. The storage result stands on its own.
- **R5.33a** used a restricted TeamWin installer to verify and run two signed packages staged from the card. The operator reported 7500. Sony Android subsequently verified the expected files on the card. Only that specific package pair was accepted.
- **R5.34** used TeamWin’s native GUI with an adapted portrait theme. It exposed all eight home sections and 24 navigation destinations. The operator confirmed the main menu, visits to Settings and Advanced, a return Home after each and an explicit restart. Android returned normally and the sampled partition hashes matched. Package installation was disabled during this navigation trial.

See `install530.py`, `sd531.py`, `install533.py`, `tw533.py`, `theme534.py` and `port534.py`. The tests distinguish operator observations from subsequent file and partition readbacks.

## What changes in R5.35

The full link preserves upstream `main`, startup argument processing, partition manager, GUI actions and `TWinstall_zip`. The four source overlays are confined to TeamWin’s graphics library. Host inspection found all 62 required libraries in the donor and resolved 5,504 strong imports. The original portrait XML declares 85 pages. Neither figure establishes runtime coverage.

The planned test selects `/sdcard/pdx535.zip` from the recovery ramdisk with ZIP signature verification enabled. The path belongs to the memory image for this test. The updater reads a marker from its own archive and writes its result to the installer status pipe. The three separate observations are a successful signature check, the message `PDX535 PASS` and TeamWin’s final success screen. No persistent installer receipt is expected.

**Normal TeamWin startup can change device state before the first tap.** Its partition setup requests removal of block read-only flags. Startup also attempts to clear the bootloader message and can process pending recovery commands. Missing entries in the seven-row recovery fstab do not guarantee isolation. The regular installer has live write paths, including an A/B update path targeting the inactive slot. The trial has no automatic restart timer that could interrupt an install.

The PC tool replaces `recovery_a` until explicitly restored. Booting Sony Android leaves that change in place. Recovery B matched Sony at the last check. Booting slot B, decrypting user data, restoring backups, flashing a LineageOS package and installing arbitrary third-party packages all remain unverified.

Review `full533.py`, `reference534.py`, `abi528.py`, `session535.py` and `zip535/update535.cpp`. The release guide covers the attended trial and return procedure.

## Separate finding on modem crashes

The Qualcomm modem subsystem reported QPORT failures on both the LineageOS guest and Sony Android. In one guest incident the remote processor driver reported recovery disabled and the kernel panicked after the modem crash. In a separate Sony incident recovery was enabled, the modem failed to start before timeout and the kernel panicked during recovery. The watchdog restart followed the panic.

These records show two different restart paths after modem faults. The cause of the original radio failure remains open. No recovery UI test establishes modem stability or demonstrates that delaying a radio power transition prevents the fault.

## R5.35 integration details

The assembled recovery keeps the seven logical partitions and adds an optional exFAT entry for the first partition of the external card. The parser test produced a read-only mount with nodev, nosuid, noexec and noatime. The entry is excluded from storage settings, backup and wipe lists. It can still be probed automatically during startup or after an install. The recovery policy grants exFAT directory listing and file reads including memory mapping. The FUSE helper is omitted so this path uses the kernel driver. These checks describe one managed mount path. A running updater can access raw devices independently. Use no card for the first test.

The full application and Xperia graphics library came from the same private link. The result uses 666 ramdisk entries, the specific card0 label and a separate recovery-specific policy. Automatic ADB shell startup is absent. The RAM exercise uses a dedicated public test certificate, so third-party and LineageOS signatures are outside its trust set. The original ZIP installer remains intact. It can execute code and write partitions. No automatic reboot is scheduled.

The public package contains the R5.35 changes and selected reference sources. Some historical source pointers refer to earlier kits. The private build and phone workflow require prior files and evidence on the originating PC. For a port to another device, reproduce the display, touch, storage, return and signing checks independently.
