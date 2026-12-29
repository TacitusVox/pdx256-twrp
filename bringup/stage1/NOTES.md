# Technical notes

What was found out about the Xperia 1 VII (XQ-FS72, pdx256) on the way to the images of 23 and 28 December 2026, and why each
change is there. Results are from one phone with firmware 71.1.A.2.265, on slot b with this project's LineageOS and its kernel 6.6.127,
unless a line says otherwise. "Read" means read in the sources or in an image and not tried on the phone.

## The recovery partition

- Each slot has a recovery partition of 104857600 bytes. The image in it has header version 4, **no kernel** and an LZ4 ramdisk.
- The kernel, its modules and the first init come from `boot`, `vendor_boot` and `init_boot` of the same slot. If one of them
  is broken, the recovery does not start either.
- On the slot of these tests only the kernel in `boot` was this project's. `vendor_boot` was Sony's, and `init_boot` was Sony's,
  for most of the time with Magisk's changes.
- Sony's recovery holds no kernel modules, so it depends on the slot in the same way.
- The image is signed with Android's public test key. The unlocked bootloader starts it. Without any signature footer Android
  would not start any more, because `vbmeta` names the recovery partition (seen in an emulator).
- The bootloader's fastboot mode writes `recovery_a` and `recovery_b`. It refuses `init_boot`. The fastboot mode of a recovery
  writes that too.
- A `vbmeta` whose flags switch verification off is refused at the start: "Your device is corrupt", the phone switches itself off
  and the slot is marked unbootable. The old `vbmeta` and then `fastboot set_active` with the same slot bring it back.

## The stored request

`fastboot reboot recovery` and Android's `reboot recovery` write the word `boot-recovery` to the partition `misc`. Only a recovery
that runs clears it. The first image of this kind hung at the logo, and after a forced restart the phone returned to the same
hang. Writing the old recovery back in the bootloader's fastboot mode ended it. A start with the keys writes nothing to `misc`.

A forced restart with the keys also clears the kernel's log memory, so a hang leaves no trace. `recovery_stage1.py apply --diag`
and then `build` make a variant for that case. It writes a report to the kernel log and to the SD card, 20 and 60 seconds after
the start.

## Display and touch

- The panel hangs on `/dev/dri/card0`. There is no `/dev/fb0`. The picture and the touch panel both have 1080 by 2340 points.
- With TeamWin's own way to the display only the firmware's logo was seen. A first version that kept TeamWin's drawing library
  (pixelflinger, which makes machine code while it draws) ended itself at the start. Nobody found the exact cause of either.
  [The display files](../../src/) work: the processor draws into memory with ordinary code, and two KMS buffers show the
  result. TeamWin's pages, fonts and pictures stay.
- SELinux keeps the recovery away from `card0`, because the policy built here has no label for it. The logo stays then. A label
  `graphics_device` for the node in `vendor_file_contexts` is one way out, the one below is the other.
- The first version of the display files ignored "screen off". The power key locked the touch panel and left the picture on.
  Now the driver shows one black frame and holds back all others until the screen is switched on. On this OLED panel black
  points are dark. The display route itself stays on, because nobody has tried whether it comes back.
  `display_blank_harness.cpp` runs the driver against a stand-in for the kernel.
- `TW_NO_SCREEN_TIMEOUT` has to stay unset. With it TeamWin leaves out the code that switches the screen off.
- The brightness goes up to 4095. The recovery sets 200, as Sony's does.

## SELinux

The policy of the phone's vendor is not in the image. Without it init may not write the USB controller's `mode` file or the
backlight, and the recovery may not open the display. The log of a session with everything allowed holds 226 different
combinations that a policy would have to cover.

So `pdx256-start.rc` switches enforcement off as its first action. That works because the build is a `userdebug` build. A
command line option is no way here, since the image has none of its own.

## ADB and USB

`init.recovery.qcom.rc` does what Sony's recovery does: configfs, `peripheral` into the controller's `mode` file, a wait for the
controller. ADB starts by itself, as root and without asking on the screen.

## Fastboot mode of the recovery

Four faults had to go before it could be used:

1. **No device on the computer.** The service manager in the image names its loader as `/system/bin/bootstrap/linker64`, a
   path of a running Android. The start-up script makes that link. (OrangeFox makes it itself.)
2. **No slot.** Without a slot service `fastbootd` takes copy 0 of the partition table, whichever slot runs. `slots/` is a
   small service for the interface `boot@1.0` that answers the running slot from `ro.boot.slot_suffix`. It refuses every
   change. `slot_service_harness.cpp` tests it with stand-ins.
3. **`getvar all` hung, and every command after it.** Two readers of battery data in `fastboot/device/variables.cpp` answer the
   computer themselves when they fail, and the list goes on sending to nobody. They now hand the message back like all others.
4. **Logical partitions were busy.** TeamWin maps the logical partitions of both slots while it reads its table. It releases
   them for the fastboot mode only in builds that load kernel modules, and only those of the running slot. The tool releases
   all of them.

After that `partition-size:super` answers `0x480000000`, and writing worked: first `recovery_b` and `odm_b` with their own
content, which read back the same, later all images of a LineageOS installation.

