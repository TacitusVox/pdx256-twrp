# Recovery: from the test builds to an ordinary build

Status: stage 1 is written and tested on the PC side with stand-in inputs
only. It has not been built in the real tree and has not run on a phone.

## State of the phone when this started

- Slot B runs LineageOS with Google apps built into the images and a patched
  `init_boot_b`. Data was wiped with Sony's own recovery. The first start
  after the wipe ended in one restart announced on screen, the second start
  was normal. That is the usual format-then-restart of a first start.
- After the wipe a root request from the ADB shell was refused without a
  prompt. Adding the shell by hand in the root manager's list resolved it.
- `recovery_b` reads back as `48154f2723239b86d7d403388f1c3852c55c0b6a43753aea5a6ff37f2215edb8`,
  the same as the stock recovery copy kept on the PC. `recovery_a` still
  holds the installer build from R5.70/R5.71.

## What the earlier recovery work really produced

Read from `port/recovery/r535/FINDINGS.md`, `port/recovery/r550b/overlays550.py`
and the public bring-up notes:

- The device configuration in both recovery trees is a deliberately locked
  down test profile: seven read-only logical partitions and nothing else, no
  data, metadata or misc, no image targets, TeamWin's restricted mode on.
- The recovery that showed a working menu on the handset was not the output
  of that tree. TeamWin's program and its display library were linked on the
  PC and then placed into **Sony's own recovery ramdisk**, with Sony's init,
  Sony's libraries and a patched copy of Sony's policy. That is why every kit
  needed the one before it, and it is also why the result cannot be given to
  anyone else: it carries Sony's files.
- The display fix itself is small and separate: four source files in
  `bootable/recovery/minuitwrp` (a CPU renderer presented through DRM/KMS).
  The kit laid them over the tree for one build and removed them again.
- The tree does build a complete image the ordinary way. Whether such an
  image starts on the handset is not recorded anywhere.

## Stage 1

`tools/recovery_stage1.py` makes the tree produce an ordinary TeamWin image
with the display fix in place. It saves what it replaces and can undo it.

| Part | Before | Stage 1 |
| --- | --- | --- |
| Restricted mode (`TW_OEM_BUILD`) | on | off |
| Data, metadata | absent | listed with the firmware's own devices and options; format works, reading does not (no decryption yet) |
| misc | absent | listed, so reboot-to-recovery requests are read and cleared |
| Image targets | none | boot, init_boot, vendor_boot, dtbo, recovery, vbmeta, vbmeta_system of the running slot |
| SD card | absent | `/dev/block/mmcblk1p1`, as in Sony's recovery |
| f2fs tools | absent | built in (`TARGET_USERIMAGES_USE_F2FS`) |
| fastbootd | built but unreachable | reachable from the menu and from `fastboot reboot fastboot` |
| Log service | absent | logd and logcat |
| Display sources | upstream | the four KMS port files |
| Build user and host in the image | the PC's | `builder` / `pdx256` |

Deliberately not in stage 1:

- **Decryption.** Data uses hardware-wrapped keys with metadata encryption.
  Until that works the recovery can format data and cannot read it, so
  files come from the SD card or ADB sideload.
- **Slot switching.** No slot service implementation is added. The recovery
  follows the slot it was started from; switching stays with
  `fastboot set_active` in the bootloader. Nothing in this build writes slot
  flags.
- The super partition as an image target, MTP, APEX mounting and lptools.

What was checked against TeamWin's public android-14.1 source: the partition
table formats (`Process_Fstab_Line`, v2 rows with comma-separated flags, v1
rows in `twrp.flags` with semicolons), what the restricted mode removes, that
fastbootd is already part of a dynamic-partition build, that the f2fs tools
depend on `TARGET_USERIMAGES_USE_F2FS`, that the slot is taken from
`ro.boot.slot_suffix`, and that a data format also clears the key directory
named in the data row.

The tool's own check of a built image looks for: partition size, header
version 4 without a kernel, the two partition tables byte for byte, the
programs `recovery`, `adbd`, `fastbootd`, `make_f2fs`, `logcat` and `sh`, the
two marker strings of the KMS port inside `libminuitwrp.so`, configfs USB in
`init.recovery.qcom.rc`, and a debuggable build so that ADB starts by itself.

Tests: `python3 -I tools/test_recovery_stage1.py` (18 tests, stand-in tree and
images, the LZ4 reader compared with the real compressor where installed).

## Open before anything is written to the phone

1. Whether the bootloader accepts a write to `recovery_b`. To be learned by
   writing the identical stock image there. If it does, Sony's recovery can
   always be put back from the bootloader.
2. How Sony's recovery starts USB, loads modules and labels the display
   device. `recovery_stage1.py facts` collects this from the stock image and
   from the tree into one text file. Sony's files stay on the PC.
3. Whether an image with TeamWin's own init starts on this kernel at all.
   The first build is a test of exactly that. It starts ADB by itself so a
   dark screen can still be diagnosed.

## Order of work

1. Prove the way back (item 1).
2. `facts`, then `apply`, then `build` on the PC. Adjust the init script from
   the facts if needed.
3. Write the image to `recovery_b` from the bootloader, start it, test:
   screen, touch, ADB, SD card, fastbootd, reboot. No format in the first run.
4. Carry the same device files to the OrangeFox tree.
5. Decryption, slot service, install packages for other owners.

## The facts report from the real tree (23 December)

`facts` ran on the PC. What it settles:

| Question | Answer from the report |
| --- | --- |
| Are the device files the ones stage 1 expects to replace? | Yes: `BoardConfig.mk`, `device.mk` and `recovery.fstab` read as "before", `twrp.flags` is absent |
| Are the display sources at hand? | Yes, all four as pinned; the tree itself holds the upstream versions |
| Does Sony's recovery carry kernel modules? | No. Its ramdisk has none, so kernel and modules come from the slot's boot and vendor_boot images, whatever recovery is installed |
| How does Sony's recovery start USB? | configfs, then it writes `peripheral` to the controller's `mode` file and waits for the controller. Whether the tree's own script does the same is to be read from the built image before any write |
| Slot service in Sony's recovery | The AIDL `android.hardware.boot-service.qti.recovery`; the tree has the older HIDL sources. Still outside stage 1 |
| Partition table | Sony's rows for metadata, data, SD card and misc match what stage 1 lists |

Local changes in `bootable/recovery` besides the display files: `openaes`
and `prebuilt/Android.mk`. Left as they are.

Consequence of the third row for other owners: a recovery image runs on the
kernel of the slot it is started from, so it has to be tried on Sony's kernel
as well as on the open one.

## First build attempt: stopped while reading the build files

The first `build` on the PC ended before compiling anything, with two faults
of the tool's own environment. The tree was not at fault and stage 1 stays
applied.

