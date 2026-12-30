# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Gateway service policy, addressing, receipt scope and trace consistency."""
from dataclasses import replace
from pathlib import Path
import csv
import io
import unittest

import loracell_gateway as gw
import loracell_gateway_pair as pair
import loracell_gateway_sim as sim

DOCS=Path(__file__).resolve().parents[1]/'docs'
HOME=gw.Domain(5,34)
LC=(gw.Client(HOME,1207),7)
FAR=(gw.Client(gw.Domain(8,17),1207),9)
K=b'A'*32
MT=b'B'*32


def service():
    return gw.Service('ridge','us',HOME,1,('public','chat'),True,frozenset((LC,)))


class Routes(unittest.TestCase):
    def setUp(self):
        self.cfg=service()
        self.contact=gw.Contact(K,17,frozenset((LC,FAR)))
        self.a=gw.Gateway(self.cfg,[self.contact])
        self.b=gw.Gateway(gw.Service('other','mediumfast',HOME,7),
                          [gw.Contact(MT,42,frozenset())])

    def test_extensions_round_trip(self):
        for region in (0,5,255):
            for net in range(512):
                for number in (1,1207,32767):
                    user=gw.Client(gw.Domain(region,net),number)
                    name=gw.extension(user,HOME)
                    self.assertEqual(gw.parse(name+' msg',HOME),(user,None,'msg'))
        self.assertEqual(gw.extension(FAR[0],HOME),'@8/17/1207')
        self.assertEqual(gw.extension(gw.Client(gw.Domain(5,17),1207),HOME),'@17/1207')
        for s in ('@0 x','@256/1/1 x','@512/1 x','@32768 x','@-1 x',
                  '@1/1/1/1 x','@1!2 msg','@４ x','@1 '+('é'*9),'@1 a\nb'):
            with self.assertRaises(ValueError):
                gw.parse(s,HOME)

    def test_dm_and_explicit_reply(self):
        t=self.a.from_legacy(1,K,11,'@1207 Hello')
        self.assertEqual((t.source,t.target,t.text),('mc/ridge/17',LC,'Hello'))
        self.assertIsNone(self.a.from_legacy(2,K,11,'@1207 Hello'))
        self.assertIsNone(self.a.notice(3,t.ref,LC,'lc_endpoint'))
        self.assertEqual(self.a.from_legacy(4,K,12,'@8/17/1207 Hello').target,FAR)
        self.assertEqual(self.a.from_lc(5,LC,44,17,'OK').text,'@1207 OK')
        self.assertEqual(self.a.from_lc(6,FAR,44,17,'OK').text,'@8/17/1207 OK')
        self.assertIsNone(self.a.from_lc(7,FAR,44,17,'OK'))

    def test_no_implicit_enrollment_or_prefix_lookup(self):
        for key in (K[:6],K[:31]+b'Z',MT):
            with self.assertRaises(PermissionError):
                self.a.from_legacy(1,key,1,'@1207 hello')
        with self.assertRaises(PermissionError):
            self.a.from_legacy(1,K,1,'@17/1207 hello')
        with self.assertRaises(PermissionError):
            self.a.from_lc(1,(LC[0],8),1,17,'changed')
        with self.assertRaises(ValueError):
            gw.Gateway(self.cfg,[self.contact,replace(self.contact,key=MT)])
        with self.assertRaises(ValueError):
            gw.Gateway(self.cfg,[self.contact,gw.Contact(MT,2,frozenset(((LC[0],8),)))])

    def test_receipt_correlation_lifetime_and_epoch(self):
        t=self.a.from_legacy(0,K,11,'@1207!42 hello')
        with self.assertRaises(ValueError):
            self.a.from_legacy(2,K,12,'@1207!42 hello')
        self.assertIsNone(self.a.notice(2,t.ref,LC,'legacy_ack'))
        self.assertIsNone(self.a.notice(2,t.ref,FAR,'lc_endpoint'))
        self.assertIsNone(self.a.notice(2,t.ref,LC,'gateway_ack'))
        self.assertEqual(self.a.notice(3,t.ref,LC,'lc_endpoint').text,'LC 42 @1207 received')
        self.assertIsNone(self.a.notice(4,t.ref,LC,'lc_endpoint'))
        q=self.a.from_lc(5,LC,44,17,'OK',True)
        self.assertIsNone(self.a.notice(6,q.ref,K,'lc_endpoint'))
        self.assertEqual(self.a.notice(8,q.ref,K,'legacy_ack').target,(LC,44))
        other=gw.Gateway(replace(self.cfg,epoch=2),[self.contact])
        v=other.from_legacy(8,K,100,'@1207!42 hello')
        self.assertIsNone(other.notice(9,t.ref,LC,'lc_endpoint'))
        self.assertIsNone(other.notice(188,v.ref,LC,'lc_endpoint'))

    def test_group_direction_and_echo(self):
        self.assertIsNone(self.b.group(0,'legacy','public',None,1,'ok'))
        self.assertIsNone(self.a.group(0,'legacy','other',None,1,'ok'))
        self.assertIsNone(self.a.group(0,'lc','chat',FAR,1,'ok'))
        t=self.a.group(0,'lc','chat',LC,1,'ok')
        self.assertEqual((t.target,t.text),('public','[LC @1207] ok'))
        self.assertIsNone(self.a.group(1,'legacy','public',None,2,t.text))
        self.assertIsNone(self.a.group(2,'lc','chat',LC,7,'ok',relayed=True))
        incoming=self.a.group(3,'legacy','public','claim',3,'@1207 hi')
        self.assertEqual((incoming.kind,incoming.target),('group','chat'))
        self.assertIn('unverified',incoming.source)
        self.assertIsNone(self.a.group(4,'legacy','public','other name',3,'@1207 hi'))
        self.assertFalse(self.a.pending)

    def test_peer_permissions_and_status(self):
        off=gw.Pair(self.a,self.b)
        self.assertIsNone(off.group(0,'mc','public',1,'ok'))
        with self.assertRaises(PermissionError):
            off.dm(0,'mc',K,1,'@mt42 hello')
        link=gw.Pair(self.a,self.b,((K,MT),),('public','crew'))
        t=link.dm(0,'mc',K,1,'@mt42!07 hello')
        self.assertEqual((t.text,t.target),('@mc17 hello',MT))
        self.assertIsNone(link.dm(1,'mc',K,1,'@mt42!07 hello'))
        self.assertIsNone(link.notice(1,'mt',K,t.ref))
        self.assertEqual(link.notice(2,'mt',MT,t.ref).text,'MT 07 legacy ACK')
        self.assertIsNone(link.notice(2,'mt',MT,t.ref))
        self.assertEqual(link.dm(3,'mt',MT,1,'@mc17 ok').text,'@mt42 ok')
        g=link.group(4,'mc','public',2,'report')
        self.assertEqual((g.target,g.text),('crew','[MC] report'))
        self.assertIsNone(link.group(5,'mt','crew',3,g.text))
        self.assertIsNone(self.a.group(6,'legacy','public',None,4,g.text))

    def test_backpressure_and_expiry(self):
        self.a.history_limit=1
        self.a.from_legacy(1,K,5,'@1207 hi')
        with self.assertRaises(BufferError):
            self.a.from_legacy(2,K,6,'@1207 hi')
        self.assertIsNotNone(self.a.from_legacy(301,K,6,'@1207 hi'))

    def test_padding_and_bursts(self):
        self.assertEqual(sim.bytes_on_air('us','data',16),38)
        self.assertEqual(sim.bytes_on_air('us','data',25),38)
        self.assertEqual(sim.bytes_on_air('us','data',28),54)
        for mode,n in sim.ADVERT.items():
            self.assertLessEqual(sim.mesh.air(mode,n),400000)


