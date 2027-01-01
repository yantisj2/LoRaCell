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
FIXED=(5,10,18,22)
ALL_DRIVES=DRIVES+FIXED


def step(dbm):
    if type(dbm) is not int or dbm not in ALL_DRIVES:
        raise ValueError('Unsupported client drive')
    return (FIXED if dbm>0 else DRIVES).index(dbm)


def check_drive(dbm,ceiling):
    # Both namespaces use the same two bits. Compare the actual chip settings.
    step(dbm)
    step(ceiling)
    if dbm>0 or ceiling>0:
        if dbm!=ceiling:
            raise ValueError('Fixed drive must match the prepared visit exactly')
    elif dbm>ceiling:
        raise ValueError('Drive exceeds local visit ceiling')


def fixed_profile(dbm):
    return ('field-5','field-10','field-18','full-22')[FIXED.index(dbm)]


def check_profile(port,board,dbm):
    # The initial lab firmware predates the profile query. Positive settings
    # require a fresh local reply before any visit material crosses USB.
    if dbm not in FIXED:
        return
    expected=f'LC2G:PAIR:{board}:{fixed_profile(dbm)}'
    port.timeout=.05
    port.reset_input_buffer()
    query=b'LC PROFILE\n'
    if port.write(query)!=len(query):
        raise IOError('Incomplete profile query')
    buf=bytearray()
    until=time.monotonic()+3
    while time.monotonic()<until:
        for line in carrier.read_lines(port,buf):
            if line=='REFUSED' or line.startswith('LC2G:'):
                if line!=expected:
                    raise ValueError('Pair firmware profile mismatch')
                return
    raise TimeoutError('Missing fixed-drive profile confirmation')


class DurableVisit(tuple):
    """Same four fields as a RAM visit, with an absolute listening deadline."""


def listen_command(key,issued,center,ceiling=-9,hours=0,*,durable=False):
    if type(durable) is not bool or type(hours) is not int or hours not in (0,1,2,4) or (durable and not hours):
        raise ValueError('Unsupported local time limit')
    if len(key)!=32 or not any(key) or not 0<=center<32:
        raise ValueError('Invalid visit')
    prefix=(b'QF' if ceiling in FIXED else b'QL')+(b'2 ' if durable else b'1 ')
    return prefix+(key+struct.pack('<IB',issued,center | step(ceiling)<<6)+(bytes([hours]) if hours else b'')).hex().encode()+b'\n'


def request(start,beats,size,key,center,*,client_dbm=-9,pattern='base',last=False,random=secrets.token_bytes,order_ref=None):
    if not 2<=beats<=60 or size not in (16,50):
        raise ValueError('Expected 1 to 59 reports, 16 or 50 bytes each')
    listen_command(key,start,center,client_dbm)
    token=int.from_bytes(random(4),'big') or 1
    # Refresh nonce and session even when pairing the RF order in a lab visit.
    salt=random(16)
    cmd,order=carrier.build_command(start%86400,'D',beats,token,random(32),version=5)
    order=[center]+[x for x in order if x!=center]
    if order_ref is not None:
        if (type(order_ref) is not list or len(order_ref)!=32 or
                any(type(k) is not int for k in order_ref) or
                sorted(order_ref)!=list(range(32)) or order_ref[0]!=center):
            raise ValueError('Expected the exact visit center and a full channel permutation')
        order=order_ref.copy()
    secret=key+struct.pack('<IB',start,size | step(client_dbm)<<6)+salt
    flags=(0,1,2,3,11,19,35,51)[carrier.PATTERNS.index(pattern)] | (int(last)<<2)
    if flags or beats not in (2,7):
        secret+=bytes([flags])
    raw=(b'QFA' if client_dbm in FIXED else b'QKA')+cmd[3:25]+(bytes(order)+secret).hex().encode()+b'\n'
    plan=dict(start=start,pattern=pattern,last_visit=last,id=f'{token:08x}',version=5,beats=beats,watch=True,
              field_bytes=size,client_dbm=client_dbm,order=order,client_mode=6,timing_fixture=carrier.FIXTURE,
              **carrier.audit(carrier.calendar(beats,order,pattern)))
    if client_dbm in FIXED:
        plan['rf_profile']=fixed_profile(client_dbm)
        plan['timing_fixture']=None  # No calibrated Done offsets for this drive.
    return raw,plan


