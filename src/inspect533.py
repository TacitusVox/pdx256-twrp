# SPDX-License-Identifier: GPL-3.0-or-later
"""Local format triage. No target execution, extraction to disk or device access."""
import os,stat,struct,zipfile
from pathlib import Path
BIN='META-INF/com/google/android/update-binary'
def require(ok,msg):
    if not ok: raise ValueError(msg)
def classify(path):
    fd=os.open(path,os.O_NOFOLLOW|os.O_NONBLOCK|os.O_RDONLY|os.O_CLOEXEC)
    with os.fdopen(fd,'rb') as f:
        s=os.fstat(fd)
        require(stat.S_ISREG(s.st_mode) and 22<=s.st_size<=32<<30,'Use a regular ZIP up to 32 GiB')
        # Bound the central directory before handing it to Python. This is a
        # desktop format check, not a complete verifier or signature check.
        end=zipfile._EndRecData(f)
        require(end is not None and end[1]==end[2]==0 and end[3]==end[4] and
                0<end[4]<=50000 and 46<=end[5]<=8<<20 and end[7]+22+end[9]==s.st_size,
                'Unsupported, truncated or excessive directory')
        with zipfile.ZipFile(f) as z:
            entries=z.infolist()
            names=set()
            require(len(entries)==end[4],'Unexpected number of entries')
            for m in entries:
                n=m.filename
                require(n and n==m.orig_filename and n not in names and not n.startswith('/') and
                        all(p not in ('','.','..') for p in n.removesuffix('/').split('/')) and
                        chr(92) not in n and not m.flag_bits&1 and
                        m.compress_type in (0,8) and not stat.S_ISLNK(m.external_attr>>16),
                        'Ambiguous or unsupported member')
                names.add(n)
            def prefix(n,count):
                e=z.getinfo(n)
                require(0<e.file_size and e.compress_size>0,'Empty critical member')
                with z.open(e) as x: return x.read(count)
            require(not {'__main__.py','manifest.json'}<=names,'PC kit. Never flash it.')
            ab=bool({'payload.bin','payload_properties.txt'}&names)
            require(sum([BIN in names,ab,'ui.xml' in names])<=1,'Mixed installer types. Manual review required')
            if ab:
                require({'payload.bin','payload_properties.txt'}<=names,'Incomplete A/B package')
                m=z.getinfo('payload.bin')
                require(m.compress_type==0 and prefix('payload.bin',4)==b'CrAU','Missing raw A/B payload')
                require(z.getinfo('payload_properties.txt').file_size<=(1<<20) and
                        prefix('payload_properties.txt',1<<20).strip(),'Invalid payload properties')
                name='A/B payload | needs update_engine_sideload and an inactive-slot plan'
            elif BIN in names:
                head=prefix(BIN,64)
                if head.startswith(b'#!'): kind='script'
                elif head[:4]==b'\x7fELF' and len(head)>=20:
                    kind='ARM64 ELF' if head[4:6]==b'\x02\x01' and head[18:20]==b'\xb7\x00' else 'other ELF'
                else: kind='unknown executable format'
                name='Traditional update-binary | '+kind
            elif 'ui.xml' in names:
                prefix('ui.xml',1)
                name='TeamWin theme candidate'
            else: raise ValueError('No TeamWin ZIP route identified')
            q=z.comment
            footer=len(q)>6 and q[-4:-2]==b'\xff\xff' and int.from_bytes(q[-2:],'little')==len(q)
            return name, len(entries),footer
def run(path):
    try:
        name,count,footer=classify(Path(path))
        print('PC only |',name)
        print('Entries',count,'| Android-style signature footer', 'present' if footer else 'not detected')
        print('Format only. Signature, compatibility, complete payload and install behavior unverified.')
        print('This check cannot authorize a phone installation.')
        return 0
    except (ValueError,zipfile.BadZipFile,NotImplementedError,struct.error,EOFError,OSError,RuntimeError) as exc:
        print('REVIEW |',str(exc) if type(exc) is ValueError else 'Unreadable or unsupported package')
        return 2