class Sweep(unittest.TestCase):
    def test_edge_records(self):
        rows=sim.read(DOCS/'loracell-gateway-seeds.csv')
        self.assertEqual(len(rows),len(sim.SEEDS)*len(sim.MODES)*len(sim.LOADS)*len(sim.PLANS))
        with (DOCS/'loracell-outage-seeds.csv').open() as f:
            refs={int(r['seed']):r['outcomes'] for r in csv.DictReader(f) if
                  (r['home'],r['level'],r['option'])==('home4','plus','hybrid')}
        for r in rows:
            self.assertEqual(r['native'],refs[r['seed']])
        totals=list(sim.summarize(rows))
        buf=io.StringIO()
        sim.write(buf,totals)
        self.assertEqual(buf.getvalue(),(DOCS/'loracell-gateway.csv').read_text())
        for r in totals:
            if r['plan']=='select':
                self.assertEqual(r['limited'],0)
            if r['plan']=='small' and r['load']=='event':
                self.assertGreater(r['limited'],0)

    def test_peer_records_and_replay(self):
        with (DOCS/'loracell-gateway-pair-seeds.csv').open() as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len(rows),len(sim.SEEDS)*len(sim.LOADS)*4*2)
        buf=io.StringIO()
        sim.write(buf,list(pair.summarize(rows)))
        self.assertEqual(buf.getvalue(),(DOCS/'loracell-gateway-pair.csv').read_text())
        for side,c in pair.trial(sim.SEEDS[0],240,'select'):
            row=next(r for r in rows if (r['load'],r['plan'],r['origin'])==('busy','select',side))
            self.assertEqual(c,{k:int(row[k]) for k in c})


if __name__=='__main__':
    unittest.main()