| Message | Cause | Change |
| --- | --- | --- |
| `open /recovery/root/twres/splash.xml: no such file or directory` | TeamWin's build plugin (`gui/libguitwrp_defaults.go`) reads `OUT` from the environment, which `lunch` normally sets. The tool started the build driver directly and left it empty. | `OUT`, `ANDROID_PRODUCT_OUT` and `TOP` are set, as in the earlier kit's environment (`port/recovery/r550b/overlays550.py`) |
| `"netbpfload" depends on undefined module "bpf_defaults"` and five more of the kind | A recovery-only checkout lacks most of Android. The tool meant to copy the earlier build's setting but looked for `soong.variables`; this tree names it `soong.twrp_pdx256.variables`. | `ALLOW_MISSING_DEPENDENCIES=true` is always set |

The device files are unchanged, so nothing needs applying again.

## Second build attempt: passed

With the corrected environment the tree built all 5224 steps and the tool's
thirteen checks of the image passed (3563 files in the ramdisk, ramdisk
sha256 `83737359597cd1b32cc4623840c08269c8cb6cb5d277aed65460c5f1642377e5`).

The built `init.recovery.qcom.rc` was read back and does what Sony's does:
backlight to 200, configfs USB, `peripheral` written to the controller's
`mode` file, a wait for the controller, and the `bootdevice` link. The built
`init.recovery.usb.rc` is the empty placeholder, so TeamWin's legacy USB
actions are out and init's own configfs actions apply. Open item 2 is closed.

First run on the phone, in this order, with no format and no install:

1. From the bootloader, write the identical stock image to `recovery_b`
   (open item 1). Stop if it is refused.
2. Write the stage 1 image to `recovery_b` and start recovery.
3. Note screen, touch and whether `adb devices` shows `recovery`. Pull
   `/tmp/recovery.log` and the kernel log.
4. Restart into Android. Write the stock image back if anything was wrong.

## First run on the phone: stays on the maker's logo

| Step | Result |
| --- | --- |
| Stock image written to `recovery_b` from the bootloader | accepted (open item 1 closed: the way back works) |
| Stage 1 image written, `fastboot reboot recovery` | the logo stays, no restart, no ADB device |
| Forced restart | came back to the same hang instead of Android |
| Stock image written back from the bootloader, restart | Android again |
| `/sys/fs/pstore/console-ramoops-0` afterwards | absent |

Two things learned besides the hang itself:

- **A request to start recovery stands until a recovery clears it.** Both
  `fastboot reboot recovery` and Android's own `reboot recovery` leave the
  command word `boot-recovery` in misc. An image that never comes up never
  clears it, so every start returns to it. The way out is the stock image
  from the bootloader, whose menu clears the word on "Reboot system now".
- **The forced restart leaves no log.** The kernel's console memory survived
  the modem panics earlier, which were warm restarts, and did not survive the
  long key press.

So the hang cannot be read from outside. The tool has a self-reporting
variant for this (`apply --diag`, then `build`; result
`twrp-s1-diag-recovery.img`). It is stage 1 with one script in place of the
empty `init.recovery.usb.rc` and one shell script:

- markers in the kernel log at `early-init`, `init`, `fs` and `boot`;
- a reporter that clears a standing `boot-recovery` word, waits 45 s, writes
  into the kernel log: SELinux mode, service states, USB properties and
  controller, processes, display and input device nodes, the end of
  `/tmp/recovery.log` and of logcat, and the telling lines from the start of
  the kernel log; then stops the kernel through `/proc/sysrq-trigger`;
- an init action that stops the kernel whenever the reporter ends, also if
  it could not be started at all.

A stop of that kind is a warm restart, so the log should be readable from
Android afterwards. If the phone does not restart by itself within two
minutes, init never reached the script, which places the fault before the
second stage. The variant is checked as its own kind: the build fails if the
image and the tree disagree about which one it is, and its result has its own
file name. The reporter was run on the PC with stand-in commands under two
shells: it clears only the first 32 bytes of a stand-in misc.

## Second run: the diagnostic variant looped, and what both runs mean

The first diagnostic variant restarted the phone over and over and never
reached Android. The stock image from the bootloader ended it again. No log
survived, for the same reason as before.

The loop was the variant's own fault. It stopped the kernel whenever its
reporter ended, including when the reporter never started, and in that case
the standing `boot-recovery` word was still in misc. The kernel stop has been
removed altogether.

The two runs do settle one thing. Both images were signed the same way and
behaved differently, a quiet hang and a loop, and the only difference between
them is the reporter. So the phone loaded and ran both. The image's signature
is not what keeps the recovery from coming up.

What does was already in the earlier record and in the policy source, and
should have been read before the first write:

| Symptom | Cause | Source |
| --- | --- | --- |
| Logo stays, system alive | The policy built in this tree has no label for `/dev/dri/card0`, and the recovery domain may only open `graphics_device`. The earlier work met exactly this through eight attempts (R5.8–R5.15) and fixed it in R5.16 with a label in Sony's ramdisk. A clean build has neither Sony's ramdisk nor that label. | `port/recovery/r535/FINDINGS.md`; Android 14 `public/recovery.te` lines 95–96; no `/dev/dri` row in `private/file_contexts` (the facts report agrees) |
| No ADB | `neverallow init sysfs:file { open write }`: init may not write a sysfs file that has no specific label, and the labels come from the vendor's policy, which this image does not carry. So the write of `peripheral` to the USB controller's `mode` file fails, and so does the backlight. The earlier hybrid also never had ADB starting by itself. | Android 14 `public/init.te` line 688 |

Stage 1 therefore changes: its own start-up script (`init/pdx256-start.rc`,
installed as `init.recovery.usb.rc`) switches SELinux enforcement off as its
first action, `exec u:r:su:s0 root root -- /system/bin/setenforce 0`. That is
possible because the build is userdebug: `allow init su:process transition`
and `permissive su` are in that policy. With enforcement off, ADB should come
up and one session can list every rule a proper policy would need. Whether
to hand out a permissive recovery or one with its own rules is decided after
that.

The diagnostic variant now adds only a reporter in the su domain. It clears
a standing `boot-recovery` word, and after 20 s and 60 s writes its report to
the kernel log and, if a card is in the phone, to the card together with the
whole kernel log and `/tmp/recovery.log`. It never restarts the phone.

## Third run: the recovery starts

With enforcement switched off at the start, the diagnostic variant came up:
TeamWin 3.7.1 on screen, ADB as root, the card mounted, slot `_b`, all
partitions of the table found. This is an ordinary TeamWin build with none of
Sony's ramdisk in it. The reporter found `boot-recovery` in misc and cleared
it.

Read from the session:

| Point | Finding |
| --- | --- |
| `/data` | `Failed to mount '/data' (Invalid argument)`. Expected in stage 1: the data is encrypted and this stage does not decrypt. |
| Denials | The kernel log holds 37 denial lines and one `kauditd_printk_skb: 681 callbacks suppressed`. The list is therefore incomplete and cannot yet be turned into a policy. The diagnostic variant now writes `0` to `/proc/sys/kernel/printk_ratelimit`. |
| `logd` | Ends with signal 6 at every start and is restarted every 5 s. Cause not read yet. No logcat until then. |
| `servicemanager` | `cannot execv('/system/bin/servicemanager')`: not in the image. Restarted in a loop. Harmless so far. |

