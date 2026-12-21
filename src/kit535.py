# SPDX-License-Identifier: GPL-3.0-or-later
"""XQ-FS72 .265 A. Assemble only the measured R5.1f donor plus the complete
R5.33 full link, Xperia policy and the signed in-memory API 3 exercise.
This is a separate hardware integration. No user-provided image or command.
"""
import ctypes as ct
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import abi528
import full533 as build
import kit526 as lab
import local535 as pc
import media58 as media
import reference534 as reference
import sd535
import stock526 as stock
import zip535

HERE=Path(__file__).resolve().parent
TEAMWIN_PATH=lab.TEAMWIN_PATH
PROFILE='pdx256-r535-full'
RECEIPT='image535.json'
PREVIOUS=lab.TEAMWIN_SHA256
EXE='70170fb631a633ad867f117ab6376ca5d7bbbc91dd7de001a142882ba8748a61'
MINI='9734aaa6a79fd02aea4c79327e5c22e6434754a0aae438cd4c046e3de1873830'
APP=stock.APP
RC=stock.INIT
DISPLAY=stock.MINUI
CERT='system/etc/security/otacerts.zip'
DEMO='sdcard/pdx535.zip'
PROP='prop.default'
SHELL='system/bin/adbd'
ABI=dict(objects=64,libraries=62,strong_imports=5504,versioned_strong_imports=2693,
         weak_without_provider=20,loads_4096_and_16384=True,runtime_tested=False)
image=lab.image
need,digest=image.need,image.digest
# The approved constants describe this specific locally assembled release.
RAW='94c9b16161409a0d0a1498fbae29484e28d34ef21b584308a622062bc1375cad'
RAW_SIZE=67549248
PACKED='a21779850a3ce080b1e25c8510d98e1bf9246189491fb627b7b93abd6fdd43a4'
PACKED_SIZE=32969917
PIN='4346d72556915ea5ce0af15dd2800985314e9bb6972695a3fc6ebf9fb37ab199'
CHANGES=(APP,DISPLAY,RC,PROP,stock.SERVICE,lab.display.VENDOR,sd535.POLICY,CERT)
def candidate(pin):
    return type(pin) is str and pin==PIN and re.fullmatch('[0-9a-f]{64}',pin)!=None and pin not in (
        PREVIOUS,media.STOCK,media.VIEWER) and len(set(pin))>1

def check_pair(gui,mini):
    need(type(gui) is bytes and type(mini) is bytes and digest(gui)==EXE and digest(mini)==MINI,
         'r535_expected_original_full_pair')
    need(all(x in gui for x in build.STARTUP+build.INSTALLER) and
         not any(x in gui for x in build.PREVIEWS+(b'R5.34 READ ONLY',)) and
         all(x in mini for x in (b'PDX528 CPU renderer',b'PDX256 display commit stopped')),
         'r535_wrong_full_link')
    sd535.check_app(gui)

def _one(b,src,dst):
    need(b.count(src)==1,'r535_rc_revision')
    return b.replace(src,dst)

def startup(files):
    """Keep the standard, unsupervised TeamWin entry. No automatic root ADB.
    Preserve the sideload and fastbootd definitions and the stock mount triggers.
    """
    f=dict(files)
    rc=bytes(f[RC][1])
    need(digest(rc)==stock.ORIGINALS[RC],'r535_init_input')
    # Remove the userdebug auto-start, shell activation and root restart,
    # without changing the recovery application's code or its action map.
    a=rc.index(b'# Always start adbd on userdebug')
    b=rc.index(b'service fastbootd ',a)
    rc=rc[:a]+rc[b:]
    a=rc.index(b'# Restart adbd so it can run as root')
    b=rc.index(b'on fs && property:sys.usb.configfs=1',a)
    rc=rc[:a]+rc[b:]
    rc=_one(rc,b'on property:sys.usb.config=adb\n    start adbd\n',b'')
    rc=_one(rc,b'service ueventd /system/bin/ueventd\n',b'service ueventd /system/bin/ueventd\n    user root\n')
    # Do not provide a privileged interactive shell service on this build.
    a=rc.index(b'service adbd ')
    b=rc.index(b'service fastbootd ',a)
    rc=rc[:a]+rc[b:]
    del f[SHELL]
    f[RC]=(f[RC][0],rc)
    f[PROP]=(f[PROP][0],_one(bytes(f[PROP][1]),b'persist.sys.usb.config=adb\n',b'persist.sys.usb.config=none\n'))
    name=b'service recovery /system/bin/recovery\n'
    f[stock.SERVICE]=(f[stock.SERVICE][0],_one(bytes(f[stock.SERVICE][1]),name,name+b'    user root\n'))
    return f

