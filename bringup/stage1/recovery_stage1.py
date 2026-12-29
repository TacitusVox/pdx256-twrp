#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 AND GPL-3.0-or-later
# The text below that goes into sources of TeamWin and OrangeFox has the licence of the changed file, mostly GPL-3.0-or-later.
"""Stage 1 of a usable TeamWin recovery for the Xperia 1 VII (pdx256).

The recovery tree on the PC was configured as a locked-down test build: no
data, metadata or misc partition, no physical flash targets, no SD card and
TeamWin's restricted mode. Its working display came from four source files
that a separate kit laid over the tree for one build.

This tool turns that into an ordinary build of the same tree:

  facts   write a text report about the tree and Sony's stock recovery image
  apply   save what is there, then install the stage 1 device files and the
          four display files into the tree
          (apply --diag: the same plus a reporter for an image that does
          not come up; apply again without it to return to the ordinary one)
  build   build the recovery image and check what is inside it
  check   check an image again without building
  undo    put the saved files back
  testzip write a small install package that changes nothing, for trying the
          recovery's Install and ADB sideload
  sources write down the exact revision of every project in the tree and every
          change in it. build does the same for the image it made

The same commands work on the OrangeFox tree (--tree with that tree): the
device files are the same, and the changes to the recovery's own sources
are the ones written for OrangeFox further down. Its work folder, build
folder and image have their own names.

Nothing here talks to a phone. Nothing is written outside the recovery tree
and one work folder next to it. Run with `python3 -I`.

Stage 1 adds: data and metadata (format only, the data stays unreadable
without decryption), misc, the slot's boot, init_boot, vendor_boot, dtbo,
recovery and vbmeta partitions as image targets, the SD card, fastbootd and
a log service. Slot switching and decryption are left for later stages.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import sys
import time

DEVICE = 'device/sony/pdx256'
MINUI = 'bootable/recovery/minuitwrp'
OVERLAY = 'pdx256-r533-full/overlay/minuitwrp'
WORK = 'pdx256-recovery-s1'
OUT = 'out-pdx256-twrp'
PRODUCT = 'target/product/pdx256'
IMAGE_BYTES = 104857600
RESULT = 'twrp-s1-recovery.img'

# The device files as the earlier kit left them.
BEFORE = {
    'BoardConfig.mk': '09165d37c20dcefa2645336e4ed264a1af17a9fd4cb8f71f0f4db08e9193a2d7',
    'device.mk': 'e5a49dbb59f85fe3914c0be415490bc07466679a77c74c376c11f02d1b219121',
    'init/recovery.fstab': '212af244ee64033720381d13ae9a0d729d14c15198211b0e58be3ecdda8f5cd5',
}
# The four display sources of the KMS port, as the earlier kit pinned them.
DISPLAY = {
    'graphics.cpp': '6845b1df3e96b6e385e7016e504d56f7dbac6c97b5c3b9c6c46de66cdcf421a0',
    'graphics_drm.cpp': '7471d044c62b21cecd541ed22108dca3e44a9042a1b95606b1b7ae7e7db1f00f',
    'resources.cpp': '2f9476ef3b0295a5d95bce915d245e76741dfdf5adba2cc920eb3961f8dd8919',
    'truetype.cpp': '7f924df9483c7dcc3fb53de7ba52320db251fda0633606300369bf770254d3d5',
}
MARKS = (b'PDX528 CPU renderer', b'PDX256 display commit stopped', b'PDX256 screen %s')

# The display port left the screen-off hook of its driver empty, so nothing
# could take the picture off the panel. These replacements fill it in: screen
# off shows a black frame, which leaves the pixels of this OLED panel unlit,
# and holds back further frames until screen on. The display route itself is
# not switched off, so there is nothing that could fail to come back.
# Each first text occurs exactly once in the pinned graphics_drm.cpp.
DRM = 'graphics_drm.cpp'
DRM_FIX = (
    ('#include <cstdio>\n', '#include <cstdio>\n#include <mutex>\n'),
    ('''
int displayNode(''', '''
// PDX256 stage 1: one black frame for screen off.
void darken(unsigned char* out, uint32_t pitch) {
    for (unsigned y=0; y<Height; ++y) {
        unsigned char* dst=out+size_t(y)*pitch;
        for (unsigned x=0; x<Width; ++x, dst+=4) {
            dst[0]=dst[1]=dst[2]=0;
            dst[3]=255;
        }
    }
}

int displayNode('''),
    ('    bool draw(size_t start, unsigned w, unsigned h, bool swap) const {',
     '    bool draw(size_t start, unsigned w, unsigned h, bool swap, bool black=false) const {'),
    ('        transfer(static_cast<unsigned char*>(pixels)+start,pitch,swap);\n        return true;',
     '        if (black) darken(static_cast<unsigned char*>(pixels)+start,pitch);\n'
     '        else transfer(static_cast<unsigned char*>(pixels)+start,pitch,swap);\n        return true;'),
    ('    bool refresh() {', '    bool refresh(bool black=false) {'),
    ('            if (!frame[back].draw(0,w,h,swap)) return false;',
     '            if (!frame[back].draw(0,w,h,swap,black)) return false;'),
    ('        return frame[front].draw(0,w,h,swap) && commit(front)==0;',
     '        return frame[front].draw(0,w,h,swap,black) && commit(front)==0;'),
    ('''Display held;
bool fault=false;
''', '''Display held;
bool fault=false;
// PDX256 stage 1. While the screen is off the canvas goes on being drawn
// and nothing of it is shown. Screen off comes from the input thread and
// frames from the drawing thread, hence the lock.
bool dark=false;
std::mutex guard;
'''),
    ('    fault=false;\n    return &surface;', '    fault=false;\n    dark=false;\n    return &surface;'),
    ('''    // commits after a fault, keeping the previously allocated canvas valid.
    if (!fault && !held.refresh()) {''',
     '''    // commits after a fault, keeping the previously allocated canvas valid.
    std::lock_guard<std::mutex> lock(guard);
    if (!dark && !fault && !held.refresh()) {'''),
    ('void bridgeBlank(minui_backend*, bool) {}\n', '''void bridgeBlank(minui_backend*, bool blank) {
    std::lock_guard<std::mutex> lock(guard);
    if (fault || held.fd<0 || dark==blank) return;
    dark=blank;
    fprintf(stderr,"PDX256 screen %s\\n",blank ? "off" : "on");
    if (!held.refresh(blank)) {
        fault=true;
        fprintf(stderr,"PDX256 display commit stopped\\n");
    }
}
'''),
)
DRM_FIXED = 'dce526e454e3f86aea63c2e8b070dc0fd96dfcf8da864cc28ca811eb70b3bab0'

# TeamWin's splash page, shown while the recovery loads, gets two lines that
# name the port. The maker's logo before it comes from the bootloader and is
# not touched. The page is pinned to the TeamWin revision of the tree.
SPLASH = 'bootable/recovery/gui/theme/portrait_hdpi/splash.xml'
SPLASH_PINNED = 'ea56798b04210d610c87e4c22f83e22e20f26088ecb730d4835de5ae505ac9d8'
SPLASH_MARK = b'github.com/TacitusVox'
SPLASH_FIX = (
    ('''				<text>Recovery Project %tw_version%</text>
			</text>
''', '''				<text>Recovery Project %tw_version%</text>
			</text>

			<text color="%header_color%">
				<font resource="font_l"/>
				<placement x="540" y="1690" placement="5"/>
				<text>Xperia 1 VII port by TacitusVox</text>
			</text>

			<text color="%accent_color%">
				<font resource="font_l"/>
				<placement x="540" y="1760" placement="5"/>
				<text>github.com/TacitusVox</text>
			</text>
'''),
)
SPLASH_FIXED = '73080393307ce74cd11b89ae4aeb68d9594d780e2860dcd518fac35a2d599bac'

# --- the fastboot program's battery variables ------------------------------
# Two readers of battery data answer the host themselves when the data cannot
# be read, in place of handing back a message. For a single "getvar" that is
# one failure. Inside "getvar all" the host takes that answer as the end of
# the request and stops listening, while the program goes on to send the next
# line and waits for ever; every later command then hangs as well. This
# recovery has no service that provides the data, so the first variable of
# the list runs into it. The readers now hand back the message as every other
# reader does, and "getvar all" skips them.
FASTBOOT = 'system/core/fastboot/device/variables.cpp'
FASTBOOT_OLD = 'return device->WriteFail("Unable to query battery data");'
FASTBOOT_NEW = '*message = "No battery data in this recovery"; return false;'
FASTBOOT_MARK = b'No battery data in this recovery'
FASTBOOT_GONE = b'Unable to query battery data'



# --- TeamWin's entry into its fastboot mode --------------------------------
# TeamWin maps every logical partition while it reads its partition table,
# in the fastboot mode as well, and releases them there only in a build that
# loads kernel modules itself. This build does not, so the fastboot program
# found the names taken ("DM_DEV_CREATE failed for [system_b]: Device or
# resource busy") and could neither size nor write a logical partition.
TEAMWIN = 'bootable/recovery/twrp.cpp'
TEAMWIN_OLD = '''#ifdef TW_LOAD_VENDOR_MODULES
		if (android::base::GetBoolProperty("ro.virtual_ab.enabled", false)) {
			PartitionManager.Unmap_Super_Devices();
		}
#endif
'''
TEAMWIN_NEW = '''		// pdx256: the fastboot program maps logical partitions itself and
		// cannot while they are mapped here. Release them in every build.
		if (android::base::GetBoolProperty("ro.virtual_ab.enabled", false)) {
			LOGINFO("pdx256: logical partitions released for the fastboot mode\\n");
			PartitionManager.Unmap_Super_Devices();
			// That call releases the running slot's. TeamWin mapped the
			// other slot's as well, and those keep super itself taken.
			std::vector<std::string> mapped;
			if (DIR* folder = opendir("/dev/block/mapper")) {
				while (struct dirent* entry = readdir(folder)) {
					std::string name = entry->d_name;
					if (android::base::EndsWith(name, "_a") || android::base::EndsWith(name, "_b"))
						mapped.push_back(name);
				}
				closedir(folder);
			}
			for (const auto& name : mapped) {
				bool gone = android::fs_mgr::DestroyLogicalPartition(name);
				LOGINFO("pdx256: released %s: %s\\n", name.c_str(), gone ? "yes" : "no");
			}
		}
'''
# The names the added lines use. TeamWin's partition manager, built into the
# same program, takes the second from the same header.
TEAMWIN_HEAD_OLD = '#include "partitions.hpp"\n'
TEAMWIN_HEAD_NEW = ('#include "partitions.hpp"\n'
                    '#include <dirent.h>            // pdx256\n'
                    '#include <vector>              // pdx256\n'
                    '#include <fs_mgr_dm_linear.h>  // pdx256\n')
TEAMWIN_MARK = b'pdx256: released %s: %s'

# --- a slot change that is refused ------------------------------------------
# The slot service below refuses every change. TeamWin reports that and then
# goes on as if the change had been made: it shows the other slot, and every
# image and backup goes to that slot's partitions, while the phone keeps
# starting the old one.
MANAGER = 'bootable/recovery/partitionmanager.cpp'
SLOT_OLD = '''\t\t\tif (!ret.isOk() || !result.success)
\t\t\t\tgui_msg(Msg(msg::kError, "unable_set_boot_slot=Error changing bootloader boot slot to {1}")(Slot));
\t\t}
'''
SLOT_NEW = '''\t\t\tif (!ret.isOk() || !result.success) {
\t\t\t\tgui_msg(Msg(msg::kError, "unable_set_boot_slot=Error changing bootloader boot slot to {1}")(Slot));
\t\t\t\tLOGINFO("pdx256: slot change refused, %s stays\\n", Active_Slot_Display.c_str());
\t\t\t\treturn;
\t\t\t}
\t\t}
'''
SLOT_MARK = b'pdx256: slot change refused, %s stays'
# The recovery adds super to its lists by itself, whatever the table says.
# One wrong tap under Install Image would overwrite the system of both slots.
SUPER_OLD = '\tsuperPartition->Can_Flash_Img = true;\n'
SUPER_NEW = '\tsuperPartition->Can_Flash_Img = false;  // pdx256: it holds both slots\n'

# --- case folding of a new data partition -----------------------------------
# This phone's vendor asks for case folding. The recovery reads that wish from
# vendor when it starts, and takes "no" when vendor was not there. Only another
# format, with the loss of all data, gives a file system the feature later.
PARTITION = 'bootable/recovery/partition.cpp'
CASE_OLD = '\t\tneeds_casefold = android::base::GetBoolProperty("external_storage.casefold.enabled", false);\n'
CASE_NEW = '''\t\t// pdx256: this phone's vendor asks for it. That also holds when vendor could not be read.
\t\tneeds_casefold = android::base::GetBoolProperty("external_storage.casefold.enabled", true);
\t\tLOGINFO("pdx256: case folding for /data: %s\\n", needs_casefold ? "yes" : "no");
'''
CASE_MARK = b'pdx256: case folding for /data: %s'

# --- A/B packages ------------------------------------------------------------
# The engine for them writes the other slot first, may give up the running
# slot's system for room, and only then asks for the slot change, which is
# refused here.
INSTALL = 'bootable/recovery/twrpinstall/twinstall.cpp'
INSTALL_OLD = '\t\t\tLOGINFO("AB zip\\n");\n'
INSTALL_NEW = INSTALL_OLD + '''\t\t\t// pdx256: the slot service only reads, so the installation could not end well.
\t\t\t// Stop before anything is written.
\t\t\tLOGERR("pdx256: this recovery cannot install A/B packages (payload.bin). Nothing was written.\\n");
\t\t\treturn INSTALL_ERROR;
'''
INSTALL_MARK = b'pdx256: this recovery cannot install A/B packages'

# --- the screen while something runs -----------------------------------------
# The screen goes dark a minute after the last touch, in the middle of an
# installation as well. A dark screen looks like a dead phone, and a forced
# restart then leaves the slot half written.
SCREEN = 'bootable/recovery/gui/gui.cpp'
SCREEN_OLD = '\t\tblankTimer.checkForTimeout();\n'
SCREEN_NEW = '''\t\t// pdx256: nobody touches the screen while something is installed. Let it stay on.
\t\tif (DataManager::GetIntValue("tw_busy") != 0 && !blankTimer.isScreenOff())
\t\t\tblankTimer.resetTimerAndUnblank();
''' + SCREEN_OLD

# --- a request to erase the phone ----------------------------------------------
# "Erase all data" in Android restarts into the recovery with such a request.
# TeamWin then deletes files, which needs a readable /data, drops the failure
# and starts Android again. Only a format works here. OrangeFox has a setting
# for the same, see FOX_SETTINGS.
STARTUP = 'bootable/recovery/startupArgs.cpp'
WIPE_OLD = 'Insert_ORS_Command("wipe data\\n")'
WIPE_NEW = 'Insert_ORS_Command("format data\\n")'
WIPE_MARK, WIPE_GONE = b'format data\n\0', b'\0wipe data\n\0'

# --- TeamWin's app -----------------------------------------------------------
# "Install TWRP App" puts it into /data/app. It can do so only right after
# Format Data, and Android's first start then stops, because it wants to
# encrypt that folder while it is empty.
APP = 'bootable/recovery/twrp-functions.cpp'
APP_OLD = 'void TWFunc::checkforapp(){\n'
APP_NEW = APP_OLD + '''\t// pdx256: in /data/app it would keep Android from starting. 2 = do not offer it.
\tLOGINFO("pdx256: the TWRP app is not offered\\n");
\tDataManager::SetValue("tw_app_install_status", 2);
\treturn;
'''
APP_MARK = b'pdx256: the TWRP app is not offered'

# --- settings that the recovery takes from vendor -------------------------------
# The recovery writes them past init, with a library that knows only one of init's two
# tables. When anything changes such a setting later, init does not find it in the other
# table and crashes, and the phone restarts into the bootloader. A LineageOS zip that ran
# "setprop external_storage.casefold.enabled 1" did that twice on 28 December 2026.
OVERRIDE_OLD = '    return setprop(Prop_Name.c_str(), Prop_Value.c_str(), false);\n'
OVERRIDE_NEW = '''    // pdx256: a new setting is made by init, in both of its tables. It crashes when it has to
    // change one that only the library has written.
    if (android::base::GetProperty(Prop_Name, "").empty() && android::base::SetProperty(Prop_Name, Prop_Value))
        LOGINFO("pdx256: init has made %s\\n", Prop_Name.c_str());
''' + OVERRIDE_OLD
OVERRIDE_MARK = b'pdx256: init has made %s'

# Source files of the tree that get one text exchanged for another. They are
# recognised by the text, not by a fingerprint of the whole file, because the
# tree's revision of them is not known here. The first group is the same in
# TeamWin's tree and in OrangeFox's.
SHARED = {FASTBOOT: ((FASTBOOT_OLD, FASTBOOT_NEW),),
          MANAGER: ((SLOT_OLD, SLOT_NEW), (SUPER_OLD, SUPER_NEW)),
          PARTITION: ((CASE_OLD, CASE_NEW),),
          INSTALL: ((INSTALL_OLD, INSTALL_NEW),),
          SCREEN: ((SCREEN_OLD, SCREEN_NEW),),
          APP: ((OVERRIDE_OLD, OVERRIDE_NEW),)}
PATCHES = dict(SHARED, **{
    TEAMWIN: ((TEAMWIN_OLD, TEAMWIN_NEW), (TEAMWIN_HEAD_OLD, TEAMWIN_HEAD_NEW)),
    STARTUP: ((WIPE_OLD, WIPE_NEW),),
    APP: ((APP_OLD, APP_NEW), *SHARED[APP])})
# What an earlier version of this tool put in place of the same old text.
PATCHES_PRIOR = {TEAMWIN: ('''		// pdx256: the fastboot program maps logical partitions itself and
		// cannot while they are mapped here. Release them in every build.
		if (android::base::GetBoolProperty("ro.virtual_ab.enabled", false)) {
			LOGINFO("pdx256: logical partitions released for the fastboot mode\\n");
			PartitionManager.Unmap_Super_Devices();
		}
''', TEAMWIN_OLD)}


# Files of the tree that get the content of another one; see FOX_FONTS.
COPIES = {}
ENV_EXTRA = {}
# A file of settings some trees' own packaging step reads; see FOX_ENV.
ENV_FILE = None


def patch_text(name, blob):
    """The file with every exchange made. Earlier exchanges are taken back first."""
    text = blob.decode()
    if name in PATCHES_PRIOR:
        text = text.replace(*PATCHES_PRIOR[name])
    for old, new in PATCHES[name]:
        text = text.replace(old, new)
    return text.encode()


def patch_state(name, blob):
    if blob is None:
        return 'absent'
    text = blob.decode('utf-8', 'replace')
    seen = set()
    for old, new in PATCHES[name]:
        has_new = new in text
        has_old = old in text.replace(new, '')
        seen.add('stage1' if has_new and not has_old
                 else 'before' if has_old and not has_new else 'other')
    if seen == {'stage1'}:
        return 'stage1'
    if seen == {'before'}:
        return 'before'
    if name in PATCHES_PRIOR and PATCHES_PRIOR[name][0] in text:
        return 'prior'
    return 'other'


# The images published on 23 December 2026 count as 1.
BUILD = '2'
BOARD = r'''# SPDX-License-Identifier: Apache-2.0
# Xperia 1 VII XQ-FS72, firmware 71.1.A.2.265. Dedicated slotted recovery.
# Stage 1: ordinary TeamWin with data format, SD card, ADB and fastbootd.
TARGET_ARCH := arm64
TARGET_ARCH_VARIANT := armv8-2a-dotprod
TARGET_CPU_ABI := arm64-v8a
TARGET_CPU_VARIANT := generic
TARGET_BOARD_PLATFORM := sun
TARGET_BOOTLOADER_BOARD_NAME := sun
TARGET_SCREEN_DENSITY := 400
TARGET_NO_BOOTLOADER := true
# Counted up with every published image, so that a log or a photo tells which
# one it comes from. TeamWin shows it behind its own version.
TW_DEVICE_VERSION := pdx256-__BUILD__

# The kernel and device tree come from the slot's boot images.
TARGET_NO_KERNEL := true
TARGET_KERNEL_VERSION := 6.6
BOARD_USES_GENERIC_KERNEL_IMAGE := true
BOARD_EXCLUDE_KERNEL_FROM_RECOVERY_IMAGE := true
BOARD_BOOT_HEADER_VERSION := 4
BOARD_RECOVERY_MKBOOTIMG_ARGS := --header_version $(BOARD_BOOT_HEADER_VERSION)
BOARD_KERNEL_PAGESIZE := 4096
BOARD_RAMDISK_USE_LZ4 := true
BOARD_RECOVERYIMAGE_PARTITION_SIZE := 104857600
TARGET_RECOVERY_FSTAB := device/sony/pdx256/init/recovery.fstab
TARGET_USERIMAGES_USE_EXT4 := true
# Data and metadata are f2fs. This brings make_f2fs into the recovery.
TARGET_USERIMAGES_USE_F2FS := true
BOARD_USES_METADATA_PARTITION := true

# Only recovery is built. The A/B variable is needed by TeamWin's product
# parsing. This list cannot be used to produce a full OS or an install ZIP.
AB_OTA_UPDATER := true
AB_OTA_PARTITIONS := recovery
TARGET_SKIP_OTA_PACKAGE := true
TARGET_SKIP_OTATOOLS_PACKAGE := true
BOARD_SUPER_PARTITION_SIZE := 19327352832
BOARD_SUPER_PARTITION_GROUPS := somc_dynamic_partitions
BOARD_SOMC_DYNAMIC_PARTITIONS_SIZE := 19323158528
BOARD_SOMC_DYNAMIC_PARTITIONS_PARTITION_LIST := odm product system system_dlkm system_ext vendor vendor_dlkm
BOARD_SYSTEMIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_PRODUCTIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_SYSTEM_EXTIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_ODMIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_VENDORIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_VENDOR_DLKMIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_SYSTEM_DLKMIMAGE_FILE_SYSTEM_TYPE := ext4
TARGET_COPY_OUT_ODM := odm
TARGET_COPY_OUT_PRODUCT := product
TARGET_COPY_OUT_SYSTEM_EXT := system_ext
TARGET_COPY_OUT_VENDOR := vendor
TARGET_COPY_OUT_SYSTEM_DLKM := system_dlkm
TARGET_COPY_OUT_VENDOR_DLKM := vendor_dlkm

# Local test key only. It differs from Sony's delegated recovery key.
BOARD_AVB_ENABLE := true
BOARD_AVB_RECOVERY_KEY_PATH := external/avb/test/data/testkey_rsa4096.pem
BOARD_AVB_RECOVERY_ALGORITHM := SHA256_RSA4096
BOARD_AVB_RECOVERY_ROLLBACK_INDEX := 1788220800
BOARD_AVB_RECOVERY_ROLLBACK_INDEX_LOCATION := 1
BOARD_AVB_RECOVERY_ADD_HASH_FOOTER_ARGS := --hash_algorithm sha256

# The display sources in bootable/recovery/minuitwrp are the KMS port.
TARGET_RECOVERY_PIXEL_FORMAT := RGBX_8888
TW_BRIGHTNESS_PATH := /sys/class/backlight/panel0-backlight/brightness
TW_DEFAULT_BRIGHTNESS := 200
TW_THEME := portrait_hdpi
TW_USE_LEGACY_BATTERY_SERVICES := true
# The recovery has no battery data (the charger driver waits for a coprocessor
# the recovery does not start). OrangeFox showed "-1%". TeamWin hides that by
# itself.
TW_NO_BATT_PERCENT := true
TW_NO_HAPTICS := true
TW_NO_CPU_TEMP := true
TW_NO_USB_STORAGE := true
TW_EXCLUDE_MTP := true
TW_EXCLUDE_APEX := true
TW_EXCLUDE_LPTOOLS := true
TW_EXCLUDE_DEFAULT_USB_INIT := true
TW_EXCLUDE_ENCRYPTED_BACKUPS := false
TW_NO_FLASH_CURRENT_TWRP := true
# Every partition is listed in this tree. Nothing is read from the vendor's
# own table, so the list does not change with the firmware on the phone.
TW_SKIP_ADDITIONAL_FSTAB := true

# Stage 1. The restricted mode is off. Screen off shows a black frame and
# sets the brightness to 0. TW_NO_SCREEN_TIMEOUT must stay unset: with it the
# power key only puts the lock page over a lit picture.
TW_INCLUDE_FASTBOOTD := true
TWRP_INCLUDE_LOGCAT := true
TARGET_USES_LOGD := true
# TeamWin takes two storage settings from the vendor's property files and
# sets them in the recovery with this library (external/magisk-prebuilt).
# Its format of data asks one of them whether to make the file system with
# case folding; without the library that setting is never there.
TW_INCLUDE_LIBRESETPROP := true
# The library reaches the image as a dependency of the resetprop program,
# which is built for the recovery. On its own it is built for the system
# only and the recovery program would name a library the image lacks.
TW_INCLUDE_RESETPROP := true
'''.replace('__BUILD__', BUILD)
PROPLIB = 'libresetprop.so'
PROPLIB_SOURCES = ('external/magisk-prebuilt/Android.mk', 'external/magisk-prebuilt/resetprop/Android.bp',
                   'external/magisk-prebuilt/include/resetprop.hpp')

# --- the slot service ------------------------------------------------------
# The recovery's fastboot mode asks a slot service which slot is running. The
# tree packs none, and the fastboot mode then treats the phone as one without
# slots. This one is built from the two files below. It answers from what the
# bootloader said and refuses every change.
SLOT_LIBRARY = 'android.hardware.boot@1.0-impl-pdx256'
SLOT_MARKS = (b'pdx256 slot service: ', b'HIDL_FETCH_IBootControl', b'ro.boot.slot_suffix')
SLOT_MK = r'''
# The recovery's fastboot mode and TeamWin ask a slot service which slot is
# running. This one answers from the bootloader's statement and refuses every
# change. Source: device/sony/pdx256/slots.
PRODUCT_PACKAGES += \
    android.hardware.boot@1.0-impl-pdx256
'''
SLOT_BP = r'''// SPDX-License-Identifier: Apache-2.0
// Read-only slot service for the XQ-FS72 recovery. See BootControl.cpp.
// The file name must start with android.hardware.boot@1.0-impl: programs in
// the recovery find the library by that name in /system/lib64/hw.
cc_library_shared {
    name: "android.hardware.boot@1.0-impl-pdx256",
    recovery: true,
    relative_install_path: "hw",
    srcs: ["BootControl.cpp"],
    cflags: [
        "-Wall",
        "-Wno-error",
    ],
    shared_libs: [
        "libhidlbase",
        "libutils",
        "android.hardware.boot@1.0",
    ],
}
'''
SLOT_CPP = r'''// SPDX-License-Identifier: Apache-2.0
//
// Read-only slot service for the XQ-FS72 recovery.
//
// The recovery's fastboot mode and TeamWin ask this interface which slot is
// running. With no answer the fastboot mode treats the phone as one without
// slots: it adds no suffix to partition names and reads the table of the
// logical partitions from copy 0 whichever slot is running.
//
// This library answers from the bootloader's own statement, the property
// ro.boot.slot_suffix, and changes nothing on the phone. Every request to
// switch, mark or disable a slot is refused and logged. Switching slots stays
// with the bootloader's fastboot mode.
//
// Not read from the phone, and therefore fixed answers: every slot is
// reported as bootable, and only the running slot as marked successful.

#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/system_properties.h>
#include <sys/types.h>
#include <unistd.h>

#include <android/hardware/boot/1.0/IBootControl.h>
#include <hidl/Status.h>

namespace android {
namespace hardware {
namespace boot {
namespace V1_0 {
namespace implementation {

using ::android::hardware::boot::V1_0::BoolResult;
using ::android::hardware::boot::V1_0::CommandResult;
using ::android::hardware::boot::V1_0::IBootControl;
using ::android::hardware::hidl_string;
using ::android::hardware::Return;
using ::android::hardware::Void;

namespace {

constexpr uint32_t kSlots = 2;
const char* const kSuffix[kSlots] = {"_a", "_b"};
const char kRefused[] = "this recovery does not change slots, use the bootloader's fastboot mode";

// One line in the kernel log. The recovery's own log service may not run.
void note(const char* what, const char* detail) {
    char line[200];
    int length = snprintf(line, sizeof(line), "pdx256 slot service: %s%s\n", what, detail);
    if (length <= 0) return;
    if (length >= static_cast<int>(sizeof(line))) length = static_cast<int>(sizeof(line)) - 1;
    int fd = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
    if (fd < 0) return;
    ssize_t done = write(fd, line, static_cast<size_t>(length));
    (void)done;
    close(fd);
}

// The slot the bootloader started, or -1 when it named none of the two.
int runningSlot() {
    char value[PROP_VALUE_MAX] = {};
    __system_property_get("ro.boot.slot_suffix", value);
    for (uint32_t slot = 0; slot < kSlots; slot++) {
        if (strcmp(value, kSuffix[slot]) == 0) return static_cast<int>(slot);
    }
    return -1;
}

CommandResult refuse(const char* request) {
    note("refused to ", request);
    CommandResult result;
    result.success = false;
    result.errMsg = kRefused;
    return result;
}

struct BootControl : public IBootControl {
    explicit BootControl(uint32_t slot) : mSlot(slot) {}

    Return<uint32_t> getNumberSlots() override { return kSlots; }

    Return<uint32_t> getCurrentSlot() override { return mSlot; }

    Return<void> markBootSuccessful(markBootSuccessful_cb _hidl_cb) override {
        _hidl_cb(refuse("mark the running slot successful"));
        return Void();
    }

    Return<void> setActiveBootSlot(uint32_t, setActiveBootSlot_cb _hidl_cb) override {
        _hidl_cb(refuse("make another slot the active one"));
        return Void();
    }

    Return<void> setSlotAsUnbootable(uint32_t, setSlotAsUnbootable_cb _hidl_cb) override {
        _hidl_cb(refuse("mark a slot unbootable"));
        return Void();
    }

    Return<BoolResult> isSlotBootable(uint32_t slot) override {
        if (slot >= kSlots) return BoolResult::INVALID_SLOT;
        return BoolResult::TRUE;
    }

    Return<BoolResult> isSlotMarkedSuccessful(uint32_t slot) override {
        if (slot >= kSlots) return BoolResult::INVALID_SLOT;
        return slot == mSlot ? BoolResult::TRUE : BoolResult::FALSE;
    }

    Return<void> getSuffix(uint32_t slot, getSuffix_cb _hidl_cb) override {
        hidl_string suffix;
        if (slot < kSlots) suffix = kSuffix[slot];
        _hidl_cb(suffix);
        return Void();
    }

  private:
    const uint32_t mSlot;
};

}  // namespace

// Looked up by name when a program in the recovery asks for the interface.
extern "C" IBootControl* HIDL_FETCH_IBootControl(const char*) {
    int slot = runningSlot();
    if (slot < 0) {
        note("the bootloader named no slot, ", "so there is no service");
        return nullptr;
    }
    note("read only, running slot ", kSuffix[slot]);
    return new BootControl(static_cast<uint32_t>(slot));
}

}  // namespace implementation
}  // namespace V1_0
}  // namespace boot
}  // namespace hardware
}  // namespace android
'''

DEVICE_MK = r'''# SPDX-License-Identifier: Apache-2.0
PRODUCT_USE_DYNAMIC_PARTITIONS := true
PRODUCT_AAPT_CONFIG := normal
PRODUCT_AAPT_PREF_CONFIG := xxhdpi

# init.rc imports init.recovery.qcom.rc via ro.hardware. The configfs gadget
# actions are already in TeamWin's init.rc. Do not add a second USB stack.
PRODUCT_COPY_FILES += \
    device/sony/pdx256/init/init.recovery.qcom.rc:$(TARGET_COPY_OUT_RECOVERY)/root/init.recovery.qcom.rc \
    device/sony/pdx256/init/pdx256-start.rc:$(TARGET_COPY_OUT_RECOVERY)/root/init.recovery.usb.rc \
    device/sony/pdx256/init/twrp.flags:$(TARGET_COPY_OUT_RECOVERY)/root/system/etc/twrp.flags

PRODUCT_VENDOR_PROPERTIES += \
    ro.recovery.usb.vid=18D1 \
    ro.recovery.usb.adb.pid=D001 \
    ro.recovery.usb.fastboot.pid=4EE0
''' + SLOT_MK

FSTAB = r'''# Recovery fstab v2 for XQ-FS72. Stage 1.
# The seven logical partitions stay read-only without journal replay.
system       /system       ext4 ro,noload wait,slotselect,avb=vbmeta_system,logical
system_ext   /system_ext   ext4 ro,noload wait,slotselect,avb=vbmeta_system,logical
product      /product      ext4 ro,noload wait,slotselect,avb=vbmeta_system,logical
vendor       /vendor       ext4 ro,noload wait,slotselect,avb=vbmeta,logical
vendor_dlkm  /vendor_dlkm  ext4 ro,noload wait,slotselect,avb=vbmeta,logical
system_dlkm  /system_dlkm  ext4 ro,noload wait,slotselect,avb=vbmeta,logical
odm          /odm          ext4 ro,noload wait,slotselect,avb=vbmeta,logical

# Devices and mount options as in the firmware's own tables. Data carries the
# options of the running system, so a format here matches what it expects.
/dev/block/bootdevice/by-name/metadata /metadata f2fs noatime,nosuid,nodev,discard wait,check,formattable,first_stage_mount
/dev/block/bootdevice/by-name/userdata /data f2fs noatime,nosuid,nodev,discard,reserve_root=32768,resgid=1065,fsync_mode=nobarrier,inlinecrypt latemount,wait,check,formattable,fileencryption=aes-256-xts:aes-256-cts:v2+inlinecrypt_optimized+wrappedkey_v0,keydirectory=/metadata/vold/metadata_encryption,metadata_encryption=aes-256-xts:wrappedkey_v0,quota,reservedsize=128M,sysfs_path=/sys/devices/platform/soc/1d84000.ufshc,checkpoint=fs
/dev/block/bootdevice/by-name/misc /misc emmc defaults defaults
'''

# TeamWin's own table: image targets of the running slot, and the SD card. The
# text stands here because TeamWin's reader of this file knows no comments.
# Metadata holds the only key of the data. Its row takes it off the Advanced
# Wipe page; Format Data still renews it.
FLAGS = r'''/metadata       f2fs  /dev/block/bootdevice/by-name/metadata       flags=wipeingui=0
/boot           emmc  /dev/block/bootdevice/by-name/boot           flags=slotselect;display="Boot";backup=1;flashimg=1
/init_boot      emmc  /dev/block/bootdevice/by-name/init_boot      flags=slotselect;display="Init Boot";backup=1;flashimg=1
/vendor_boot    emmc  /dev/block/bootdevice/by-name/vendor_boot    flags=slotselect;display="Vendor Boot";backup=1;flashimg=1
/dtbo           emmc  /dev/block/bootdevice/by-name/dtbo           flags=slotselect;display="DTBO";backup=1;flashimg=1
/recovery       emmc  /dev/block/bootdevice/by-name/recovery       flags=slotselect;display="Recovery";backup=1;flashimg=1
/vbmeta         emmc  /dev/block/bootdevice/by-name/vbmeta         flags=slotselect;display="VBMeta";backup=1;flashimg=1
/vbmeta_system  emmc  /dev/block/bootdevice/by-name/vbmeta_system  flags=slotselect;display="VBMeta System";backup=1;flashimg=1
/external_sd    auto  /dev/block/mmcblk1p1 /dev/block/mmcblk1      flags=display="MicroSD";storage;wipeingui;removable
'''

# TeamWin's build copies the system's service manager into the recovery. That
# program names its loader as /system/bin/bootstrap/linker64, a path that
# exists in a running Android and not in a recovery, so it never started, and
# the fastboot mode waits for it without end.
LOADER_WANTED = '/system/bin/bootstrap/linker64'
LOADER_HAVE = '/system/bin/linker64'
LOADER_RC = f'''
# The service manager in this image names its loader as
# {LOADER_WANTED}. The recovery's own loader serves.
on early-init
    mkdir /system/bin/bootstrap 0755 root root
    symlink {LOADER_HAVE} {LOADER_WANTED}
'''

# Nothing in a recovery lowers the processor frequency. Both policies of this
# phone sat at their top step (3532800 and 4320000 kHz, governor performance)
# with the recovery idle, the cores at 82 to 93 degrees and the board sensors
# above 70. Limited by hand to 1500000 kHz, the cores read 45 to 46 degrees
# three minutes later. The script sets that limit on every policy it finds.
CPU_LIMIT = 1500000
CPU_SH = r'''#!/system/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Limits the frequency of every processor policy in the recovery. Started by
# init. It repeats for a while, because the frequency driver may appear after
# init has started this script.
LIMIT=__LIMIT__
SYS=${PDX256_SYS:-/sys}
LOG=${PDX256_LOG:-/dev/kmsg}
PAUSES=${PDX256_PAUSES:-0 2 5 10 20}

limit() {
    for policy in "$SYS"/devices/system/cpu/cpufreq/policy*; do
        [ -f "$policy/scaling_max_freq" ] || continue
        was=$(cat "$policy/scaling_max_freq" 2>/dev/null)
        [ -n "$was" ] && [ "$was" -le "$LIMIT" ] 2>/dev/null && continue
        echo "$LIMIT" > "$policy/scaling_max_freq" 2>/dev/null
        now=$(cat "$policy/scaling_max_freq" 2>/dev/null)
        echo "pdx256: ${policy##*/} limited to $now kHz, was $was" > "$LOG" 2>/dev/null
    done
}

for pause in $PAUSES; do
    sleep "$pause"
    limit
done
exit 0
'''.replace('__LIMIT__', str(CPU_LIMIT))
CPU_RC = '''
# Limits the processor frequency. See pdx256-cpu.sh.
service pdx256-cpu /system/bin/sh /system/bin/pdx256-cpu.sh
    user root
    group root
    seclabel u:r:su:s0
    disabled
    oneshot

on init
    start pdx256-cpu
'''
CPU_MK = (' \\\n    device/sony/pdx256/init/pdx256-cpu.sh:'
          '$(TARGET_COPY_OUT_RECOVERY)/root/system/bin/pdx256-cpu.sh')

# init starts the recovery as soon as the first storage node exists, while the
# nodes of more than a hundred partitions are still being made. The recovery
# looks for super once. In the recorded start of OrangeFox it was not there yet,
# so system, vendor and the other five were missing for the whole session.
# "on fs" is over before init starts the recovery. The paths have to be these:
# init.recovery.qcom.rc makes /dev/block/bootdevice later, in its own "on fs".
STORAGE_RC = '''
# The recovery reads its partitions once. Start it when their nodes are there.
on fs
    wait /dev/block/by-name/super 10
    wait /dev/block/by-name/userdata 10
'''

# Installed as init.recovery.usb.rc, which TeamWin's init.rc imports and which
# is otherwise empty in this tree.
ENFORCE_RC = r'''# SPDX-License-Identifier: Apache-2.0
# pdx256 start-up additions.
#
# The kernel and the vendor's SELinux labels come from the phone, not from
# this image. The policy built here has no label for the display node
# /dev/dri/card0, so the recovery may not open it, and it forbids init to
# write unlabelled sysfs files, so the USB controller is never switched to
# device mode and the backlight is never set. Until the image carries its own
# labels and rules, enforcement is switched off when the session starts.
# This works in a userdebug build only, where init may start the su domain.
on early-init
    exec u:r:su:s0 root root -- /system/bin/setenforce 0
    write /dev/kmsg "pdx256: SELinux enforcement off for this recovery session"
'''
START_RC = ENFORCE_RC + STORAGE_RC + LOADER_RC + CPU_RC

# --- the self-reporting variant ------------------------------------------
# A recovery that does not come up leaves nothing to read: no screen, no ADB,
# and the forced restart that ends the hang wipes the kernel's log memory.
# The diagnostic variant adds a reporter that clears a standing "start
# recovery" request, so that any restart leads to Android, and writes what
# it sees to the kernel log and, if a card is in the phone, to the card.
# It never restarts the phone by itself.
DIAG_TIMES = (20, 60)
DIAG_RESULT = 'twrp-s1-diag-recovery.img'
DIAG_RC = START_RC + r'''
# pdx256 diagnostic variant.
on early-init
    write /proc/sys/kernel/printk_devkmsg on
    # Every SELinux denial is wanted in the kernel log, not the first few.
    write /proc/sys/kernel/printk_ratelimit 0
    write /dev/kmsg "pdx256-diag: early-init"

on init
    write /dev/kmsg "pdx256-diag: init"
    start pdx256-diag

on fs
    write /dev/kmsg "pdx256-diag: fs"

on boot
    write /dev/kmsg "pdx256-diag: boot"

service pdx256-diag /system/bin/sh /system/bin/pdx256-diag.sh
    user root
    group root
    seclabel u:r:su:s0
    disabled
    oneshot
'''
DIAG_SH = r'''#!/system/bin/sh
# SPDX-License-Identifier: Apache-2.0
# pdx256 diagnostic variant: clear a standing recovery request, then report.
log() { echo "pdx256-diag: $*" > /dev/kmsg; }
each() { cut -c1-300 | while IFS= read -r line; do echo "$1 $line"; done; }
echo on > /proc/sys/kernel/printk_devkmsg 2>/dev/null
log "reporter started, enforce [$(getenforce 2>&1)]"

# A standing request to start recovery would bring the phone straight back
# here after every restart. Clear the command word, as a working recovery does.
misc=/dev/block/bootdevice/by-name/misc
n=0
while [ ! -e $misc ] && [ $n -lt 10 ]; do sleep 1; n=$((n + 1)); done
if [ -e $misc ]; then
    word=$(dd if=$misc bs=32 count=1 2>/dev/null | tr -d '\000')
    log "misc command [$word]"
    case "$word" in
    boot-recovery*)
        dd if=/dev/zero of=$misc bs=32 count=1 conv=notrunc 2>/dev/null
        log "misc command cleared, result $?" ;;
    esac
else
    log "no $misc after ${n}s"
fi

report() {
    echo "report $1 at $(cut -d' ' -f1 /proc/uptime)s"
    echo "enforce [$(getenforce 2>&1)] slot [$(getprop ro.boot.slot_suffix)] hardware [$(getprop ro.hardware)]"
    getprop 2>&1 | grep -E 'init\.svc\.|sys\.usb\.|ro\.boot\.usb|ro\.boot\.bootdevice|twrp|ro\.bootmode' | each prop
    ps -A -o PID,PPID,S,NAME 2>&1 | grep -vE ' \[|kworker' | each ps
    ls /sys/class/udc 2>&1 | each udc
    cat /config/usb_gadget/g1/UDC 2>&1 | each gadget
    ls /dev/dri /dev/input /sys/class/backlight 2>&1 | each dev
    ls -l /dev/block/bootdevice 2>&1 | each bootdevice
    lsmod 2>/dev/null | wc -l | each modules
    tail -n 80 /tmp/recovery.log 2>&1 | each rlog
    logcat -d -b all -t 60 2>&1 | each logcat
    dmesg 2>&1 | grep -v 'pdx256-diag' \
        | grep -iE 'init:|selinux|avc:|recovery|adbd|ueventd|dwc3|udc|gadget|drm|panel|touch|denied|unable|fail|error' \
        | tail -n 200 | each k
    echo "report $1 ends"
}

# To the card if one is in the phone: the report, the whole kernel log and
# the recovery's own log. TeamWin may have mounted the card already.
card() {
    dir=/external_sd
    own=0
    if ! grep -q " $dir " /proc/mounts; then
        dir=/tmp/pdx256-card
        mkdir -p $dir
        for kind in exfat vfat; do
            mount -t $kind /dev/block/mmcblk1p1 $dir 2>/dev/null && own=1 && break
        done
        [ $own = 1 ] || { log "no card mounted"; return; }
    fi
    cp /tmp/pdx256-report-$1.txt $dir/pdx256-report-$1.txt
    dmesg > $dir/pdx256-dmesg-$1.txt 2>&1
    cp /tmp/recovery.log $dir/pdx256-recovery-log-$1.txt 2>/dev/null
    sync
    [ $own = 1 ] && umount $dir
    log "report $1 written to the card"
}

last=0
for at in __TIMES__; do
    sleep $((at - last))
    last=$at
    report $at > /tmp/pdx256-report-$at.txt 2>&1
    while IFS= read -r line; do log "$line"; done < /tmp/pdx256-report-$at.txt
    card $at
done
exit 0
'''.replace('__TIMES__', ' '.join(str(t) for t in DIAG_TIMES))
_START_LINE = ('device/sony/pdx256/init/pdx256-start.rc:'
               '$(TARGET_COPY_OUT_RECOVERY)/root/init.recovery.usb.rc')
_FLAGS_LINE = ('device/sony/pdx256/init/twrp.flags:'
               '$(TARGET_COPY_OUT_RECOVERY)/root/system/etc/twrp.flags')
assert DEVICE_MK.count(_FLAGS_LINE + '\n') == 1
# The recovery's log service asks for the task profile SCHED_SP_BACKGROUND at
# start and ends itself when /etc/task_profiles.json is not there. TeamWin
# copies that file only under a name for one API level. With the file in
# place the profile loads; the parts of it that name a control group the
# recovery does not have are left out by the library with a warning.
PROFILES = 'system/core/libprocessgroup/profiles/task_profiles.json'
PROFILES_MK = (f' \\\n    {PROFILES}:'
               '$(TARGET_COPY_OUT_RECOVERY)/root/system/etc/task_profiles.json')
DEVICE_MK = DEVICE_MK.replace(_FLAGS_LINE + '\n', _FLAGS_LINE + CPU_MK + PROFILES_MK + '\n')
DIAG_MK = DEVICE_MK.replace(_START_LINE, (
    'device/sony/pdx256/init/pdx256-diag.rc:'
    '$(TARGET_COPY_OUT_RECOVERY)/root/init.recovery.usb.rc \\\n'
    '    device/sony/pdx256/init/pdx256-diag.sh:'
    '$(TARGET_COPY_OUT_RECOVERY)/root/system/bin/pdx256-diag.sh'))
assert DIAG_MK != DEVICE_MK
# Files that exist only in the diagnostic variant.
DIAG = {'init/pdx256-diag.rc': DIAG_RC, 'init/pdx256-diag.sh': DIAG_SH}
# What earlier versions of this tool wrote. Replaced freely.
PRIOR = {'BoardConfig.mk': ('0699c4ea874a50a13481f59cc86ec6294ef73d1d00f2936102e5ec5d337b5508',
                            '1f7d45ac31a70332dbfb956eda7c8e4b751612c8fc6fb610403f9616dec1d3ee',
                            '9057acd739ebd3a77838981d3076eb27679edc86c97f646bc364b1fbcaf18cde',
                            '00e6ec377972e01e1835de862eb5fee461e2449bca6118f60b1ef52d6b39379c',
                            'ce3b778bb045a143004ab633fd68c64454a404e418dca0e812937b099ce3adf8'),
         'device.mk': ('36e91866c6fe9a762eca6bb66c16b63055671ab2f2819c3b224e3032c1a3dccb',
                       'd5dec4e844ba0a7dc025fcef85a0d5087b5580901a9201b038b59feed570d997',
                       'ff2c33a5fe6b76a456d35c14e7608696a55c0127aefc520e2874aa901ce2eb70',
                       '715b6419626327606f37d0bf34cb0d9effb506513c394b85a602aa09eaf56e84',
                       '5bd01443dbb784832b2a2aeeaac2b04dc952342ded53d6d74ec45ba5657d7c52',
                       '7e73fc2dea9386b9528eb6689e7ff3a35ee0296077e120a8df546c75072c7ac7',
                       '7eb0db5276c32e793597f47080a0179f2e783727fda31b6cf3384e46df9f5443'),
         'init/pdx256-start.rc': ('2dd92d92c06c42acdfd10120d1b3ee1a6e87040763fb5189f0117cfeed4e4bdf',
                                  'ef3dadc1d9c30f3284b83c5f2790ccc84992c966bcf04763f70f2de22171be9c',
                                  'ddb6e54ee2954df54612f239224b86909c9106a6378e6c037fc2d8b569ea0f40'),
         'init/twrp.flags': ('7dc8f2e7fa4871f4496a8a9282cabd28d6465ac679b25cf72d5b9e155b4bf93f',)}

NEW = {'BoardConfig.mk': BOARD, 'device.mk': DEVICE_MK,
       'init/recovery.fstab': FSTAB, 'init/twrp.flags': FLAGS,
       'init/pdx256-start.rc': START_RC, 'init/pdx256-cpu.sh': CPU_SH,
       'slots/Android.bp': SLOT_BP, 'slots/BootControl.cpp': SLOT_CPP}
# In the image: the path inside the ramdisk and the text it must hold.
PLACED = {'system/etc/recovery.fstab': FSTAB, 'system/etc/twrp.flags': FLAGS}
PROGRAMS = ('recovery', 'adbd', 'fastbootd', 'make_f2fs', 'logcat', 'sh', 'servicemanager')
LIBRARIES = ('system/lib64', 'vendor/lib64', 'vendor/lib64/hw')
BATTERY_MARK = b'TW_NO_BATT_PERCENT := true'


# --- OrangeFox --------------------------------------------------------------
# The second tree: OrangeFox fox_14.1. Its recovery is TeamWin's with its own
# interface and additions, so the device files carry over and these things
# differ. They are swapped in by orangefox() below while a command runs on
# that tree.
#
# 1. The board file gets OrangeFox's settings at its end.
# 2. OrangeFox's interface asks the display code one question TeamWin's does
#    not, so the pinned resources.cpp gets the answer added.
# 3. Three places in its interface write the size of a pointer where the
#    size of the structure belongs. The pinned renderer checks that field
#    and draws nothing for a surface that fails it.
# 4. The fastboot mode already releases the running slot's logical
#    partitions, in other words than TeamWin's; the other slot's are added.
# 5. Two entries are taken off its Install Image page, see FOX_DATA.
# 6. Five fonts get the content of a free one, see FOX_FONTS.
FOX_SIGN = 'bootable/recovery/orangefox.mk'
FOX_WORK = 'pdx256-fox-s1'
FOX_OUT = 'out-pdx256-fox'
FOX_RESULT = 'fox-s1-recovery.img'
FOX_DIAG_RESULT = 'fox-s1-diag-recovery.img'
FOX_SETTINGS = (('FOX_DISABLE_UPDATEZIP', '1'), ('FOX_DELETE_INITD_ADDON', '1'),
                ('FOX_BUILD_DEVICE', 'pdx256'), ('FOX_BUILD_TYPE', 'Unofficial'),
                ('FOX_VIRTUAL_AB_DEVICE', '1'), ('FOX_AB_DEVICE', '1'),
                ('OF_AB_DEVICE_WITH_RECOVERY_PARTITION', '1'),
                ('OF_DISABLE_MIUI_SPECIFIC_FEATURES', '1'),
                ('OF_DONT_PATCH_ON_FRESH_INSTALLATION', '1'),
                # "Flash current OrangeFox" writes the recovery of the other slot, which may be the last
                # one of Sony's. TW_NO_FLASH_CURRENT_TWRP does not reach it: OrangeFox reads that too late.
                ('OF_NO_REFLASH_CURRENT_ORANGEFOX', '1'),
                # A request to erase the phone formats the data. See WIPE_NEW.
                ('OF_VAB_ORS_WIPE_DATA_IS_FORMAT', '1'),
                # Its Magisk page needs a file that only OrangeFox's own installer zip brings.
                ('FOX_DELETE_MAGISK_ADDON', '1'),
                # Shown behind OrangeFox's version, like TW_DEVICE_VERSION in TeamWin.
                ('FOX_MAINTAINER_PATCH_VERSION', BUILD))
FOX_BOARD = (BOARD + '\n# OrangeFox. Its packaging script gets the same settings from recovery_stage1.py.\n'
             + ''.join(f'{name} := {value}\n' for name, value in FOX_SETTINGS))
# What earlier versions of this tool wrote into the OrangeFox tree.
FOX_PRIOR = {'BoardConfig.mk': ('a6923b470d8ff3ab1bd2bc87bb4e6d8ef6d1bfcf2e1f9a51d5371e635a169d69',
                                '492eb505bdcd5a94e6b71560bf836024abafe22eab3a8a241b9c3ff3336326c1'),
             'init/pdx256-start.rc': PRIOR['init/pdx256-start.rc'][-1:],
             'init/twrp.flags': PRIOR['init/twrp.flags']}
FOX_BEFORE = dict(BEFORE, **{
    'BoardConfig.mk': '4218327b4955576e1dabfc4043d55303298d128c976efb2592f2e139722ce51b'})
FOX_RES = 'resources.cpp'
FOX_RES_ADD = '''
// pdx256: OrangeFox's interface asks which pixel order the surfaces it makes
// itself should carry. This renderer draws RGBA and RGBX surfaces only.
int res_get_pixel_format(void) {
    return GGL_PIXEL_FORMAT_RGBA_8888;
}
'''
FOX_RES_WANT = 'ff60fd719d1aa1d802b22b13340f83d1fac24fa2d78e4ea41a08ceaafb3ef118'
FOX_SPLASH = '1d3f9f9ac68442130d44293324a8d4c79213a9d4674259bbc472adcd7ece073c'
FOX_SIZE_OLD = 'surface->version = sizeof(surface);'
FOX_SIZE_NEW = "surface->version = sizeof(*surface);  // pdx256: the structure's size"
FOX_SIZE_FILES = ('bootable/recovery/gui/nanosvg.cpp', 'bootable/recovery/gui/resources.cpp',
                  'bootable/recovery/gui/scrolllist.cpp')
# 6. OrangeFox's packaging script (vendor/recovery) runs twice inside the
#    build and takes its settings and its output folder from a file that
#    OrangeFox's own "lunch" leaves in /tmp. The build's sandbox hands the
#    script almost none of the environment, so without the file the script
#    sees no settings and an empty output folder, and tries to put its copy
#    of the image in "/". This tool starts the build without "lunch", so it
#    writes the file itself. The script deletes it when it has finished.
FOX_ENV = '/tmp/pdx256/fox_env.sh'

# 5. Two functions of the bundled encryption library are written in the form
#    C had before prototypes, which the tree's compiler refuses. They get
#    prototypes; nothing else about them changes.
FOX_RAND_C = 'bootable/recovery/openaes/src/isaac/rand.c'
FOX_RAND_H = 'bootable/recovery/openaes/src/isaac/rand.h'
FOX_RAND = {
    FOX_RAND_C: (('void     isaac(ctx)\nrandctx *ctx;\n{',
                  'void     isaac(randctx *ctx)  /* pdx256: with a prototype */\n{'),
                 ('void randinit(ctx, flag)\nrandctx *ctx;\nword     flag;\n{',
                  'void randinit(randctx *ctx, word flag)  /* pdx256: with a prototype */\n{')),
    FOX_RAND_H: (('void randinit(/*_ randctx *r, word flag _*/);',
                  'void randinit(randctx *r, word flag);  /* pdx256: with a prototype */'),
                 ('void isaac(/*_ randctx *r _*/);',
                  'void isaac(randctx *r);  /* pdx256: with a prototype */')),
}
# OrangeFox has magiskboot, so its Install Image page offers "Install Recovery Ramdisk" and "Install
# Ramdisk". Both write the recovery of both slots, and the other one may be the last good one. "Recovery"
# on the same page writes the running slot only. TeamWin's image has no magiskboot and offers neither.
FOX_DATA = 'bootable/recovery/data.cpp'
FOX_REPACK_OLD = '\t\tmConst.SetValue("tw_has_repack_tools", "1");\n'
FOX_REPACK_NEW = '''\t{\t// pdx256: it would write the recovery of both slots.
\t\tLOGINFO("pdx256: Install Ramdisk is not offered\\n");
\t\tmConst.SetValue("tw_has_repack_tools", "0");
\t}
'''
FOX_REPACK_MARK = b'pdx256: Install Ramdisk is not offered'

# Google Sans, Euclid Flex and Chococooky may not be passed on: their own licence texts forbid it.
# Pages and settings of OrangeFox name the files, so they stay, with the free Inter Display inside.
FONTS = 'bootable/recovery/gui/theme/common/fonts'
FOX_FONTS = {'GoogleSans-Medium.ttf': 'InterDisplay-Medium.ttf', 'GoogleSans-Regular.ttf': 'InterDisplay-Regular.ttf',
             'EuclidFlex-Medium.ttf': 'InterDisplay-Medium.ttf', 'EuclidFlex-Regular.ttf': 'InterDisplay-Regular.ttf',
             'Chococooky.ttf': 'InterDisplay-Regular.ttf'}

FOX_ENTRY_OLD = '''		if (android::base::GetBoolProperty("ro.boot.dynamic_partitions", false)) {
			PartitionManager.Unmap_Super_Devices();
		}
'''
FOX_ENTRY_NEW = '''		// pdx256: OrangeFox releases the running slot's logical partitions
		// here. Both signs of dynamic partitions count on this phone.
		if (android::base::GetBoolProperty("ro.boot.dynamic_partitions", false)
				|| android::base::GetBoolProperty("ro.virtual_ab.enabled", false)) {
			LOGINFO("pdx256: logical partitions released for the fastboot mode\\n");
			PartitionManager.Unmap_Super_Devices();
		}
		// pdx256: the other slot's were mapped at start as well, and those
		// keep super itself taken. Release whatever carries a slot suffix.
		{
			std::vector<std::string> mapped;
			if (DIR* folder = opendir("/dev/block/mapper")) {
				while (struct dirent* entry = readdir(folder)) {
					std::string name = entry->d_name;
					if (android::base::EndsWith(name, "_a") || android::base::EndsWith(name, "_b"))
						mapped.push_back(name);
				}
				closedir(folder);
			}
			for (const auto& name : mapped) {
				bool gone = android::fs_mgr::DestroyLogicalPartition(name);
				LOGINFO("pdx256: released %s: %s\\n", name.c_str(), gone ? "yes" : "no");
			}
		}
'''


def orangefox(out=None):
    """The names this tool uses, as they are for the OrangeFox tree."""
    patches = dict(SHARED, **{
        TEAMWIN: ((FOX_ENTRY_OLD, FOX_ENTRY_NEW), (TEAMWIN_HEAD_OLD, TEAMWIN_HEAD_NEW)),
        FOX_DATA: ((FOX_REPACK_OLD, FOX_REPACK_NEW),)})
    for name in FOX_SIZE_FILES:
        patches[name] = ((FOX_SIZE_OLD, FOX_SIZE_NEW),)
    patches.update(FOX_RAND)
    return dict(
        WORK=FOX_WORK, OUT=out or FOX_OUT, RESULT=FOX_RESULT, DIAG_RESULT=FOX_DIAG_RESULT,
        BEFORE=FOX_BEFORE, PRIOR=FOX_PRIOR, NEW=dict(NEW, **{'BoardConfig.mk': FOX_BOARD}),
        PATCHES=patches, PATCHES_PRIOR={},
        DISPLAY_ADD={FOX_RES: FOX_RES_ADD}, DISPLAY_WANT={FOX_RES: FOX_RES_WANT},
        # OrangeFox's own splash page stays as it is.
        SPLASH_PINNED=FOX_SPLASH, SPLASH_FIXED=FOX_SPLASH, SPLASH_FIX=(),
        COPIES={f'{FONTS}/{name}': f'{FONTS}/{source}' for name, source in FOX_FONTS.items()},
        ENV_EXTRA=dict(FOX_SETTINGS), ENV_FILE=FOX_ENV)


def is_orangefox(tree):
    return (Path(tree).expanduser() / FOX_SIGN).is_file()


def build_folders(tree):
    """Build folders of this device that are already in the tree."""
    tree = Path(tree).expanduser()
    return sorted(path.name for path in tree.glob('out*') if (path / PRODUCT).is_dir())


class Stop(Exception):
    pass


def need(ok, text):
    if not ok:
        raise Stop(text)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    return sha(path.read_bytes()) if path.is_file() else None



def rewrite(blob, fixes, label):
    text = blob.decode()
    for old, new in fixes:
        need(text.count(old) == 1, f'{label}: a place to change was not found exactly once')
        text = text.replace(old, new)
    return text.encode()


# Text added to the end of a pinned display source, and what such a source
# reads as once it is in the tree. Empty for TeamWin's tree.
DISPLAY_ADD = {}
DISPLAY_WANT = {}


def display_text(name, blob):
    """What goes into the tree for one pinned display source."""
    made = rewrite(blob, DRM_FIX, DRM) if name == DRM else blob
    return made + DISPLAY_ADD.get(name, '').encode()


def display_want(name):
    return DISPLAY_WANT.get(name) or (DRM_FIXED if name == DRM else DISPLAY[name])


def say(text=''):
    print(text, flush=True)


def publish(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.new')
    temp.write_bytes(data)
    if path.is_file():
        # Some of TeamWin's sources are marked as programs. Without the mark git takes them for
        # changed, even after "undo", and a sync that brings a newer one of them stops.
        shutil.copymode(path, temp)
    os.replace(temp, path)


class Place:
    """The recovery tree, the display sources and the work folder."""

    def __init__(self, tree, display=None, work=None):
        self.tree = Path(tree).expanduser().resolve()
        base = self.tree.parent
        self.display = Path(display).expanduser().resolve() if display else base / OVERLAY
        self.work = Path(work).expanduser().resolve() if work else base / WORK
        self.device = self.tree / DEVICE
        self.minui = self.tree / MINUI
        self.saved = self.work / 'saved'
        self.image = self.tree / OUT / PRODUCT / 'recovery.img'

    def check(self):
        need((self.tree / 'build/soong/soong_ui.bash').is_file(),
             f'No Android build tree at {self.tree}')
        need(self.device.is_dir(), f'No {DEVICE} in the tree')
        need(self.minui.is_dir(), f'No {MINUI} in the tree')

    def state(self):
        """Per file: 'stage1', 'diag', 'before', 'prior', 'absent' or 'other'.

        'prior' is what an earlier version of this tool wrote."""
        result = {}
        for name, text in NEW.items():
            got = digest(self.device / name)
            result[DEVICE + '/' + name] = (
                'absent' if got is None else 'stage1' if got == sha(text.encode())
                else 'diag' if name == 'device.mk' and got == sha(DIAG_MK.encode())
                else 'before' if got == BEFORE.get(name)
                else 'prior' if got in PRIOR.get(name, ()) else 'other')
        for name, text in DIAG.items():
            got = digest(self.device / name)
            result[DEVICE + '/' + name] = (
                'absent' if got is None else 'diag' if got == sha(text.encode()) else 'prior')
        for name, pinned in DISPLAY.items():
            got = digest(self.minui / name)
            result[MINUI + '/' + name] = (
                'absent' if got is None else 'stage1' if got == display_want(name)
                else 'prior' if got == pinned else 'other')
        got = digest(self.tree / SPLASH)
        result[SPLASH] = ('absent' if got is None else 'stage1' if got == SPLASH_FIXED
                          else 'before' if got == SPLASH_PINNED else 'other')
        for name in PATCHES:
            source = self.tree / name
            result[name] = patch_state(name, source.read_bytes() if source.is_file() else None)
        for name, source in COPIES.items():
            got = digest(self.tree / name)
            if got is not None:         # a tree without the file needs nothing in its place
                result[name] = 'stage1' if got == digest(self.tree / source) else 'before'
        return result

    def variant(self):
        """'stage1', 'diag' or None when neither is completely in the tree."""
        state = self.state()
        extra = {DEVICE + '/' + name for name in DIAG}
        made = DEVICE + '/device.mk'
        rest = all(value == 'stage1' for name, value in state.items()
                   if name != made and name not in extra)
        if rest and state[made] == 'stage1' and all(state[n] == 'absent' for n in extra):
            return 'stage1'
        if rest and state[made] == 'diag' and all(state[n] == 'diag' for n in extra):
            return 'diag'
        return None

    def applied(self):
        return self.variant() is not None


def apply(place, force=False, diag=False):
    place.check()
    state = place.state()
    wanted = 'diag' if diag else 'stage1'
    if place.variant() == wanted:
        say('Already applied. Nothing to do.')
        return
    for name, want in DISPLAY.items():
        need(state[MINUI + '/' + name] == 'stage1' or digest(place.display / name) == want,
             f'{place.display / name} is missing or is another version of the display port.\n'
             'Nothing was changed.')
    need(state[SPLASH] in ('before', 'stage1'),
         f'{place.tree / SPLASH} is missing or is another version of TeamWin\'s splash page.\n'
         'Nothing was changed.')
    need((place.tree / PROFILES).is_file(),
         f'{place.tree / PROFILES} is not in the tree.\n'
         'The build copies it into the recovery. Nothing was changed.')
    for name in PROPLIB_SOURCES:
        need((place.tree / name).is_file(),
             f'{place.tree / name} is not in the tree.\n'
             'The build needs TeamWin\'s property library from there. Nothing was changed.')
    for name in PATCHES:
        need(state[name] in ('before', 'stage1', 'prior'),
             f'{place.tree / name} is missing or does not have the lines\n'
             'this tool changes in the form it expects. Nothing was changed.')
    for name, source in COPIES.items():
        need(name not in state or (place.tree / source).is_file(),
             f'{place.tree / source} is not in the tree.\n'
             f'It takes the place of {Path(name).name}, which may not be passed on. Nothing was changed.')
    strange = [name for name, value in state.items()
               if value == 'other' and name.startswith(DEVICE)]
    need(force or not strange,
         'These device files are neither the earlier ones nor stage 1:\n  '
         + '\n  '.join(strange) + '\nNothing was changed. Use --force to save and replace them.')
    # Save first. An earlier saved copy is the original and is never replaced.
    record = place.work / 'saved.json'
    if not record.exists():
        listing = {}
        for name in NEW:
            source = place.device / name
            listing[DEVICE + '/' + name] = digest(source)
            if source.is_file():
                publish(place.saved / DEVICE / name, source.read_bytes())
        for name in DISPLAY:
            source = place.minui / name
            listing[MINUI + '/' + name] = digest(source)
            if source.is_file():
                publish(place.saved / MINUI / name, source.read_bytes())
        if place.image.is_file():
            listing['earlier recovery.img'] = digest(place.image)
            shutil.copyfile(place.image, place.saved / 'earlier-recovery.img')
        publish(record, (json.dumps(listing, indent=1, sort_keys=True) + '\n').encode())
        say(f'Saved the current files to {place.saved}')
    # Files that joined later are added to the saved list once: a copy of
    # somebody else's file, or the note that there was none.
    listing = json.loads(record.read_text())
    for name in NEW:
        key = DEVICE + '/' + name
        if key in listing:
            continue
        source = place.device / name
        if state[key] in ('before', 'other') and source.is_file():
            publish(place.saved / key, source.read_bytes())
            listing[key] = digest(source)
        else:
            listing[key] = None
        publish(record, (json.dumps(listing, indent=1, sort_keys=True) + '\n').encode())
    for name in DISPLAY:        # a newer revision of the tree's own display files
        key, source = MINUI + '/' + name, place.minui / name
        if state[key] == 'other' and listing.get(key) != digest(source):
            publish(place.saved / key, source.read_bytes())
            listing[key] = digest(source)
            publish(record, (json.dumps(listing, indent=1, sort_keys=True) + '\n').encode())
    if SPLASH not in listing and state[SPLASH] == 'before':
        original = (place.tree / SPLASH).read_bytes()
        publish(place.saved / SPLASH, original)
        listing[SPLASH] = sha(original)
        publish(record, (json.dumps(listing, indent=1, sort_keys=True) + '\n').encode())
    for name in PATCHES:
        if state[name] == 'stage1':
            continue
        original = (place.tree / name).read_bytes()
        # 'before' has none of our text in it, so it is the file to give back, also when
        # an older revision of it was saved before the tree was synced.
        if state[name] == 'before' and listing.get(name) != sha(original):
            publish(place.saved / name, original)
            listing[name] = sha(original)
            publish(record, (json.dumps(listing, indent=1, sort_keys=True) + '\n').encode())
        made = patch_text(name, original)
        need(patch_state(name, made) == 'stage1', f'{name} did not come out as expected')
        publish(place.tree / name, made)
    for name, source in COPIES.items():
        if state.get(name) != 'before':
            continue
        original = (place.tree / name).read_bytes()
        if listing.get(name) != sha(original):
            publish(place.saved / name, original)
            listing[name] = sha(original)
            publish(record, (json.dumps(listing, indent=1, sort_keys=True) + '\n').encode())
        publish(place.tree / name, (place.tree / source).read_bytes())
    if state[SPLASH] == 'before':
        made = rewrite((place.tree / SPLASH).read_bytes(), SPLASH_FIX, 'splash.xml')
        need(sha(made) == SPLASH_FIXED, 'splash.xml did not come out as expected')
        publish(place.tree / SPLASH, made)
    for name, text in NEW.items():
        publish(place.device / name, (DIAG_MK if diag and name == 'device.mk' else text).encode())
    for name, text in DIAG.items():
        if diag:
            publish(place.device / name, text.encode())
        elif (place.device / name).is_file():
            (place.device / name).unlink()
    for name in DISPLAY:
        if state[MINUI + '/' + name] == 'stage1':
            continue
        made = display_text(name, (place.display / name).read_bytes())
        need(sha(made) == display_want(name), f'{name} did not come out as expected')
        publish(place.minui / name, made)
    need(place.variant() == wanted, 'The files do not read back as written')
    if diag:
        say('Applied the DIAGNOSTIC variant: the stage 1 files and a reporter.')
    else:
        say(f'Applied: {len(NEW)} device files and {len(DISPLAY)} display files.')
    say('Next: build')


def undo(place):
    place.check()
    record = place.work / 'saved.json'
    need(record.is_file(), 'Nothing was saved, so there is nothing to put back')
    listing = json.loads(record.read_text())
    for name, want in listing.items():
        if name.startswith('earlier'):
            continue
        target = place.tree / name
        if want is None:
            if target.is_file():
                target.unlink()
            continue
        data = (place.saved / name).read_bytes()
        need(sha(data) == want, f'The saved copy of {name} has changed')
        publish(target, data)
    for name in DIAG:
        if (place.device / name).is_file():
            (place.device / name).unlink()
    for name in NEW:        # files of this tool that were never in the saved list
        if DEVICE + '/' + name not in listing and (place.device / name).is_file():
            (place.device / name).unlink()
    folder = place.device / 'slots'
    if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
    copy = place.tree / OUT / PRODUCT / 'recovery/root/twres/splash.xml'
    if copy.is_file() and SPLASH_MARK in copy.read_bytes():
        data = copy.read_bytes()
        for old, new in SPLASH_FIX:
            data = data.replace(new.encode(), old.encode())
        publish(copy, data)
    say('The saved device and display files are back in the tree.')


# --- reading a recovery image -------------------------------------------

def lz4_block(src):
    out = bytearray()
    i, n = 0, len(src)
    while i < n:
        token = src[i]
        i += 1
        count = token >> 4
        if count == 15:
            while True:
                byte = src[i]
                i += 1
                count += byte
                if byte != 255:
                    break
        need(i + count <= n, 'Damaged LZ4 block')
        out += src[i:i + count]
        i += count
        if i >= n:
            break
        offset = src[i] | src[i + 1] << 8
        i += 2
        need(0 < offset <= len(out), 'Damaged LZ4 block')
        count = token & 15
        if count == 15:
            while True:
                byte = src[i]
                i += 1
                count += byte
                if byte != 255:
                    break
        count += 4
        start = len(out) - offset
        if offset >= count:
            out += out[start:start + count]
        else:
            piece = bytes(out[start:])
            out += (piece * (count // offset + 1))[:count]
    return bytes(out)


def lz4_legacy(data):
    need(data[:4] == b'\x02\x21\x4c\x18', 'The ramdisk is not in the legacy LZ4 format')
    out, i = [], 4
    while i + 4 <= len(data):
        size = struct.unpack_from('<I', data, i)[0]
        if size == 0x184c2102:       # a second frame follows
            i += 4
            continue
        i += 4
        need(0 < size and i + size <= len(data), 'Damaged LZ4 ramdisk')
        out.append(lz4_block(data[i:i + size]))
        i += size
    return b''.join(out)


def cpio(data):
    """name -> (mode, content) for a newc archive, or several in a row."""
    result, i = {}, 0
    while True:
        i = data.find(b'07070', i)
        if i < 0 or i + 110 > len(data):
            return result
        need(data[i:i + 6] in (b'070701', b'070702'), 'Unexpected cpio format')
        field = [int(data[i + 6 + 8 * k:i + 14 + 8 * k], 16) for k in range(13)]
        mode, size, name_bytes = field[1], field[6], field[11]
        name = data[i + 110:i + 110 + name_bytes - 1].decode('utf-8', 'replace')
        start = (i + 110 + name_bytes + 3) & ~3
        need(start + size <= len(data), 'Damaged cpio archive')
        if name != 'TRAILER!!!':
            result[name.lstrip('./')] = (mode, data[start:start + size])
        i = (start + size + 3) & ~3


def unpack(path):
    """The header facts and the files of a recovery image."""
    data = Path(path).read_bytes()
    need(data[:8] == b'ANDROID!', f'{path} is not an Android boot image')
    kernel, ramdisk = struct.unpack_from('<II', data, 8)
    version = struct.unpack_from('<I', data, 40)[0]
    need(version == 4, f'Boot header version {version}, expected 4')
    start = 4096 + ((kernel + 4095) & ~4095)
    packed = data[start:start + ramdisk]
    need(len(packed) == ramdisk and ramdisk, 'The image holds no ramdisk')
    facts = dict(bytes=len(data), header_version=version, kernel_bytes=kernel,
                 ramdisk_bytes=ramdisk, signed=data[-64:-60] == b'AVBf', sha256=sha(data))
    return facts, cpio(lz4_legacy(packed))


def target(files, name):
    """Follow symlinks inside the archive. Returns the content or None."""
    for _ in range(8):
        if name not in files:
            return None
        mode, body = files[name]
        if mode & 0o170000 != 0o120000:
            return body
        link = body.decode('utf-8', 'replace')
        name = (link.lstrip('/') if link.startswith('/')
                else os.path.normpath(os.path.join(os.path.dirname(name), link)))
    return None


def loader(body):
    """The loader an ELF program names, or None when it names none."""
    if body[:4] != b'\x7fELF' or len(body) < 64 or body[5] != 1:
        return None
    wide = body[4] == 2
    try:
        if wide:        # table offset, entry size, entries; then per entry: offset, length
            table, = struct.unpack_from('<Q', body, 32)
            size, count = struct.unpack_from('<HH', body, 54)
        else:
            table, = struct.unpack_from('<I', body, 28)
            size, count = struct.unpack_from('<HH', body, 42)
        if table + size * count > len(body):
            return None
        for index in range(count):
            entry = table + index * size
            if struct.unpack_from('<I', body, entry)[0] != 3:        # PT_INTERP
                continue
            if wide:
                start, = struct.unpack_from('<Q', body, entry + 8)
                length, = struct.unpack_from('<Q', body, entry + 32)
            else:
                start, = struct.unpack_from('<I', body, entry + 4)
                length, = struct.unpack_from('<I', body, entry + 16)
            if start + length > len(body):
                return None
            return body[start:start + length].split(b'\0')[0].decode('utf-8', 'replace') or None
    except struct.error:
        pass
    return None


def without_loader(files, usb):
    """Programs of the image whose loader is neither in it nor made at start."""
    made = set()
    if f'symlink {LOADER_HAVE} {LOADER_WANTED}'.encode() in usb and target(files, LOADER_HAVE[1:]):
        made.add(LOADER_WANTED)
    lost = {}
    for name, (mode, body) in files.items():
        if mode & 0o170000 != 0o100000 or '/bin/' not in '/' + name:
            continue
        want = loader(body)
        if want and want not in made and target(files, want.lstrip('/')) is None:
            lost[name] = want
    return lost


def linkage(body):
    """Of a 64-bit program or library: the libraries it names, the functions it wants, those it offers."""
    table, = struct.unpack_from('<Q', body, 32)
    size, count = struct.unpack_from('<HH', body, 54)
    heads = [struct.unpack_from('<IIQQQQQQ', body, table + size * index) for index in range(count)]
    dynamic = next(((offset, length) for kind, _, offset, _, _, length, _, _ in heads if kind == 2), None)
    if dynamic is None:
        return [], set(), set()

    def place(address):
        return next(address - start + offset for kind, _, offset, start, _, length, _, _ in heads
                    if kind == 1 and start <= address < start + length)

    entries = []
    for tag, value in struct.iter_unpack('<QQ', body[dynamic[0]:sum(dynamic)]):
        if tag == 0:
            break
        entries.append((tag, value))
    first = dict(reversed(entries))
    strings, symbols = place(first[5]), place(first[6])

    def text(at):
        return body[strings + at:body.index(b'\0', strings + at)].decode()

    if 0x6ffffef5 in first:         # DT_GNU_HASH. The table ends with the last name of the last chain.
        at = place(first[0x6ffffef5])
        buckets, start, bloom, _ = struct.unpack_from('<IIII', body, at)
        chains = at + 16 + 8 * bloom + 4 * buckets
        last = max(struct.unpack_from(f'<{buckets}I', body, chains - 4 * buckets))
        while last >= start and not struct.unpack_from('<I', body, chains + 4 * (last - start))[0] & 1:
            last += 1
        number = max(last + 1, start)
    else:
        number = struct.unpack_from('<I', body, place(first[4]) + 4)[0]
    wants, offers = set(), set()
    for name, info, _, section in struct.iter_unpack('<IBBH16x', body[symbols:symbols + 24 * number]):
        if section:
            offers.add(text(name))
        elif info >> 4 == 1:        # a weak name may stay open
            wants.add(text(name))
    return [text(value) for tag, value in entries if tag == 1], wants, offers


def unlinked(files, program):
    """What a program of the image needs and the image lacks. Android's loader does not start a
    program when a library or a function is missing, however rarely the program uses it."""
    libraries = {}
    for folder in LIBRARIES:
        for name in files:
            if name.rpartition('/')[0] == folder:
                libraries.setdefault(name.rpartition('/')[2], name)
    todo, seen, wanted, offered, lost = [program], set(), {}, set(), []
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        try:
            needs, wants, offers = linkage(target(files, name) or b'')
        except (struct.error, ValueError, KeyError, StopIteration):
            lost.append(f'{name} is not a 64-bit program that can be read')
            continue
        lost += [f'{name} needs {library}' for library in needs if library not in libraries]
        todo += [libraries[library] for library in needs if library in libraries]
        offered |= offers
        for want in wants:
            wanted.setdefault(want, name)
    return lost + [f'{name} needs the function {want}' for want, name in sorted(wanted.items()) if want not in offered]


def inspect(path, variant=None):
    """Print one line per check. True when every check passed."""
    facts, files = unpack(path)
    fox = target(files, 'sbin/foxstart.sh') is not None
    rows = [('size is that of the recovery partition', facts['bytes'] == IMAGE_BYTES),
            ('header version 4 without a kernel', facts['kernel_bytes'] == 0),
            ('signature at the end of the partition. Android does not start without one', facts['signed'])]
    for name, text in PLACED.items():
        rows.append((name, target(files, name) == text.encode()))
    for name in PROGRAMS:
        found = [n for n in files if n.rsplit('/', 1)[-1] == name and target(files, n)]
        rows.append((f'program {name}', bool(found)))
    library = [n for n in files if n.endswith('/libminuitwrp.so')]
    body = target(files, library[0]) if library else b''
    rows.append(('display library is the KMS port',
                 bool(body) and all(mark in body for mark in MARKS)))
    if SPLASH_FIX and not fox:          # OrangeFox has a splash page of its own, also when its tree is not here
        rows.append(('splash page names the port', SPLASH_MARK in (target(files, 'twres/splash.xml') or b'')))
    rc = target(files, 'init.recovery.qcom.rc') or b''
    rows.append(('init.recovery.qcom.rc selects configfs USB', b'sys.usb.configfs 1' in rc))
    props = b''.join(body for name, (mode, body) in files.items()
                     if name.endswith('prop.default') or name.endswith('build.prop'))
    rows.append(('debuggable build, so ADB starts by itself', b'ro.debuggable=1' in props))
    usb = target(files, 'init.recovery.usb.rc') or b''
    script = target(files, 'system/bin/pdx256-diag.sh')
    found = 'diag' if b'pdx256-diag' in usb or script is not None else 'stage1'
    rows.append(('start-up script switches enforcement off before anything else',
                 usb.startswith(ENFORCE_RC.encode())))
    rows.append(('start-up script waits for the storage before the recovery starts', STORAGE_RC.encode() in usb))
    rows.append(('start-up script as written', usb == (DIAG_RC if found == 'diag' else START_RC).encode()))
    rows.append(('program setenforce', target(files, 'system/bin/setenforce') is not None))
    lost = without_loader(files, usb)
    needed = [name for name in lost if name.rsplit('/', 1)[-1] in PROGRAMS]
    rows.append(('the programs the recovery starts find their loader'
                 + ''.join(f'\n         {name} names {lost[name]}' for name in needed), not needed))
    slots = [n for n in files if n.endswith(f'/hw/{SLOT_LIBRARY}.so')]
    starts = [n for n in files if n.rsplit('/', 1)[-1] in PROGRAMS and '/bin/' in '/' + n] + slots
    open_ends = sorted({row for name in starts for row in unlinked(files, name)})
    rows.append(('the programs the recovery starts find their libraries and functions'
                 + ''.join(f'\n         {row}' for row in open_ends[:12]), not open_ends))
    profiles = target(files, 'system/etc/task_profiles.json') or b''
    rows.append(('task profiles for the log service', b'SCHED_SP_BACKGROUND' in profiles))
    rows.append(('property library is in the image',
                 any(name.rsplit('/', 1)[-1] == PROPLIB and (target(files, name) or b'')[:4] == b'\x7fELF'
                     for name in files)))
    rows.append(('recovery program uses the property library',
                 PROPLIB.encode() in (target(files, 'system/bin/recovery') or b'')))
    rows.append(('processor frequency is limited at start',
                 CPU_RC.encode() in usb
                 and target(files, 'system/bin/pdx256-cpu.sh') == CPU_SH.encode()))
    body = target(files, 'system/bin/recovery') or b''
    rows += [('recovery releases the logical partitions for its fastboot mode', TEAMWIN_MARK in body),
             ('recovery stays with its slot when a slot change is refused', SLOT_MARK in body),
             ('recovery refuses A/B packages before anything is written', INSTALL_MARK in body),
             ('Format Data asks for case folding', CASE_MARK in body),
             ('a request to erase the phone formats the data', WIPE_MARK in body and WIPE_GONE not in body),
             ('settings from vendor are made by init', OVERRIDE_MARK in body),
             ('no battery level is shown', BATTERY_MARK in body)]
    rows.append(('"Install Ramdisk" is not offered', FOX_REPACK_MARK in body) if fox else
                ('the TWRP app is not offered', APP_MARK in body))
    if fox:
        fonts = {name: target(files, 'twres/fonts/' + name) for name in (*FOX_FONTS, *FOX_FONTS.values())}
        left = [name for name, source in FOX_FONTS.items() if fonts[name] not in (None, fonts[source])]
        rows.append(('no font that may not be passed on' + ''.join(f'\n         {name}' for name in left), not left))
    body = target(files, 'system/bin/fastbootd') or b''
    rows.append(('fastboot program hands back unreadable battery data, so "getvar all" ends',
                 FASTBOOT_MARK in body and FASTBOOT_GONE not in body))
    body = target(files, slots[0]) if slots else b''
    rows.append(('slot service that only reads',
                 bool(body) and all(mark in body for mark in SLOT_MARKS)))
    if found == 'diag':
        rows.append(('diagnostic variant: start-up script and reporter as written',
                     usb == DIAG_RC.encode() and script == DIAG_SH.encode()))
    if variant is not None:
        rows.append((f'the image is the {"diagnostic variant" if variant == "diag" else "ordinary build"}'
                     ' that the tree asks for', found == variant))
    for text, ok in rows:
        say(f'  {"ok  " if ok else "FAIL"} {text}')
    for name in sorted(set(lost) - set(needed)):
        say(f'  NOTE {name} names the loader {lost[name]}, which is not in the image')
    say(f'  {len(files)} files in the ramdisk, sha256 {facts["sha256"]}')
    if found == 'diag':
        say('  DIAGNOSTIC VARIANT with the reporter. A test image only.')
    return all(ok for _, ok in rows)


# --- build ---------------------------------------------------------------

def missing_allowed(place):
    """What the earlier build recorded. For the facts report only."""
    for name in ('soong/soong.twrp_pdx256.variables', 'soong/soong.variables'):
        try:
            text = (place.tree / OUT / name).read_text()
            return bool(json.loads(text).get('Allow_missing_dependencies'))
        except (OSError, ValueError):
            continue
    return False


def environment(place):
    product = str(place.tree / OUT / PRODUCT)
    return dict(PATH='/usr/bin:/bin', LANG='C.UTF-8', LC_ALL='C.UTF-8', TZ='UTC',
                HOME=os.environ.get('HOME', '/tmp'), USER='builder', LOGNAME='builder',
                SHELL='/bin/bash', TERM=os.environ.get('TERM', 'dumb'),
                # Keep the PC's user and host name out of the image.
                BUILD_USERNAME='builder', BUILD_HOSTNAME='pdx256',
                TARGET_PRODUCT='twrp_pdx256', TARGET_RELEASE='ap2a',
                TARGET_BUILD_VARIANT='userdebug', OUT_DIR=OUT,
                # What `lunch` would set. TeamWin's build plugin copies the
                # theme to $OUT/recovery/root/twres while the build files are
                # read, and fails on an empty OUT.
                OUT=product, ANDROID_PRODUCT_OUT=product, TOP=str(place.tree),
                # A recovery-only checkout lacks most of Android, so modules
                # that name absent ones must not stop the analysis.
                ALLOW_MISSING_DEPENDENCIES='true', **ENV_EXTRA)


def settings_text(tree, out, extra):
    """What the packaging script is to read: output folder, product, settings."""
    values = dict(OUT=str(Path(tree) / out / PRODUCT), TARGET_PRODUCT='twrp_pdx256',
                  FOX_MANIFEST_ROOT=str(tree), **extra)
    head = '# Written by recovery_stage1.py for the packaging script of this tree.\n'
    return head + ''.join(f'export {name}={shlex.quote(str(value))}\n'
                          for name, value in values.items())


def write_settings(place):
    """Leave the settings file where the tree's packaging script looks for it."""
    if not ENV_FILE:
        return None
    path = Path(ENV_FILE)
    folder = path.parent
    need(not folder.is_symlink() and not path.is_symlink(),
         f'{folder} or the file in it is a link. Remove it and run build again.')
    folder.mkdir(mode=0o700, exist_ok=True)
    need(folder.stat().st_uid == os.geteuid(),
         f'{folder} belongs to another user. Remove it and run build again.')
    path.write_text(settings_text(place.tree, OUT, ENV_EXTRA))
    return path