### Screen off did nothing but lock the input

Reported from the phone: the power key puts the lock page over the picture,
and the picture never goes away. Two causes, both in the sources:

1. `TW_NO_SCREEN_TIMEOUT := true` was in the stage 1 board file. With it,
   `blanktimer::blank()` and `resetTimerAndUnblank()` in TeamWin's
   `gui/blanktimer.cpp` are compiled empty. `toggleBlank()` then only calls
   `PageManager::ChangeOverlay("lock")`, and the state stays "on", so every
   press shows the lock page again. The flag is removed.
2. The display port's driver had `void bridgeBlank(minui_backend*, bool) {}`
   (`port/recovery/r535/kms526.py`). Nothing could take the picture off the
   panel, flag or no flag.

The tool now changes the driver when it copies it into the tree (`DRM_FIX` in
`tools/recovery_stage1.py`): screen off commits one black frame and holds
back further frames; screen on commits the current picture again. On this
OLED panel black pixels are unlit. The display route is deliberately not
switched off: that path has never run on this phone, and a panel that does
not come back would be worse than one that is powered and black. TeamWin
also writes brightness 0 at screen off and restores it afterwards.

`tools/display_blank_harness.cpp` runs the driver against a stand-in for the
kernel's display interface. The changed driver passes with two buffers and
with one, also under the address and undefined-behaviour checkers. The
unchanged driver fails the same run at "screen off shows black". Not yet
run on the phone.

### The first build with the fix packed the old library

The tool's check stopped the image: `FAIL display library is the KMS port`.
The tree held the changed driver and the build had compiled it. The copy in
`system/lib64` was new and had the marker text; the copy in
`recovery/root/system/lib64` was the one from the build before.

Cause: TeamWin copies libraries and programs into the recovery tree with a
post-install command on an empty marker (`relink_libraries` and its siblings
in `prebuilt/Android.mk`, phony packages, installed as
`recovery/root/relink_*-timestamp`). The command runs only while the marker
is missing. A library that is compiled again later is not copied again.
`build` now removes these markers first, so every build repeats the copy.

## Fourth run: screen off works, and the complete denial list

After the copy markers were removed the build passed, and on the phone the
power key now takes the picture away and brings it back. The recovery's log
has the sequence: `Setting brightness control to 0`, `PDX256 screen off`,
`PDX256 screen on`, `Setting brightness control to 200`.

With the kernel's rate limit off the log holds every denial: 700 lines, 226
distinct source/target/class combinations, none suppressed.

| Source | What | Reading |
| --- | --- | --- |
| recovery | `device:chr_file { open read write ioctl map getattr }` on `/dev/dri/card0` | The display node has no label in this policy. This is the logo that stayed. |
| init | `sysfs:file { open write }` on the backlight's `brightness` | Init may not write unlabelled sysfs files. Only the first such file is logged, so the USB controller's `mode` file is covered by the same line. This is the missing ADB. |
| recovery | `sysfs:file`, `dm_device:blk_file ioctl`, `block_device` links under `by-name`, `rootfs` files, dirs and fifos, `tmpfs:fifo_file`, `netlink_kobject_uevent_socket`, `capability { fsetid sys_rawio }`, `system_dlkm_file:dir`, `fuseblk:dir` | TeamWin's ordinary work: partition links, `/etc/fstab`, the script and ADB-backup pipes, the card. |
| recovery (as `vndservicemanager`) | `vndbinder_device`, `binder set_context_mgr`, `service_manager add`, `selinuxfs` | The service manager runs in the recovery's domain. |
| recovery | 197 property types, `{ getattr map open }` | TeamWin reads every property once for its log. |
| logd | `rootfs:file { entrypoint execute ... }` | The program has no label of its own in the ramdisk. |
| ueventd, vendor_init | one denial each, enforced | Before the switch. No visible effect. |

So both causes named after the second run are confirmed by the log, and the
rest is what any TeamWin build does. Device trees for TeamWin commonly run the
recovery permissive for this reason, usually through the kernel command
line (my understanding of common practice, not checked against a list of
trees here). That route is closed on this phone, because the recovery image
has no kernel and no command line of its own, so the switch at early-init
stays. A written policy would be a later refinement, not a condition for
handing the recovery out.

`logd` ends itself: `failed to set background scheduling policy: No such
file or directory`, right after `Failed to read task profiles from
/etc/task_profiles.json`. That file is not in the ramdisk. Open.

### Splash page

The maker's logo is drawn by the bootloader before the recovery runs and is
not something a recovery image can change. The picture with the port's name
from the earlier work was the first frame of that work's own test program
(`paintTacitusVox` in `port/recovery/r535/native/graphics.cpp`), which the
TeamWin build replaced. What can carry the name is TeamWin's own splash page,
shown while the recovery loads. `apply` now adds two text lines to
`gui/theme/portrait_hdpi/splash.xml` and leaves TeamWin's logo and line as
they are; `build` updates the copy in the build's recovery tree, which
TeamWin only refreshes when the build files are read again; `check` looks
for the new line in the image.

## Fifth run: the ordinary build, and a fastboot mode that does not answer

The ordinary image (no reporter) with the screen fix and the splash lines
starts. The splash page is on screen too briefly to read. No request to
start the recovery was standing afterwards: the command word in `misc` read
back empty.

TeamWin's Reboot, Fastboot leads to its fastboot page, and `fastboot` on the
PC finds no device there. ADB comes back with the page's button. What the
recovery reported from that page: `init.svc.fastbootd` stopped,
`init.svc.servicemanager` restarting. The kernel log has the order:

    init: starting service 'fastbootd'...
    ServiceManagerCppClient: Waited for servicemanager.ready for a second, waiting another...
    init: cannot execv('/system/bin/servicemanager'). ... No such file or directory

The second line repeats until the page is left. The third has been in every
log of every run. The program is in the image; what is missing is the loader
it names:

    [Requesting program interpreter: /system/bin/bootstrap/linker64]

TeamWin's `prebuilt/Android.mk` copies the system's `servicemanager`
(`$(TARGET_OUT_EXECUTABLES)/servicemanager`) into the recovery, and that
build of the program expects the loader path of a running Android. The
recovery has `/system/bin/linker64` only.

While a recovery in this state is on the slot, `adb reboot fastboot` and
`fastboot reboot fastboot` end on a page that does not answer. The
bootloader's own fastboot mode is not affected.

## Sixth run: the loader path made by hand

In the running recovery, over ADB, with nothing written to storage:

    mkdir -p /system/bin/bootstrap
    ln -s /system/bin/linker64 /system/bin/bootstrap/linker64

