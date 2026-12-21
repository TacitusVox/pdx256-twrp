# SPDX-License-Identifier: Apache-2.0
"""Pinned R5.35 API 3 RAM demonstration. No commands or device access.

The host checks the identity and structure of both artifacts. On the phone
TeamWin handles signature verification using its ordinary installer.
"""
import io
import struct
import zipfile
from zip533 import signed_parts
from .build535 import HERE, BIN, SCRIPT, NAME, PAYLOAD, COMMENT, CERT, digest

ZIP_SHA = '648dd362f592a78b7600e985aaae923df71302a60821fd0fcedec35915949ea9'
CERT_SHA = '18b263e76d6d94ee0bd25b3841470c2fad668b6c103990adf1f152051f3537e6'
BIN_SHA = 'ba2a2a3b3fbf1377dc9cbc2cfe2aa9dd1f490a4e30abd02aa99e2656118affa4'
ZIP_SIZE, CERT_SIZE, BIN_SIZE = 246507, 1300, 244728
PINS = {
    'pdx535.zip': ZIP_SHA,
    'otacerts.zip': CERT_SHA,
    'update535.cpp': '53216cfbc392a1b39d73e929ba7940dd6ab7fbd64196d39dc9f40a5fe8721ad8',
    'build535.py': '95e55773880bcb754867e9e4b6602d389c1e7e667d32b77d9e26a5cda8ba378b',
}

def _require(ok):
    if not ok:
        raise ValueError('Unexpected R5.35 test ZIP or certificate')

def inspect(raw, certs):
    _require(type(raw) is bytes and len(raw) == ZIP_SIZE and digest(raw) == ZIP_SHA)
    _require(type(certs) is bytes and len(certs) == CERT_SIZE and digest(certs) == CERT_SHA)
    signed_parts(raw)
    with zipfile.ZipFile(io.BytesIO(certs)) as z:
        _require(z.namelist() == [CERT] and z.read(CERT).startswith(b'-----BEGIN CERTIFICATE-----'))
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        _require(z.namelist() == [NAME, BIN, SCRIPT] and z.read(NAME) == PAYLOAD and z.read(SCRIPT) == COMMENT)
        _require(all(i.compress_type == 0 and not i.flag_bits for i in z.infolist()))
        _require(z.getinfo(NAME).header_offset == 0 and not z.getinfo(NAME).extra)
        app = z.read(BIN)
    _require(len(app) == BIN_SIZE and digest(app) == BIN_SHA and app[:6] == b'\x7fELF\x02\x01' and
             struct.unpack_from('<HH', app, 16) == (2, 183) and b'ui_print PDX535 PASS\nui_print\n' in app)
    offset = struct.unpack_from('<Q',app,32)[0]
    stride, count = struct.unpack_from('<HH',app,54)
    _require(stride == 56 and 0 < count <= 64 and offset + count*stride <= len(app))
    headers = [struct.unpack_from('<IIQQQQQQ',app,offset+stride*i) for i in range(count)]
    loads = [h for h in headers if h[0] == 1]
    _require(loads and all(h[0] not in (2,3) for h in headers) and
             all(h[7] >= 16384 and h[2] % 16384 == h[3] % 16384 for h in loads))
    return app

def package():
    data = {}
    for name, pin in PINS.items():
        path = HERE/name
        _require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 768 << 10)
        data[name] = path.read_bytes()
        _require(digest(data[name]) == pin)
    raw, certs = data['pdx535.zip'], data['otacerts.zip']
    inspect(raw, certs)
    return raw, certs