def forget_copies(place):
    """Make the build copy libraries and programs into the recovery again.

    TeamWin copies them from the system tree with a command tied to an empty
    marker file (prebuilt/Android.mk, relink_libraries and its siblings). The
    command runs only while the marker is missing, so a library compiled
    again later stays in the recovery as its old copy. Removing the markers
    makes the next build repeat the copy. They are empty and are made again.
    """
    root = place.tree / OUT / PRODUCT / 'recovery/root'
    markers = sorted(root.glob('relink_*-timestamp'))
    for marker in markers:
        marker.unlink()
    if markers:
        say('  libraries and programs will be copied into the recovery again')
    elif root.is_dir():
        say('  NOTE: no copy markers found in the recovery tree. If the display check\n'
            '  fails below, the image may hold an older copy of a library.')
    return markers


def refresh_splash(place):
    """Bring the splash page in the recovery tree of the build up to date.

    TeamWin copies the theme while the build files are read, not as a build
    step, so a changed page would otherwise wait for the next full reading.
    The copy there has the theme version filled in, so it is changed in
    place the same way as the source.
    """
    copy = place.tree / OUT / PRODUCT / 'recovery/root/twres/splash.xml'
    if not SPLASH_FIX or not copy.is_file():
        return False
    data = copy.read_bytes()
    if SPLASH_MARK in data:
        return False
    publish(copy, rewrite(data, SPLASH_FIX, 'the built splash.xml'))
    return True


