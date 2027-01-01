# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline R2 boundary checks including the target allocator with a fault-injection stub."""
import ctypes as ct
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from .native import Turn, SRC, build, library, r

def ids(*values):
    return (ct.c_uint16*len(values))(*values)

class Compiled(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder=TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.c=library(build(folder.name))

    def arena(self,n,rotation=1,steady=False):
        size=self.c.lc_map_bytes(n)
        data=ct.create_string_buffer(size)
        self.assertFalse(self.c.lc_map_init(data,size-1,n,7,rotation,steady,12,160))
        self.assertTrue(self.c.lc_map_init(data,size,n,7,rotation,steady,12,160))
        return data

    def test_calendar_caps(self):
        c=self.c
        self.assertEqual(c.lc_map_bytes(0),0)
        self.assertEqual(c.lc_map_bytes(4609),0)
        for limit in (2048,4608):
            a=self.arena(limit,160)
            self.assertEqual(len(a),816+limit*26)
            for i,start in enumerate(range(0,limit,160)):
                owners=ids(*range(start+1,min(limit,start+160)+1))
                self.assertTrue(c.lc_map_add(a,1+i//7,i%7,1,0,owners,len(owners)))
            self.assertFalse(c.lc_map_add(a,17,6,1,0,ids(32767),1))
            self.assertTrue(c.lc_map_seal(a,ct.create_string_buffer(4096),4096))
            for j in range(limit):
                lane,phase=divmod(j,160)
                args=(a,160+phase,1+lane//7,lane%7,j+1,12,2,1)
                self.assertEqual(c.lc_accept(*args),1)
                self.assertEqual(c.lc_accept(*args),0)
            # Exact entries survive all intervening owners without FIFO eviction.
            self.assertEqual(c.lc_accept(a,160,1,0,1,12,2,1),0)

    def test_reject_bad_roster(self):
        c=self.c
        a=self.arena(6)
        scratch=ct.create_string_buffer(4096)
        for u in (0,32768):
            self.assertFalse(c.lc_map_add(a,1,1,2,0,ids(u),1))
        self.assertTrue(c.lc_map_add(a,1,1,2,0,ids(71),1))
        self.assertFalse(c.lc_map_add(a,1,2,1,0,ids(72),1))
        self.assertTrue(c.lc_map_add(a,1,3,1,0,ids(71),1))
        self.assertFalse(c.lc_map_seal(a,scratch,4095))
        self.assertFalse(c.lc_map_seal(a,scratch,4096))
        self.assertFalse(c.lc_turn_at(a,160,1,1,Turn()))

    def test_wrap_and_stale(self):
        for steady in (False,True):
            c=self.c
            a=self.arena(2,1,steady)
            for col,span in ((0,1),(1,2)):
                self.assertTrue(c.lc_map_add(a,1,col,span,159 if steady else 0,ids(32766+col),1))
            self.assertTrue(c.lc_map_seal(a,ct.create_string_buffer(4096),4096))
            self.assertFalse(c.lc_map_add(a,3,0,1,0,ids(1),1))
            start=319 if steady else 160
            self.assertFalse(c.lc_turn_at(a,159,1,1,Turn()))
            self.assertFalse(c.lc_turn_at(a,start,1,2,Turn()))
            for col,reps in ((0,4),(1,6)):
                u=32766+col
                for invalid in [(u,12,2,0),(u,11,2,1),(u,12,3,1),(900,12,2,1)]:
                    self.assertEqual(c.lc_accept(a,start,1,col,*invalid),-1)
                for k in range(reps):
                    self.assertEqual(c.lc_accept(a,start+k,1,col,u,12,2,1),int(k==0))
                self.assertFalse(c.lc_turn_at(a,start+reps,1,col,Turn()))
                self.assertEqual(c.lc_accept(a,start+160,1,col,u,12,3,1),1)
                self.assertEqual(c.lc_accept(a,start,1,col,u,12,2,1),-1)

    def test_full_queue(self):
        q,b=r.Queue(),r.Batch()
        self.c.lc_init(q)
        regular=r.Record(kind=3,expires=100)
        urgent=r.Record(kind=4,expires=100)
        for slot in range(184):
            self.assertEqual(self.c.lc_put(q,regular,0),slot)
        self.assertEqual(self.c.lc_put(q,regular,0),-1)
        for slot in range(184,192):
            self.assertEqual(self.c.lc_put_copy(q,urgent),slot)
        self.assertEqual(self.c.lc_put_copy(q,urgent),-1)
        self.assertEqual(q.used,192)
        self.assertFalse(self.c.lc_pack_limit(q,1,2,0,103,b))
        self.assertTrue(self.c.lc_pack_limit(q,1,2,0,104,b))
        self.assertEqual((b.n,b.taken[0],b.bytes,q.used),(1,184,104,191))
        self.assertEqual(self.c.lc_take(q,3),0)
        self.assertTrue(self.c.lc_pack_limit(q,100,101,0,168,b))
        self.assertEqual((b.discarded,q.used),(190,0))
        self.assertEqual(len(set(b.expired[:190])),190)

    def test_target_guard(self):
        # Compile the ESP-only path against a tiny fake heap. The real SDK
        # cross-link separately checks declarations and the resulting image.
        with TemporaryDirectory() as folder:
            d=Path(folder)
            (d/'esp_heap_caps.h').write_text("""
#define MALLOC_CAP_INTERNAL 1
#define MALLOC_CAP_SPIRAM 2
#define MALLOC_CAP_8BIT 4
size_t heap_caps_get_free_size(unsigned);
void *heap_caps_calloc(size_t, size_t, unsigned);
void heap_caps_free(void *);
""")
            (d/'main.c').write_text("""
#include "dormant.h"
#include "esp_heap_caps.h"
#include <assert.h>
#include <stdlib.h>
static size_t a,b;
static int calls,fail,extra,released;
size_t heap_caps_get_free_size(unsigned caps) {
    assert(caps==5 || caps==6);
    return caps==5 ? a : b;
}
void *heap_caps_calloc(size_t n,size_t bytes,unsigned caps) {
    assert(caps==6 && n==1 && bytes==lc_map_bytes(2048)+4096);
    ++calls;
    if (fail) return NULL;
    b-=bytes+extra;
    return calloc(n,bytes);
}
void heap_caps_free(void *p) { ++released; free(p); }
int main(void) {
    uint8_t *s=NULL;
    a=LC_INTERNAL_FLOOR+511;
    b=LC_EXTERNAL_FLOOR+lc_map_bytes(2048)+4096+1024;
    assert(!lc_map_reserve(2048,&s,512,1024) && !calls);
    ++a;
    assert(!lc_map_reserve(2048,&s,512,1025) && !calls);
    assert(!lc_map_reserve(2048,&s,SIZE_MAX,0) && !calls);
    fail=1;
    assert(!lc_map_reserve(2048,&s,512,1024) && calls==1 && !s);
    fail=0;
    extra=1;
    size_t old=b;
    assert(!lc_map_reserve(2048,&s,512,1024) && released==1 && !s);
    b=old;
    extra=0;
    lc_map *p=lc_map_reserve(2048,&s,512,1024);
    assert(p && s==(uint8_t *)p+lc_map_bytes(2048) && calls==3);
    heap_caps_free(p);
    return 0;
}
""")
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-DESP_PLATFORM',
                            '-I',folder,'-I',str(SRC),str(SRC/'dormant.c'),str(d/'main.c'),
                            '-o',str(d/'probe')],check=True)
            subprocess.run([str(d/'probe')],check=True)

    def test_pressure_limits(self):
        from .report import budgets
        rows={(x['role'],x['limit']):x for x in budgets(self.c)}
        for n in (2048,4608):
            radio=rows['radio',n]
            self.assertTrue(radio['passes'])
            self.assertTrue(radio['pass_plus_1k'])
            self.assertFalse(radio['pass_plus_2k'])
            self.assertEqual(radio['internal_cushion'],1536)
            self.assertFalse(rows['radio+sd',n]['pass_plus_1k'])
        self.assertTrue(rows['radio+sd',2048]['passes'])
        self.assertFalse(rows['radio+sd',4608]['passes'])
