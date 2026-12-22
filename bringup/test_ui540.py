# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic navigation, queue and status checks. No handset required."""
import unittest
from xml.etree import ElementTree as ET
import ui540 as ui


def actions(node):
    return [(a.get('function'),a.text or '') for a in node.findall('action')]


def visible(node,state,paths):
    for c in node.findall('condition'):
        key,value=c.get('var1'),c.get('var2')
        op=c.get('op','=')
        if key=='fileexists':
            ok=value in paths
        elif op in ('<','>'):
            ok=int(state[key])<int(value) if op=='<' else int(state[key])>int(value)
        else:
            ok=state[key]==value
        if ok==(op=='!='):
            return False
    return True


def labels(page,paths,successful=True):
    state={'tw_operation_status':'0' if successful else '1'}
    return [x.findtext('text').replace('%%','%') for x in page.findall('text')
            if visible(x,state,paths)]


def queue():
    state={'tw_busy':'0','tw_simulate_actions':'0'}
    queued=['different.zip']
    for k,v in actions(ET.fromstring(ui._home()).find('button')):
        if k=='queueclear':
            queued.clear()
        elif k=='set':
            name,value=v.split('=',1)
            state[name]=value.replace('%tw_file%',state.get('tw_file',''))
        elif k=='queuezip':
            queued.append(state['tw_filename'])
            state['tw_zip_queue_count']=str(len(queued))
            if any(state[key]!='0' for key in ui.OFF) or state['tw_signed_zip_verify']!='1':
                raise AssertionError('Unexpected queue options')
        elif (k,v)!=('page','flash_confirm'):
            raise AssertionError((k,v))
    return state,queued


class NativeFiles540(unittest.TestCase):
    def test_both_unlocked_destinations(self):
        source='tw_clear_destination=pdx539_home\n'*2+ui.prior._home()
        result=ui._main(source)
        self.assertEqual(result.count('tw_clear_destination=filemanagerlist'),2)
        self.assertNotIn('pdx539_home',result)
        with self.assertRaises(ValueError): ui._main(source+ui.prior._home())

    def test_independent_files_entry(self):
        bar=ui.lab._bar().replace('R5.38a ZIP lab','R5.39a ZIP lab').replace('pdx538_home','pdx539_home')
        tree=ET.fromstring(ui._files('<page><fileselector/>'+bar+'<template name="base_nav_basic"/></page>'))
        test,power=tree.findall('button')
        self.assertEqual(test.findtext('text'),'R5.40 RAM test')
        self.assertEqual(actions(test),[('page','pdx540_lab')])
        self.assertEqual(actions(power),[('set','tw_back=filemanagerlist'),('overlay','reboot')])
        self.assertIsNotNone(tree.find('fileselector'))
        self.assertEqual(tree.find('template').get('name'),'base_nav_basic')
        self.assertTrue(visible(test,{'tw_busy':'0'},set()))
        self.assertFalse(visible(test,{'tw_busy':'1'},set()))

    def test_jumps_never_mount_or_run(self):
        home=ET.fromstring(ui._home())
        self.assertEqual(home.get('name'),'pdx540_lab')
        buttons={b.findtext('text'):b for b in home.findall('button')}
        self.assertEqual(list(buttons),['Test ZIP','Files','microSD','Search','Power menu'])
        for label,path in (('Files','/sdcard'),('microSD','/external_sd')):
            sequence=actions(buttons[label])
            self.assertEqual(sequence[0],('set','tw_file_location1='+path))
            self.assertEqual(sequence[-1],('page','filemanagerlist'))
            self.assertTrue(all(k in ('set','page') for k,v in sequence))
        self.assertEqual(actions(buttons['Search'])[-1],('page','file_search'))
        self.assertEqual(actions(buttons['Power menu'])[-1],('overlay','reboot'))
        self.assertTrue(all(x.find('touch') is not None for x in home.findall('action')))
        self.assertFalse(home.findall('.//action[@function="flash"]'))

    def test_readonly_queue_is_exact(self):
        state,q=queue()
        self.assertEqual(q,['/sdcard/pdx540.zip'])
        self.assertEqual(state['tw_q_1'],'pdx540.zip')
        self.assertEqual(state['tw_zip_location'],'/sdcard')
        self.assertEqual(state['tw_install_reboot'],'0')
        self.assertEqual(state['tw_signed_zip_verify'],'1')
        self.assertEqual(state['tw_zip_queue_count'],'1')
        self.assertEqual(actions(ET.fromstring(ui._home()).find('button')).count(('queuezip','')),1)

    def test_swipe_rejects_each_invalid_state(self):
        panel=ET.fromstring(ui._confirmation())
        slider,=panel.findall('slider')
        self.assertEqual(actions(slider),[('flash','flash_zip')])
        self.assertEqual(panel.findall('.//action[@function="flash"]'),[slider.find('action')])
        state,_=queue()
        for control in (slider,*panel.findall('fill')):
            self.assertTrue(visible(control,state,{ui.DEMO}))
            self.assertFalse(visible(control,state,{ui.PASS,ui.DEMO}))
            self.assertFalse(visible(control,state,{ui.MARKER}))
            for k in (*ui.OFF,'tw_signed_zip_verify','tw_busy','tw_simulate_actions','tw_file',
                      'tw_filename','tw_zip_location','tw_zip_queue_count'):
                bad={**state,k:'1' if state[k]!='1' else '0'}
                self.assertFalse(visible(control,bad,{ui.DEMO}),k)

    def test_live_gauge_has_one_visible_label(self):
        home=ET.fromstring(ui._home())
        for n in range(-1,102):
            state=dict(tw_busy='0',tw_battery=str(n))
            labels=[t.findtext('text').replace('%tw_battery%',str(n)) for t in home.findall('text')
                    if t.findtext('text').startswith('Live battery') and visible(t,state,set())]
            self.assertEqual(labels,[f'Live battery   {n} percent' if 0<=n<=100 else 'Live battery unavailable'])

    def test_marker_does_not_gate_test_or_replace_live_gauge(self):
        home=ET.fromstring(ui._home())
        for paths in ({ui.DEMO},{ui.DEMO,ui.MARKER}):
            state=dict(tw_busy='0',tw_battery='83')
            self.assertTrue(visible(home.find('button'),state,paths))
            self.assertFalse(visible(home.find('button'),state,paths|{ui.PASS}))
            texts=[t.findtext('text') for t in home.findall('text') if visible(t,state,paths)]
            self.assertIn('Live battery   %tw_battery% percent',texts)
            self.assertEqual('microSD marker found' in texts,ui.MARKER in paths)
            self.assertEqual('Marker unavailable' in texts,ui.MARKER not in paths)
        self.assertNotIn('bat_',ui._home())
        self.assertNotIn(ui.prior.BAR,ui.CHANGES)