def refresh_copies(place):
    """Bring the files of COPIES in the recovery tree of the build up to date, for the same reason."""
    for name in COPIES:
        source, copy = place.tree / name, place.tree / OUT / PRODUCT / 'recovery/root/twres/fonts' / Path(name).name
        if source.is_file() and copy.is_file() and digest(copy) != digest(source):
            publish(copy, source.read_bytes())


# --- the sources of an image ------------------------------------------------
# The recoveries are free software under the GPL: whoever passes an image on
# has to name the source of exactly that image. After the next sync of the
# tree nobody could tell any more what it was built from. release_pkg.py puts
# both files into the zip.
SOURCES, CHANGES = '.sources.txt', '.changes.patch'
BYTES = 'utf-8', 'surrogateescape'       # old sources are not all UTF-8, and a patch has to give back every byte
def git(folder, *args):
    """What git prints there, or '' when it fails. A difference gives the code 1."""
    done = subprocess.run(['git', '-C', str(folder), *args], capture_output=True,
                          env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'))
    return done.stdout.decode(*BYTES) if done.returncode in (0, 1) else ''


def projects(tree):
    """What repo knows, and what was cloned beside it. OrangeFox's own script does that."""
    listed = tree / '.repo/project.list'
    names = {name for name in (listed.read_text().splitlines() if listed.is_file() else ())
             if name and (tree / name).is_dir()}
    folders = ['']
    while folders:
        above = folders.pop()
        for entry in os.scandir(tree / above):
            name = os.path.join(above, entry.name)
            if (name in names or name == DEVICE or not entry.is_dir(follow_symlinks=False)
                    or not above and (entry.name == '.repo' or entry.name.startswith('out'))):
                continue
            if (tree / name / '.git').exists():
                names.add(name)
            else:
                folders.append(name)
    return sorted(names)


def new_file(tree, name):
    """A file that no project knows, as a patch that makes it. None for a program or a picture: whose
    it is and whether it may be passed on, only a person can tell."""
    text = git(tree, 'diff', '--no-index', '--no-ext-diff', '--no-color', '--src-prefix=a/', '--dst-prefix=b/',
               '/dev/null', name)
    return None if '\nBinary files /dev/null and ' in text else text


def write_sources(place, stem, image=None):
    """Every project with its address and revision, and every change in the tree as one patch."""
    tree, rows, patch, extra = place.tree, [], [], []
    # A patch holds the old content of a changed file as well, and these files may not be passed on.
    copied = {name: source for name, source in COPIES.items()
              if digest(tree / name) is not None and digest(tree / name) == digest(tree / source)}
    for name in projects(tree):
        address = git(tree / name, 'config', '--get-regexp', r'^remote\..*\.url$').split()
        rows.append(' '.join((name, re.sub(r'//[^/@]*@', '//', address[1]) if address else 'unknown',
                              git(tree / name, 'rev-parse', 'HEAD').strip() or 'unknown')))
        patch.append(git(tree / name, 'diff', '--binary', '--no-ext-diff', '--no-color', f'--src-prefix=a/{name}/',
                         f'--dst-prefix=b/{name}/', 'HEAD', '--', '.',
                         *(':(exclude)' + file[len(name) + 1:] for file in copied if file.startswith(name + '/'))))
        others = git(tree / name, 'ls-files', '-z', '--others', '--exclude-standard')
        extra += [f'{name}/{file}' for file in others.split('\0') if file]
    extra += [str(path.relative_to(tree)) for path in sorted(place.device.rglob('*'))
              if path.is_file() and '.git' not in path.parts]
    made = {name: new_file(tree, name) for name in extra}
    patch += filter(None, made.values())
    unread = [name for name, text in made.items() if text is None]
    # release_pkg.py reads the third line and the one with the image. The columns are those of the public lists.
    head = ('# What this recovery was built from: folder, address and revision of every project.\n'
            '# Every change to them, and the folder of this phone, is in the patch beside this list.\n'
            f'# recovery {"orangefox" if is_orangefox(tree) else "twrp"}, ')
    # Without an image the tree may still hold what an earlier version of this tool put in, so no build number.
    head += f'build {BUILD}\n# image {digest(image)}\n' if image else 'as the tree is now\n'
    head += ''.join(f'# not in the patch, because it is no text: {name}\n' for name in unread)
    head += ''.join(f'# not in the patch: {name} is a copy of {Path(source).name} beside it\n' for name, source in copied.items())
    home = str(Path.home())         # it holds the user's name. "$(OUT)/root/..." is another thing
    named = re.compile(r'(?<![\w)])' + re.escape(home) + r'(?![\w-])')
    place.work.mkdir(parents=True, exist_ok=True)
    listing, changes = (place.work / (stem + end) for end in (SOURCES, CHANGES))
    publish(listing, named.sub('~', head + '\n'.join(rows) + '\n').encode(*BYTES))
    publish(changes, ''.join(patch).encode(*BYTES))
    say(f'Wrote down {len(rows)} projects in {listing}')
    say(f'      and every change to them in {changes}')
    if not rows:
        say('  NOTE: this tree has no list of projects. The record is not complete.')
    if unread:
        say(f'  NOTE: {len(unread)} new files are no text and not in the patch. {listing.name} names them.')
    if named.search(''.join(patch)):
        say(f'  NOTE: {changes.name} names your home folder. Look at it before you publish it.')


def build(place, jobs):
    place.check()
    need(place.applied(), 'Stage 1 is not applied to the tree. Run apply first.')
    need(os.geteuid() != 0, 'Run the build as your own user')
    env = environment(place)
    forget_copies(place)
    refresh_splash(place)
    refresh_copies(place)
    command = ['build/soong/soong_ui.bash', '--make-mode', f'-j{jobs}', 'recoveryimage']
    say('Building. This can take from several minutes to more than an hour.')
    say('  ' + ' '.join(command))
    started = time.time()
    settings = write_settings(place)
    try:
        done = subprocess.run(command, cwd=place.tree, env=env)
    finally:
        if settings and settings.is_file() and not settings.is_symlink():
            settings.unlink()
    if done.returncode:
        log = place.tree / OUT / 'error.log'
        say()
        say(f'THE BUILD STOPPED with code {done.returncode}. Nothing was produced.')
        if log.is_file():
            say(f'Last lines of {log}:')
            say('\n'.join(log.read_text(errors='replace').splitlines()[-60:]))
        raise Stop('Send these lines back. The tree is unchanged apart from stage 1.')
    need(place.image.is_file() and place.image.stat().st_mtime >= started - 2,
         f'The build ended without a new {place.image}')
    say()
    say('Built. Checking the image:')
    variant = place.variant()
    good = inspect(place.image, variant)
    result = place.work / (DIAG_RESULT if variant == 'diag' else RESULT)
    place.work.mkdir(parents=True, exist_ok=True)
    earlier = result.with_name('earlier-' + result.name)
    if result.is_file() and not earlier.exists() and digest(result) != digest(place.image):
        shutil.copyfile(result, earlier)
        say(f'The image that was there is kept as {earlier}')
    shutil.copyfile(place.image, result)
    say()
    if good:
        try:
            write_sources(place, result.name, result)
        except OSError as error:        # the image is good all the same
            say(f'NOTE: the sources were not written down ({error}). Build once more before you publish this image.')
        say(f'BUILD PASSED | {result}')
        say('It has not run on any phone yet. Have the recovery that is on the phone now at hand before you write it.')
    else:
        say(f'BUILT, BUT A CHECK FAILED | {result}')
        say('Do not write it to the phone. Send this output back.')
    return good


# --- facts ---------------------------------------------------------------

TEXT = ('.rc', '.fstab', 'prop.default', 'build.prop', '.xml')
NAMES = ('lib/modules', 'lib/firmware', 'etc/vintf', 'system/bin', 'vendor/bin')
WORDS = (b'dri', b'graphics', b'backlight', b'input', b'usb', b'udc')


def lines(path, words, limit=80):
    try:
        text = path.read_text(errors='replace').splitlines()
    except OSError:
        return []
    hits = [f'{n}: {line.strip()[:200]}' for n, line in enumerate(text, 1)
            if any(word in line for word in words)]
    return hits[:limit]


def walk(root, suffixes, limit=4000):
    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('.git', 'out')]
        found += [Path(folder) / n for n in names if n.endswith(suffixes)]
        if len(found) > limit:
            break
    return sorted(found)


