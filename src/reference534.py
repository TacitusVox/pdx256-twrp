# SPDX-License-Identifier: GPL-3.0-or-later
"""PC-only static comparison of the separate R5.33 full link and R5.1f donor.

No package is produced, no Android code runs and no paths are opened here. The
ELF pair must originate from full533.linked_locked. A review result is advisory
and must never be used to select an image or authorize a hardware trial.
"""
from xml.etree import ElementTree as ET

import abi528
import combine526 as elf
import full533
import stock526 as stock

ROOTS=('install','wipe','backup','restore','mount','settings','advanced','reboot')
SCRIPTS=(b'/system/bin/runatboot.sh',b'/system/bin/postrecoveryboot.sh')

def _reference(packed):
    donor=stock.donor
    if (type(packed) is not bytes or len(packed)!=donor.TEAMWIN_BYTES or
            stock._sha(packed)!=donor.TEAMWIN_PACKED):
        raise ValueError('donor')
    raw=stock.cpio._legacy(packed)
    if stock._sha(raw)!=donor.TEAMWIN_CPIO:
        raise ValueError('donor_cpio')
    files=stock.cpio.members(raw)
    baseline=stock._audit(files)
    return files,baseline

def _menus(files):
    ui=ET.fromstring(stock._file(files,'twres/ui.xml'))
    names=[n.get('name') for n in ui.findall('./include/xmlfile')]
    if names!=['portrait.xml']:
        raise ValueError('portrait_include')
    pages=ET.fromstring(stock._file(files,'twres/portrait.xml')).findall('./pages/page')
    unique={n.get('name') for n in pages}
    if len(unique)!=len(pages) or not all(unique) or 'main2' not in unique:
        raise ValueError('portrait_names')
    main=next(n for n in pages if n.get('name')=='main2')
    targets=tuple(n.text for n in main.findall('./button') for n in n.findall('.//action[@function="page"]'))
    if targets!=ROOTS or not set(targets)<=unique:
        raise ValueError('home_menu')
    return len(pages),len(targets)

def _startup(files,gui,imports):
    # Evidence of code paths, not of execution. The pinned source calls
    # Clear_Bootloader_Message before gui_start. ORS and scripts are conditional.
    return dict(
        bcb_clear_import=any(name.startswith('_Z24clear_bootloader_message') and not weak
                             for name,_,_,weak in imports),
        ors_path=b'/recovery/openrecoveryscript' in gui,
        script_paths=all(item in gui for item in SCRIPTS),
        boot_script_in_donor=any(item[1:].decode('ascii') in files for item in SCRIPTS),
        mtp_start_marker=b'mtp.crash_check' in gui,
        ab_inactive_marker=b'flash_ab_inactive=' in gui,
        upstream_markers=all(w in gui for w in full533.STARTUP+full533.INSTALLER)
                           and not any(w in gui for w in full533.PREVIEWS))

def compare(packed,gui,mini):
    """Return only bounded, deterministic observations, even for a bad input."""
    out=dict(status='review',pc_only=True,executed=False,hardware_tested=False,
             image_created=False,installable=False,portrait_pages=None,
             fstab_ro_noload=[],startup=None,abi=None,review=[])
    stage='donor'
    try:
        files,baseline=_reference(packed)
        out['fstab_ro_noload']=list(baseline['fstab_ro_noload'])
        context=stock._file(files,stock.display.VENDOR)
        out['donor_card0_rule']=any(r.split()[:2]==[stock.display.NODE,stock.display.LABEL]
                                    for r in context.splitlines())
        stage='portrait'
        out['portrait_pages'],out['home_buttons']=_menus(files)
        stage='pair'
        if not (type(gui) is bytes and type(mini) is bytes and
                0<len(gui)<=64<<20 and 0<len(mini)<=16<<20):
            raise ValueError('size')
        _,imports,direct=abi528._inspect(gui,abi528.APP)
        elf._inspect(mini)
        out['startup']=_startup(files,gui,imports)
        out['graphics_pair']=(elf._graphics(gui,False)==elf._graphics(mini,True)
                              ==sorted(elf.GRAPHICS) and stock.donor.MINUI in direct)
        out['xperia_renderer_markers']=all(m in mini for m in (
            b'PDX528 CPU renderer',b'PDX256 display commit stopped'))
        # The ABI reader's APP key is an in-memory name for its PIE role.
        # The original service, storage and files remain unmodified.
        stage='dependencies'
        trial=dict(files)
        trial[abi528.APP]=(files[stock.APP][0],gui)
        trial[stock.MINUI]=(files[stock.MINUI][0],mini)
        closure,missing,unaligned=elf._closure(trial,direct)
        out['needed_libraries']=len(closure)
        out['missing_libraries']=len(missing)
        out['unaligned_libraries']=len(unaligned)
        if not out['startup']['upstream_markers']:
            out['review'].append('full_markers')
        if not out['graphics_pair']:
            out['review'].append('graphics_pair')
        if missing or unaligned:
            out['review'].append('dependencies')
        if not missing:
            stage='abi'
            out['abi']=abi528.validate(trial)
            if out['abi']['libraries']!=len(closure):
                out['review'].append('dependency_count')
        if not out['review']:
            out['status']='compared'
    except Exception:
        # This is an optional comparison, isolated from trial verification.
        # No exception text, binary content or private paths enter the report.
        out['review'].append(stage)
    return out
