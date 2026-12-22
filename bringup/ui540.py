# SPDX-License-Identifier: GPL-3.0-or-later
"""Native OrangeFox Files as home with one attended RAM diagnostic.

The package path, signature option and swipe are guarded on the guided
route. The rest of OrangeFox is live. This module changes only three XML
pages. It never mounts storage, executes a package or reboots the device.
"""
from xml.etree import ElementTree as ET
import ui538 as base
import ui538a as lab
import ui539a as prior

MAIN,FILES,INSTALL=prior.MAIN,prior.FILES,prior.INSTALL
DEMO='/sdcard/pdx540.zip'
MARKER=prior.MARKER
STATUS='/tmp/pdx540_'
PASS=STATUS+'pass'
LAB='pdx540_lab'
HOME='filemanagerlist'
BEFORE={k:prior.AFTER[k] for k in (MAIN,FILES,INSTALL)}
CHANGES=tuple(BEFORE)
DEPENDENCIES={k:v for k,v in {**prior.DEPENDENCIES,**prior.AFTER}.items() if k not in BEFORE}
AFTER={'twres/pages/main.xml': '79bc92989d61a17761a882da7d6793266de7f57fad57777979ffdce29c64fb81', 'twres/pages/files.xml': 'db895515f66225c885af1bd195426b4bcdc7aa72a1f2327206bf747e582706b5', 'twres/pages/install.xml': 'cf0c0b0e33a79ae6e65d2c511d1057fd74334b92762a9bd7910304a7dd1ca375'}
SETTINGS,OFF=prior.SETTINGS,prior.OFF
QUEUE=tuple((k,v.replace('pdx539a.zip','pdx540.zip')) for k,v in prior.QUEUE)
GUARD=tuple((k,v.replace('pdx539a.zip','pdx540.zip')) for k,v in prior.GUARD)
ERRNOS=(0,1,2,5,6,11,13,19,20,22,40,61,110,'other')
BAT_STEPS=('soc','pmic','charger','supply','cell','cap','read')
REASONS=('dir','open','read','size','data','meta','type','close','card')
OK='<condition var1="tw_operation_status" var2="0"/>'
FAILED='<condition var1="tw_operation_status" op="!=" var2="0"/>'
COMMIT=OK+prior._exists(PASS)

def _jump(path):
    # Reset search and extension filters. No mount, scan command or install.
    return (('set','tw_file_location1='+path),('set','tw_name_filter='),
            ('set','fm_type_sort='),('set','tw_reload_fm=1'),('page',HOME))

def _back():
    return (lab._button('Files',72,1650,446,132,_jump('/sdcard'))+
            lab._button('Power menu',562,1650,446,132,lab._power('flash_done')))

def _gauge():
    # A single Fox variable expansion. Spell out units so the release
    # never depends on how adjacent percent escapes are parsed. Separate
    # zero from a missing sample, which numeric comparisons coerce to 0.
    def cond(op,n):
        return f'<condition var1="tw_battery" op="{op}" var2="{n}"/>'
    def gauge(known, guard):
        text='Live battery   %tw_battery% percent' if known else 'Live battery unavailable'
        color='#70EDC0' if known else lab.ORANGE
        return lab._label(text,402,'subhead',color,guard)
    return ''.join((gauge(True,cond('&gt;',0)+cond('&lt;',101)),
                    gauge(True,cond('=',0)),
                    gauge(False,cond('&lt;',1)+cond('!=',0)),
                    gauge(False,cond('&gt;',100))))

def _home():
    label=lab._label
    ready=prior._exists(DEMO)+prior._exists(PASS,True)
    missing=prior._exists(DEMO,True)
    finished=prior._exists(DEMO)+prior._exists(PASS)
    search=(('set','tw_name_filter='),('page','file_search'))
    return f'''<page name="{LAB}">
    <background color="{lab.DARK}"/>
    <template name="keys"/>
    {label('OrangeFox   /   R5.40',186,'title')}
    {label('Xperia 1 VII    /    RAM test',266,'body2',lab.ORANGE)}
    <fill color="{lab.ORANGE}"><placement x="444" y="328" w="192" h="6"/></fill>
    {_gauge()}
    {label('microSD marker found',492,guard=prior._exists(MARKER))}
    {label('Marker unavailable',492,'body1',lab.MUTED,prior._exists(MARKER,True))}
    {label('Signed diagnostic',638,'subhead')}
    {label(DEMO,716,'body1',lab.MUTED)}
    {lab._button('Test ZIP',72,808,936,148,QUEUE,True,ready)}
    {label('pdx540.zip missing',878,'subhead',lab.RED,missing)}
    {label('RAM test already completed',878,'subhead',lab.MUTED,finished)}
    {label('Confirmation required',1042,'body2',lab.ORANGE,ready)}
    {label('Use Power menu to finish.',1042,'body2',lab.MUTED,finished)}
    {label('Stop here. Use Power menu.',1042,'body2',lab.RED,missing)}
    {lab._button('Files',72,1200,446,128,_jump('/sdcard'))}
    {lab._button('microSD',562,1200,446,128,_jump('/external_sd'))}
    {lab._button('Search',72,1372,446,128,search)}
    {lab._button('Power menu',562,1372,446,128,lab._power(LAB))}
    {label('The test can run without a marker.',1634,'body1',lab.MUTED,ready)}
    <action><touch key="back"/><action function="page">{HOME}</action></action>
    <action><touch key="home"/><action function="page">main</action></action>
    </page>
    '''