def facts(place, stock):
    place.check()
    out = []
    add = out.append
    tree = place.tree

    def git(*args):
        done = subprocess.run(['git', '-C', str(tree / 'bootable/recovery'), *args],
                              capture_output=True, text=True)
        return (done.stdout + done.stderr).strip()

    add('== recovery tree')
    add('bootable/recovery HEAD: ' + git('log', '-1', '--format=%H %s'))
    add('changed there:\n' + git('status', '--short'))
    for name, value in place.state().items():
        add(f'{value:7} {name}')
    for name, want in DISPLAY.items():
        add(f'display source {name}: '
            + ('as pinned' if digest(place.display / name) == want else 'MISSING OR DIFFERENT'))
    add('splash page: ' + place.state()[SPLASH])
    add('missing dependencies allowed in the earlier build: ' + str(missing_allowed(place)))
    add('folders in device/: ' + ' '.join(sorted(
        f'{a.name}/{b.name}' for a in (tree / 'device').iterdir() if a.is_dir()
        for b in a.iterdir() if b.is_dir())))
    add('folders in external/ of interest: ' + ' '.join(
        n for n in ('libdrm', 'bash', 'nano', 'lptools', 'f2fs-tools', 'exfat', 'zip')
        if (tree / 'external' / n).is_dir()))

    add('\n== policy: permissive domains and the display device')
    for root in ('bootable/recovery', 'vendor/twrp', 'device/qcom/twrp-common', 'system/sepolicy'):
        for path in walk(tree / root, ('.te', 'file_contexts')):
            wanted = ('permissive ',) if path.suffix == '.te' and path.stem != 'recovery' \
                else ('permissive ', 'gpu_device', 'graphics_device', '/dev/dri', '/dev/graphics')
            for hit in lines(path, wanted, 12):
                add(f'{path.relative_to(tree)}:{hit}')

    add('\n== slot service sources')
    for path in walk(tree / 'hardware/qcom-caf/bootctrl', ('Android.bp', 'Android.mk')):
        for hit in lines(path, ('name:', 'LOCAL_MODULE', 'shared_libs', 'gpt'), 30):
            add(f'{path.relative_to(tree)}:{hit}')
    for path in walk(tree / 'hardware/interfaces/boot', ('Android.bp',)):
        for hit in lines(path, ('name:',), 30):
            add(f'{path.relative_to(tree)}:{hit}')

    add('\n== vendor/twrp/config')
    for path in walk(tree / 'vendor/twrp/config', ('.mk',)):
        add(f'-- {path.relative_to(tree)}')
        out.extend(path.read_text(errors='replace').splitlines()[:120])

    root = tree / OUT / PRODUCT / 'recovery/root'
    add('\n== earlier build, recovery/root')
    if root.is_dir():
        add('top: ' + ' '.join(sorted(p.name for p in root.iterdir())))
        add('system/bin: ' + ' '.join(sorted(p.name for p in (root / 'system/bin').iterdir()))
            if (root / 'system/bin').is_dir() else 'no system/bin')
        for path in walk(root, ('prop.default',)):
            for hit in lines(path, ('debuggable', 'adb', 'usb', 'secure'), 20):
                add(f'{path.relative_to(root)}:{hit}')
    else:
        add('absent')

    add('\n== stock recovery image')
    if stock and Path(stock).is_file():
        header, files = unpack(stock)
        add(json.dumps(header, sort_keys=True))
        add(f'{len(files)} files')
        for name in sorted(files):
            mode, body = files[name]
            kind = 'l' if mode & 0o170000 == 0o120000 else 'd' if mode & 0o170000 == 0o40000 else '-'
            tail = ' -> ' + body.decode('utf-8', 'replace') if kind == 'l' else ''
            if kind != 'd' and (any(part in name for part in NAMES) or '/' not in name):
                add(f'  {kind} {len(body):9} {name}{tail}')
        for name in sorted(files):
            mode, body = files[name]
            if mode & 0o170000 != 0o100000:
                continue
            if 'file_contexts' in name or 'ueventd' in name:
                add(f'-- {name} (matching lines)')
                out.extend('  ' + line.decode('utf-8', 'replace')[:200]
                           for line in body.splitlines() if any(w in line for w in WORDS))
            elif name.endswith(TEXT) and b'\0' not in body[:4096]:
                add(f'-- {name}')
                text = body.decode('utf-8', 'replace').splitlines()
                out.extend('  ' + line[:240] for line in text[:700])
                if len(text) > 700:
                    add(f'  ... {len(text) - 700} more lines')
    else:
        add(f'not found at {stock}')

    home = str(Path.home())
    text = '\n'.join(out).replace(home, '~') + '\n'
    place.work.mkdir(parents=True, exist_ok=True)
    report = place.work / 'facts.txt'
    publish(report, text.encode())
    say(f'Wrote {report} ({len(text.splitlines())} lines). Nothing else was changed.')