`init.svc.servicemanager` went to running within its restart period, and the
fastboot page answered:

    is-userspace: yes
    current-slot:

The empty slot is the second defect. From the log:

    fastbootd: AIDL IBootControl not available, falling back to HIDL.
    HidlServiceManagement: Trying to get transport of android.hardware.boot@1.0::IBootControl/default without hwservicemanager
    fastbootd: Error getting bootctrl v1.0 module.
    fastbootd: Unable to get AIDL health service, trying HIDL...
    fastbootd: No fastboot implementation is found.

There is no interface manifest in the recovery, so nothing counts as declared
and every lookup falls back to loading a library from `/system/lib64/hw`.
That folder holds one file, `android.hardware.health@2.0-impl-2.1.so`, which
is why the battery lookup succeeds and the slot lookup does not. The missing
fastboot extension is optional.

An empty slot is more than a cosmetic gap. In Android's `fastbootd`,
`FastbootDevice::GetCurrentSlot()` returns an empty string without a slot
service, and `GetSuperSlotSuffix()` then picks copy 0 of the logical
partition table whichever slot is running. On a phone running slot B the
right copy is 1. Partition names given without a suffix are not completed
either. So until the slot is known, this fastboot mode is not to be used on
logical partitions (system, vendor, product, odm and the rest of `super`).

### What the build does about both

- The start-up script makes the loader path at early-init, after the switch
  of enforcement: `mkdir /system/bin/bootstrap`, `symlink
  /system/bin/linker64 /system/bin/bootstrap/linker64`. The same two steps
  that worked by hand.
- A slot service that only reads: `device/sony/pdx256/slots`, built as
  `android.hardware.boot@1.0-impl-pdx256.so` into `/system/lib64/hw`, the
  name and place the lookup above searches. It answers the running slot from
  `ro.boot.slot_suffix` (present in the recovery: `_b` in the run-four log),
  the number of slots and their suffixes. Every request to switch, mark or
  disable a slot is refused with a reason and logged to the kernel log. It
  opens nothing but `/dev/kmsg`. If the bootloader named no slot it offers no
  service, which leaves the state of the sixth run.
- Two answers are fixed and not read from the phone: every slot is reported
  as bootable, and only the running slot as marked successful. Reading the
  real marks means reading the partition table of the boot device, which
  belongs with the writing service below.
- `check` reads the loader each program in the image names and fails the
  image when one of the programs the recovery starts cannot find its own;
  others are listed as notes. It also looks for the slot service.

Consequences that are intended: `fastboot set_active` in this fastboot mode
fails with `Unable to set slot`, and stays a job for the bootloader's
fastboot mode. An A/B update package installed through the recovery cannot
finish, because its last step is a slot switch. Installing a system that way
needs a slot service that writes, checked against this phone's boot device
layout before it is allowed near it. That is a later stage.

State of this change: the service was compiled and exercised here against
stand-ins for Android's interface headers (`tools/slot_service_harness.cpp`),
not against the real headers. Its first real compile is the next build in
the tree, and it has not run on the phone.

## Seventh run: the slot is known, and "getvar all" hangs the fastboot mode

The build with the loader path and the slot service compiled in the tree and
ran. Without any step by hand:

    pdx256 slot service: read only, running slot _b
    fastbootd: Using HIDL version 1.0 of IBootControl

    current-slot: b

`fastboot getvar all` then answered `FAILED (remote: 'Unable to query battery
data')` at once, and every command after it hung until the page was left.
The log of the phone has nothing from the fastboot program between the
request and the moment the USB function was taken down, 68 seconds later,
and then:

    fastbootd: Failed to write battery-part-status:: Cannot send after transport endpoint shutdown
    fastbootd: Failed to write cpu-abi:arm64-v8a: Cannot send after transport endpoint shutdown
    fastbootd: Failed to write super-partition-name:super: ...

The program keeps its variables in an unordered table. Built here with the
same C++ library, the table of Android 14's `fastboot/device/commands.cpp`
is walked in this order: `battery-part-status`, `cpu-abi`,
`snapshot-update-status`, `super-partition-name`, `battery-voltage`,
`off-mode-charge`, `is-force-debuggable`, `treble-enabled`, `is-userspace`,
`max-fetch-size`, `partition-size`, ... That is the order of the failed
writes above, less the two variables that have nothing to report here. So
the write that waited for 68 seconds was that of the first variable.

Why, in `fastboot/device/variables.cpp`: `GetBatteryPartStatus` and
`GetBatterySerialNumber` end with `return device->WriteFail("Unable to query
battery data")` when the battery data cannot be read. That sends an answer
to the host and returns true when the sending worked. `GetAllVars` takes the
true as "there is a value" and sends the line `battery-part-status:` next.
The host has taken the first answer as the end of its request and is not
listening, so that line is never fetched; the program waits in the write and
reads no further command. The data cannot be read here because the only
battery library in the image is the older interface behind a translation
layer whose `getBatteryHealthData` answers "not supported". The slot service
has no part in this: before it, nobody had asked for the whole list.

`apply` now changes those four returns to hand the message back
(`*message = ...; return false;`), which is what every other reader in the
file does. A single `getvar battery-part-status` then fails with that
message, and `getvar all` leaves the two variables out. The original file is
kept for `undo`. `check` looks for the new message in the fastboot program
and for the absence of the old one.

Also reported in this run: the phone gets warm in the recovery and in its
fastboot mode. Not measured yet.

## Eighth run: "getvar all" completes, and the recovery runs hot

With the battery readers changed, `fastboot getvar all` on the recovery's
fastboot page prints its list and ends (`Finished. Total time: 0.059s`).
`current-slot:b`, `slot-count:2`, `is-userspace:yes`, `unlocked:yes`,
`dynamic-partition:true`, `super-partition-name:super`; `has-slot` and
`is-logical` are right for every partition, the fourteen logical ones
included.

Open from that list:

- No `partition-size` line for any logical partition, nor for `super` and
  `sda`. The reader gives up with "Could not open partition" and the list
  leaves the line out. The reason is not established; the single query and
  the log are the next step. Until then nothing says that this fastboot mode
  can write a logical partition, only that it now looks in the right copy of
  the table.
- `battery-voltage:0`, `battery-soc:0`: the battery library finds no battery
  (`healthd: No battery devices found`).
- No `slot-successful` and `slot-unbootable` lines. Those readers want a slot
  argument and the list calls them without one; not a fault of this build.

Temperatures after some minutes in the recovery, screen on, nothing running
(`/sys/class/thermal`, thousandths of a degree Celsius):

| Sensor | Reading |
|---|---|
| `cpu-1-1-1`, `cpu-1-0-1`, `cpu-1-1-0`, `cpu-1-0-0` | 93.0, 88.0, 82.6, 81.8 |
| `cpuss-1-1`, `cpuss-1-0` | 81.4, 73.7 |
| `xo_therm`, `sys_therm1`, `pa_therm2` (board) | 74.6, 72.0, 71.1 |
| `cpu-0-0-1`, `cpuss-0-0`, `cpuss-0-1` | 69.5, 69.1, 68.3 |