`fastboot set_active` fails there. In the bootloader's fastboot mode it works. Never use it to go to the other slot:
[that slot can be empty or old, and then the phone may not start at all](https://github.com/TacitusVox/pdx256-lineage#never-do-this).

## Slots and A/B packages

A service that switches slots has to write the marks in this phone's partition table. Nobody has worked that out, so the
service here only reads.

Read: the recovery starts Android's update engine for every zip with a `payload.bin` and does not ask first whether slots can be
switched. The engine writes the other slot and may give up the partitions of the running one for room. The switch at the end is
refused. After a refused switch in the Reboot menu the recovery goes on with the other slot as if it were the running one. The
tool now changes both: such a package is refused before anything is written, and after a refused switch the recovery stays with
the running slot. The second was seen on the phone with build 2 on 28 December 2026. The first was not tried there yet.

## Data

- `/data` has hardware-wrapped keys (`wrappedkey_v0`) and metadata encryption. The key lies on `/metadata`. Decryption needs the
  phone's key service, and nothing of it starts in these recoveries.
- **Format Data** runs `make_f2fs -g android -O project_quota,extra_attr -O casefold -C utf8` and formats `/metadata` too. The
  result has the same features as a file system made by Android on this phone: `casefold`, `encryption`, `extra_attr`,
  `project_quota`, `quota_ino`, `verity`. Android encrypts it at the first start.
- Case folding is only switched on if the property `external_storage.casefold.enabled` is 1. The recovery takes it from the vendor
  partition with the library `libresetprop`. The library only comes into the image together with the program `resetprop`.
- **For makers of zips: do not change `external_storage.casefold.enabled` or `external_storage.sdcardfs.enabled` with `setprop`
  in the recoveries of 23 December 2026.** The phone restarts. The library writes them past init, into one of init's two tables.
  When init then has to change one, it does not find it in the other table (`/dev/__properties__/appcompat_override`) and crashes. This
  happened on the phone with a LineageOS zip on 28 December 2026, and in a virtual phone with the files of both recoveries.
  `resetprop -n NAME VALUE` is safe. The tool now lets init make these settings. In both recoveries of build 2 the command
  `setprop external_storage.casefold.enabled 1` did no harm on the phone.
- Read: "Erase all data" in Android sends `--wipe_data`. TeamWin then tries to delete files, cannot open `/data` and starts
  Android again. Android 16 has deleted its keys before that. The tool now turns the request into a format. Not tried on the
  phone yet.

## Start: the race for the storage

Init starts the recovery as soon as the first storage node exists. The recovery reads its partition table once. If the node of
`super` is not there yet, `system`, `vendor` and the other logical partitions are missing for the whole session, and Format
Data finds no vendor setting. In the one recorded start of OrangeFox this happened. TWRP was lucky so far: it waited a second
for another node. A restart of the recovery gives it another chance. The start-up script now waits for the nodes of `super` and
`userdata` before the recovery starts. In the starts with build 2 on 28 December 2026 all partitions were there.

## Heat, battery, clock

- Without a limit every core runs at its highest frequency although nothing is to do. Cores reached 93 °C. `pdx256-cpu.sh` limits
  them to 1.5 GHz from the first second, and they stay at about 46 °C.
- Four sensors on the board read 20 to 32 °C more in the recovery than in Android right after it. The reason is open. In °C:

  | Sensor | Recovery | Android, right after |
  | --- | --- | --- |
  | `xo_therm` | 66.5 | 42.9 |
  | `sys_therm1` | 64.8 | 41.2 |
  | `pa_therm2` | 63.0 | 42.8 |
  | `DISP_THERM` | 63.3 | 31.8 |

- `/sys/class/power_supply` is empty. The battery data comes from the charger part of the audio processor (ADSP, channel
  `PMIC_RTR_ADSP_APPS`, domain `msm/adsp/charger_pd`). The recovery does not start that processor.
- Nothing sets the clock chip. On this phone it started at 1 January 1970 about a year ago. The correction that Android keeps for
  it is not used here. So TWRP shows a date in 1971, and OrangeFox the date of its build.
- The log service ends itself without `task_profiles.json`, so the build copies that file into the recovery.

## OrangeFox

The device files are the same. These things differ from TeamWin's tree:

- The board file gets a few more settings. With them OrangeFox takes the phone for a virtual A/B device with a recovery
  partition and leaves out what it does to boot images after a ROM.
- `gui/resources.cpp` calls `res_get_pixel_format()`, which the display files do not have. The tool adds it.
- Three places in the theme code store a wrong version number in the pictures they make. The display files do not draw such a
  picture. The tool corrects the number.
- `isaac()` and `randinit()` in the bundled encryption library get prototypes. The compiler refuses them otherwise.
- Read: the Install Image page has an entry "Install Recovery Ramdisk" and a button "Install Ramdisk", because `magiskboot` is in
  the image and `OF_AB_DEVICE_WITH_RECOVERY_PARTITION` is set. Both write the recovery of both slots. The tool now takes both
  away. TWRP shows neither, since `magiskboot` is not in its image.
- The packaging script reads its settings from `/tmp/pdx256/fox_env.sh`, which `lunch` would write. The tool starts the build
  without `lunch` and writes the file itself.

## Two traps of the build

- The build needs `ALLOW_MISSING_DEPENDENCIES=true`, `OUT`, `ANDROID_PRODUCT_OUT` and `TOP`. The tool sets them.
- TeamWin copies libraries into the recovery only while a marker file is missing. After a second build the image had the old
  display library. The tool removes the markers first.

## Open, in the order of use

1. Starting with Sony's own kernel. Nobody has tried it.
2. Decryption.
3. A slot service that writes, and with it A/B packages.
4. Battery data and charging in the recovery.
5. A written SELinux policy in place of the switch.
6. The board sensors and the clock.