def assemble(packed,gui,mini):
    check_pair(gui,mini)
    audit=reference.compare(packed,gui,mini)
    need(audit.get('status')=='compared' and audit['abi']==ABI and
         audit['portrait_pages']==85 and audit['home_buttons']==8 and
         audit['xperia_renderer_markers'] and not audit['startup']['boot_script_in_donor'],
         'r535_dependency_check')
    raw,_=stock.stage(packed)
    original=image.s.members(raw)
    f=startup(sd535.apply(original))
    need(DEMO not in f and not any(k.startswith('sdcard/') for k in f)
         and f['sdcard'][0]==0o40777 and f[CERT][0]==0o100644,'r535_sdcard_layout')
    demo,cert=zip535.package()
    f[DEMO]=(0o100644,demo)
    f[CERT]=(0o100644,cert)
    f[APP]=(0o100755,gui)
    f[DISPLAY]=(0o100644,mini)
    need(set(f)-set(original)=={sd535.DIR,sd535.FLAGS,DEMO}
         and set(original)-set(f)=={sd535.FUSE,SHELL}
         and {k for k in set(f)&set(original) if f[k]!=original[k]}==
         set(CHANGES)-{lab.display.VENDOR},'r535_donor_difference')
    readback(f)
    return f

def readback(f):
    need(len(f)==666 and SHELL not in f and abi528.APP not in f and f['init']==(0o120750,b'/system/bin/init')
         and f[APP][0]==0o100755 and f[DISPLAY][0]==0o100644
         and f[DEMO][0]==f[CERT][0]==0o100644 and sd535.verify(f)
         and digest(f[lab.display.VENDOR][1])==lab.display.AFTER,'r535_readback')
    check_pair(bytes(f[APP][1]),bytes(f[DISPLAY][1]))
    zip535.inspect(bytes(f[DEMO][1]),bytes(f[CERT][1]))
    need(reference._menus(f)==(85,8) and
         abi528.validate({**f,abi528.APP:f[APP]})==ABI,'r535_menu_or_abi')
    rc=bytes(f[RC][1])
    service=bytes(f[stock.SERVICE][1])
    need(all(t not in rc for t in (b'start adbd',b'service adbd',b'setprop service.adb.root',
                 b'setprop sys.usb.config adb',b'pdxreturn')) and
         b'class_start default' in rc and b'import /init.recovery.service.rc' in rc
         and b'service recovery /system/bin/recovery\n    user root\n' in service and
         not any(t in service for t in (b'disabled',b'pdx',b'--return')) and
         b'persist.sys.usb.config=none\n' in bytes(f[PROP][1]),'r535_startup')
    return True

def _unpack(packed):
    # The full unstripped ELF makes this archive larger than the 64 MiB
    # preview limit. Decode only the precisely pinned stream and output size.
    need(len(packed)==PACKED_SIZE and digest(packed)==PACKED and
         packed.startswith(image.s.LEGACY) and 0<RAW_SIZE<=72<<20,'r535_compressed')
    decode=image.s._lz4().LZ4_decompress_safe
    decode.argtypes=[ct.c_char_p,ct.c_void_p,ct.c_int,ct.c_int]
    decode.restype=ct.c_int
    raw=bytearray()
    buf=ct.create_string_buffer(8<<20)
    pos=4
    while pos<len(packed):
        need(pos+4<=len(packed),'r535_short_lz4')
        n,=struct.unpack_from('<I',packed,pos)
        pos+=4
        need(0<n<=9<<20 and pos+n<=len(packed),'r535_lz4_block')
        length=decode(packed[pos:pos+n],buf,n,len(buf))
        need(length==min(len(buf),RAW_SIZE-len(raw)) and length>0,'r535_lz4_length')
        raw.extend(buf[:length])
        pos+=n
    need(len(raw)==RAW_SIZE and digest(raw)==RAW,'r535_uncompressed')
    return raw

