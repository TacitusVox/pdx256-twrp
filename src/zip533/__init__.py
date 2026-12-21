# SPDX-License-Identifier: Apache-2.0
"""Byte contracts for the two signed trial packages. No device access."""
from .build533 import HERE,RESULTS,NAMES,BIN,SCRIPT,COMMENT,CERT,digest,require
import io,struct,zipfile

ZIP_SHA=('fb28fd0e3654b5a2ce65485d10bee4d007d78786274acf629d26cebb3283468d',
         '26853c6e687afddfad1f7b4450019799b693d5892ab71d7835a48b4a5794aa10')
ZIP_SIZE=(248928,139177)
BIN_SHA=('2b4977cde6e83957ec3c823b7943396fd8dd8b77a8fb3b7841e3b88ea7c7cca4',
         '3deb34516a121ee3bd8a91c3b6d37156ef4f852e893ae86693958d209deb31a5')
BIN_SIZE=(247096,266616)
CERT_SHA='70113b2587612cd0f3750dcc1b1e87deadb711f1cb578551a20b40f0111c667a'
def signed_parts(raw):
    require(type(raw) is bytes and 28<len(raw)<768*1024)
    start,mark,n=struct.unpack_from('<H2sH',raw,len(raw)-6)
    require(6<start==n and mark==b'\xff\xff' and len(raw)>=22+n)
    eocd=raw[-n-22:]
    require(eocd[:4]==b'PK\x05\x06' and b'PK\x05\x06' not in eocd[4:] and
            int.from_bytes(eocd[20:22],'little')==n)
    return raw[:-2-n],raw[-n:-6]
def certs():
    raw=(HERE/'otacerts.zip').read_bytes()
    require(digest(raw)==CERT_SHA)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.namelist()==[CERT] and z.read(CERT).startswith(b'-----BEGIN CERTIFICATE-----'))
    return raw
def inspect(i,raw):
    require(i in (0,1) and type(raw) is bytes and len(raw)==ZIP_SIZE[i] and digest(raw)==ZIP_SHA[i])
    signed_parts(raw)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name='pdx256/'+NAMES[i]+'.txt'
        require(z.namelist()==[name,BIN,SCRIPT] and z.read(name)==RESULTS[i] and z.read(SCRIPT)==COMMENT)
        require(all(m.compress_type==(0,8)[i] and m.flag_bits==0 for m in z.infolist()))
        app=z.read(BIN)
        require(len(app)==BIN_SIZE[i] and digest(app)==BIN_SHA[i] and app[:6]==b'\x7fELF\x02\x01' and
                app[18:20]==b'\xb7\x00')
    return app
def packages():
    raw=tuple((HERE/(n+'.zip')).read_bytes() for n in NAMES)
    for i,blob in enumerate(raw):inspect(i,blob)
    return raw
