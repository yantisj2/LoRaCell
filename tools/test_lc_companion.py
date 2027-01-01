# MIT
import subprocess
import tempfile
import unittest
from pathlib import Path
from collections import defaultdict
from lc_tak import client as c

class Companion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build=tempfile.TemporaryDirectory()
        subprocess.run(['sh','tools/lc_tak/build.sh',cls.build.name],check=True)
        cls.lib=c.library(Path(cls.build.name)/'companion.so')

    @classmethod
    def tearDownClass(cls):
        cls.build.cleanup()

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.keys=c.provision(True)
        self.users={u:self.open(u) for u in (1,2,7,13)}
        self.a,self.b=self.users[1],self.users[13]
        self.now=64800000000

    def open(self,u):
        return c.Client(self.lib,u,Path(self.tmp.name)/str(u),self.keys[u],defaultdict(list))

    def tearDown(self):
        for cl in self.users.values():
            cl.close()
        self.tmp.cleanup()

    def test_return_bound_to_durable_storage(self):
        raw=self.a.submit(c.CHAT,13,7,self.now,'Test & café')
        self.assertEqual(self.a.poll(self.now),raw)
        code,xml,reply=self.b.accept(raw,self.now+1000000)
        c.verify(raw,xml,'Test & café')
        self.assertEqual(code,2)
        self.b.close()
        self.b=self.users[13]=self.open(13)
        self.assertEqual(self.b.accept(raw,self.now+2000000),(4,b'',reply))
        self.assertEqual(self.a.poll(self.now+10000000),raw)
        self.assertEqual(self.a.accept(reply,self.now+12000000)[0],3)
        self.assertEqual(self.a.accept(reply,self.now+13000000)[0],0)
        self.assertIsNone(self.a.poll(self.now+24000000))
        with self.assertRaises(ValueError):
            self.a.submit(c.CHAT,13,7,self.now,'conflict')

    def test_loss_and_expiry(self):
        f=self.a.submit(c.CHAT,13,4,self.now,'Copy')
        for j in range(4):
            copy=self.a.poll(self.now+j*10000000)
            self.assertEqual(f,copy)
            code,_,ack=self.b.accept(copy,self.now+j*10000000)
            self.assertEqual(code,2 if j==0 else 4)
        self.assertIsNone(self.a.poll(self.now+45000000))
        self.assertEqual(self.a.accept(ack,self.now+180000000)[0],0)
        self.assertEqual(self.users[2].accept(ack,self.now)[0],-1)

    def test_audiences_and_freshness(self):
        f=self.users[2].submit(c.FIX,14,4,self.now)
        self.assertEqual(self.users[7].accept(f,self.now)[0],-1)
        code,xml,_=self.b.accept(f,self.now)
        c.verify(f,xml,'')
        self.assertEqual(code,1)
        self.assertEqual(self.b.accept(f,self.now)[0],0)
        self.assertEqual(self.a.accept(f,f.expiry)[0],0)
        self.assertEqual(self.a.accept(f[:-1]+bytes([f[-1]^1]),self.now)[0],-1)
        with self.assertRaises(ValueError):
            self.a.submit(c.CHAT,13,12,self.now,'é'*9)

    def test_limit(self):
        for i in range(32):
            self.a.submit(c.CHAT,13,i+1,self.now,'A')
        with self.assertRaises(ValueError):
            self.a.submit(c.CHAT,13,99,self.now,'B')

if __name__=='__main__':
    unittest.main()
