# TWRP and OrangeFox for the Xperia 1 VII (pdx256)

Experimental recovery images for the Sony Xperia 1 VII, model **XQ-FS72**: TeamWin 3.7.1 (TWRP) and OrangeFox R12.0.
They are the work of one person and were tried on one phone.

- **Images:** [Releases page](https://github.com/TacitusVox/pdx256-twrp/releases)
- **Build steps, sources, technical notes:** [bringup/stage1](bringup/stage1/)
- **LineageOS for this phone:** [pdx256-lineage](https://github.com/TacitusVox/pdx256-lineage)

This page describes the two images of **23 December 2026**. It is newer than the README.txt inside their zips. Where the
two differ, follow this page.

## Is this for you?

**Not yet, if Sony's Android is on your phone.** The images have no kernel of their own. They start with the one of the slot
they are written to. Up to 25 December 2026 they were only started on a slot that holds this project's LineageOS with its own
kernel (6.6.127), never with Sony's kernel. Nobody knows whether they come up there. So LineageOS goes on first, from a PC.
Whether its zip is out yet stands on [the page of pdx256-lineage](https://github.com/TacitusVox/pdx256-lineage). Never take
the package of 23 December 2026 for this.
[It can leave the phone unable to start.](https://github.com/TacitusVox/pdx256-lineage#what-is-wrong-with-the-package-of-23-december-2026)

**Not, if you want to read or back up the data on your phone.** The internal storage is encrypted, and neither recovery can
open it.

**Not, if you have another model of the Xperia 1 VII.** Nobody has tried one, and nothing here checks the model for you.

What TWRP is good for today: Format Data, saving and writing partitions, a fastboot mode that writes a LineageOS image set,
and full access through ADB. OrangeFox was tried much less. The LineageOS zip of this project is made for both. The page of
pdx256-lineage says whether it is out yet, and which of the two has installed it on a phone.

A wrong step can cost all data on the phone or leave it without a working Android. You need

- a phone with an unlocked bootloader and this project's LineageOS on it,
- a computer with `adb` and `fastboot`, and a USB cable,
- a copy of the recovery that is on the phone now, or Sony's complete firmware. It is your way back:
  [Save the present recovery](#save-the-present-recovery).

## Two terms

**Slot.** The phone has two sets of system partitions, slot a and slot b. Each slot has a recovery of its own, and the phone
starts the recovery of the slot it runs from. The data partition is there once, for both slots.

**Fastboot mode.** There are two of them. On this page

- **blue light** is the fastboot mode of the bootloader. Phone off, cable out. Hold volume up and plug in the cable until the
  light turns blue. This works even if neither Android nor the recovery starts.
- **fastboot mode of the recovery** is Reboot > Fastboot in its menu.

## What was tried on the phone

All of it on 23 December 2026, on one XQ-FS72, on slot b with this project's LineageOS. Some of it was tried with a build a few
hours older than the published image.

| | TWRP | OrangeFox |
| --- | --- | --- |
| Starts, picture, touch | works | works |
| Screen off and on with the power key | works | not tried |
| ADB | works | works |
| SD card (exFAT) | works | works |
| Fastboot mode of the recovery | reads; wrote single partitions and a whole LineageOS | reads; wrote one recovery image |
| ADB sideload | works. On 28 December 2026 it installed this project's LineageOS zip and MindTheGapps | not tried |
| Installing a zip from the menu | works with a test zip that writes nothing. No ROM yet | not tried |
| Writing an image from the menu (Install Image) | not tried | not tried |
| Format Data | works, done twice. LineageOS started afterwards | not tried |
| Backup and restore | not tried | not tried |

More was tried in TWRP. Take it if you have no reason for the other.

## What does not work, and what to know

- **Internal storage.** It stays encrypted. The recovery shows 0 MB and reports `Failed to mount '/data'`. Files come from an
  SD card or through ADB. OrangeFox says "not encrypted". That is wrong.
- **"Swipe to Factory Reset"** needs readable data, so it cannot work. Only Format Data does.
- **Changing the slot, and packages for A/B updates.** See the next section.
- **Battery level and clock.** OrangeFox shows -1 %. Nobody has checked whether the phone charges while a recovery runs.
  Charge it before.
- **USB storage and MTP.**
- **Settings.** Both recoveries forget them at every restart, because they belong on the encrypted storage.
- **OrangeFox's Magisk page.** Its two entries end with "File doesn't exist".
- **The recovery needs the boot images of its slot** (`boot`, `vendor_boot`, `init_boot`). If one of them is broken, the
  recovery does not start either. The blue light still works, but it refuses to write `init_boot`.
- **ADB is open.** Whoever holds the phone can start the recovery and has full access through USB, without a question on the
  screen. The data stays encrypted, but the system can be changed.

## Never do these

1. **Never install a package for A/B updates.** It has a file `payload.bin` inside, as many ROMs have. These recoveries do not
   refuse it. They write it over the other slot, may delete the system of the running slot to make room, and then fail.
2. **Never tick Metadata:** in TWRP under Wipe > Advanced Wipe, in OrangeFox on the Wipe page itself. It holds the only key of
   your data. Without it the data is lost, and Android does not start until you do Format Data.
3. **Never write both slots.** Write only the slot the phone runs from. The script in the zip also takes the word `both`, and
   Install Image has a tick box "Flash to both slots". Use neither: the other slot may hold the last good recovery you have.
4. **Never use `fastboot reboot recovery` or `adb reboot recovery` for the first start.** The phone remembers such a request
   until a recovery has run. If the image does not come up, the phone goes back to it at every start.
5. **OrangeFox: never use Menu > Flash current OrangeFox,** and on the Install Image page never "Install Recovery Ramdisk"
   and never the button "Install Ramdisk". The first overwrites the recovery of the other slot, the other two the recoveries of
   both.
6. **TWRP: never use Advanced > Install TWRP App,** and decline the app when the recovery offers it. After Format Data it keeps
   Android from starting.
7. **Never choose Super under Install Image.** It holds the systems of both slots.
8. **Never switch to the other slot.** It can be empty or old, and then the phone may not start at all,
   [not even into the blue light](https://github.com/TacitusVox/pdx256-lineage#never-do-this). `fastboot set_active` with the
   other letter does switch. Reboot > Slot A or Slot B in the recovery is refused, but the recovery then shows the other slot and
   writes images there. If you tapped it, switch the phone off and start the recovery again.
9. **Do not use "Erase all data" in Android's settings** while one of these recoveries is installed, and do not count on erasing
   the phone from afar. Android deletes its keys and leaves the rest to the recovery, which cannot do it. The data can be lost
   and Android may not start. Use Wipe > Format Data in the recovery instead. It is also the way out if you tried it already.
10. **Never flash `vbmeta` with `--disable-verity` or `--disable-verification`,** whatever guides for other phones say. This
    phone then shows "Your device is corrupt", switches itself off and marks the slot as unbootable. Way back: blue light,
    flash the unchanged `vbmeta` of the installed system to the same slot, then `fastboot set_active` with the letter of that
    slot. It needs both, in this order.
11. **Never lock the bootloader** with one of these recoveries or with LineageOS on the phone. A locked phone starts only what
    Sony has signed.

Points 4 and 10 happened on the test phone. The others come from reading the sources and from caution. Nobody tried them out,
and you should not either.

## Save the present recovery

Do this before you write anything. First find the slot: blue light, then `fastboot getvar current-slot`. The examples are for
slot b. Use your letter in every command.

**With root in Android,** for example with Magisk:

```
adb shell "su -c 'dd if=/dev/block/by-name/recovery_b of=/sdcard/Download/recovery_b.img'"
adb pull /sdcard/Download/recovery_b.img
```

**Without root** Android does not let you read this partition. A recovery image of the installed firmware that you already have
does as well. If you have none, get Sony's complete firmware before you begin. It holds the recovery as a `.sin` file. Do not
write that file with fastboot: fastboot would write it as it is, and that is not a recovery. Newflasher can write it, alone in
a folder, as the README.txt of the LineageOS zip describes. Nobody has tried that on this phone.

The file has to be 104857600 bytes long. Sony's recovery of firmware 71.1.A.2.265 has the SHA-256 sum below. Another sum means
another firmware, or that the slot holds something else than Sony's recovery.

```
48154f2723239b86d7d403388f1c3852c55c0b6a43753aea5a6ff37f2215edb8
```

As soon as TWRP runs, save the recovery of the other slot too. For slot a:

```
adb pull /dev/block/bootdevice/by-name/recovery_a recovery_a.img
```

The commands in this section were not run on the phone in exactly this form. Check the size and the sum.

## Install

1. Charge the phone. Download one zip from the [Releases page](https://github.com/TacitusVox/pdx256-twrp/releases), unpack it on
   the computer and compare the SHA-256 sums:

   | File | SHA-256 |
   | --- | --- |
   | `pdx256-twrp-experimental-20261223.zip` | `d63f45a9eced9fabc312a3a93af4e27969a5780b397a63ffb535ad94f09d9c21` |
   | `recovery.img` in it | `68dd49e12b71a98014bc9b5523e838527ab0e8c112b1a3ad7e6713d31651cca6` |
   | `pdx256-orangefox-experimental-20261223.zip` | `6c63a2ed8828cf25ec34b81fa89af854caed5e6dbe956344e4d5e03550f402f1` |
   | `recovery.img` in it | `14948e15ad0e6c628a58f09f211420332cb1f424ff3ba07258914d166f1c41c5` |

2. Blue light: phone off, cable out, hold volume up and plug in the cable.
3. `fastboot getvar current-slot` names the slot the phone runs from.
4. Write the recovery of this slot. For slot b:

   ```
   fastboot flash recovery_b recovery.img
   ```

5. Make the first start with the keys. Cable out. If the phone is still on, hold power and volume up until it has vibrated
   three times: now it is off. Then hold volume down and press power. Let go when the logo appears, and wait.
6. Open Mount. If System and Vendor are not in the list, the recovery started before the storage was ready. Switch the phone
   off and start the recovery again before you do anything else.

`fastboot boot recovery.img` cannot start these images, because they have no kernel.

## If something goes wrong

**The logo stays, and you started with the keys.** Hold power and volume up until the phone has vibrated three times. It is off
now. Press power alone, and Android starts. Then [go back](#go-back).

**The logo stays at every start.** A command asked for the recovery, and the phone still remembers it. Force it off as above,
go to the blue light, write the recovery you saved and enter `fastboot reboot`. If a recovery menu appears, choose "Reboot
system now". That clears the request.

**The screen goes dark after a minute,** also while something is being installed. Press the power key once, briefly. Never hold
the keys down then: that switches the phone off in the middle of the work.

**The flash worked, but another recovery opens.** You wrote the slot the phone does not run from. If you do not have the
[recovery of the slot it does run from](#save-the-present-recovery) yet, save that first. Then write that slot. Do not switch the
slot instead.

**You want to report a fault.** Say which image, which slot and which Android it was. `adb pull /tmp/recovery.log` copies the log
while the recovery runs. Advanced > Copy Log in TWRP and Menu > Copy Log to SD in OrangeFox only help if you choose the SD card
as storage first. Before you post the log, delete the lines with `ro.serialno` and `ro.boot.serialno`. They hold the serial
number of your phone.

## Go back

Blue light, then write the recovery you saved into the same slot:

```
fastboot flash recovery_b recovery_b.img
fastboot reboot
```

This way back was used on the test phone more than once. The recovery has a partition of its own. Writing it changes neither
Android nor the data.

## Format Data and backups

**Format Data erases everything on the internal storage,** for the Android in both slots. LineageOS then starts like a new
phone. Use TWRP for it. In OrangeFox it was not tried, and if System and Vendor are missing under Mount, it leaves out a
feature of the storage that Android expects. If you want to do anything else in the recovery afterwards, choose
Reboot > Recovery first.

**Before you format, remove the Google account and the screen lock in Android's settings,** above all if you want to sell the
phone. Android's theft protection has a partition of its own, and Format Data does not reach it. The next set-up can then ask
for the old account, and a LineageOS without Google apps can refuse every PIN and every app. This comes from reading the
sources. Nobody tried it on this phone.

**Backups** were not tried. If you make one, choose the SD card as storage and untick Data and Super. Super holds the systems
of both slots. The other images are those of the running slot, and the backup does not say which one that was. Write the letter
into its name, and restore it only while the same slot runs.

## For builders

[bringup/stage1](bringup/stage1/) has the build steps for both recoveries, the
[sources and their revisions](bringup/stage1/SOURCES.md) and the [technical notes](bringup/stage1/NOTES.md). The images need no
file of Sony's firmware and contain none.

The test kits from before 23 December 2026 (R5.35 to R5.71) are no longer among the present files, because their instructions
do not hold any more. The history has them, for example
[the files as they were at the release](https://github.com/TacitusVox/pdx256-twrp/tree/e8e5bb48b59382a30a50f4cead39db58526b168a).

## Licences

TeamWin's recovery and OrangeFox are under the GNU General Public License, version 3 or later. The images also contain programs
under version 2 of it and under other free licences. The texts are here: [GPL 2](COPYING-GPL-2), [GPL 3](COPYING-GPL-3),
[Apache 2.0](LICENSE-Apache-2.0). [SOURCES.md](bringup/stage1/SOURCES.md#licences) says which licence the files of this
repository have.

This is a private project. It is not connected with Sony, TeamWin or OrangeFox and comes without any warranty.
