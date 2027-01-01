# Copyright (c) 2026 Jonathan Yantis. MIT.
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import loracell_border_plan as border
import loracell_config as cfg
import loracell_config_binary as wire
import loracell_core_media as media
import loracell_twin as twin
import loracell_tower_reports as reports


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw,cls.plans=cfg.book()

    def test_inventory(self):
        self.assertEqual((len(self.raw),len(self.plans)),(43,14))
        self.assertEqual(cfg.validate(self.plans['maximum']),32)
        self.assertEqual(cfg.setup(self.plans['fast']),cfg.site.Setup(4,1,3))
        for label in cfg.PRESETS:
            p=cfg.preset_nodes(label)
            self.assertEqual(len(p),28)
            cfg.validate(p)
            with self.assertRaises(ValueError):
                cfg.validate(p[:-1])

    def test_invalid(self):
        for name,old,new in [
            ('solo','clock source pps',''), ('solo','key-ref device','password abc'),
            ('solo','1024','1025'),('solo','sr channel-slot 1','sr channel-slot 9'),
            ('ridge-db','storage sd','storage flash'),('ridge-db','shutdown','no shutdown'),
            ('ridge-border','policy-version 12','policy-version 0'),
            ('ridge-mc','group import mc-local','group import wrong'),
            ('ridge','profile site-1','profile site-2'),('cabin','parent 101','parent 201'),
            ('ridge','router loracell 5/34','router loracell 5/512'),
            ('ridge','  storage flash','  storage flash\n  permit roaming')]:
            with self.subTest(name=name,old=old),self.assertRaises(ValueError):
                cfg.parse(name,self.raw[name].replace(old,new))

    def test_interface_lifecycle(self):
        original=twin.desired('dedicated',self.raw,self.plans['dedicated'])
        for iface in ('tower-wifi','lora0'):
            down=twin.interface_command(original,'ridge',iface,'shutdown')
            self.assertEqual(twin.interface_command(down,'ridge',iface,'shutdown'),down)
            raw,groups=twin.compile_plan(down)
            unit,source,_,_=wire.unpack_verified(wire.unsigned('ridge',raw['ridge'],7,1))
            self.assertEqual(source,raw['ridge'])
            self.assertFalse(unit.interface_up(iface))
            with self.assertRaises(ValueError):
                cfg.setup(groups['dedicated'])
            up=twin.interface_command(down,'ridge',iface,'no shutdown')
            self.assertEqual(up,original)
            self.assertEqual(twin.interface_command(up,'ridge',iface,'no shutdown'),up)
            self.assertTrue(cfg.parse('ridge',self.raw['ridge']).interface_up(iface))
        with self.assertRaises(ValueError):
            twin.interface_command(original,'unknown','tower-wifi','shutdown')
        with self.assertRaises(ValueError):
            twin.interface_command(original,'ridge','cellular0','no shutdown')
        with self.assertRaises(ValueError):
            twin.interface_command(original,'ridge','lora0','shutdown\n  no shutdown')
        label='star24'
        raw=dict(cfg.preset_files(label))
        plan=twin.desired(label,raw,cfg.preset_nodes(label))
        name=next(iter(raw))
        disabled=twin.interface_command(plan,name,'lora0','shutdown')
        self.assertEqual(twin.interface_command(disabled,name,'lora0','no shutdown'),plan)
        disabled['nodes'][name]['site']=7
        with self.assertRaises(ValueError):
            twin.compile_plan(disabled)

    def test_both_holders(self):
        for label,name,old,new in [
            ('dedicated','valley','client-limit 1024','client-limit 1023'),
            ('dedicated','ridge-bh1','pairs 1','pairs 2'),
            ('dedicated','ridge','channel-slot 1','channel-slot 2'),
            ('dedicated','ridge','access-point','station'),
            ('controllers','ridge-ap','backup 210','backup 211'),
            ('peered','ridge-border','policy-version 12','policy-version 11')]:
            p=[cfg.parse(name,self.raw[name].replace(old,new)) if n.name==name else n
               for n in self.plans[label]]
            with self.subTest(name=name,old=old),self.assertRaises(ValueError):
                cfg.validate(p)
        self.assertTrue(media.media_ok(1024,'flash'))
        self.assertFalse(media.media_ok(1025,'flash'))
        self.assertTrue(media.media_ok(1025,'sd'))
        for f in ['verified','current','present']:
            self.assertFalse(media.media_ok(1025,'sd',**{f:False}))

    def test_policy_and_gateways(self):
        self.assertEqual(len(border.verify(self.plans)),9)
        a,b=border.pairings(self.plans['peered'])[0]
        for cond in [dict(verified=False),dict(current=False),dict(used=8)]:
            self.assertFalse(border.grants(a,b,**cond))
        self.assertEqual(border.grants(a,b),{'roaming','dm-home'})

    def test_builder(self):
        for label,plan in self.plans.items():
            desired=twin.desired(label,self.raw,plan)
            raw,checked=twin.compile_plan(desired)
            self.assertEqual(checked[label],plan)
            for n in plan:
                self.assertEqual(wire.unsigned(n.name,self.raw[n.name],1,1),
                                 wire.unsigned(n.name,raw[n.name],1,1))
        desired=twin.desired('solo',self.raw,self.plans['solo'])
        desired['nodes']['solo']['router'].append('  invalid')
        with self.assertRaises(ValueError):
            twin.compile_plan(desired)

    def test_reconcile(self):
        n=cfg.parse('ridge-db',self.raw['ridge-db'])
        observed=dict(target=(n.home,n.node,n.site),fresh=True,capabilities={'tower-wifi','sd'},
                      schema=1,generation=2,digest='a')
        self.assertEqual(twin.reconcile(n,'a',2,observed),'blocked')
        for state,edits in [('current',{}),('unknown',dict(fresh=False)),('conflict',dict(digest='b')),
               ('blocked',dict(target=(n.home,1,2))),('blocked',dict(generation=3)),
               ('provision',dict(generation=0,claimed=True)),('blocked',dict(generation=0)),
               ('stage',dict(generation=1)),('incompatible',dict(capabilities={'tower-wifi'}))]:
            self.assertEqual(twin.reconcile(n,'a',2,observed|edits,authorized=True),state)

    def test_bank(self):
        n=cfg.parse('solo',self.raw['solo'])
        target=(n.home,n.node,n.site)
        p=wire.unsigned('solo',self.raw['solo'],5,3)
        good=dict(verified=True,committed=True)
        for i in range(len(p)):
            self.assertEqual(wire.recover_config('old',p[:i],target,4,3,**good),'old')
        for override in [{'verified':False},{'committed':False}]:
            self.assertEqual(wire.recover_config('old',p,target,4,3,**(good|override)),'old')
        self.assertNotEqual(wire.recover_config('old',p,target,4,3,**good),'old')
        for t,f,v in [(target,5,3),(target,4,2),((n.home,19,1),4,3)]:
            with self.assertRaises(ValueError):
                wire.candidate(p,t,f,v,verified=True)
        with self.assertRaises(ValueError):
            wire.unpack_verified(p[:-1]+b'\xff')
        self.assertEqual([len(wire.packets(i)) for i in (176,177,4032)],[1,2,23])
        with self.assertRaises(ValueError):
            wire.packets(4033)

    def test_review_export(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'out'
            wire.export(root,*wire.inventory(cfg.BOOK))
            self.assertEqual(len(list(root.glob('*.lcfg'))),127)
            self.assertEqual(len(list((root/'twins').glob('*.json'))),17)
            info=json.loads((root/'manifest.json').read_text())
            for name,entry in info['files'].items():
                raw=(root/(name+'.lcfg')).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(),entry['sha256'])
                self.assertEqual(hashlib.sha256(raw[:-64]).hexdigest(),entry['payload_sha256'])
                self.assertEqual(wire.unpack_verified(raw[:-64])[0].name,name)

    def test_observations(self):
        v=dict.fromkeys(reports.FIELDS,1)
        v.update(flags=0,seconds=900,dm=10,confirmed=9)
        a=reports.encode(v)
        b=reports.encode(v|{'node':2})
        expected={(i,1,900,1,1) for i in (1,2,3)}
        r=reports.totals(expected,[a,a,b])
        self.assertEqual((len(a),r['dm'],r['confirmed'],r['missing']),(48,20,18,1))
        r=reports.totals(expected,[a,reports.encode(v|{'confirmed':7}),b])
        self.assertEqual((r['dm'],r['invalid'],r['usable']),(10,1,1))
        with self.assertRaises(ValueError):
            reports.encode(v|{'confirmed':11})


if __name__=='__main__':
    unittest.main()
