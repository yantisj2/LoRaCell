# MIT. Bindings, synthetic CoT generator and independent checks of returned events.
import ctypes as C
import os
import struct
from collections import defaultdict
from time import perf_counter_ns
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from pathlib import Path

FIX,CHAT,ACK,POINT,HELP,CANCEL=range(1,7)
DESK=13
def team(u):
    return 14 if u<=6 else 15
def audience(u):
    return 16 if u in (1,7) else team(u)

def provision(full):
    keys=defaultdict(dict)
    for u in range(1,DESK):
        for link in [(u,DESK),(DESK,u)]:
            keys[u][link]=keys[DESK][link]=os.urandom(32)
        for group in {audience(u),team(u)}:
            key=os.urandom(32)
            for v in range(1,14):
                if group==16 or (v==DESK and (full or u in (1,7))) or (v<DESK and team(v)==group):
                    keys[v][u,group]=key
    return keys

class Frame(bytes):
    atak=True
    def __new__(cls,b):
        assert len(b)==48 and b[0]==1
        obj=super().__new__(cls,b)
        _,obj.kind,obj.src,obj.dst,obj.seq,when,ttl=struct.unpack_from('<BBBBIIB',b)
        obj.born=when*1000
        obj.expiry=obj.born+ttl*1000000
        return obj

def stamp(us):
    sec=us//1000000
    return f'2026-12-31T{sec//3600:02}:{sec//60%60:02}:{sec%60:02}.{us//1000%1000:03}Z'

def coords(src,when):
    j=when//30000000
    return 35+src/1000+(j%32)/100000,-82+src/1000+(j%21)/100000

def cot(src,dst,kind,seq,when,text):
    origin,target,mid=f'LC-{src}',f'LC-{dst}',f'LC-{src}-{seq}'
    lat,lon=coords(src,when)
    t=stamp(when)
    stale=stamp(when+(120 if kind==FIX else 180)*1000000)
    if kind in (FIX,POINT):
        uid=origin if kind==FIX else mid
        typ='a-f-G-U-C' if kind==FIX else 'b-m-p-s-m'
        detail=f'<contact callsign="{origin}"/>'
    else:
        lat=lon=0
        uid,typ=f'GeoChat.{origin}.{target}.{mid}','b-t-f'
        detail=(f'<__chat id="{target}" chatroom="{target}" senderCallsign="{origin}" messageId="{mid}" groupOwner="false">'
                f'<chatgrp id="{target}" uid0="{origin}" uid1="{target}"/></__chat>'
                f'<link uid="{origin}" type="a-f-G-U-C" relation="p-p"/>'
                f'<remarks source="BAO.F.ATAK.{origin}" to="{target}" time="{t}">{escape(text)}</remarks>')
    how='m-g' if kind==FIX else 'h-e'
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<event version="2.0" type="{typ}" uid="{uid}" time="{t}" '
            f'start="{t}" stale="{stale}" how="{how}"><point lat="{lat:.7f}" lon="{lon:.7f}" hae="9999999" '
            f'ce="5" le="9999999"/><detail>{detail}</detail></event>').encode()

def verify(f,xml,text):
    event=ET.fromstring(xml)
    assert event.get('time')==stamp(f.born) and event.get('stale')==stamp(f.expiry)
    if f.kind in (FIX,POINT):
        assert event.get('uid')==(f'LC-{f.src}' if f.kind==FIX else f'LC-{f.src}-{f.seq}')
        lat,lon=coords(f.src,f.born)
        assert abs(float(event.find('point').get('lat'))-lat)<1e-7
        assert abs(float(event.find('point').get('lon'))-lon)<1e-7
        assert event.find('point').get('ce')=='5'
    else:
        assert event.get('type')=='b-t-f'
        assert event.find('detail/remarks').text==text
        chat=event.find('detail/__chat')
        assert chat.get('messageId')==f'LC-{f.src}-{f.seq}' and chat.get('id')==f'LC-{f.dst}'
        assert chat.find('chatgrp').get('uid0')==f'LC-{f.src}'

def library(path):
    lib=C.CDLL(str(Path(path).resolve()))
    v,i,s=C.c_void_p,C.c_int,C.c_char_p
    for name,args,out in [('open',(i,s),v),('key',(v,i,i,s),i),('submit',(v,i,i,i,i,s,v),i),
                          ('receive',(v,s,i,v,v),i),('pop',(v,i,v),i),('messages',(v,i),i),('points',(v,i),i),('close',(v,),None)]:
        fn=getattr(lib,'lc_'+name)
        fn.argtypes,fn.restype=args,out
    return lib

class Client:
    def __init__(self,lib,id,path,keys,cost):
        self.id,self.lib,self.cost=id,lib,cost
        self.ptr=lib.lc_open(id,os.fsencode(path))
        assert self.ptr
        self.out=C.create_string_buffer(48)
        self.xml=C.create_string_buffer(2048)
        for (src,dst),key in keys.items():
            status=lib.lc_key(self.ptr,src,dst,key)
            assert status==1

    def close(self):
        self.lib.lc_close(self.ptr)
        self.ptr=None

    def submit(self,kind,dst,seq,time,text=''):
        xml=cot(self.id,dst,kind,seq,time,text)
        start=perf_counter_ns()
        code=self.lib.lc_submit(self.ptr,kind,dst,seq,time//1000,xml,self.out)
        self.cost['submit_fix' if kind==FIX else 'submit_msg'].append(perf_counter_ns()-start)
        if code<0:
            raise ValueError('rejected CoT')
        return Frame(self.out.raw)

    def poll(self,time):
        start=perf_counter_ns()
        code=self.lib.lc_pop(self.ptr,time//1000,self.out)
        self.cost['poll'].append(perf_counter_ns()-start)
        assert code>=0
        return Frame(self.out.raw) if code else None

    def accept(self,f,time):
        start=perf_counter_ns()
        code=self.lib.lc_receive(self.ptr,f,time//1000,self.out,self.xml)
        self.cost['rx_fix' if f[1]==FIX else 'rx_msg'].append(perf_counter_ns()-start)
        return code,self.xml.value,Frame(self.out.raw) if code in (2,4) else None