Both frequency policies run the `performance` governor at their top step,
3532800 and 4320000 kHz, while `top` shows 772 of 800 percent idle and the
recovery itself at 28 percent of one core. So the heat is not work being
done: every core is held at its highest frequency and voltage with nothing
to do, and nothing in the recovery lowers it. Board sensors above 70 degrees
are too hot to leave. Sessions in the recovery stay short until the start-up
script sets a frequency policy; what to set is to be tried by hand first.

## Ninth run: a frequency limit cools the cores; why logical partitions had no size

Frequency. `scaling_max_freq` of both policies set to 1500000 by hand in the
running recovery; the policies settle on 1363200 and 1401600 kHz. Three
minutes later:

| Sensor | Before | With the limit |
|---|---|---|
| `cpu-1-1-1`, `cpu-1-0-1`, `cpu-1-1-0`, `cpu-1-0-0` | 93.0, 88.0, 82.6, 81.8 | 46.3, 45.9, 46.3, 45.1 |
| `cpuss-1-1`, `cpuss-1-0` | 81.4, 73.7 | 45.9, 45.1 |
| `xo_therm`, `sys_therm1`, `pa_therm2` (board) | 74.6, 72.0, 71.1 | 71.6, 69.9, 68.3 |
| `DISP_THERM` | not in the first list | 66.8 |

The cores follow at once. The board sensors had three minutes to shed what
the minutes before had put in, so their small drop says little yet; a
reading from a start that is limited from the first second is still owed.
No difference in how the recovery responds was noticed. The start-up script
now starts `pdx256-cpu.sh`, which sets the limit on every policy it finds
and repeats for some seconds in case the frequency driver appears late. It
logs each policy it limits to the kernel log.

Logical partitions. The single query gives the reason the list hid:

    fastbootd: Fastboot command: getvar:partition-size:system_b
    fastbootd: DM_DEV_CREATE failed for [system_b]: Device or resource busy
    fastbootd: Could not map partition: system_b

The name is taken. Two seconds into the same start the kernel log shows
seven filesystems on `dm-1` to `dm-13` mounted and unmounted: TeamWin maps
every logical partition of its table while it reads it
(`TWPartitionManager::Process_Fstab` calls `Prepare_Super_Volume`), in the
fastboot mode too. It releases them on entering the fastboot mode
(`process_fastbootd_mode` in `twrp.cpp`), but that call stands inside
`#ifdef TW_LOAD_VENDOR_MODULES`, a switch for builds in which TeamWin loads
kernel modules itself. This build does not use it, and should not start
loading modules to get a side effect. `apply` now takes the release out of
the `#ifdef` and adds a log line; the original `twrp.cpp` is kept for
`undo`. The name TeamWin releases is the one it mapped: both add the suffix
of the running slot, the release because `ro.virtual_ab.enabled` is true in
this recovery. `super` and `sda` had no size for the same reason, held by
the mapped partitions.

`check` looks for the frequency script, its service, and the new log line in
the recovery program. Not yet run on the phone in this form.

## Tenth run: limit from the first second; the running slot is released, the other is not

The frequency script logs at 1.1 seconds after start:

    pdx256: policy0 limited to 1363200 kHz, was 3532800
    pdx256: policy6 limited to 1401600 kHz, was 4320000

Fastboot mode: `partition-size` now answers for all seven logical partitions
of the running slot (`system_b` 0x33603000, `vendor_b` 0x625E8000, and so
on). `partition-size:super` still fails with "Could not open partition". The
holders of `super` are `odm_a`, `product_a`, `system_a`, `system_dlkm_a`,
`system_ext_a`, `vendor_a` and `vendor_dlkm_a`, on the even device numbers
`dm-0` to `dm-12`. TeamWin's `Setup_Super_Devices` maps everything in the
table, both slots, with one `CreateLogicalPartitions` call, and
`Unmap_Super_Devices` releases only the names with the running slot's
suffix. With the other slot's still mapped, the fastboot mode cannot open
`super` as a whole and cannot open a logical partition of the other slot.
The package for LineageOS writes named partitions and never `super`, so it
is affected only when its target is not the running slot.

`apply` now adds, after TeamWin's own release, a pass over
`/dev/block/mapper` that releases every remaining name ending in `_a` or
`_b` and logs each. A tree with the earlier form of the change is brought up
to the new one. The added lines were compiled here against stand-ins only.

Temperatures, one reading a minute, phone untouched, screen dark from minute
1 (brightness 0 of 4095; it was at 200 before):

| Sensor | Minute 0 | Minute 5 |
|---|---|---|
| `xo_therm` | 67.5 | 66.5 |
| `sys_therm1` | 65.7 | 64.8 |
| `pa_therm2` | 64.1 | 63.0 |
| `DISP_THERM` | 63.7 | 63.3 |
| `pmih010x_lite_tz` | 56.0 | 56.9 |
| hottest core | 42.0 | 41.3 |

So neither the processor nor the screen explains the four board readings.
Two readings of this table are possible and the data does not yet separate
them. Either something else on the board gives off several watts, or the
four board sensors, which are thermistors read through a converter, read
high in the recovery while the sensors inside the chips read true. For the
second speaks that a chip at 41 degrees cannot sit for minutes on a board
at 65, and that four thermistors in different places agree within four
degrees. Against it speaks that they fell when the processor was limited.
`/sys/class/power_supply` is empty in the recovery: the processors that run
charging on this phone (`adsp`, `soccp`) find no firmware there and do not
start, so nothing reports or manages the battery. The test that separates
the two readings is the same sensors read under Android within a minute of
leaving the recovery, and the battery's own temperature.

### The board readings in the recovery are too high

The same sensors under Android, read shortly after leaving the recovery:

| Sensor | Recovery, last reading | Android, after the restart |
|---|---|---|
| `xo_therm` | 66.5 | 42.9 |
| `sys_therm1` | 64.8 | 41.2 |
| `pa_therm2` | 63.0 | 42.8 |
| `DISP_THERM` | 63.3 | 31.8 |
| `pmih010x_lite_tz` | 56.9 | 49.5 |
| battery (`dumpsys battery`) | not available | 32.0 |
| skin (thermal service) | not available | 36.7 |

A phone does not lose 20 to 30 degrees in the time of a restart, and a
battery that had sat in a 65 degree phone would not read 32. So the four
board thermistors read roughly 20 to 30 degrees high in the recovery, and
the second reading of the table above is the right one: with the frequency
limit the phone is not hot. The sensors inside the chips agree between the
two systems as far as the load allows and are the ones to go by in the
recovery. The heat before the limit was real: those were chip sensors, and
the phone was hot to the hand.

Why the thermistors read high there is not established; the kernel is the
same in both cases, so it is something Android sets up and the recovery
does not. Open, with one consequence to keep in mind: the kernel's own
thermal rules act on these sensors too, and a reading that is 25 degrees
high could trip one of them in a warm room.

