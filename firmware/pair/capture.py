# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Run one bounded sweep on two already selected, exclusively owned lab ports."""
import hashlib
import hmac
import json
import os
import secrets
import time


def build_command(start, direction, count, token, key, *, version=1):
    if version not in (1,3,4,5) or (version in (4,5) and direction!="D"):
        raise ValueError("invalid calendar")
    if direction not in ('U','D') or not 1<=count<=(60 if version==5 else 384) or not 0<token<2**32:
        raise ValueError("invalid sweep")
    if not 0<=start<86400 or start%10:
        raise ValueError("not a 10-second boundary")
    def rank(i):
        msg=b'LC-pair-v1'+token.to_bytes(4,'big')+bytes([i])
        return hmac.digest(key,msg,hashlib.sha256)
    order=bytes(sorted(range(32),key=rank))
    return f'QK{version} {direction}{start:08x}{count:04x}{token:08x}{order.hex()}\n'.encode(),order


def read_lines(port, buf):
    # A CDC queue length of zero is only a snapshot. Keep issuing short
    # reads on both devices and preserve fragments across polling cycles.
    buf.extend(port.read(max(1, min(port.in_waiting, 1024))))
    while b'\n' in buf:
        end=buf.index(10)
        if end>512:
            raise IOError('oversized bench report')
        line=buf[:end].decode('ascii','replace').strip()
        del buf[:end+1]
        if line:
            yield line
    if len(buf)>512:
        raise IOError('unterminated bench report')


def run(ports, path, direction, count, *, version=1):
    if not __debug__:
        raise RuntimeError("Assertions required")
    if version not in (1,3,4):
        raise ValueError("Use carrier.arm for version 5")
    if set(ports)!={'T','H'}:
        raise ValueError("missing radio")
    with path.open('x') as out:
        def event(role,line):
            out.write(json.dumps([time.time_ns(),role,line])+'\n')
            out.flush()

        buffers={role:bytearray() for role in ports}

        def receive():
            for role,port in ports.items():
                for msg in read_lines(port,buffers[role]):
                    event(role,msg)
                    if 'panic' in msg.lower() or 'Guru Meditation' in msg:
                        raise RuntimeError('board fault')
                    yield role,msg

        for p in ports.values():
            p.timeout=.012
            p.reset_input_buffer()
        ready={}
        stop=time.monotonic()+45
        while time.monotonic()<stop:
            for role,line in receive():
                if line.startswith('QK1 '+role+' IDLE '):
                    fields=line.split()
                    now=time.time()
                    phase=int(fields[5])/1e6
                    # Match the local PPS epoch at the host to within 250 ms.
                    # RMC may arrive near the end of the labeled second.
                    epoch=round(now-phase)
                    if (fields[3]=='1' and 0<=phase<1 and abs(now-phase-epoch)<.25
                            and (epoch-int(fields[4]))%86400<=1):
                        ready[role]=(now,now-phase)
                    else:
                        ready.pop(role,None)
            now=time.time()
            if len(ready)==2 and now-min(x[0] for x in ready.values())<1.3:
                break
        else:
            raise TimeoutError('no dual fix')
        start=((int(now)+16)//10)*10
        token=secrets.randbelow(2**32-1)+1
        cmd,order=build_command(start%86400,direction,count,token,secrets.token_bytes(32),version=version)
        event('plan',dict(start=start,count=count,version=version,direction=direction,id=f'{token:08x}',order=list(order)))
        done=set()
        armed=set()
        try:
            # Open each arming window against its own latest edge. Both
            # radios still schedule their work from GNSS, independently.
            when={}
            for role,(_,edge) in ready.items():
                target=edge+.875
                while target<now+.05:
                    target+=1
                when[role]=target
            for role,target in sorted(when.items(),key=lambda x:x[1]):
                while time.time()<target:
                    time.sleep(.002)
                if time.time()-target>.015 or ports[role].write(cmd)!=len(cmd):
                    raise IOError('late or incomplete arm command')
            while time.time()<start+count/2+4:
                for role,line in receive():
                    if line=='ARMED':
                        armed.add(role)
                    elif line=='REFUSED':
                        raise RuntimeError('arm refused by '+role)
                    elif line.startswith('END '):
                        if line!=f'END {token:08x} {count} OK':
                            raise RuntimeError(f'{role} {line}')
                        done.add(role)
                    if line.startswith('E ') and int(line.split()[2])%32==0:
                        print(role,line,flush=True)
                if len(done)==2:
                    break
                if time.time()>start-2 and len(armed)!=2:
                    raise TimeoutError('not both armed')
            if len(done)!=2:
                raise TimeoutError('incomplete sweep')
        finally:
            if len(done)!=2:
                for p in ports.values():
                    try:
                        p.write(b'!\n')
                    except OSError:
                        pass
            out.flush()
            os.fsync(out.fileno())
