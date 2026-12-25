#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Write the four display files of the Xperia 1 VII from TeamWin's recovery sources.

The sources have to be https://github.com/TeamWin/android_bootable_recovery at commit
426b747737e7ce9e9e17da5b4d2ba883f296aec7 (branch android-14.1). They are only read.
The new folder then holds minuitwrp/ with graphics.cpp, graphics_drm.cpp, resources.cpp
and truetype.cpp. recovery_stage1.py takes them with --display <new folder>/minuitwrp.
"""
import argparse
import hashlib
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import kms528

def export(source,dest):
    source=Path(source).resolve(strict=True)
    dest=Path(dest)
    if not source.is_dir() or dest.exists() or dest.is_symlink():
        raise ValueError('Name the folder of the TeamWin sources and a folder that does not exist yet.')
    base=dest.parent.resolve(strict=True)
    if base==source or source in base.parents:
        raise ValueError('Choose a folder outside the TeamWin sources.')
    changes=kms528.build_overlay(source)
    dest.mkdir(mode=0o700)
    for name,blob in sorted(changes.items()):
        path=dest/name
        path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
        with path.open('xb') as f:
            f.write(blob)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=kms528.OVERLAY_HASHES[name]:
            raise ValueError('Output differs at '+name)
        print(kms528.OVERLAY_HASHES[name],name)
    return len(changes)
if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('teamwin',type=Path,help='folder of the TeamWin sources')
    p.add_argument('destination',type=Path,help='new folder for the four files')
    a=p.parse_args()
    try: print('Wrote',export(a.teamwin,a.destination),'files. The TeamWin sources were not changed.')
    except (OSError,ValueError) as e: sys.exit('STOP | '+str(e))
