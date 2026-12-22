# SPDX-License-Identifier: GPL-3.0-or-later
"""Visible lock overlay for the dedicated TeamWin installer. No panel power change."""
from xml.etree import ElementTree as ET
from hashlib import sha256
def need(condition, label):
    if not condition:
        raise ValueError(label)
def sha(data):
    return sha256(data).hexdigest()


SHARED = 'twres/ui.xml'
IN_PORTRAIT = '2306208e3d8687b90c5f261aca23e4fb4b7dd41efadab11ad57e7caa1f0fe95c'
IN_SHARED = '54a9e30ff37dd78479e8d38fd28edb622a91b5e9fe937fc991ecfb9f8d8da29e'
OUT_PORTRAIT = '0e529eecafbf7dcc566d47ab7df06ffa0d12d212f126af215a114df4eea01ffc'
OUT_SHARED = '2a1dd36e0040ea74b0c3d7b6d1912b198a364596ef8ecb1f8e736ece142bdf9e'
TIMER = b'<action function="set">tw_screen_timeout_secs=0</action>'
BACKLIGHT = b'<action function="togglebacklight"/>'
LOCK = b'<action function="overlay">lock</action>'
MAIN = b'<action function="set">tw_clear_destination=main2</action>'
VERIFY = b'<action function="set">tw_signed_zip_verify=1</action>'
OLD = b'<page name="lock">\n\t\t\t<background color="%semi_transparent%"/>'
NEW = (b'<page name="lock">\n\t\t\t<background color="#000000"/>\n'
       b'\t\t\t<fill color="#000000">\n'
       b'\t\t\t\t<placement x="0" y="0" w="%screen_width%" h="%screen_height%"/>\n'
       b'\t\t\t</fill>')

def _edit(portrait, common):
    need(sha(portrait)==IN_PORTRAIT and sha(common)==IN_SHARED, 'r571_screen_input')
    need(portrait.count(MAIN)==4 and portrait.count(VERIFY)==1 and portrait.count(OLD)==1
         and portrait.count(BACKLIGHT)==2 and common.count(BACKLIGHT)==1
         and portrait.index(OLD)<portrait.index(BACKLIGHT), 'r571_screen_anchors')
    # Avoid the blank timer on startup and again at the beginning of the ZIP
    # actions. On the lock page consume Power without pushing another overlay.
    for anchor in (MAIN, VERIFY):
        portrait = portrait.replace(anchor, TIMER+b'\n'+b'\t'*5+anchor, 1)
    portrait = portrait.replace(OLD, NEW).replace(BACKLIGHT, TIMER, 1).replace(BACKLIGHT, LOCK)
    common = common.replace(BACKLIGHT, LOCK)
    root = ET.fromstring(portrait)
    ET.fromstring(common)
    lock = root.find('./pages/page[@name="lock"]')
    need(lock is not None and lock.find('./slider/action[@function="overlay"]') is not None
         and lock.find('./image/image[@resource="unlock_icon"]') is not None
         and root.find('./pages/page[@name="main"]/action/actions/action').text=='tw_screen_timeout_secs=0'
         and BACKLIGHT not in portrait+common
         and portrait.count(LOCK)==common.count(LOCK)==1, 'r571_lock_page')
    return portrait, common

def edit(portrait, common):
    a,b = _edit(portrait, common)
    need(sha(a)==OUT_PORTRAIT and sha(b)==OUT_SHARED, 'r571_screen_output')
    return a,b
