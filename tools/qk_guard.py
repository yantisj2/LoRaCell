#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Phase sweep for SX1262 inter-packet guards. All values in microseconds.

This is an engineering stress test, not a fit to board measurements. No
firmware, credentials, radios, tracing tools or external libraries are used.
"""
import argparse
import csv
from dataclasses import dataclass, replace
import math
import random
import sys

import qk_airplan
import qk_beats


@dataclass(frozen=True)
class Board:
    spi_mhz: int
    rx_bytes: int
    tx_bytes: int
    spi_overhead: int
    fem_us: int
    active_us: int
    heavy_us: int


# Read/write sizes are stress envelopes, not the current firmware FIFO limit.
BOARDS = {
    'HV4': Board(2,216,216,26,50,250,1000),
    'T096': Board(8,160,152,20,50,600,2000),
    'HT1': Board(8,160,152,20,15,600,2000),
}
PATHS = ('poll_rc','event_rc','event_warm')
LOADS = ('quiet','active','heavy','stalls')
DIRECTIONS = ('RX-TX','RX-RX','TX-RX','TX-TX')
GUARDS = (1,2,3,4,5,6,8,10,12,15,20,25,30,35,40,60,90)


def commands(board,direction,warm=True):
    """Return (SPI bytes, radio BUSY allowance, firmware CPU overhead).

    SPI transfers are serial. A queued TX buffer is already encrypted in
    host RAM. RX retirement copies before reuse. Always change channel/PHY.
    """
    prev,nxt = direction.split('-')
    cmds = [(4,0)]  # GetIrqStatus
    if prev=='RX':
        cmds += [(4,0),(board.rx_bytes+3,0),(5,0)]  # length, FIFO, RSSI
    # ClearIrqStatus, standby, frequency, modulation, packet, DIO mask.
    cmds += [(3,10),(2,25),(5,15),(5,15),(7,15),(9,10)]
    if nxt=='TX':
        # BW500 workaround and FIFO load. Final command time includes ramp.
        cmds += [(5,0),(4,10),(board.tx_bytes+2,10)]
    # Table 8-2 gives direct timings from each standby mode. Add the
    # programmed DIO3 hold once if the TCXO must start on this turn.
    tx,rx = (105,62) if warm else (5000+126,5000+83)
    cmds.append((4,tx if nxt=='TX' else rx))
    return [(math.ceil(n*8/board.spi_mhz),busy,board.spi_overhead)
            for n,busy in cmds]


def service(t,cpu,period,block):
    """CPU service interrupted by periodic blackouts starting at phase zero."""
    if block==0:
        return t+cpu
    pos = t%period
    if pos<block:
        t += block-pos
        pos = block
    left = cpu-(period-pos)
    if left<=0:
        return t+cpu
    return t+cpu+block*((left+period-block-1)//(period-block))


def durations(name,path,load,direction,trials,seed,pause_us=8000,extra_us=0,reserve_us=1000,
              *,ble_us=None,beat=None):
    """Use common start phases across paths. SPI and BUSY can overlap BLE.

    Conservatively add one full pause if a pause intersects the modeled
    work. No catch-up or late launch is credited in the deadline score.
    """
    b = BOARDS[name]
    period,block = ble_us or {
        'quiet':(15000,0),'active':(15000,b.active_us),
        'heavy':(7500,b.heavy_us),'stalls':(7500,b.heavy_us)
    }[load]
    jobs = commands(b,direction,path=='event_warm')
    poll = path=='poll_rc'
    rng = random.Random(seed)
    # Hold the initial BLE, host pause and scheduler phases for each
    # recurring slot. Dispatch and worker latency can vary on later beats.
    jitter = random.Random(seed+beat) if beat else None
    samples = []
    for _ in range(trials):
        start = (rng.randrange(period)+(beat or 0)*qk_beats.BEAT)%period
        tick = rng.randrange(1000)
        pause = rng.randrange(1000000)
        dispatch = rng.randrange(20,101)
        idle = rng.randrange(2001)
        if jitter:
            dispatch = jitter.randrange(20,101)
            idle = jitter.randrange(2001)
        # HV4 worker's two-ms notification timeout is an upper polling
        # opportunity in this scenario, not a measured interrupt delay.
        t = start+(idle if poll and name=='HV4' else 0)
        t = service(t,dispatch+100+b.fem_us+extra_us,period,block)
        for wire,busy,overhead in jobs:
            t = service(t,overhead,period,block)+wire
            if not busy:
                continue
            if poll:
                # Stress case where firmware observes BUSY on every write.
                # vTaskDelay(1) can wake at the next tick. Zephyr sleeps
                # for >=1 ms here, plus a small assumed quantization cost.
                if name=='HV4':
                    ready = t+busy
                    t += 1000-(t+tick)%1000
                    if t<ready:
                        t += math.ceil((ready-t)/1000)*1000
                else:
                    t += math.ceil(busy/1031)*1031
                t = service(t,10,period,block)
            else:
                t += busy
                t = service(t,10,period,block)
        elapsed = t-start
        if load=='stalls' and pause_us and (pause<pause_us or pause+elapsed>1000000):
            elapsed += pause_us
        # Preserve the original data-slot boundary and propagation reserve.
        samples.append(elapsed+reserve_us)
    if beat is None:
        samples.sort()
    return samples


def percentile(data,q):
    return data[math.ceil(q*len(data))-1]


def report(name,path,load,direction,trials,seed,pause_us,extra_us,reserve_us,
           *,ble_us=None,locked=False):
    from bisect import bisect_right
    args = name,path,load,direction,trials,seed,pause_us,extra_us,reserve_us
    if locked:
        # Minimum across three turns exceeds a guard only if all three fail.
        turns = [durations(*args,ble_us=ble_us,beat=j) for j in range(3)]
        data = sorted(map(min,zip(*turns)))
    else:
        data = durations(*args,ble_us=ble_us)
    return dict(board=name,path=path,load=load,turn=direction,
                trials=trials,seed=seed,pause_us=pause_us,extra_us=extra_us,reserve_us=reserve_us,
                override_ble_us=' '.join(map(str,ble_us or [])),score='three_late' if locked else 'one_late',
                p50_us=percentile(data,.5),p99_us=percentile(data,.99),
                p999_us=percentile(data,.999),max_us=data[-1],
                **{f'late_{g}ms':trials-bisect_right(data,g*1000) for g in GUARDS},
                license='CC BY 4.0, Jonathan Yantis')


def geometry():
    for ms in GUARDS:
        for n in (12,16,24):
            plan = replace(qk_airplan.PLANS['shield60'],guard_ms=ms,sr_open_and_leased=n)
            try:
                _,frame = qk_airplan.frame(plan,qk_beats.ROW,400)
            except ValueError as exc:
                yield dict(guard_ms=ms,express=n,close_us='',remaining_us='',status=str(exc),
                           license='CC BY 4.0, Jonathan Yantis')
            else:
                yield dict(guard_ms=ms,express=n,close_us=frame['close_us'],
                           remaining_us=9700000-frame['close_us'],status='fits',
                           license='CC BY 4.0, Jonathan Yantis')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--trials',type=int,default=20000)
    p.add_argument('--seed',type=int,default=1710)
    p.add_argument('--pause-us',type=int,default=8000)
    p.add_argument('--extra-us',type=int,default=0,help='additional CPU service per turn')
    p.add_argument('--reserve-us',type=int,default=1000,help='boundary reserve per turn')
    p.add_argument('--ble-us',type=int,nargs=2,metavar=('INTERVAL','BLOCK'),
                   help='override periodic host blocking for selected loads')
    p.add_argument('--locked',action='store_true',
                   help='score three consecutive misses at a recurring 10-second beat offset')
    p.add_argument('--geometry',action='store_true')
    p.add_argument('--boards',nargs='+',choices=tuple(BOARDS),default=list(BOARDS))
    p.add_argument('--paths',nargs='+',choices=PATHS,default=PATHS)
    p.add_argument('--loads',nargs='+',choices=LOADS,default=LOADS)
    a = p.parse_args()
    if a.trials<1 or any(not 0<=v<=100000 for v in (a.pause_us,a.extra_us,a.reserve_us)):
        p.error('invalid trial count, pause or CPU service')
    if a.ble_us and not 0<=a.ble_us[1]<a.ble_us[0]:
        p.error('BLE block must be nonnegative and shorter than its interval')
    rows = geometry() if a.geometry else (
        report(name,path,load,direction,a.trials,a.seed,a.pause_us,a.extra_us,a.reserve_us,
               ble_us=a.ble_us,locked=a.locked)
        for name in a.boards for path in a.paths for load in a.loads for direction in DIRECTIONS)
    writer = None
    for row in rows:
        if writer is None:
            writer = csv.DictWriter(sys.stdout,fieldnames=list(row))
            writer.writeheader()
        writer.writerow(row)


if __name__=='__main__':
    main()
