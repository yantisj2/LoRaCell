"""Copyright (c) 2026 Jonathan Yantis. MIT. Offline regional scheduling tests."""
import unittest
from collections import Counter
from unittest.mock import patch

import loracell_pass as p
from loracell_pass import active, t, mesh
from loracell_overlap import Overlap


class Mountains(unittest.TestCase):
    def test_geography_and_route_budget(self):
        for name,distribution in p.SHAPES.items():
            for crossing in p.PASSES:
                with p.fixture(name,crossing) as graph:
                    a=p.Region(graph,'ridge','festival')
                    self.assertEqual(tuple(sum(t.PARENT[i]==h for i in p.LEAVES) for h in p.HUBS),
                                     distribution)
                    self.assertTrue(all(t.PARENT[i]//3==(i%6)//3 for i in t.PARENT))
                    self.assertEqual(len(t.next_hop(a,False)),36*35)
                    self.assertEqual(len(t.links(a)),37+(crossing=='bypass'))
                    self.assertEqual(sum(a.demand(i)[0] for i in t.PARENT),p.TARGET)
                    self.assertLessEqual(max(len(mesh.route(a,i,j)) for i in t.PARENT for j in t.PARENT),7)
        self.assertEqual(mesh.CLIENT,24)
        self.assertEqual(len(t.PARENT),24)

    def test_hardware_and_calendar(self):
        for crossing in p.PASSES:
            with p.fixture('uneven',crossing) as graph:
                for mode,boards in zip(p.PLANS,(36,42,46,50)):
                    a=active.Run('busy2','festival',mode,graph)
                    case=a.case()
                    self.assertEqual(case.boards,boards)
                    with t.model(case):
                        m=active.build(a,1710)
                    used=Counter()
                    for tick in range(36):
                        events=p.calendar(a,m.shapes,tick)
                        self.assertTrue(t.check(case,events))
                        for k,r,at,n,w in events:
                            if k=='R' and r[0] in (7,9):
                                for e,up,*_ in r[1]:
                                    used[e,up]+=1
                    self.assertEqual(len(used),len(t.links(case))*2)
                    for edge in range(30,len(t.links(case))):
                        for up in (True,False):
                            self.assertEqual(used[edge,up],12 if mode=='shared' else 72)

    def test_repeats_do_not_mint_receipts_or_extra_listeners(self):
        with p.fixture('uneven','bypass') as graph:
            peer=Overlap(mesh.Profile('mediumfast','festival',graph),1710)
            post=next(q for q in peer.m.group_offer if q.topic=='regional' and p.START<=q.born<p.END)
            site=peer.m.home[post.sender]
            peer.now=post.born+p.S
            with patch.object(peer,'hear',return_value=False):
                self.assertFalse(peer.receive_group(post,site,site,set()))
            with patch.object(peer,'hear',return_value=True):
                self.assertTrue(peer.receive_group(post,site,site,set()))
                listeners=len(post.heard)
                self.assertEqual(peer.c['later_rx'],listeners)
                self.assertFalse(peer.receive_group(post,site,site,set()))
                self.assertEqual(peer.c['listener_dupes'],listeners)
                self.assertEqual(peer.c['regional60'],listeners)
                self.assertFalse(peer.ack)

    def test_client_cancels_router_keeps(self):
        with p.fixture('uneven','pass') as graph:
            peer=Overlap(mesh.Profile('mediumfast','festival',graph),1710)
            post=next(q for q in peer.m.group_offer if q.topic=='regional')
            peer.now=post.born+p.S
            packet=mesh.Packet('group',post,(0,),post.expires,seen=set(t.PARENT))
            for j in (1,6):
                peer.queue(mesh.Packet('group',post,(0,j),post.expires,1,seen=packet.seen))
            with patch.object(peer,'hear',return_value=True):
                peer.flood(packet,set())
            self.assertIn(('group',post,1),peer.pending)
            self.assertNotIn(('group',post,6),peer.pending)
            self.assertEqual(peer.c['cancelled'],1)
            self.assertFalse(peer.ack)

    def test_airtime_and_overheard_echo(self):
        with p.fixture('uneven','pass') as graph:
            peer=Overlap(mesh.Profile('mediumfast','festival',graph),1710)
            post=peer.m.groups[0][0]
            src=post.sender+mesh.CLIENT
            hop=peer.site(src)
            key='data',post,src
            packet=mesh.Packet('data',post,(src,hop),post.expires,1)
            peer.waiting[key]=packet
            with patch.object(peer,'hear',return_value=False):
                peer.echo(packet,hop,set())
            self.assertIn(key,peer.waiting)
            with patch.object(peer,'hear',return_value=True):
                peer.echo(packet,hop,set())
            self.assertNotIn(key,peer.waiting)
            self.assertFalse(peer.ack)
            self.assertEqual(peer.c['echo_stop'],1)


if __name__=='__main__':
    unittest.main()