The recovery column above is from the minute-by-minute series. The same
command was also run in the recovery directly before that restart, after
about five idle minutes: `xo_therm` 66.0, `sys_therm1` 64.4, `DISP_THERM`
63.1, `pa_therm2` 62.6, `pmih010x_lite_tz` 57.5, hottest core 40.9, and
`pmih010x_tz`, a sensor inside the charging chip, 32.8. So the two columns
are minutes apart, and a chip sensor on the board read 33 degrees while the
thermistors beside it read 63 to 66.

## Eleventh run: `super` opens, and the first writes through the fastboot mode

With the other slot's partitions released as well: `partition-size:super:
0x480000000`.

First writes through the recovery's fastboot mode, each of content the
partition already held, so that a correct write changes nothing:

- `recovery_b`, an ordinary partition: the recovery image that was on it.
- `odm_b`, a logical partition: a copy read from `/dev/block/mapper/odm_b` in
  the running recovery just before (2371584 bytes).

After `fastboot reboot recovery` the SHA-256 of both partitions, read on the
phone, matched the files on the PC (reported as matching; the values were
not sent).

The first start of Android after this test restarted by itself; the second
came up. The two partitions held verified, unchanged content at that point,
and a first start that restarts has been seen on this phone before, after
the data wipe and after slot switches. The reason for this one is not
established; the restart reasons Android recorded are the next thing to
read.

Prepared for the next build, not yet on the phone:

- `/system/etc/task_profiles.json` in the recovery, copied from the tree's
  `system/core/libprocessgroup/profiles`. The log service ends itself at
  start without it (`failed to set background scheduling policy`). Read from
  the library's source: the profile it asks for has three parts, two name a
  control group the recovery does not have and are left out with a warning,
  the third sets a timer value.
- `testzip`: writes `pdx256-install-test.zip`, a package whose installer
  prints five lines and writes nothing, for a first try of Install and of
  ADB sideload.

The restart reason Android recorded for that first start, read in the second:

    kernel_panic,panicking,_remoteproc_4080000.remoteproommss_crashed

So the restart was the phone's known fault, a modem crash with modem
recovery `disabled`, and not the recovery or the write test. Whether a start
that follows the recovery is more likely to meet it is not known; it has
been seen three times after leaving a recovery, and no count of ordinary
starts exists to compare with.

## Twelfth run: the log service stays up; first install from the menu

With `/system/etc/task_profiles.json` in the image: `init.svc.logd` is
`running` and `logcat` prints.

The package that changes nothing, pushed to `/tmp` and installed from the
menu, was reported as installed successfully (signature verification off,
which is TeamWin's default; the package is not signed). ADB sideload: not
reported yet.

Messages on the screen during it, all present before as well:

- `Failed to mount '/data' (invalid argument)` and `Unable to mount storage`.
  Expected at this stage: data is encrypted and this build does not decrypt.
- `E: Unable to override 'external_storage.casefold.enabled' due to missing
  libresetprop`, and the same for `external_storage.sdcardfs.enabled`.
  TeamWin reads these two from the vendor's and odm's property files and
  sets them in the recovery; without its property library
  (`TW_INCLUDE_LIBRESETPROP`, source in `external/magisk-prebuilt`) it
  cannot. This one has a consequence: TeamWin's format of data asks
  `external_storage.casefold.enabled` whether to create the file system with
  case folding (`partition.cpp`, `-O casefold -C utf8`). With the property
  unset in the recovery, a format here would leave that out whatever the
  system expects. So: no Format Data from this recovery until the property
  arrives. Open; needs the values the running system has and a look at
  whether the library's source is in the tree.

The start of Android that restarted by itself (eleventh run) happened with
airplane mode on. Android applies that mode after the modem is up, so it
does not cover the modem's own start; what the modem was doing when it
failed is in that start's panic record, if it is still kept.

ADB sideload of the same package, started from Advanced, ADB Sideload on the
phone: works. (A first try without starting it on the phone gave
`sideload connection failed: closed` on the PC, which is what that looks
like.) The menu install's log: the five lines, slot `_b`, `Updater process
ended with RC=0`.

For the next build: `TW_INCLUDE_LIBRESETPROP := true`. The library's source
is in the tree (`external/magisk-prebuilt`, with `resetprop/Android.bp`).
`apply` stops if it is not; `check` wants the library in the image and named
by the recovery program, because a recovery program that names a library the
image lacks would not start. Side effect, by TeamWin's design: with the
library the recovery also sets its seven build date properties to 0. Format
Data stays held back until the two storage settings have been read in the
recovery and compared with the running system's.

That build stopped at the check: the property library was not in the image.
`TW_INCLUDE_LIBRESETPROP` makes the recovery program link the library and
asks for the module by its plain name, which is the system's build of it,
and TeamWin's list of libraries to copy into the recovery does not have it.
The build for the recovery comes in as a dependency of the `resetprop`
program (`recovery: true` in `external/magisk-prebuilt/resetprop`), so the
board file now sets `TW_INCLUDE_RESETPROP := true` as well. Read from the
build files, not yet built. The check is now two rows, one for the library
in the image and one for the recovery program naming it. The image of the
stopped build was not written to the phone.

## Thirteenth run: the vendor's storage settings arrive

Built with both settings, `BUILD PASSED`, written to `recovery_b`, starts.
In the recovery:

    [external_storage.casefold.enabled]: [1]
    [external_storage.sdcardfs.enabled]: [0]

and no `missing libresetprop` line in the log. TeamWin's format of data
(`partition.cpp`) is then `make_f2fs -g android -O project_quota,extra_attr
-O casefold -C utf8` on the raw partition, followed by a wipe of the key
directory named in the table (`/metadata/vold/metadata_encryption`).

The same two properties did not show in `getprop` from the unprivileged
shell under Android, so the direct comparison is missing. The recovery takes
them from the property files Android itself loads at start. What the data
file system Android made for itself has switched on (`/sys/fs/f2fs/*/
feature_list`, root) is the stronger comparison and is asked for.

Under Android, with root: `external_storage.casefold.enabled` 1,
`external_storage.projid.enabled` 1, `external_storage.sdcardfs.enabled` 0.
The two the recovery sets agree. (The recovery does not set the third;
TeamWin's format switches project quota on without asking.)

The listing of `/sys/fs/f2fs/*/feature_list` did not answer what was asked:
it gave the same fifteen names for data (`dm-59`) and for metadata
(`sda51`), because the names are there for every file system and the answer
is inside each file (`supported` or `unsupported`). Asked again as contents.
`/sys/fs/pstore` was empty, so no record of the start-up panic is left.

## OrangeFox: first look at the second tree

The tool's `facts` report on the OrangeFox tree (`fox_14.1`,
`bootable/recovery` at `1b01fbcbfa26`), and that commit's sources read from
the project's public repository:

- The device folder holds the earlier locked-down files; its
  `BoardConfig.mk` is not one this tool knows. No earlier build output.
- OrangeFox's own policy already makes `recovery`, `init`, `logd`, `adbd`,
  `fastbootd`, `postinstall` and `ueventd` permissive.
- `twrp.cpp` differs where the fastboot mode starts: OrangeFox releases the
  running slot's logical partitions there already, on
  `ro.boot.dynamic_partitions`, without the `#ifdef` TeamWin has. The
  release of the other slot's partitions needs its own exchange text.