class Results540(unittest.TestCase):
    def setUp(self):
        self.page=ET.fromstring(ui._result())

    def test_installer_and_commit_required(self):
        sample={ui.STATUS+s for s in ('card_ro','marker_match','bat_83')}
        for successful in (False,True):
            for done in (False,True):
                paths=sample|({ui.PASS} if done else set())
                text=labels(self.page,paths,successful)
                self.assertEqual('{@successful}' in text,successful)
                self.assertEqual('{@failed}' in text,not successful)
                for label in ('PDX540 PASS','CARD RO','MARKER MATCH','BAT 83%'):
                    self.assertEqual(label in text,successful and done)
                self.assertEqual('No diagnostic receipt' in text,successful and not done)

    def test_all_battery_values_and_no_sample(self):
        for n in range(-1,102):
            text=labels(self.page,{ui.PASS,ui.STATUS+'bat_'+str(n)})
            values=[s for s in text if s.startswith('BAT ')]
            self.assertEqual(values,[f'BAT {n}%'] if 0<=n<=100 else [])
        self.assertNotIn('tw_battery',ui._result())

    def test_errno_details_and_codes(self):
        for errno in (0,1,2,5,6,11,13,19,20,22,40,61,110,'other'):
            flags=('card_error','marker_error','mark_open','mark_e_'+str(errno),
                   'bat_error','bat_e_'+str(errno))
            text=labels(self.page,{ui.PASS}|{ui.STATUS+k for k in flags})
            self.assertIn('CARD ERROR',text)
            self.assertIn('MARKER ERROR / OPEN',text)
            self.assertIn('E'+str(errno) if type(errno) is int else 'OTHER',text)
            self.assertIn('BAT E'+str(errno) if type(errno) is int else 'BAT ERROR',text)
            self.assertNotIn('MARKER MATCH',text)

    def test_battery_step_only_on_battery_error(self):
        for step in ('soc','pmic','charger','supply','cell','cap','read'):
            flags={ui.PASS,ui.STATUS+'bat_step_'+step,ui.STATUS+'bat_e_13'}
            self.assertNotIn(step.upper(),labels(self.page,flags))
            flags.add(ui.STATUS+'bat_error')
            reported=labels(self.page,flags)
            self.assertIn(step.upper(),reported)
            self.assertIn('BAT E13',reported)
            self.assertNotIn(step.upper(),labels(self.page,flags,False))

    def test_marker_status(self):
        for status in ('missing','error'):
            for reason in (('dir','open') if status=='missing' else ('dir','open','read','size','data','meta','type','close','card')):
                paths={ui.PASS,ui.STATUS+'mark_'+reason,ui.STATUS+'marker_'+status}
                text=labels(self.page,paths)
                shown=[s for s in text if s.startswith('MARKER')]
                self.assertEqual(shown,['MARKER '+status.upper()+' / '+reason.upper()])

    def test_manual_exit_and_console(self):
        self.assertIsNotNone(self.page.find('console'))
        files,power=self.page.findall('button')
        self.assertEqual(actions(files)[-1],('page','filemanagerlist'))
        self.assertEqual(actions(power),[('set','tw_back=flash_done'),('overlay','reboot')])
        for b in (files,power): self.assertFalse(visible(b,{'tw_busy':'1'},set()))
        self.assertTrue(all(t.find('touch') is not None for t in self.page.findall('action')))
        self.assertTrue(all(n.get('function') in (None,'set','page','overlay') for n in self.page.iter('action')))

    def test_exact_xml_delta(self):
        source='<pages>'+ui.prior._confirmation()+ui.prior._running()+ui.prior._result()+'</pages>'
        result=ui._install(source)
        self.assertIn(ui.prior._running(),result)
        self.assertEqual(set(ui.CHANGES),{ui.MAIN,ui.FILES,ui.INSTALL})
        self.assertEqual(set(ui.AFTER),set(ui.BEFORE))
        for k in ui.CHANGES:
            self.assertNotEqual(ui.AFTER[k],ui.BEFORE[k])
            self.assertRegex(ui.AFTER[k],r'^[a-f0-9]{64}$')
        with self.assertRaises(ValueError): ui.apply({})
        with self.assertRaises(ValueError): ui.verify({})
