# Xperia 1 VII • pdx256 recovery

**23 December 2026: [stage 1](bringup/stage1/).** A TeamWin and an OrangeFox image, built from the stock 14.1 trees with one tool, start from `recovery_b` on the test phone. TeamWin's fastboot mode, ZIP install, sideload and Format Data were used for a clean LineageOS install. No decryption, battery level or slot switching yet. Experimental images of both are on the [Releases page](https://github.com/TacitusVox/pdx256-twrp/releases). The text below is the earlier R5.35 record.

**R5.35 is an experimental TeamWin port for one XQ-FS72 on Sony 71.1.A.2.265.** The R5.34 menu test passed on the handset. R5.35 ran its signed RAM test on the phone and displayed `PDX535 PASS`. There is no release for general phone installation.

[Newer TeamWin and OrangeFox source, tests and results](bringup/) · [LineageOS bring-up](https://github.com/TacitusVox/pdx256-lineage/tree/main/bringup)

The R5.40 OrangeFox RAM test passed too. R5.71 addressed a busy super partition in the dedicated installer. Normal LineageOS startup on B still loops. The older instructions below refer to R5.35.

[Technical findings](FINDINGS.md) · [Operator guide](pdx256-r535-steps.pdf)

## What is here

The public ZIP is an incremental Python kit. **Never flash the download.** The kit contains source code, integration checks and a small signed API 3 test package. It excludes phone backups, Sony firmware, private reports, signing secrets and previous experimental executables.

The new image uses the normal TeamWin startup, native partition manager, all 85 portrait page definitions and the upstream ZIP installer. Four graphics changes in minuitwrp retain the Xperia DRM/KMS output and CPU renderer. The RAM test package has no firmware payload. Its updater checks a marker inside the signed archive and reports through the status pipe. The installer and every other live menu action retain their own capabilities.

This is a development build with a test AVB signature. It has no automatic reboot. Startup can process pending commands, clear the bootloader message, change block read-only flags and mount volumes. Some actions and packages can erase data or modify firmware and slots. The regular ADB shell service is omitted from the recovery ramdisk. Sideload remains untested. There is no userdata or metadata mount entry. This build cannot establish decryption, backup, A/B update, OrangeFox or LineageOS install support.

## Public checks without a phone

From the directory holding the release ZIP, run

~~~bash
python3 -I pdx256-r535.zip public-test
python3 -I pdx256-r535.zip inspect-zip /path/to/package.zip
~~~

The inspector identifies package structure only. It cannot establish device compatibility, signature validity or safety.

To examine the graphics port, unpack the release in its own directory and use the exact matching TeamWin 14.1 sources. The script checks six source hashes and writes four changed source files to a new directory. It leaves the checkout intact.

~~~bash
python3 -m zipfile -e pdx256-r535.zip pdx256-r535-src
cd pdx256-r535-src
python3 -IB export_kms535.py /path/to/bootable/recovery ../pdx256-kms
~~~

The matching upstream code is on the [TeamWin Android 14.1 branch](https://github.com/TeamWin/android_bootable_recovery/tree/android-14.1). Branch tips can differ from the revisions this kit expects. See the per-file hashes in kms528.py and full533.py. The optional host signature and sanitizer checks are documented in zip535/README.md. Existing zip533 fixtures support verifier regression checks. They are not the R5.35 phone test.

## Original development handset only

The following commands depend on the prior XQ-FS72 project. They require the matching R5.34 return ZIP, reports and local bindings, the original R5.1f recovery build, full TeamWin tree, Sony backups, and the already verified .265 A configuration. Other users should stay with the public checks. No option accepts a replacement image or ignores the predecessor checks.

The launcher checks the previous ZIP fingerprint and combines the two versions locally. It stores an independent private rescue copy under ~/xperia-265/pdx256-r535-return. Keep that folder, the original backups and the earlier project directories. Do not post them.

1. Read all three pages of the guide. Keep current off-device backups and another way to sign in. Use a charged phone and steady PC power. Avoid updates or slot changes.
2. Build under the regular Arch account. The verified R5.33 full link needs only assembly, with 2 GiB free. A fresh full link needs 18 GiB and must exactly match the inspected pair.

~~~bash
python3 -I "$HOME/Downloads/pdx256-r535.zip" build --jobs 4
~~~

3. Wait for READY. Confirm R5.34 showed UI PASS and DONE. Eject the microSD safely and leave it out when testing recovery. Unlock Sony Android on USB and run

~~~bash
python3 -I "$HOME/Downloads/pdx256-r535.zip" run --with-root
~~~

4. The exact write confirmation is WRITE TWRP A. This replaces recovery A until restored or overwritten. Recovery B stays stock and remains untested. A failed write or boot can cost data or recovery access. Never interrupt a transfer. **Stay in Android until MONITOR READY before the second power-off.**
5. In TeamWin choose Keep Read Only if offered. Install only /sdcard/pdx535.zip with Zip signature verification enabled. This is the in-memory folder, even if storage says 0 MB. Check for the signature confirmation, PDX535 PASS and Successful. Use Reboot System when idle. Decline the app. Do not swipe for any other action. Return to the guide if a warning appears.
6. After Android returns, complete the PC prompts truthfully. Preserve the report. A successful session leaves TWRP installed on A. To check later on this same setup, use

~~~bash
python3 -I "$HOME/xperia-265/pdx256-r535-return/pdx256-r535.zip" verify --with-root
~~~

The rescue kit provides a separate restore for the unchanged handset in idle native fastboot. See page 3 before using it. It restores only Sony recovery A. It cannot recover user data. A firmware update or slot switch can change which recovery boots.

## Licensing

This is an independent project. File headers and the included notices identify the applicable licenses. See NOTICE.r535, COPYING, COPYING-GPL-3 and LICENSE-Apache-2.0.
