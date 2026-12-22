# SPDX-License-Identifier: GPL-3.0-or-later
"""A first-screen card check and a single, manual RAM test in OrangeFox.

This module edits six verified XML resources in memory. It does not change the
app, mount, authorize an installer, substitute a package, or fabricate results.
Files and other parts of the app remain live. The route is an operator aid,
not an application-wide restriction. The launcher checks the ZIP and cert.
"""
from hashlib import sha256
from xml.etree import ElementTree as ET

MAIN='twres/pages/main.xml'
INSTALL='twres/pages/install.xml'
BAR='twres/pages/templates/statusbar.xml'
BASE='twres/pages/templates/base.xml'
LOCK='twres/pages/anywhere.xml'
CUSTOM='twres/pages/customization.xml'
SPLASH='twres/splash.xml'
APP='system/bin/recovery'
MARKER='/external_sd/PDX533/marker.txt'
DEMO='/sdcard/pdx538.zip'
BEFORE={
    MAIN: '81898fef4faf7714574d209351fda602dc5b45fc4f39c7599b201ed2b2377244',
    INSTALL: '78bda272f30b99330bda7af7c5956df9f6918da17a9e78d934f07313cb3c19ec',
    BAR: '52a831203ca91db5600415c3b99fea6843716e0cfca783aed8ade8974c5b17e7',
    LOCK: 'a3d47347eea1540a30c8f53c37d62d122e9cac6bc899afd0d2f31bc69a6e94d6',
    CUSTOM: 'de68c3633f4ad0850160923e53ccb6ed65b28282a71e8ece9b29119fbcc18158',
    SPLASH: '1d3f9f9ac68442130d44293324a8d4c79213a9d4674259bbc472adcd7ece073c',
}
CHANGES=tuple(BEFORE)
AFTER={
    'twres/pages/main.xml': '3e2d87089c7d9ba52d00d56e04b71a17a6db224ecaa6a90540de60e553c542e2',
    'twres/pages/install.xml': 'cd21781d8100f3cb714fa908d4da25d9181cff1aa0c3a9e7b18a842e8a8cde77',
    'twres/pages/templates/statusbar.xml': '5db34a3aff24d8f5fec957c593d53a5705bab4038755b41030d30b94c8e7d498',
    'twres/pages/anywhere.xml': '9693a2783aef60789211873349217591d1a6b9616ef53ac52dcba93277d768ee',
    'twres/pages/customization.xml': '2807e539b41350aae5617eef14f6a463d165c117dcfc55b5d2f9f1d891d00ec2',
    'twres/splash.xml': 'c6969e4a3be8e88f63610cbf12f8dccf16775ea2c2819d7a0a64e6c81ff336e4',
}
DEPENDENCIES={
    BASE:'32b4e70492d79788cf8eb9eb38bb6bd6574dfe64ff1daae27b4a28f59c5f752e',
    'twres/pages/reboot.xml':'6e56d1dfd197ad750135f6e4fb93b971175c9ead1540fbd718052e581e4fc7ee',
    'twres/pages/universal.xml':'44e6e4bcc152153ff338e67375308fae3c428a1005e3db671410d048b60352b1',
    'twres/pages/files.xml':'279dce2d6c273355f2d47b3e721aa3f3972b95c34ec1f7d728e6547d991c859e',
    'twres/images/SVG/Logos/logo_o.svg':'11fd9a6445d64c072d4775d7450af2eb507d83a009e409290b227fab04e75593',
    'twres/ui.xml':'fcfb65e1833d394b941120042c00e283d84a06bff3d9142539af5aef8ffede12',
    'twres/resources/vars.xml':'637ac30185ca4c3edc8973e93f9c77d6e52d72806af7828e725ab4f8b739c50f',
    'twres/resources/styles.xml':'6e9334e6a09c5db53f25919fcab514247fa52c7c48cd6dcf8157caef16a00b47',
    'twres/resources/images.xml':'c561009924f1919d8ba14185a4d93709b91113b628c18be428c0875bb909d33d',
    'twres/themes/font.xml':'1faa3a2b8a58e7b3e4e8d9f39a97181b6c8245a459f3fcf967d14bb7499ae05a',
    APP:'77954d33ab1a013c04be3ebb0eadb9e869e07a7140cea46a00aa5436f50df8e0',
}

def _need(ok,step):
    if not ok:
        raise ValueError('r538_ui_'+step)

def _pins(files,pins):
    for path,digest in pins.items():
        member=files.get(path)
        _need(isinstance(member,tuple) and len(member)==2 and
              member[0]==(0o100755 if path==APP else 0o100644) and
              isinstance(member[1],(bytes,bytearray,memoryview)) and
              sha256(member[1]).hexdigest()==digest,'resource_changed')