def _main(s):
    # Change the two unlocked destinations only. Leave first_start, password
    # checks and the native tab routing untouched.
    s=base._once(s,prior._home(),_home())
    return base._once(s,'tw_clear_destination=pdx539_home','tw_clear_destination='+HOME,2)

def _files(s):
    previous=lab._bar().replace('R5.38a ZIP lab','R5.39a ZIP lab').replace('pdx538_home','pdx539_home')
    new=previous.replace('R5.39a ZIP lab','R5.40 RAM test').replace('pdx539_home',LAB)
    return base._once(s,previous,new)

def _confirmation():
    # The same native shape-based slider, hit area and guarded labels.
    # One extra guard hides every swipe affordance after a completed run.
    s=prior._confirmation()
    s=base._once(s,'R5.39a','R5.40')
    old=prior._conditions(prior.GUARD)+prior._exists(prior.DEMO)
    new=prior._conditions(GUARD)+prior._exists(DEMO)+prior._exists(PASS,True)
    return base._once(s,old,new,8)

def _flag(name):
    return prior._exists(STATUS+name)

def _results():
    # No UI action sets these files. The signed diagnostic creates a unique
    # flag for each value and publishes pass last. Always require both the
    # commit and success from the native installer, including for errno.
    def row(text,y,guard,color=lab.LIGHT,x=540,font='body2'):
        return (f'<text>{COMMIT}{guard}<font resource="{font}" color="{color}"/>'
                f'<placement x="{x}" y="{y}" placement="4"/><text>{text}</text></text>')
    out=[row('PDX540 PASS',232,'',lab.ORANGE),
         row('CARD RO',310,_flag('card_ro')),
         row('CARD ERROR',310,_flag('card_error'),lab.RED),
         row('MARKER MATCH',386,_flag('marker_match'))]
    for state in ('missing','error'):
        for reason in (('dir','open') if state=='missing' else REASONS):
            out.append(row('MARKER '+state.upper()+' / '+reason.upper(),386,
                           _flag('marker_'+state)+_flag('mark_'+reason),lab.ORANGE))
    for errno in ERRNOS:
        title='E'+str(errno) if type(errno) is int else 'OTHER'
        out.append(row(title,386,_flag('mark_e_'+str(errno)),lab.ORANGE,930,'caption'))
        out.append(row('BAT '+(title if title!='OTHER' else 'ERROR'),462,
                       _flag('bat_error')+_flag('bat_e_'+str(errno)),lab.ORANGE))
    for step in BAT_STEPS:
        out.append(row(step.upper(),462,_flag('bat_error')+_flag('bat_step_'+step),
                       lab.ORANGE,916,'caption'))
    for n in range(101):
        out.append(row(f'BAT {n}%%',462,_flag('bat_'+str(n))))
    return ''.join(out)

def _result():
    # The level in this block is explicitly an updater snapshot. The live
    # gauge in Files and the lab continues to use Fox's numeric variable.
    missing=OK+prior._exists(PASS,True)
    console=base._once(prior._console(),'y="336" w="1008" h="1200"','y="640" w="1008" h="936"')
    return f'''<page name="flash_done">
    <background color="{lab.DARK}"/>
    <template name="keys"/>
    {lab._label('{@successful}',138,'title','#70EDC0',OK)}
    {lab._label('{@failed}',138,'title',lab.RED,FAILED)}
    {_results()}
    {lab._label('No diagnostic receipt',310,'subhead',lab.RED,missing)}
    {lab._label('Review the log. Do not retry.',400,'body2',lab.MUTED,missing)}
    {lab._label('Review the log. Do not retry.',310,'body2',lab.MUTED,FAILED)}
    {lab._label('Installer log',560,'body2',lab.MUTED)}
    {console}
    {_back()}
    <action><touch key="home"/><action function="page">main</action></action>
    </page>'''

def _install(s):
    s=base._once(s,prior._confirmation(),_confirmation())
    return base._once(s,prior._result(),_result())

def _render(files):
    base._pins(files,BEFORE)
    base._pins(files,DEPENDENCIES)
    out=dict(files)
    for path,edit in ((MAIN,_main),(FILES,_files),(INSTALL,_install)):
        result=edit(bytes(files[path][1]).decode()).encode()
        ET.fromstring(result)
        out[path]=(0o100644,result)
    return out

def verify(files):
    if set(AFTER)!=set(BEFORE):
        raise ValueError('r540_ui_pin_count')
    base._pins(files,DEPENDENCIES)
    base._pins(files,AFTER)
    return True

def apply(files):
    out=_render(files)
    verify(out)
    return out
