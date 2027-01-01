# Copyright (c) 2026 Jonathan Yantis. MIT.
from copy import deepcopy
from dataclasses import replace
import unittest

from loracell_members import profiles, installation, membership, group_trial, station, twin


class Members(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net,cls.doc,cls.members,cls.paths=installation('meshcore')

    def test_pair(self):
        for protocol in ('meshcore','meshtastic'):
            n,d,m,p=installation(protocol)
            self.assertEqual(membership(m[:1],n,protocol)['active'],[])
            self.assertEqual(membership(m[:2],n,protocol)['active'],[130,230])
            self.assertEqual(membership(m,n,protocol)['active'],[130,230,330])
            self.assertEqual(membership(m[1:],n,protocol)['active'],[230,330])
            self.assertNotEqual(profiles()['meshcore'],profiles()['meshtastic'])
            row=group_trial(n,p,m,protocol,61305)
            self.assertEqual(row['dm_exports'],0)
            self.assertTrue(0 < row['heard10'] <= row['heard60'] <= row['listener_opportunities'])

    def test_no_inferred_rights(self):
        a,b,c=self.members
        for change in (dict(home='5/13'),dict(protocol='meshtastic'),dict(preset='mediumfast'),
                       dict(channel='different'),dict(verified=False),dict(epoch=0),
                       dict(current=False),dict(site='unattached')):
            state=membership([a,replace(b,**change)],self.net,'meshcore')
            self.assertEqual(state['discovered'],[130])
            self.assertFalse(state['active'])
        with self.assertRaises(ValueError):
            membership([a,a],self.net,'meshcore')

    def test_overlap(self):
        a,b,c=self.members
        def check(members,heard=()):
            return membership(members,self.net,'meshcore',heard=heard)
        self.assertFalse(check([a,replace(b,zone=a.zone)])['active'])
        self.assertEqual(check([a,b,replace(c,zone='')])['monitor'],[330])
        self.assertEqual(check([a,b,replace(c,zone=b.zone,node=12)])['active'],[130,230])
        common=[(230,'x'),(330,'x')]
        self.assertEqual(check([a,b,c],common)['monitor'],[330])
        self.assertFalse(check([a,b,c],common+[(330,'y'),(130,'y')])['active'])
        self.assertEqual(check([a,replace(b,current=False),replace(c,zone=b.zone)])['active'],[130,330])

    def test_expand_site(self):
        original=deepcopy(self.doc)
        def add(d,n,mode):
            return station(d,self.net.root,n,mode,authorized=True,pps=True)
        moved=add(original,102,'backhaul')
        expanded=add(moved,103,'access')
        self.assertEqual(original,self.doc)
        def nodes(d):
            return {n.node:n for n in twin.compile_plan(d)[1][d['plan']]}
        before,after=nodes(original),nodes(expanded)
        self.assertEqual(before[101].links,after[102].links)
        self.assertFalse(after[101].links)
        self.assertEqual({n.site for n in before.values()},{n.site for n in after.values()})
        self.assertEqual(after[103].site,after[101].site)
        for k,n in before.items():
            self.assertEqual(n.one('access'),after[k].one('access'))
            self.assertEqual(n.one('directory'),after[k].one('directory'))
        self.assertEqual(after[103].args['access'][-1],'6')
        with self.assertRaises(ValueError):
            add(add(expanded,104,'access'),105,'access')
        for node,mode in ((101,'access'),(102,'backhaul'),(112,'gateway')):
            with self.assertRaises(ValueError):
                add(moved,node,mode)
        for kw in ({'authorized':True},{'pps':True}):
            with self.assertRaises(ValueError):
                station(original,self.net.root,160,'access',**kw)


if __name__=='__main__':
    unittest.main()
