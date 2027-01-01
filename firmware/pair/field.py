# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Pairwise diagnostic visit. Secret material only crosses a trusted local USB link."""
import json
import os
from pathlib import Path
import secrets
import socket
import struct
import subprocess
import tempfile
import time
import carrier

HERE=Path(__file__).resolve().parent


DRIVES=(-9,-6,-3,0)


def step(dbm):
    if type(dbm) is not int or dbm not in DRIVES:
        raise ValueError('Unsupported client drive')
    return DRIVES.index(dbm)


def listen_command(key,issued,center,ceiling=-9,hours=0):
    if hours not in (0,1,2,4):
        raise ValueError('Unsupported local time limit')
    if len(key)!=32 or not any(key) or not 0<=center<32:
        raise ValueError('Invalid visit')
    return b'QL1 '+(key+struct.pack('<IB',issued,center | step(ceiling)<<6)+(bytes([hours]) if hours else b'')).hex().encode()+b'\n'


def request(start,beats,size,key,center,*,client_dbm=-9,pattern='base',last=False,random=secrets.token_bytes):
    if not 2<=beats<=60 or size not in (16,50):
        raise ValueError('Expected 1 to 59 reports, 16 or 50 bytes each')
    listen_command(key,start,center)
    token=int.from_bytes(random(4),'big') or 1
    # Every request uses a fresh random nonce prefix and a new keyed hop order.
    salt=random(16)
    cmd,order=carrier.build_command(start%86400,'D',beats,token,random(32),version=5)
    order=[center]+[x for x in order if x!=center]
    secret=key+struct.pack('<IB',start,size | step(client_dbm)<<6)+salt
    flags=carrier.PATTERNS.index(pattern) | (int(last)<<2)
    if flags or beats not in (2,7):
        secret+=bytes([flags])
    raw=b'QKA'+cmd[3:25]+(bytes(order)+secret).hex().encode()+b'\n'
    plan=dict(start=start,pattern=pattern,last_visit=last,id=f'{token:08x}',version=5,beats=beats,watch=True,
              field_bytes=size,client_dbm=client_dbm,order=order,client_mode=6,timing_fixture=carrier.FIXTURE,
              **carrier.audit(carrier.calendar(beats,order,pattern)))
    return raw,plan


def virtual(path,beats,size,client_dbm=-9,pattern='base',last=False,*,faults=False):
    """Two host schedulers linked by socket. Fixed test bytes only on their command lines."""
    if faults and (pattern!='five' or beats<6):
        raise ValueError('Fault case requires at least six frames of the five-second calendar')
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        exe=tmp/'air'
        subprocess.run(['cc','-std=c11','-O2','-I../htv4/main','-I../../tools/loracell_r2',
                        'replay_screen.c','t096/lamps.c','plan.c','vendor/monocypher.c','../htv4/main/status.c',
                        '-o',exe,'-lm'],cwd=HERE,check=True)
        key=bytes(range(32))
        cmd,p=request(10,beats,size,key,7,client_dbm=client_dbm,pattern=pattern,last=last,random=lambda n:bytes(range(n)))
        a,b=socket.socketpair()
        procs=[]
        try:
            for role,s,raw in [('T',a,listen_command(key,5,7,client_dbm,1)),('H',b,cmd)]:
                with (tmp/role).open('wb') as out:
                    fd=s.fileno()
                    procs.append(subprocess.Popen([exe,role,'11' if faults else '10',raw.decode().strip(),str(fd)],
                                                 stdout=out,pass_fds=(fd,)))
                s.close()
            for proc in procs:
                if proc.wait(timeout=45)!=0:
                    raise RuntimeError('Virtual field scheduler stopped')
        finally:
            a.close()
            b.close()
            for proc in procs:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        with path.open('x') as f:
            print(json.dumps([0,'plan',p]),file=f)
            for role in 'HT':
                for line in (tmp/role).read_text().splitlines():
                    print(json.dumps([0,role,line]),file=f)


def prepare(port,path,binding,ceiling=-9,hours=0,exclude=(),*,client_label=None):
    """Create the visit only on a locally owned client. Never copy it into a capture."""
    key=secrets.token_bytes(32)
    issued=round(time.time())
    # A field kit may keep multiple clients listening on different centers.
    center=secrets.choice([i for i in range(32) if i not in exclude])
    port.reset_input_buffer()
    port.timeout=.05
    cmd=listen_command(key,issued,center,ceiling,hours)
    if port.write(cmd)!=len(cmd):
        raise IOError('Client command incomplete')
    buf=bytearray()
    until=time.monotonic()+4
    while time.monotonic()<until:
        for m in carrier.read_lines(port,buf):
            if m=='REFUSED':
                raise ValueError('Client not available for a new visit')
            if m=='LISTEN':
                with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:
                    visit=dict(key=key.hex(),issued=issued,center=center,binding=binding,ceiling=ceiling,hours=hours)
                    if client_label is not None:
                        visit['client_label']=client_label
                    json.dump(visit,f)
                return issued+1800
    raise TimeoutError('No local visit acknowledgement')