- The display sources are not interchangeable. Against TeamWin's
  `minuitwrp`: `truetype.cpp` and `Android.bp` are identical, `graphics.cpp`
  differs by a landscape option, and `resources.cpp` has a function TeamWin's
  lacks (`res_get_pixel_format`), so the four working display files made
  from TeamWin's sources cannot simply be laid over this tree.
  `graphics_drm.cpp` still to compare; what the tree holds there now is
  asked for.

So the same device files carry over, and the tool needs a second set of
exchange texts and display files for this tree. Nothing built yet.

### What Android's own data file system has, and what the recovery would make

Android's data file system on this phone (`/sys/fs/f2fs/dm-59/feature_list`,
the contents this time): `casefold`, `encryption`, `extra_attr`,
`project_quota`, `quota_ino` and `verity` are on; `compression` and the
rest are off.

TeamWin's format of data here is `make_f2fs -g android -O
project_quota,extra_attr -O casefold -C utf8`, with no compression because
the table's data line has no compression flag. Android's own format
(`fs_mgr/fs_mgr_format.cpp`) builds the same command from the same two
properties: `-g android`, then `-O project_quota,extra_attr`, then
`-O casefold -C utf8`. So the recovery asks the tool for what Android asks
it for.

One option is not settled by reading: `quota_ino`. In the upstream source of
the format tool the `android` preset adds encryption, project quota, extra
attributes and verity always, and `quota_ino` only on kernels older than
4.14, yet the file system on the phone has it. Which program made that file
system (Sony's recovery at the wipe, or Android at its first start) and with
which version of the tool is not known, and the tool in the recovery tree
is older than the one read. The format in the final clean install will show
it: the same listing afterwards, before Android has started.

### OrangeFox: the tool works on the second tree

A listing of the tree: its `bootable/recovery` is unchanged from OrangeFox's
commit (the four display files there are OrangeFox's own, by SHA-256 against
the project's repository), its `device.mk` and table are the earlier ones,
and its board file is the earlier one with nine OrangeFox settings at the
end, the same nine as in `vendorsetup.sh` beside it.

The four working display files were reproduced here from TeamWin's sources
at the first tree's commit with the earlier work's own script
(`port/recovery/r535`), with the pinned SHA-256 values, and read against
OrangeFox's sources at the commit:

- `graphics.h` is identical and `truetype.cpp` upstream is identical. The
  display driver is replaced as a whole. OrangeFox's `graphics.cpp` differs
  from TeamWin's only by a landscape option this phone does not use.
- OrangeFox's interface calls `res_get_pixel_format()`, which its own
  `resources.cpp` has after the part the port replaces. The pinned file gets
  that function added, answering RGBA, the order OrangeFox's own function
  gives for this board's pixel format and one of the two the port draws.
- Its `gr_draw_rect` sits in a helper file the port leaves alone and draws
  with `gr_line`, which the port has.
- Three places in the interface (`gui/nanosvg.cpp`, `gui/resources.cpp`,
  `gui/scrolllist.cpp`) set a surface's `version` to the size of a pointer.
  The port's `gr_blit` draws nothing for a surface whose `version` is not
  the size of the structure. The earlier work found the same three
  (`orangefox-14.1.patch` in the public recovery repository); its fourth
  change there, which stopped OrangeFox from clearing read-only flags on
  block devices, belonged to the locked-down installer and is not taken
  over.
- OrangeFox's `init.rc` makes the loader path itself.

`recovery_stage1.py` recognises the tree by `bootable/recovery/orangefox.mk`
and then works with: the board file plus the nine settings (also passed in
the build's environment), the function added to `resources.cpp`, the three
size corrections, OrangeFox's form of the release for the fastboot mode
(the running slot on either `ro.boot.dynamic_partitions` or
`ro.virtual_ab.enabled`, then the other slot's as in the first tree), its
own splash page left alone, and its own names: work folder `pdx256-fox-s1`,
image `fox-s1-recovery.img`, build folder `out-pdx256-fox` unless the tree
already has one.

Checked here: `apply`, `state` and `undo` on a stand-in tree holding
OrangeFox's real recovery sources at the commit, the real board file and
`device.mk` from the listing, and the reproduced display files: every place
is found, and after `undo` every file is byte for byte as before. The added
lines for the fastboot mode compile against stand-ins. Nothing of it has
been built in the Android tree, and nothing has run on the phone.

### OrangeFox, first build: stops in the bundled encryption library

`apply` went through on the real tree and the build started in a new build
folder (`out-pdx256-fox`, 8914 steps). It stopped at step 1085 in
`libopenaes`: `isaac()` and `randinit()` in `openaes/src/isaac/rand.c` are
written in the form C had before prototypes, and the tree's compiler
(clang-r510928) takes that as an error (`-Wdeprecated-non-prototype` under
`-Werror`). TeamWin's tree has the same two files; there they carry local
changes from the earlier work (`facts`: `M openaes/src/isaac/rand.c`, `M
openaes/src/isaac/rand.h`, `M prebuilt/Android.mk`), which is why the first
tree never met this. What the third change there does is asked for.

For OrangeFox the tool now gives the two functions prototypes, in `rand.c`
and `rand.h`. With them `rand.c` and `oaes_lib.c`, the two files the build
named, compile here with that warning as an error. A tree in the state the
previous version of the tool left is brought up by `apply`.

### OrangeFox, second build: an image that passes every check

With the two prototypes the build ran through (7882 steps) and the image
passed all 25 checks of the tool, among them the display library, the
loader path, the task profiles, the property library and the release for
the fastboot mode. It has not run on the phone.

The earlier work's local changes in the first tree's `bootable/recovery`
were read from a `git diff`: the same two prototypes, and one line in
`prebuilt/Android.mk` that makes the recovery's files wait for the system
copy of `task_profiles.json`. That line does not put the file into the
recovery; the copy line in `device.mk` does, in both trees. It is not taken
over.

The compiler warnings of that build are all in code that comes with the
tree (the bundled shell and its line editor, the health and key store
programs, the archive and file-transfer libraries of the recovery). None is
in a file this work changes.

One thing in the output was this tool's doing. OrangeFox's packaging script
(`vendor/recovery/OrangeFox_A14.sh`) runs inside the build, once before the
image is made and once after. It takes its settings and the output folder
from `/tmp/<device>/fox_env.sh`, which OrangeFox's patched `lunch` writes;
the build's sandbox passes the script next to nothing of the environment.
The tool starts the build without `lunch`, so the file was missing: the
script warned, ran with its defaults, and after the image was made tried to
put its own copy of the image and an installer package into `/`, which the
sandbox keeps read-only. Read against the script (the public `fox_14.1`
branch, close to but not the same revision as the tree's, by its line
numbers): of the tree's nine settings none changes what the first run puts
into the recovery's files, so the image is what it would have been.

The tool now writes that file before an OrangeFox build (output folder,
product name, the nine settings) and removes it afterwards if the script
has not. Rehearsed here with the public script's second run on a stand-in
output folder: it reports a virtual A/B device, copies the image into the
output folder under OrangeFox's name, and skips the installer package as
the tree's settings ask.

OrangeFox also warns that `TW_MAX_BRIGHTNESS` is not set. Neither tree sets
it; the code then takes the highest value from the panel itself. Left as it
is until the brightness slider has been tried on the phone.

### OrangeFox, first run on the phone

Written to `recovery_b` through the first recovery's fastboot mode and
started. From its log and the kernel log:

- It starts and draws: `PDX528 CPU renderer`, the splash page, then the
  whole interface; pages change on touch. ADB answers, the SD card mounts
  (exFAT), the processor limit is set at 1.1 s (1363200 and 1401600 kHz),
  the log service runs, enforcement is off from early-init.
- OrangeFox's `init.rc` has already made the loader path, so this work's
  own `symlink` line there reports "File exists". Harmless.
- `ro.orangefox.vanilla=1`: OrangeFox's build file turns every virtual A/B
  device into what it calls a vanilla build, which leaves out its handling
  of ROM packages after install, its OTA menu and its MIUI features. That
  is its own rule (`orangefox.mk`), not a setting of this tree. Its
  settings, themes, backups and module manager live on internal storage,
  which stage 1 does not read, so those are empty too.
- `/data` is not mounted, as in the first recovery (no decryption in
  stage 1). OrangeFox reports the storage as "not encrypted", which is
  wrong for this phone; nothing acts on it in this run.
- Battery level shows as -1 %. `/sys/class/power_supply` is empty in
  recovery, as measured in the first recovery: the charger driver is loaded
  but gets its data from a coprocessor whose firmware the recovery does not
  start. Open for both recoveries.
- The clock is wrong. The clock chip starts the system at 1971-01-08; the
  correction Android keeps is on the encrypted data partition. OrangeFox
  then falls back to its own build time and shows it in its default zone
  (Central European). The first recovery shows the 1971 date. Open for
  both, with decryption.
- Brightness: the panel's highest value is 4095 and the recovery sets 200,
  the default this tree asks for. Whether that looks dim is to be asked.

Not tried in this run: screen off and on, the fastboot mode, installing a
package.

### OrangeFox's fastboot mode, and a first try at battery data

OrangeFox's fastboot mode answers `partition-size:super: 0x480000000` and
wrote the first recovery back to `recovery_b`, which then started.

Battery data, tried live in the first recovery, nothing written. The kernel
log of a recovery start shows the charger and link drivers loaded
(`qti_pmic_glink`, `qti_battery_charger`) and the kernel trying to start
four coprocessors at 1.04 s, each failing on its firmware file (`adsp.mdt`,
`cdsp.mdt`, `soccp.mbn`: error -2). With `modem_b` mounted read-only at
`/vendor/firmware_mnt`, the firmware search path set to its `image` folder
and `start` written to the SoCCP entry, that coprocessor comes up
(`Booting fw image soccp.mbn, size 564072`, `is now up`), and nothing
follows: no link channel is announced, `/sys/class/power_supply` stays
empty. So either the battery data comes over another coprocessor, or the
link needs a helper from the vendor partition. Which channel and which
coprocessor the driver waits for is to be read from the device tree and
from a running LineageOS.

### Battery data: what the driver waits for

Read from the device tree in recovery (`/soc/qcom,pmic_glink`): channel
`PMIC_RTR_ADSP_APPS`, subsystem `lpass`, protection domain `tms/servreg`
with `msm/adsp/charger_pd`. So the battery data comes from the charger
domain on the ADSP, not from the SoCCP that the live test started, and the
driver finds that domain through the service registry. No link device
exists in recovery (`/sys/bus/rpmsg/devices` is empty). Getting there
needs the ADSP started in recovery and, as far as the sources show, a
registry helper that Android runs from the vendor partition. Not pursued
now.

Until then both recoveries are built with `TW_NO_BATT_PERCENT := true`, so
they show no level where they showed "-1%". A tree an earlier version of
the tool left is taken up by `apply` (55 tests; rehearsed on the OrangeFox
stand-in tree). Not built yet.

After that session LineageOS failed to start several times and came up
only after a pass through recovery, and `su` was then missing in the
shell. Cause not known; logs are asked for before anything is wiped.

### Format Data in the first recovery

Run once, on slot B, after all images of the slot, the patched `init_boot_b`
and the recovery had been written again through the recovery's fastboot
mode. Before it, a LineageOS log was saved: that start was clean, the data
was intact, and nothing in it explains the failed starts before it.

Format Data (`Wipe`, `Format Data`, `yes`) ended with status 0:

- `/data`: `make_f2fs -g android -O project_quota,extra_attr -O casefold
  -C utf8` on the raw partition, 56701097 of 56701101 blocks, exit 0.
  Superblock features `encrypt extra_attr project_quota quota verity
  casefold`.
- `/metadata`: formatted too (`-g android -O project_quota,extra_attr`),
  exit 0, so the old key folder for the data partition is gone with the
  data it belonged to.
- The logical partitions of slot B were only unmapped ("removing dynamic
  partition"), not changed.

Read back from the running recovery before any start of Android,
`/sys/fs/f2fs/sda104/feature_list`: casefold, encryption, extra_attr,
project_quota, quota_ino, verity. These are the same six the filesystem
made by Android had (read earlier from `dm-59`), which settles the open
question about `quota_ino`. `external_storage.casefold.enabled` is 1.

The recovery's remark "You may need to reboot recovery to be able to use
/data again" is its standard text after a format. The recovery had the new,
still unencrypted filesystem mounted afterwards (220123 MB free); Android
encrypts it in place on its first start. Result of that start: see below.

### First start after the format, and packing for others

LineageOS started on the filesystem the recovery made. It then restarted
often. The one reading taken shows a start recorded as an ordinary restart
(`reboot`), reached through the recovery, with airplane mode off; what ends
the failed starts is not recorded yet.

`tools/release_pkg.py` packs what lies on the PC into zips: one recovery
image with flash scripts, or the image set of slot B with the flash script
of its folder (7 tests on stand-in folders; not yet run on the real
folders). The LineageOS zip holds Sony's firmware images, and Google's apps
if the base is the Google apps folder; its README names them. Publishing is
the owner's decision. A published recovery needs its changes published too:
they are in `tools/recovery_stage1.py` of this repository.
