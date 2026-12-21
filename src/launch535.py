# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the measured full link only when it is absent. No phone operations."""
import os
import shutil
import full533 as build
import session535
from launch534 import _wait

def build_local(root,count,archive,jobs):
    linked=os.path.lexists(root/build.WORK/build.SUCCESS)
    free=shutil.disk_usage(root).free
    if free < ((2 if linked else 18)<<30):
        raise ValueError('Leave 2 GiB free to assemble or 18 GiB for a new full link.')
    if linked:
        print('Found the R5.33 full link. Rechecking sources, receipts and both binaries during assembly.',flush=True)
    else:
        print('No existing full link. Linking TeamWin with the four Xperia rendering changes.',flush=True)
        if _wait(lambda:build.run(root,jobs=jobs))!=0:
            raise ValueError('Full link stopped. Keep its log and output.')
    rc=_wait(lambda:session535.run(root,'prepare',count,archive))
    if not rc:
        print('READY | R5.35 full TeamWin and return kit verified offline. No phone accessed.',flush=True)
        print('The next command is only for the original .265 A project with a passing R5.34 report.',flush=True)
        print('Use off-device backups. Safely eject and remove the microSD. Unlock Sony on USB.',flush=True)
        print('python3 -I "$HOME/Downloads/pdx256-r535.zip" run --with-root',flush=True)
    return rc
