"""Offline LoRa backhaul checks. Copyright (c) 2026 Jonathan Yantis. MIT."""
import unittest
from collections import Counter
from dataclasses import replace
from unittest.mock import Mock

import qk_star as q
import qk_beats as access
from qk_field import Field


class Backhaul(unittest.TestCase):
    def test_same_cell_message_requires_tower_downlink(self):
        cell=access.Simulation(access.arguments(['--hours','1']))
        cell.tick=cell.first
        site=cell.sites['SR'][0]
        sender,recipient=cell.users[site][:2]
        start=cell.tick*q.BEAT
        post=access.Post(start,sender,'local',{site:(recipient,)},1,start+q.H)
        cell.accept_posts(sender,[post],False,start,100000)
        self.assertEqual(post.arrived,{site})
        self.assertFalse(post.heard)
        self.assertEqual(len(cell.dl[site]),1)
        due,_,_,down=cell.dl[site][0]
        self.assertIs(down.post,post)
        self.assertEqual(due,start+100000)
        self.assertFalse(any(cell.links.values()))

    def test_radio_plans(self):
        jobs=[(a,s) for a,seeds in q.study() for s in seeds]
        self.assertEqual(len(jobs),len(set(jobs)))
        plans={q.Config(a.spokes,a.radios,a.lend,route=a.route) for a,_ in jobs}
        for a in plans:
            with self.subTest(plan=a):
                self.assertTrue(q.validate(a))
        for a in (q.Config(7,2,route='tiered'),q.Config(8,1,False),
                  q.Config(3,3,route='peer'),q.Config(12,1,route='hybrid')):
            with self.assertRaises(ValueError):
                q.validate(a)

    def test_radio_cost_and_opportunities(self):
        for route,n,r,lend,boards,pairs in [
                ('shared',8,1,True,9,2),('shared',8,2,False,10,2),
                ('shared',8,2,True,10,4),('shared',8,4,True,12,8),
                ('tiered',8,2,True,10,8),('dedicated',8,2,False,18,8),
                ('peer',3,2,True,6,8),('hybrid',24,5,True,39,30)]:
            a=q.Config(n,r,lend,route=route)
            self.assertEqual(q.boards(a),boards)
            self.assertEqual(sum(len(row[3]) for row in q.calendar(a,0)),2*pairs)

    def test_local_wifi_retry_and_deadline(self):
        m=q.Star(q.Config(rate=0),1710)
        m.bus_rng.random=Mock(side_effect=[0,.5,0,0,0])
        self.assertEqual(m.local(0,40000,1),2*q.WIFI_US)
        self.assertIsNone(m.local(0,40000,2))
        self.assertEqual(m.local(0,1,0),0)
        self.assertIsNone(m.local(0,1,3))
        self.assertEqual((m.c['bus_requests'],m.c['bus_tries'],m.c['bus_retries']),(3,5,3))
        self.assertEqual((m.c['bus_deadline'],m.c['bus_missed']),(1,2))

    def test_packing_and_expiry(self):
        p,c=q.Pipe(),Counter()
        for _ in range(250):
            p.put((0,q.SENSOR,999,-1,()),c)
        self.assertEqual(c['sample_drop'],2)
        p.put((1,q.DATA,2,0,()),c)
        for _ in range(3):
            p.put((1,q.DATA,999,0,()),c)
        first=p.next_packet(2,2,c)
        self.assertEqual((c['post_expired'],first.size),(1,196))
        self.assertEqual([item[1] for item in first.items],[q.DATA]*3)
        self.assertEqual(len(p.next_packet(3,3,c).items),6)
        self.assertIs(p.next_packet(2+2*q.BEAT,2+2*q.BEAT,c),first)

    def test_only_busy_sites_collect(self):
        a=q.Config(3,2,rate=0,work='mixed',hours=3,collector='edge')
        m=q.Star(a,1710)
        self.assertEqual({src for _,_,src,item in m.arrivals if item[1]==q.LOCAL_BATCH},{0})
        self.assertEqual({src for _,_,src,item in m.arrivals if item[1]==q.SENSOR},{1,2})
        c=m.run()
        self.assertEqual(c['local_wanted'],96*20)
        self.assertEqual(c['samples'],(48+24)*20)
        self.assertEqual(c['local_wanted'],c['local_done'])
        m=q.Star(replace(a,collector='outage'),1710)
        m.collect_local(0,(q.H+1300*q.SEC,q.LOCAL_BATCH,2*q.H,-1,[(q.H,True)]))
        self.assertEqual((m.c['local_failed'],m.c['bus_tries'],m.up[0].n),(1,3,0))

    def test_no_path_no_delivery(self):
        a=q.Config(3,2,rate=60,work='seats8',hours=3,loss=100,route='tiered')
        c=q.simulate(replace(a,spokes=4),1710)
        self.assertGreater(c['dialogs'],0)
        self.assertGreater(c['retry'],0)
        self.assertEqual(c['rf_tx'],c['erased'])
        self.assertEqual(c['done']+c['acked']+c['collected']+c['groups_done'],0)

    def test_causal_dialogues_and_reference(self):
        a=q.Config(8,4,rate=60,loss=0)
        c=q.simulate(a,1710)
        ref=q.reference(a.rate,'62.5/38',.5,seeds=[1710])
        self.assertEqual(c['dialogs']*6,ref['planned'])
        self.assertEqual(c['done'],ref['planned'])
        self.assertEqual(c['complete'],c['dialogs'])
        self.assertEqual(c['acked'],c['done'])
        self.assertEqual(q.simulate(replace(a,ack=0),1710)['acked'],0)

    def test_passive_receiver_shared_blackout(self):
        m=object.__new__(Field)
        m.home=[1]
        m.found={(0,1):{},(0,2):{}}
        m.collision=False
        m.at,m.tick=100,1
        m.watched=Counter()
        m.blocks={}
        m.fade=Mock()
        m.fade.random.side_effect=[0,.9,.9,.9,.03,.9]
        m.uplink(0,7,50,[],[1,2],False)
        self.assertEqual(m.found[0,1],{'attempt':150})
        m.tick,m.at=2,300
        m.uplink(0,7,50,[],[1,2],False)
        self.assertEqual(m.found[0,1],m.found[0,2])
        self.assertEqual(m.found[0,1][2,0],350)
        self.assertNotIn((10,0),m.found[0,1])
        self.assertEqual(m.found[0,1][10,1],350)


if __name__=='__main__':
    unittest.main()