# --- a package that changes nothing ----------------------------------------
# For the first try of Install and of ADB sideload. A recovery runs the file
# META-INF/com/google/android/update-binary of a package with three
# arguments: an interface version, a file descriptor for messages to the
# screen, and the path of the package. This one prints and ends.
TESTZIP = 'pdx256-install-test.zip'
TESTZIP_SCRIPT = '''#!/sbin/sh
# SPDX-License-Identifier: Apache-2.0
# Install test for the pdx256 recovery. Reads a little, writes nothing.
OUT=/proc/self/fd/$2
say() { echo "ui_print $1" >> "$OUT"; echo "ui_print" >> "$OUT"; }
say "pdx256 install test"
say "package: $3"
say "slot: $(getprop ro.boot.slot_suffix)"
say "recovery: $(getprop ro.twrp.version) $(getprop ro.build.date.utc)"
say "Nothing on the phone was changed."
exit 0
'''
TESTZIP_NOTE = '''# This package has a shell script as its installer and needs no script here.
'''


def testzip(place):
    import zipfile
    place.work.mkdir(parents=True, exist_ok=True)
    path = place.work / TESTZIP
    temp = path.with_name(path.name + '.new')
    with zipfile.ZipFile(temp, 'w', zipfile.ZIP_STORED) as package:
        for name, text, mode in (('META-INF/com/google/android/update-binary', TESTZIP_SCRIPT, 0o755),
                                 ('META-INF/com/google/android/updater-script', TESTZIP_NOTE, 0o644)):
            entry = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            entry.external_attr = (0o100000 | mode) << 16
            entry.create_system = 3
            package.writestr(entry, text)
    os.replace(temp, path)
    say(f'Wrote {path} ({path.stat().st_size} bytes, sha256 {digest(path)[:16]}).')
    say('It prints five lines on the phone and changes nothing there.')
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('command', choices=('facts', 'apply', 'build', 'check', 'undo', 'state', 'testzip', 'sources'),
                        nargs='?', default='state')
    parser.add_argument('image', nargs='?', help='for check: the image to read')
    parser.add_argument('--tree', default='~/xperia-265/twrp-14.1')
    parser.add_argument('--display', help=f'folder with the four display sources (default: {OVERLAY} beside the tree)')
    parser.add_argument('--work', help=f'work folder (default: {WORK} beside the tree)')
    parser.add_argument('--stock', default='~/xperia-265/pdx256-r57-stock-copy/sony-265-recovery-only.img')
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--diag', action='store_true',
                        help='for apply: the self-reporting variant (a test image only)')
    parser.add_argument('--out', help='build folder inside the tree (default: the one this tool used before)')
    parser.add_argument('-j', '--jobs', type=int, default=os.cpu_count() or 4)
    args = parser.parse_args(argv)
    names = orangefox() if is_orangefox(args.tree) else {}
    if args.out:
        if '/' in args.out or args.out in ('', '.', '..'):
            say('STOP: --out is the name of a folder inside the tree')
            return 2
        names['OUT'] = args.out
    elif names:
        # A tree that was built before keeps its build folder: a new one
        # means building everything again.
        found = build_folders(args.tree)
        if len(found) > 1 and FOX_OUT not in found:
            say('STOP: more than one build folder in the tree: ' + ', '.join(found)
                + '\nName the one to use with --out. Nothing was changed.')
            return 2
        if found:
            names['OUT'] = FOX_OUT if FOX_OUT in found else found[0]
    kept = {name: globals()[name] for name in names}
    globals().update(names)
    try:
        return run_command(args)
    finally:
        globals().update(kept)