def load_visit(path,binding,*,client_label=None):
    import stat
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise ValueError('Need a private visit file owned by this operator')
    try:
        visit=json.loads(path.read_bytes())
        hours=visit.get('hours',0)
        hard=visit['issued']+(hours*3600 or 1800)
        if visit['binding']!=binding or not visit['issued']<=time.time()<hard:
            raise ValueError
        if client_label is not None and client_label!=visit.get('client_label'):
            raise ValueError
        key=bytes.fromhex(visit['key'])
        ceiling=visit.get('ceiling',-9)
        listen_command(key,visit['issued'],visit['center'],ceiling,hours)
    except (KeyError,TypeError,ValueError,struct.error):
        raise ValueError('Invalid, expired or mismatched visit') from None
    lease=path.with_suffix(path.suffix+'.lease')
    renewed=visit['issued']
    if lease.exists():
        data=json.loads(lease.read_bytes())
        if data['issued']!=visit['issued'] or data['closed'] or data['runs']>=(128 if hours else 8):
            raise ValueError('Closed or exhausted visit')
        renewed=data['start']
    if time.time()+12>=renewed+1800:
        raise ValueError('Idle visit expired')
    return key,visit['center'],hard,ceiling


def note_visit(path,body):
    # Only verified client reports move the host's conservative deadline.
    # No credential is duplicated in the progress file.
    visit=json.loads(path.read_bytes())
    p=body['events'][0][1]
    lease=path.with_suffix(path.suffix+'.lease')
    runs=json.loads(lease.read_bytes())['runs'] if lease.exists() else 0
    status=dict(issued=visit['issued'],start=p['start'],runs=runs+1,closed=p['last_visit'])
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as f:
        json.dump(status,f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,lease)


def run(port,path,visit,beats,size,client_dbm=-9,pattern='base',last=False):
    """Only the tower's USB port is used here. Never log outbound commands."""
    key,center,expiry,ceiling=visit
    if step(client_dbm)>step(ceiling):
        raise ValueError("Drive exceeds local visit ceiling")
    history=[]
    buf=bytearray()
    port.timeout=.009
    port.reset_input_buffer()
    def receive():
        for m in carrier.read_lines(port,buf):
            if m=='REFUSED' or any(x in m.lower() for x in ('panic','fatal','guru meditation')):
                raise RuntimeError('Tower refused or faulted')
            yield m
    limit=time.monotonic()+40
    edge=None
    while time.monotonic()<limit:
        for m in receive():
            if m.startswith('QK1 H IDLE '):
                edge=carrier.tower_edge(history,m,time.time())
        if edge and 0<=time.time()-edge<1.1 and 7<=(-round(edge))%10<=9:
            break
    else:
        raise TimeoutError('Tower clock unavailable')
    start=round(edge)+(-round(edge))%10
    stop=start+(beats+carrier.TRAIN)*10
    if stop+4>=expiry:
        raise ValueError('Visit ends too soon')
    cmd,p=request(start,beats,size,key,center,client_dbm=client_dbm,pattern=pattern,last=last)
    with path.open('x') as f:
        print(json.dumps([time.time_ns(),'plan',p]),file=f,flush=True)
        target=edge+.875
        while target<time.time()+.05:
            target+=1
        while time.time()<target:
            time.sleep(.001)
        armed=finished=False
        try:
            if time.time()-target>.015 or port.write(cmd)!=len(cmd):
                raise IOError('Missed local arm deadline')
            limit=time.monotonic()+stop-time.time()+5
            while time.monotonic()<limit:
                for m in receive():
                    if m!='ARMED' and not m.startswith(('C ','L ','D ','R ','F ','END ')):
                        continue
                    print(json.dumps([time.time_ns(),'H',m]),file=f,flush=True)
                    if m=='ARMED':
                        armed=True
                    if m.startswith('D '):
                        import diagnostics
                        _,token,n,rssi,_,text=m.split()
                        if token!=p['id']:
                            raise ValueError('Unexpected session')
                        r=diagnostics.record(int(n),text,p)
                        print(f"Beat {r['beat']}  DL {r['downlink']['valid']}/{r['downlink']['expected']}"
                              f"  UL receipts {r['uplink']['receipts']}/{r['uplink']['sent']}  tower RX {int(rssi)/2} dBm",
                              flush=True)
                    if m.startswith('END '):
                        if m!=f"END {p['id']} {beats*29} OK":
                            raise RuntimeError('Incomplete tower run')
                        finished=True
                        return
                if not armed and time.time()>start-2:
                    raise RuntimeError('Tower not armed')
            raise TimeoutError('Tower session did not end')
        finally:
            if not finished:
                port.write(b'!\n')
            os.fsync(f.fileno())
