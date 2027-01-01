# Copyright (c) 2027 Jonathan Yantis. MIT.
import ctypes as ct
import tempfile
import unittest

import loracell_hotspot as hs
import loracell_virtual as vc


class HotspotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.lib=hs.build(tmp.name)
        cls.vc=vc.build(tmp.name)

    def setUp(self):
        self.g=hs.Gateway(self.lib)
        self.ptr=self.g.ptr

    def permit(self,n=4):
        self.assertTrue(self.lib.hs_permit(self.ptr,0,1,4,n,500))

    def enroll(self,conn):
        i=self.g.write(0,conn,hs.JOIN,conn+100)
        self.assertTrue(i)
        n,(r,)=self.g.pack(0,216,1)
        self.assertEqual((i,hs.JOIN,53),(r.slot,r.kind,n))
        self.assertTrue(self.lib.hs_finish(self.ptr,0,1,i,r.token,100+conn,450))
        return r

    def test_default_deny_and_loss_of_trust(self):
        self.assertFalse(self.g.write(0,1,hs.JOIN,101))
        self.assertFalse(self.lib.hs_permit(self.ptr,0,1,4,9,500))
        self.assertFalse(self.g.write(0,1,hs.JOIN,101))
        self.assertTrue(self.lib.hs_permit(self.ptr,0,2,4,1,400))
        self.assertFalse(self.g.write(0,1,hs.JOIN,101,False))
        self.assertTrue(self.g.write(0,1,hs.JOIN,101))
        self.assertFalse(self.g.write(0,2,hs.JOIN,102))
        self.assertFalse(self.g.write(0,1,hs.DATA,101))
        self.assertFalse(self.g.write(0,1,hs.DATA,101,False))
        self.assertEqual((0,[]),self.g.pack(0,216,8))
        self.lib.hs_stop(self.ptr)
        self.assertFalse(self.lib.hs_permit(self.ptr,1,2,4,1,400))

    def test_grant_requires_sent_proof_and_unique_identity(self):
        self.permit()
        self.enroll(0)
        self.assertEqual(2,self.g.write(0,2,hs.JOIN,100))
        self.assertEqual(2,self.lib.hs_status(self.ptr,0,2))
        self.assertFalse(self.lib.hs_finish(self.ptr,0,1,2,65536,102,200))
        _,(join,)=self.g.pack(0,216,8)
        for epoch,addr,end in ((0,102,300),(1,100,300),(1,0,300),(1,102,501)):
            self.assertFalse(self.lib.hs_finish(self.ptr,0,epoch,2,join.token,addr,end))
        self.assertFalse(self.lib.hs_finish(self.ptr,60,1,2,join.token,102,200))
        self.assertEqual(1,self.lib.hs_status(self.ptr,60,2))

    def test_stale_rejoin_and_handoff(self):
        self.permit()
        r=self.enroll(0)
        self.assertEqual(0,self.lib.hs_route(self.ptr,0,1,r.slot,1,100))
        self.assertLess(self.lib.hs_route(self.ptr,0,1,r.slot,1,101),0)
        self.assertTrue(self.g.write(1,0,hs.DATA,77))
        _,(pending,)=self.g.pack(2,216,8)
        self.lib.hs_close(self.ptr,0)
        self.assertFalse(self.lib.hs_finish(self.ptr,3,1,1,pending.token,100,0))
        self.assertTrue(self.g.write(3,0,hs.JOIN,101))
        _,(new,)=self.g.pack(4,216,8)
        self.assertEqual(r.slot,new.slot)
        self.assertNotEqual(new.token,r.token)
        self.assertFalse(self.lib.hs_finish(self.ptr,5,1,1,r.token,100,300))
        self.assertTrue(self.lib.hs_finish(self.ptr,5,1,1,new.token,101,300))
        self.assertLess(self.lib.hs_route(self.ptr,5,1,1,r.token>>16,100),0)
        self.assertTrue(self.lib.hs_permit(self.ptr,6,2,5,4,400))
        self.assertLess(self.lib.hs_route(self.ptr,6,1,1,new.token>>16,101),0)
        self.assertFalse(self.g.write(6,0,hs.DATA,78))
        self.assertEqual((0,[]),self.g.pack(6,216,8))

    def test_round_robin_and_stable_retries(self):
        self.permit(8)
        for i in range(1,9): self.enroll(i)
        self.assertLessEqual(self.lib.hs_bytes(),768)
        self.assertEqual((0,[]),self.g.pack(0,216,8))
        for i in range(1,9):
            self.assertTrue(self.g.write(1,i,hs.DATA,i))
            self.assertFalse(self.g.write(1,i,hs.DATA,88))
        self.assertEqual(4,self.lib.hs_status(self.ptr,1,1))
        seen=[]
        for t in range(2,6):
            size,records=self.g.pack(t,216,8)
            self.assertEqual((size,len(records)),(159,3))
            seen.extend(records)
        self.assertEqual([r.slot for r in seen],list(range(1,9))+list(range(1,5)))
        self.assertEqual(seen[:4],seen[-4:])
        self.assertTrue(self.lib.hs_finish(self.ptr,6,1,1,seen[0].token,101,0))
        self.assertFalse(self.lib.hs_finish(self.ptr,6,1,1,seen[0].token,101,0))
        self.assertEqual(3,self.lib.hs_status(self.ptr,6,1))
        self.assertEqual((0,[]),self.g.pack(181,216,8))
        self.assertEqual(0,self.lib.hs_status(self.ptr,500,1))

    def test_idle_mask_and_capacity_bound(self):
        self.permit()
        self.enroll(1)
        self.enroll(2)
        self.assertTrue(self.g.write(0,2,hs.SAMPLE,777))
        self.assertEqual((0,[]),self.g.pack(0,52,1))
        n,(item,)=self.g.pack(1,53,8)
        self.assertEqual((29,2,777),(n,item.slot,item.msg))
        self.assertEqual(1,self.lib.hs_tick(self.ptr,5))
        self.assertEqual(0,self.lib.hs_tick(self.ptr,4))
        self.assertFalse(self.g.write(5,2,hs.SAMPLE,777))

    def test_tower_policy_replay_and_revoke(self):
        t=(ct.c_uint32*(self.lib.hs_gate_bytes()//4))()
        self.assertLessEqual(self.lib.hs_gate_bytes(),112)
        def test(kind=hs.JOIN,token=65536,slot=1,addr=55,epoch=9,site=2,commit=1,now=0):
            return self.lib.hs_gate_check(t,now,epoch,site,slot,token,kind,addr,150,commit)
        self.assertFalse(test())
        self.assertTrue(self.lib.hs_gate_policy(t,9,2,2,200))
        self.assertFalse(test(epoch=8))
        self.assertFalse(test(site=3))
        self.assertFalse(test(slot=3))
        self.assertFalse(test(hs.DATA,65537))
        self.assertEqual(1,test())
        self.assertEqual(2,test())  # lost approval may be repeated
        self.assertFalse(test(slot=2))  # conflicting active address
        self.assertFalse(test(hs.DATA,65537,addr=56))
        self.assertEqual(1,test(hs.DATA,65537,commit=0))
        self.assertEqual(1,test(hs.DATA,65537))  # pressure did not advance custody
        self.assertEqual(2,test(hs.DATA,65537))
        self.assertFalse(test(hs.DATA,65538,now=150))
        self.lib.hs_gate_drop(t,9,1,1)
        self.assertFalse(test(hs.DATA,65538))
        self.assertFalse(test())
        self.assertEqual(1,test(token=131072))
        self.assertFalse(self.lib.hs_gate_policy(t,10,2,0,300))
        self.assertFalse(test(hs.DATA,131073))
        self.assertFalse(test(token=196608,epoch=10))

    def test_queue_spam_cannot_starve_another_guest(self):
        self.permit()
        self.enroll(1)
        self.assertTrue(self.g.write(0,1,hs.DATA,1))
        self.assertTrue(self.g.write(0,2,hs.JOIN,102))
        first=self.g.pack(0,77,1)[1][0]
        second=self.g.pack(1,77,1)[1][0]
        self.assertEqual({first.kind,second.kind},{hs.DATA,hs.JOIN})
        self.assertFalse(self.lib.hs_permit(self.ptr,2,2,4,0,400))
        self.assertFalse(self.lib.hs_status(self.ptr,2,1))
        self.assertEqual((0,[]),self.g.pack(3,216,8))


    def test_multiword_ready_mask(self):
        fleet=vc.Fleet(self.vc,100)
        select=self.vc.vc_next_ready
        select.argtypes=ct.POINTER(vc.Pool),ct.c_uint,ct.POINTER(ct.c_uint32)
        select.restype=ct.c_uint
        fleet.assign(1,100,1)
        mask=(ct.c_uint32*4)(2,0,0,8)
        self.assertEqual([select(fleet.pool,vc.PENDING,mask) for _ in range(4)],[2,100,2,100])
        self.assertTrue(fleet.accept(2,1))
        self.assertEqual(select(fleet.pool,vc.ACTIVE,mask),2)
        self.assertEqual(select(fleet.pool,vc.PENDING,mask),100)

    def test_gatt_client_through_compiled_scheduler(self):
        import asyncio
        import loracell_hotspot_client as client

        self.permit()
        g=self.g
        grant=bytes([17])*48
        class Connection:
            is_connected=True
            async def read_gatt_char(self,attr):
                assert attr==client.STATUS
                return bytes([g.lib.hs_status(g.ptr,0,7)])

            async def start_notify(self,attr,callback):
                assert attr==client.FRAME
                self.callback=callback

            async def stop_notify(self,attr):
                assert attr==client.FRAME
                g.lib.hs_close(g.ptr,7)

            async def write_gatt_char(self,attr,wire,response):
                assert attr==client.FRAME and response
                slot=g.lib.hs_write(g.ptr,0,7,1,wire,len(wire))
                if not slot: raise ValueError('denied')
                if wire[0]==hs.JOIN:
                    _,(record,)=g.pack(0,216,1)
                    assert record.body==wire[1:]
                    if g.lib.hs_finish(g.ptr,0,1,slot,record.token,107,450):
                        self.callback(attr,bytes([hs.JOIN])+grant)

        async def run():
            ble=Connection()
            proof=bytes([12])*48
            with self.assertRaises(PermissionError):
                async with client.connect(ble,proof,lambda reply:False):
                    self.fail('failed verification')
            async with client.connect(ble,proof,lambda reply:reply==grant) as session:
                await session.send(hs.DATA,bytes([49])*48)
                with self.assertRaises(BlockingIOError):
                    await session.send(hs.SAMPLE,bytes(24))
                _,(r,)=g.pack(0,216,1)
                self.assertEqual(r.body,bytes([49])*48)
                self.assertTrue(g.lib.hs_finish(g.ptr,0,1,r.slot,r.token,107,0))
                self.assertEqual(g.lib.hs_route(g.ptr,0,1,r.slot,r.token>>16,107),7)
                with self.assertRaises(asyncio.TimeoutError):
                    await session.receive(.001)  # custody alone did not create a receipt
                ble.callback(client.FRAME,bytes([hs.RECEIPT])+bytes(48))
                self.assertEqual(await session.receive(),(hs.RECEIPT,bytes(48)))
            with self.assertRaises(ConnectionError):
                await session.send(hs.DATA,bytes(48))
            self.assertEqual(g.lib.hs_status(g.ptr,0,7),client.AVAILABLE)

        asyncio.run(run())


    def test_directory_opt_in_and_binary_twin(self):
        import loracell_config as cfg
        import loracell_config_binary as wire
        import loracell_twin as twin
        raw,plans=cfg.book()
        self.assertEqual(hs.tower_policy(plans['solo'],'solo'),(0,1,5,34))
        old=wire.unsigned('solo',raw['solo'],1,1)
        config=raw['solo']+'\n  hotspot-limit 4\n'
        encoded=wire.unsigned('solo',config,1,1)
        self.assertEqual(len(encoded),len(old)+2)
        node,text,_,_=wire.unpack_verified(encoded)
        self.assertEqual(node.one('hotspot-limit'),'4')
        plan=twin.desired('solo',{'solo':text},[node])
        def cap(plan):
            return hs.tower_policy(twin.compile_plan(plan)[1]['solo'],'solo')[0]
        self.assertEqual(cap(plan),4)
        down=twin.interface_command(plan,'solo','lora0','shutdown')
        self.assertEqual(cap(down),0)
        self.assertEqual(cap(twin.interface_command(down,'solo','lora0','no shutdown')),4)
        for name,k in [('solo',0),('solo',9),('ridge-bh1',2)]:
            with self.assertRaises(ValueError):
                cfg.parse(name,raw[name]+f'\n  hotspot-limit {k}\n')
        for nodes in (plans['mixed'],cfg.preset_nodes('ring24')):
            owners=[n for n in nodes if 'directory' in n.features]
            owners[0].args['hotspot-limit']=['2']
            with self.assertRaises(ValueError):
                cfg.validate(nodes)
            owners[1].args['hotspot-limit']=['2']
            cfg.validate(nodes)
            self.assertEqual(hs.tower_policy(nodes,owners[0].name)[0],2)

    def test_tower_rejects_malformed_aggregates(self):
        items=(hs.Item*8)()
        def parse(raw):
            return self.lib.hs_unpack(raw,len(raw),items)
        join=bytes([0x11,0,1,0,0])+bytes(48)
        data=bytes([0x22,0,1,0,1])+bytes(48)
        self.assertEqual(parse(b''),0)
        self.assertEqual(parse(join+data),2)
        self.assertEqual((items[1].slot,items[1].offset,items[1].length),(2,58,48))
        for raw in [join+bytes([0x12])+join[1:],data*2,join+data[:-1],join+b'x',
                    bytes(193),bytes([0x10])+join[1:],bytes([0x21])+join[1:]]:
            self.assertEqual(parse(raw),-1)

    def test_bad_frames(self):
        self.permit()
        for wire in (b'',b'\x01',b'\x01'+bytes(49),b'\xff'+bytes(48)):
            self.assertFalse(self.lib.hs_write(self.ptr,0,1,1,wire,len(wire)))
        for raw in (b'\x11',b'\x21'+bytes(52),b'\x11\x00\x01\0\0x'):
            with self.assertRaises(ValueError):list(hs.decode(raw))

    def test_network_denied_underfilled_grant_and_idle(self):
        for policy in (hs.Policy(),hs.Policy(True,sf=10,slot_ms=120),hs.Policy(True,ble_loss=100)):
            row=hs.trial(self.lib,policy,4,10,10,101,'batch')
            self.assertEqual(row['offered_dm'],40)
            self.assertEqual((row['tx'],row['confirmed'],row['joined']),(0,0,0))
        row=hs.trial(self.lib,hs.Policy(True,cap=2,loss=0,ble_loss=0),4,0,0,101,'batch')
        self.assertEqual((row['denied'],row['joined'],row['tx']),(4,4,8))

    def test_matched_load_and_failure(self):
        for mode in ('single','batch'):
            row=hs.trial(self.lib,hs.Policy(True,loss=0,ble_loss=0),4,24,12,2,mode)
            self.assertEqual((row['delivered'],row['confirmed'],row['samples']),(96,96,48))
        row=hs.trial(self.lib,hs.Policy(True,loss=100),4,24,12,2,'batch')
        self.assertEqual((row['joined'],row['confirmed'],row['samples']),(0,0,0))
        self.assertGreater(row['lost'],0)

    def test_custody_is_not_a_receipt(self):
        row=hs.trial(self.lib,hs.Policy(True,outage=300),4,80,24,61305,'batch')
        self.assertGreater(row['delivered'],0)
        self.assertLessEqual(row['confirmed'],row['delivered'])
        self.assertLess(row['confirmed'],row['offered_dm'])


if __name__=='__main__':
    unittest.main()