def run_command(args):
    place = Place(args.tree, args.display, args.work)
    if is_orangefox(args.tree):
        say(f'OrangeFox tree. Build folder {OUT}, work folder {place.work}.')
    try:
        if args.command == 'facts':
            facts(place, Path(args.stock).expanduser())
        elif args.command == 'apply':
            apply(place, args.force, args.diag)
        elif args.command == 'undo':
            undo(place)
        elif args.command == 'testzip':
            testzip(place)
        elif args.command == 'sources':
            place.check()
            write_sources(place, 'tree')
        elif args.command == 'build':
            return 0 if build(place, args.jobs) else 1
        elif args.command == 'check':
            made = DIAG_RESULT if place.variant() == 'diag' else RESULT
            image = Path(args.image).expanduser() if args.image else place.work / made
            say(f'Checking {image}:')
            good = inspect(image)
            say('CHECK PASSED' if good else 'A CHECK FAILED')
            if not good:
                say('An image that an earlier version of this tool built fails the rows that were added since.')
            return 0 if good else 1
        else:
            place.check()
            for name, value in place.state().items():
                say(f'{value:7} {name}')
            say({'stage1': 'Stage 1 is applied.', 'diag': 'The DIAGNOSTIC variant of stage 1 is applied.',
                 None: 'Stage 1 is not applied.'}[place.variant()])
    except Stop as stop:
        say()
        say(f'STOP: {stop}')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