def _once(s,old,new,n=1):
    _need(s.count(old)==n,'unexpected_xml')
    return s.replace(old,new)

def _between(s,a,b):
    _need(a in s,'missing_start')
    i=s.index(a)
    _need(b in s[i+len(a):],'missing_end')
    return s[i:s.index(b,i+len(a))]

def _battery(home):
    # The app's legacy monitor publishes -1 before it has a reading. Never
    # display this as charge. Values over 100 also mean no valid percentage.
    if home:
        style='text_body1'
        at='<placement x="540" y="1010" placement="4"/>'
        live='Battery  %tw_battery_charge%'
        unknown='Battery unavailable'
    else:
        style='text_status'
        at='<placement x="%status_right_x%" y="%status_info_y%" placement="1"/>'
        live='%tw_battery_charge%'
        unknown='BAT --'
    out=''
    for cond,label in (
        ('<condition var1="tw_battery" op="&gt;" var2="-1"/>'
         '<condition var1="tw_battery" op="&lt;" var2="101"/>',live),
        ('<condition var1="tw_battery" op="&lt;" var2="0"/>',unknown),
        ('<condition var1="tw_battery" op="&gt;" var2="100"/>',unknown),
    ):
        out+=f'<text style="{style}">{cond}{at}<text>{label}</text></text>\n'
    return out

def _bar(s):
    # Use the left clock style to keep a fixed, unambiguous right hand
    # battery field. Preserve the simulation indicator.
    new='''<text style="text_status">
        <placement x="%status_indent_left%" y="%status_info_y%"/>
        <text>%tw_time%</text>
    </text>
    <text style="text_status">
        <condition var1="tw_simulate_actions" var2="1"/>
        <placement x="540" y="%status_info_y%" placement="5"/>
        <text>{@simulating}</text>
    </text>
    '''+_battery(False)
    return _once(s,_between(s,'<!-- Time, etc. -->','</template>'),new)

def _splash(s):
    # The donor uses h= instead of height= and references screen variables
    # supplied later by the main UI. Give this standalone page its own layout.
    s=_once(s,'width="1080" h="1920"','width="1080" height="1920"')
    s=_once(s,'value="%screen_h%-400"','value="1350"')
    s=_once(s,'value="%screen_h%-320"','value="1440"')
    s=_once(s,'y="%center_y%"','y="860"',2)
    return _once(s,'<text style="menu_text">','<text>',2)

def _power(back,x,y,place='0'):
    return f'''<button style="btn_raised">
        <condition var1="tw_busy" op="!=" var2="1"/>
        <placement x="{x}" y="{y}" placement="{place}"/>
        <text>Power menu</text>
        <action function="set">tw_back={back}</action>
        <action function="overlay">reboot</action>
    </button>'''

# Match Fox's native files_redirect flow. The same toggles are tested again
# by the slider. No queueing or install is triggered by entering a page.
OFF=('tw_install_reboot','tw_auto_reflashtwrp','tw_auto_disable_avb2',
     'tw_inject_after_zip','tw_unmount_system','tw_unmount_vendor')
SETTINGS=tuple(name+'=0' for name in OFF)+('tw_signed_zip_verify=1',)
QUEUE=(('queueclear',''),)+tuple(('set',v) for v in SETTINGS+(
       'tw_file=pdx538.zip','tw_filename='+DEMO,'install_back=main',
       'tw_zip_location=/sdcard'))+(('queuezip',''),('set','tw_q_1=%tw_file%'),
                                   ('page','flash_confirm'))
GUARD=(('tw_filename',DEMO),('tw_zip_location','/sdcard'),
       ('tw_file','pdx538.zip'),('tw_zip_queue_count','1'),
       ('tw_signed_zip_verify','1'))+tuple((v,'0') for v in OFF)

