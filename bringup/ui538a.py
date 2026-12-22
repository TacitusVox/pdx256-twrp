# SPDX-License-Identifier: GPL-3.0-or-later
"""Reach the signed R5.38 RAM test from the actual OrangeFox Files page.

Change the main and Files XML only. Files keeps the path, sort, menu, both
selectors and navigation. Search moves onto the lab page. The install page,
its exact name and queue guards, the updater and Power Off are unmodified.
"""
from xml.etree import ElementTree as ET
import ui538 as old

MAIN=old.MAIN
FILES='twres/pages/files.xml'
INSTALL=old.INSTALL
DEMO=old.DEMO
MARKER=old.MARKER
BEFORE={MAIN:old.AFTER[MAIN],FILES:old.DEPENDENCIES[FILES]}
CHANGES=tuple(BEFORE)
DEPENDENCIES={k:v for k,v in {**old.DEPENDENCIES,**old.AFTER}.items() if k not in BEFORE}
AFTER={'twres/pages/main.xml': 'd0d81ad3041bdb294cf1e07f16be7f47ffa7205908dfc091a124fa090235b38c', 'twres/pages/files.xml': '8b548b95a24b62f7c2662dc63a6af4b5fce82b4135cedbe6ff2bf24727489e78'}

ORANGE='#FF972B'
DARK='#101C2B'
NAVY='#28466B'
LIGHT='#FFFFFF'
MUTED='#C3D4E6'
RED='#FF8585'
IDLE='<condition var1="tw_busy" op="!=" var2="1"/>'

def _actions(seq):
    return ''.join(f'<action function="{fn}">{val}</action>' for fn,val in seq)

def _button(title,x,y,w,h,seq,orange=False,guard=''):
    return f'''<button>
        {IDLE}{guard}
        <placement x="{x}" y="{y}" w="{w}" h="{h}"/>
        <fill color="{ORANGE if orange else NAVY}"/>
        <font resource="button" color="{DARK if orange else LIGHT}"/>
        <highlight color="#00000033"/>
        <text>{title}</text>
        {_actions(seq)}
    </button>'''

def _label(title,y,font='body1',color=LIGHT,guard=''):
    return f'''<text>{guard}
        <font resource="{font}" color="{color}"/>
        <placement x="540" y="{y}" placement="4"/>
        <text>{title}</text>
    </text>'''

def _power(back):
    return (('set','tw_back='+back),('overlay','reboot'))

def _bar():
    # Header starts at 96 + cutout. The 144 px native sort target starts
    # at x=744. The path begins at y=240 + cutout. Leave a gap to both.
    y='%search_bar_bg_y%'
    return (_button('R5.38a ZIP lab',48,y,370,134,(('page','pdx538_home'),),True)+
            _button('Power menu',435,y,294,134,_power('filemanagerlist')))

def _files(src):
    page=old._between(src,'<page name="filemanagerlist">','</page>')
    search=old._between(page,'<button>\n\t\t\t\t<placement x="0" y="%search_bar_y%"',
                        '<text>\n\t\t\t\t<font resource="body1" color="%text_dark%"/>\n\t\t\t\t<placement x="%col1_x_indent%" y="%path_text_y%"')
    icon=old._between(page,'<image>\n\t\t\t\t<placement x="132" y="%ab_search_y%"','</image>')+'</image>'
    updated=old._once(old._once(page,search,_bar()),icon,'')
    return old._once(src,page,updated)

def _home():
    yes=f'<condition var1="fileexists" var2="{DEMO}"/>'
    missing=f'<condition var1="fileexists" op="!=" var2="{DEMO}"/>'
    present=f'<condition var1="fileexists" var2="{MARKER}"/>'
    absent=f'<condition var1="fileexists" op="!=" var2="{MARKER}"/>'
    files=(('set','tw_file_location1=/sdcard'),('set','tw_reload_fm=1'),('page','filemanagerlist'))
    search=(('set','tw_name_filter='),('page','file_search'))
    battery=old._battery(True).replace('y="1010"','y="468"').replace(
        '<text style="text_body1">','<text><font resource="body1" color="#FFFFFF"/>')
    return f'''<page name="pdx538_home">
    <background color="{DARK}"/>
    <template name="keys"/>
    {_label('OrangeFox   /   R5.38a',226,'title')}
    {_label('Xperia 1 VII    /    ZIP lab',317,'body2',ORANGE)}
    <fill color="{ORANGE}"><placement x="444" y="386" w="192" h="6"/></fill>
    {battery}
    {_label('microSD marker found',554,guard=present)}
    {_label('Marker unavailable',554,guard=absent)}
    {_label('Signed RAM test',720,'subhead')}
    {_label(DEMO,810,'body1',MUTED)}
    {_button('Test ZIP',100,902,880,154,old.QUEUE,True,yes)}
    {_label('pdx538.zip missing',978,'subhead',RED,missing)}
    {_label('Confirmation required',1150,'body2',ORANGE,yes)}
    {_label('Check the name and signature option.',1236,'body1',MUTED,yes)}
    {_label('Stop here. Use Power menu.',1150,'body2',RED,missing)}
    {_button('Power menu',100,1380,880,144,_power('main'))}
    {_button('Files',100,1576,420,128,files)}
    {_button('Search',560,1576,420,128,search)}
    </page>
    '''

def _render(files):
    old._pins(files,BEFORE)
    old._pins(files,DEPENDENCIES)
    out=dict(files)
    for key in CHANGES:
        src=bytes(files[key][1]).decode()
        result=(_files(src) if key==FILES else old._once(src,old._home(),_home())).encode()
        ET.fromstring(result)
        out[key]=(0o100644,result)
    return out

def verify(files):
    if set(AFTER)!=set(BEFORE):
        raise ValueError('r538a_ui_pin_count')
    old._pins(files,DEPENDENCIES)
    old._pins(files,AFTER)
    import zip538  # Historical full-kit validation dependency
    return zip538.verify(files)

def apply(files):
    out=_render(files)
    if not verify(out):
        raise ValueError('r538a_zip_unavailable')
    return out