def virtual(path,beats,size,client_dbm=-9,pattern='base',last=False,*,faults=False,order_ref=None,session=0x00010203):
    """Two host schedulers linked by socket. Fixed test bytes only on their command lines."""
    if type(session) is not int or not 0<session<2**32:
        raise ValueError('Invalid synthetic session')
    def fixed(n):
        return session.to_bytes(4,'big') if n==4 else bytes(range(n))
    if faults and (pattern!='five' or beats<6):
        raise ValueError('Fault case requires at least six frames of the five-second calendar')
    step(client_dbm)
    chip=client_dbm if client_dbm in FIXED else -9
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        exe=tmp/'air'
        subprocess.run(['cc','-std=c11','-O2',f'-DLC_PAIR_DBM={chip}','-I../htv4/main','-I../../tools/loracell_r2',
                        'replay_screen.c','t096/lamps.c','plan.c','vendor/monocypher.c','../htv4/main/status.c',
                        '-o',exe,'-lm'],cwd=HERE,check=True)
        key=bytes(range(32))
        cmd,p=request(10,beats,size,key,7,client_dbm=client_dbm,pattern=pattern,last=last,order_ref=order_ref,random=fixed)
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


def _save_visit(path,visit,*,confirm=False):
    if confirm:
        f=tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False)
    else:
        f=os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w')
    with f:
        json.dump(visit,f)
        f.flush()
        os.fsync(f.fileno())
    if confirm:
        os.replace(f.name,path)
    directory=os.open(path.parent,os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def prepare(port,path,binding,ceiling=-9,hours=0,exclude=(),*,client_label=None,durable=False):
    """Create the visit only on a locally owned client. Never copy it into a capture."""
    step(ceiling)
    check_profile(port,'t096',ceiling)
    key=secrets.token_bytes(32)
    issued=int(time.time()) if durable or ceiling in FIXED else round(time.time())
    # A field kit may keep multiple clients listening on different centers.
    center=secrets.choice([i for i in range(32) if i not in exclude])
    cmd=listen_command(key,issued,center,ceiling,hours,durable=durable)
    visit=dict(key=key.hex(),issued=issued,center=center,binding=binding,ceiling=ceiling,hours=hours)
    if ceiling in FIXED:
        visit['rf_profile']=fixed_profile(ceiling)
    if client_label is not None:
        visit['client_label']=client_label
    if durable:
        # Keep the credential even if the device commits and its reply is lost.
        # An ambiguous write must never become a usable host authorization.
        path=Path(path)
        if os.path.lexists(path.with_suffix(path.suffix+'.lease')):
            raise ValueError('Need a fresh visit path')
        visit.update(durable=True,confirmed=False)
        _save_visit(path,visit)
    port.reset_input_buffer()
    port.timeout=.05
    if port.write(cmd)!=len(cmd):
        raise IOError('Client command incomplete')
    buf=bytearray()
    until=time.monotonic()+4
    while time.monotonic()<until:
        for m in carrier.read_lines(port,buf):
            if m=='REFUSED':
                raise ValueError('Client not available for a new visit')
            if m==('QL2 LISTEN' if durable else 'LISTEN'):
                if durable:
                    visit['confirmed']=True
                _save_visit(Path(path),visit,confirm=durable)
                return issued+(hours*3600 if durable else 1800)
    raise TimeoutError('No local visit acknowledgement')


def load_visit(path,binding,*,client_label=None):
    import stat
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise ValueError('Need a private visit file owned by this operator')
    try:
        visit=json.loads(path.read_bytes())
        hours=visit.get('hours',0)
        durable=visit.get('durable',False)
        if durable and visit.get('confirmed') is not True:
            raise ValueError
        hard=visit['issued']+(hours*3600 or 1800)
        if visit['binding']!=binding or not visit['issued']<=time.time()<hard:
            raise ValueError
        if client_label is not None and client_label!=visit.get('client_label'):
            raise ValueError
        key=bytes.fromhex(visit['key'])
        ceiling=visit.get('ceiling',-9)
        listen_command(key,visit['issued'],visit['center'],ceiling,hours,durable=durable)
        if visit.get('rf_profile')!=(fixed_profile(ceiling) if ceiling in FIXED else None):
            raise ValueError
    except (KeyError,TypeError,ValueError,struct.error):
        raise ValueError('Invalid, expired or mismatched visit') from None
    lease=path.with_suffix(path.suffix+'.lease')
    renewed=visit['issued']
    if lease.exists():
        data=json.loads(lease.read_bytes())
        if data['issued']!=visit['issued'] or data['closed'] or data['runs']>=(128 if hours else 8):
            raise ValueError('Closed or exhausted visit')
        renewed=data['start']
    if not durable and time.time()+12>=renewed+1800:
        raise ValueError('Idle visit expired')
    values=key,visit['center'],hard,ceiling
    return DurableVisit(values) if durable else values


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


def run(port,path,visit,beats,size,client_dbm=-9,pattern='base',last=False,*,order_ref=None):
    """Only the tower's USB port is used here. Never log outbound commands."""
    key,center,expiry,ceiling=visit
    check_drive(client_dbm,ceiling)
    check_profile(port,'htv4',client_dbm)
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
    cmd,p=request(start,beats,size,key,center,client_dbm=client_dbm,pattern=pattern,last=last,order_ref=order_ref)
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
                    if m!='ARMED' and not m.startswith(('C ','L ','D ','R ','F ','Z ','U ','END ')):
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
