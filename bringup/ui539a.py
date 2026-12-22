# SPDX-License-Identifier: GPL-3.0-or-later
"""OrangeFox Files entry, RAM-only selection and manual diagnostic swipe.

The UI constrains the guided flow only. OrangeFox verifies the signatures.
Other recovery features remain live, and updater code is not sandboxed here.
"""
from xml.etree import ElementTree as ET
import ui538 as old
import ui538a as lab

MAIN,FILES,INSTALL,BAR=old.MAIN,lab.FILES,old.INSTALL,old.BAR
DEMO='/sdcard/pdx539a.zip'
MARKER='/external_sd/PDX533/marker.txt'
IMAGES='twres/resources/images.xml'
BEFORE={IMAGES:old.DEPENDENCIES[IMAGES],MAIN:lab.AFTER[MAIN],FILES:lab.AFTER[FILES],INSTALL:old.AFTER[INSTALL],BAR:old.AFTER[BAR]}
CHANGES=tuple(BEFORE)
DEPENDENCIES={k:v for k,v in lab.DEPENDENCIES.items() if k not in BEFORE and k!=old.APP}
AFTER={'twres/resources/images.xml': '009d925497dcf0ec6446cde60098ccc799c5d3242e95fbfa49bdd02814028a77', 'twres/pages/main.xml': '669ada50a31511bbdc76871e783d9b9ff6b05f50cca9ff4e5b9402c31ec9d583', 'twres/pages/files.xml': '652cfe47b023ef5c50fcf2317fe60728820f85f361a64dd4e6622c5fe7287c83', 'twres/pages/install.xml': '37a4e43cb3808a89efa0d808edeb7d9298dc222456e754bfc78055d807a34e63', 'twres/pages/templates/statusbar.xml': '5d243fb264e199225dd3c911ae73035cb406573d3135c8d1413b1d56ec8ee4ee'}
SETTINGS,OFF=old.SETTINGS,old.OFF
QUEUE=tuple((k,v.replace('pdx538.zip','pdx539a.zip')) for k,v in old.QUEUE)
GUARD=tuple((k,v.replace('pdx538.zip','pdx539a.zip')) for k,v in old.GUARD)

def _battery(home):
    # Fox writes two distinct variables on each sample. Use the number for
    # both visibility and value. %% renders a literal percent in gui_parse_text.
    key='tw_battery'
    value='%'+key+'%%%'
    def text(label,guard):
        if home:
            return lab._label(label,396,'body1',lab.LIGHT,guard)
        return (f'<text style="text_status">{guard}'
                '<placement x="%status_right_x%" y="%status_info_y%" placement="1"/>'
                f'<text>{label}</text></text>')
    known=('Battery  ' if home else '')+value
    unknown='Battery unavailable' if home else 'BAT --'
    def cond(op,n):
        return f'<condition var1="{key}" op="{op}" var2="{n}"/>'
    # Numeric comparisons coerce absent and non-numeric values to zero.
    # Treat only the exact string "0" as a valid zero-percent sample.
    return ''.join((text(known,cond('&gt;',0)+cond('&lt;',101)),
                    text(known,cond('=',0)),
                    text(unknown,cond('&lt;',1)+cond('!=',0)),
                    text(unknown,cond('&gt;',100))))

def _exists(path,missing=False):
    op=' op="!="' if missing else ''
    return f'<condition var1="fileexists"{op} var2="{path}"/>'

def _home():
    label=lab._label
    present=_exists(DEMO)
    missing=_exists(DEMO,True)
    return f'''<page name="pdx539_home">
    <background color="{lab.DARK}"/>
    <template name="keys"/>
    {label('OrangeFox   /   R5.39a',186,'title')}
    {label('Xperia 1 VII    /    ZIP lab',266,'body2',lab.ORANGE)}
    <fill color="{lab.ORANGE}"><placement x="444" y="328" w="192" h="6"/></fill>
    {_battery(True)}
    {label('microSD marker found',498,guard=_exists(MARKER))}
    {label('Marker unavailable',498,'body2',lab.MUTED,_exists(MARKER,True))}
    {label('Signed RAM test',704,'subhead')}
    {label(DEMO,790,'body1',lab.MUTED)}
    {lab._button('Test ZIP',100,902,880,154,QUEUE,True,present)}
    {label('pdx539a.zip missing',978,'subhead',lab.RED,missing)}
    {label('Confirmation required',1150,'body2',lab.ORANGE,present)}
    {label('The test runs even without the marker.',1236,'body1',lab.MUTED,present)}
    {label('Stop here. Use Power menu.',1150,'body2',lab.RED,missing)}
    {lab._button('Power menu',100,1380,880,144,lab._power('main'))}
    </page>
    '''

def _main(s):
    s=old._once(s,lab._home(),_home())
    return old._once(s,'tw_clear_destination=pdx538_home','tw_clear_destination=pdx539_home',2)

def _files(s):
    # The native Files route has its own independent entry to the lab.
    bar=lab._bar().replace('R5.38a ZIP lab','R5.39a ZIP lab').replace('pdx538_home','pdx539_home')
    return old._once(s,lab._bar(),bar)

def _conditions(pairs):
    return ''.join(f'<condition var1="{key}" var2="{val}"/>' for key,val in pairs)

# The native slider takes its hit area from the base image dimensions and
# its start/release bands from the handle width. Generate both as solid
# OrangeFox shapes, independent of SVG rasterization and active theme tint.
TRACK_X,TRACK_Y,TRACK_W,TRACK_H,HANDLE=72,1320,936,176,176
def _images(s):
    shapes=f'''
    <shape name="pdx539_track" w="{TRACK_W}" h="{TRACK_H}" color="{lab.NAVY}"/>
    <shape name="pdx539_used" w="{TRACK_W}" h="{TRACK_H}" color="#30615B"/>
    <shape name="pdx539_handle" w="{HANDLE}" h="{TRACK_H}" color="{lab.ORANGE}"/>
    '''
    return old._once(s,'<resources>','<resources>'+shapes)