def _home():
    queue=''.join(f'<action function="{fn}">{value}</action>' for fn,value in QUEUE)
    return f'''<page name="pdx538_home">
    <background color="%background%"/>
    <template name="keys"/>
    <image>
        <image resource="splash_logo_o"/>
        <placement x="540" y="401" placement="4"/>
    </image>
    <text style="text_ab_title">
        <placement x="540" y="717" placement="4"/>
        <text>OrangeFox</text>
    </text>
    <text style="caption">
        <placement x="540" y="798" placement="4"/>
        <text>Xperia 1 VII   /   R5.38</text>
    </text>
    <fill color="%accent%"><placement x="462" y="895" w="156" h="6"/></fill>
    {_battery(True)}
    <text style="text_body1">
        <condition var1="fileexists" var2="{MARKER}"/>
        <placement x="540" y="1086" placement="4"/>
        <text>microSD marker found</text>
    </text>
    <text style="text_body1">
        <condition var1="fileexists" op="!=" var2="{MARKER}"/>
        <placement x="540" y="1086" placement="4"/>
        <text>Marker unavailable</text>
    </text>
    <text style="caption">
        <placement x="540" y="1230" placement="4"/>
        <text>RAM test only   /   pdx538.zip</text>
    </text>
    <button style="btn_raised_hl">
        <condition var1="tw_busy" op="!=" var2="1"/>
        <condition var1="fileexists" var2="{DEMO}"/>
        <placement x="540" y="1350" placement="4"/>
        <text>Test ZIP</text>
        {queue}
    </button>
    <button style="btn_raised">
        <condition var1="tw_busy" op="!=" var2="1"/>
        <placement x="48" y="1496"/>
        <text>Files</text>
        <action function="set">tw_file_location1=/sdcard</action>
        <action function="set">tw_reload_fm=1</action>
        <action function="page">filemanagerlist</action>
    </button>
    {_power('main','1032','1496','1')}
    </page>
    '''

def _main(s):
    # Use the normal, already unlocked destination. Preserve first_start,
    # the password flow, busy handling, and standby keys.
    s=_once(s,'tw_clear_destination=navbar','tw_clear_destination=pdx538_home',2)
    return _once(s,'<page name="navbar">',_home()+'<page name="navbar">')

def _install(s,base):
    # Preserve the original queue/filename readout and explicit install gesture.
    confirm=_between(s,'<page name="flash_confirm">','</page>')
    choice=_between(confirm,'<listitem name="{@zip_sig_chk}">','</listitem>')+'</listitem>'
    opts=f'''<listbox style="settingslist">
        <placement x="0" y="%row4_2a_y%" w="%screen_w%" h="164"/>
        {choice}
    </listbox>
    <text style="text_body1">
        <placement x="%col1_x%" y="%row5_2a_y%"/>
        <text>RAM test only</text>
    </text>
    {_power('flash_confirm','%btn_raised_left_x%','%row_btn2_y%')}
    '''
    conds=''.join(f'<condition var1="{key}" var2="{val}"/>' for key,val in GUARD)
    slider=_between(confirm,'<slider style="slider_action">','</slider>')+'</slider>'
    caption='<text style="caption">\n\t\t\t\t<placement x="%center_x%" y="%slider_text_y%" placement="5"/>'
    desc=_between(confirm,caption,'</text>\n\t\t\t</text>')+'</text>\n\t\t\t</text>'
    def guarded(xml):
        return xml.replace('>','>'+conds+'<condition var1="tw_simulate_actions" op="!=" var2="1"/>',1)
    updated=confirm[:confirm.index('<listbox style="settingslist">')]+opts+guarded(desc)+guarded(slider)+confirm[confirm.index('<template name="gestures"/>'):]
    s=_once(s,confirm,updated)
    # Copy the real result controls and consoles, dropping Reboot System
    # for this one page. No success text or updater log is synthesized.
    done=_between(s,'<page name="flash_done">','</page>')
    result=_between(base,'<template name="base_done">','</template>').split('>',1)[1]
    result=_once(result,_between(result,'<button style="btn_raised_hl">','</button>')+'</button>','')
    out=_once(done,'<template name="base_done"/>',result)
    out=_once(out,_between(out,'<button style="btn_raised">','<template name="gestures"/>'),
              _power('flash_done','%btn_raised_left_x%','%row_btn1_y%'))
    return _once(s,done,out)

def _render(files):
    _pins(files,BEFORE)
    _pins(files,DEPENDENCIES)
    text=lambda p: bytes(files[p][1]).decode('utf-8')
    changes={MAIN:_main(text(MAIN)),BAR:_bar(text(BAR)),SPLASH:_splash(text(SPLASH)),
             INSTALL:_install(text(INSTALL),text(BASE))}
    for path in (LOCK,CUSTOM):
        changes[path]=_once(text(path),'{@cpu_temp} | %tw_battery_charge%','{@cpu_temp}')
    out=dict(files)
    for path,src in changes.items():
        ET.fromstring(src)
        out[path]=(0o100644,src.encode('utf-8'))
    return out

def verify(files):
    _pins(files,DEPENDENCIES)
    _need(set(AFTER)==set(BEFORE),'pin_count')
    _pins(files,AFTER)
    return True

def apply(files):
    out=_render(files)
    verify(out)
    return out