def describe():
    return dict(profile=PROFILE,sha256=PIN,entries=666,bytes=media.SIZE,header=4,kernel_bytes=0,
        baseline=PREVIOUS,changed_members=list(CHANGES),added_members=[sd535.DIR,sd535.FLAGS,DEMO],
        removed_members=[sd535.FUSE,SHELL],executable_sha256=EXE,minui_sha256=MINI,
        cpio_sha256=RAW,ramdisk_sha256=PACKED,ramdisk_bytes=PACKED_SIZE,
        sepolicy_sha256=sd535.AFTER,original_teamwin_main=True,general_installer='TWinstall_zip',
        full_twrp_startup=True,parsed_pages=85,home_sections=list(reference.ROOTS),abi=dict(ABI),
        automatic_return=False,automatic_adb=False,may_clear_bootloader_message=True,
        may_change_block_readonly_flags=True,firmware_install_tested=False,hardware_tested=False,
        controls_live=True,userdata_in_fstab=False,external_sd='exfat ro, automatic probe possible',
        test_zip='/'+DEMO,test_zip_sha256=zip535.ZIP_SHA,test_certificate_zip_sha256=zip535.CERT_SHA,
        dev_key=image.KEY_ID,development_verified=True,sony_key_match=False)

def validate(data,info):
    need(type(data) is bytes and len(data)==media.SIZE and type(info) is dict and
         candidate(PIN) and digest(data)==PIN and lab._same(info,describe()),'r535_image_or_receipt')
    n,=struct.unpack_from('<I',data,12)
    media._envelope(data,n)
    raw=_unpack(data[4096:4096+n])
    readback(image.s.members(raw))
    return PIN

def create(root,out):
    with build._locked(root/build.TREE):
        gui,mini=build.linked_locked(root)
        f=assemble(lab.libs._packed_from_project(root),gui,mini)
        raw=image.c._newc(f)
        need(len(raw)==RAW_SIZE and digest(raw)==RAW,'r535_archive_mismatch')
        packed=image.c._compress(raw)
        need(len(packed)==PACKED_SIZE and digest(packed)==PACKED,'r535_check_lz4_version')
        header=bytearray(media.load_viewer(root)[:4096])
        struct.pack_into('<I',header,12,len(packed))
        body=bytes(header)+packed.ljust(image.s.align(len(packed)),b'\0')
        with tempfile.TemporaryDirectory(dir=out,prefix='r535-assembly-') as tmp:
            data=image._sign(root,Path(tmp),body)
    info=describe()
    validate(data,info)
    return data,info

def receipt(root,info,*,publish=False):
    # This private receipt is only a cross-run consistency check. The build is
    # regenerated from the checked source and binary inputs before each trial.
    folder=pc.directory(root,create=publish)
    dest=folder/RECEIPT
    data=build._json(info)
    need(len(data)<32768 and candidate(info.get('sha256')),'r535_image_pin')
    if publish and not os.path.lexists(dest):
        with tempfile.NamedTemporaryFile(dir=folder) as tmp:
            tmp.write(data)
            tmp.flush()
            os.fchmod(tmp.fileno(),0o400)
            os.fsync(tmp.fileno())
            os.link(tmp.name,dest)
        pc.sync(folder)
    need(pc.read(folder,RECEIPT,32768)==data,'r535_build_changed')
    return info['sha256']

def prepared(root):
    try:
        folder=pc.directory(root)
        info=json.loads(pc.read(folder,RECEIPT,32768))
        need(info['profile']==PROFILE and info['executable_sha256']==EXE
             and info['baseline']==PREVIOUS and candidate(info['sha256']),'r535_wrong_build')
        return receipt(root,info)
    except (OSError,KeyError,TypeError,ValueError,RecursionError):
        raise ValueError('r535_build_required') from None