def _confirmation():
    guard=(_conditions(GUARD)+_exists(DEMO)+lab.IDLE+
           '<condition var1="tw_simulate_actions" op="!=" var2="1"/>')
    yes='<condition var1="tw_signed_zip_verify" var2="1"/>'
    no='<condition var1="tw_signed_zip_verify" op="!=" var2="1"/>'
    back=(('queueclear',''),('page','%install_back%'))
    def fill(x,y,w,h,color):
        return f'<fill color="{color}">{guard}<placement x="{x}" y="{y}" w="{w}" h="{h}"/></fill>'
    def point(word,x):
        return f'''<text>{guard}
        <font resource="button" color="{lab.LIGHT}"/>
        <placement x="{x}" y="1556" placement="4"/>
        <text>{word}</text></text>'''
    label=lab._label
    # The separate backdrop and labels also mark the exact drag zone when
    # the compositor cannot show a blitted shape. They have no touch actions.
    return f'''<page name="flash_confirm">
    <background color="{lab.DARK}"/>
    <template name="keys"/>
    {label('Confirm signed ZIP',170,'title')}
    {label('OrangeFox    /    R5.39a',254,'body2',lab.ORANGE)}
    {label('Selected package',388,'body1',lab.MUTED)}
    {label('%tw_file%',482,'title')}
    {label('%tw_zip_location%',578,'body1',lab.MUTED)}
    {label('Queue   /   %tw_zip_queue_count%',660)}
    {label('Signature check ON',770,'subhead','#70EDC0',yes)}
    {label('STOP   /   Signature check off',770,'subhead',lab.RED,no)}
    {label('No automatic reboot',852,'body1',lab.MUTED,'<condition var1="tw_install_reboot" var2="0"/>')}
    {label('Check the name and folder before swiping.',982,'body1',lab.MUTED)}
    {label('Swipe to install',1122,'title',lab.ORANGE,guard)}
    {label('Drag from START to END, then release.',1218,'body2',lab.LIGHT,guard)}
    {fill(TRACK_X-5,TRACK_Y-5,TRACK_W+10,TRACK_H+10,lab.MUTED)}
    {fill(TRACK_X,TRACK_Y,TRACK_W,TRACK_H,lab.NAVY)}
    {fill(TRACK_X,TRACK_Y,HANDLE,TRACK_H,lab.ORANGE)}
    <slider>{guard}
        <resource base="pdx539_track" used="pdx539_used" touch="pdx539_handle"/>
        <placement x="{TRACK_X}" y="{TRACK_Y}" placement="0"/>
        <action function="flash">flash_zip</action>
    </slider>
    {point('START',160)}
    {point('END',954)}
    {lab._button('Cancel',72,1680,446,128,back)}
    {lab._button('Power menu',562,1680,446,128,lab._power('flash_confirm'))}
    <action><touch key="back"/>{lab._actions(back)}</action>
    <action><touch key="home"/><action function="queueclear"/><action function="page">main</action></action>
    </page>'''

def _console():
    # Match the native fixed-font console. Keep the text live and scrollable.
    return f'''<console>
        <placement x="36" y="336" w="1008" h="1200"/>
        <font resource="fixed"/>
        <color foreground="{lab.LIGHT}" background="{lab.DARK}"/>
    </console>'''

def _running():
    return f'''<page name="flash_zip">
    <background color="{lab.DARK}"/>
    <action><action function="set">qcount_temp=%tw_zip_queue_count%</action></action>
    {lab._label('Installing ZIP',158,'title')}
    {lab._label('%tw_file%',248,'body2',lab.ORANGE)}
    {_console()}
    {lab._label('Wait for the installer to finish.',1650,'body1',lab.MUTED)}
    <action>
        <condition var1="tw_operation_state" var2="1"/>
        <action function="page">flash_done</action>
    </action>
    </page>'''

def _result():
    # Only the genuine installer status and its own console supply results.
    ok='<condition var1="tw_operation_status" var2="0"/>'
    failed='<condition var1="tw_operation_status" op="!=" var2="0"/>'
    return f'''<page name="flash_done">
    <background color="{lab.DARK}"/>
    <template name="keys"/>
    {lab._label('{@successful}',158,'title','#70EDC0',ok)}
    {lab._label('{@failed}',158,'title',lab.RED,failed)}
    {lab._label('OrangeFox    /    Installer log',248,'body2',lab.MUTED)}
    {_console()}
    {lab._button('Power menu',100,1650,880,142,lab._power('flash_done'))}
    </page>'''

def _install(s):
    for name,render in (('flash_confirm',_confirmation),('flash_zip',_running),('flash_done',_result)):
        page=old._between(s,'<page name="'+name+'">','</page>')+'</page>'
        s=old._once(s,page,render())
    return s

def _bar(s):
    return old._once(s,old._battery(False),_battery(False))

def _render(files):
    old._pins(files,BEFORE)
    old._pins(files,DEPENDENCIES)
    out=dict(files)
    for path,edit in ((MAIN,_main),(FILES,_files),(INSTALL,_install),(BAR,_bar),(IMAGES,_images)):
        result=edit(bytes(files[path][1]).decode()).encode()
        ET.fromstring(result)
        out[path]=(0o100644,result)
    return out

def verify(files):
    if set(AFTER)!=set(BEFORE):
        raise ValueError('r539a_ui_pin_count')
    old._pins(files,DEPENDENCIES)
    old._pins(files,AFTER)
    return True

def apply(files):
    out=_render(files)
    verify(out)
    return out
