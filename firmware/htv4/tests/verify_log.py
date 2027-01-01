# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Evaluate a saved, plain-text HTV4 diag4 serial log. Never opens a radio."""
import argparse
import re
from pathlib import Path

BOOT = 'LC HTV4 diag4 rf=off oled=1 uart=1 wifi_init=1 controller=1'
EXPECTED = dict(rounds=64, first=131072, duplicates=438272, packed=98304,
                fifo_bytes=16384, irq=64, err=0, loaded=81)
FLOORS = {'ram': 96 * 1024, 'psram': 838861}
STATUS = re.compile(
    r'LC (\d\d:\d\d:\d\d|--:--:--) gnss=(.+?) pps=(.+?) cell=(.+?) rf=(off|rx-test) '
    r'nmea=(\d+) bad=(\d+) other=(\d+) tag=[A-Z]+ reject=[A-Z]+ checksum=(\d+) overflow=(\d+) edges=(\d+) ram_k=(\d+) low_k=(\d+) psram_k=(\d+) screen_err=(\d+)'
)


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def analyze(lines, runs=3):
    check(runs >= 1, 'invalid run count')
    boot = observed = active = False
    complete = 0
    cycle = None
    minima = dict(ram=2**32, psram=2**32, stack=2**32)
    baseline = {}
    edges = frames = rejected = 0
    ready = None
    clocks = 0
    for i, line in enumerate(lines, 1):
        line = line.strip()
        if not line.startswith('LC '):
            continue
        msg = f'line {i} '
        if line.startswith('LC HTV4'):
            check(not boot and line == BOOT, msg + 'reboot or startup check failed')
            boot = True
            continue
        check(boot, msg + 'missing successful boot')
        if line.startswith('LC BENCH'):
            check(line.startswith('LC BENCH PASS core=PASS radio=PASS '), msg + line)
            check(active, msg + 'missing live RX status before bench result')
            pairs = [p.split('=', 1) for p in line.split()[5:]]
            check(all(len(p) == 2 for p in pairs), msg + 'malformed result')
            v = {k: int(s, 16 if k == 'err' else 10) for k, s in pairs}
            required = set(EXPECTED) | {'worst_spi_us', 'elapsed_us', 'last_rssi_half_dbm',
                                        'stack_min', 'ram_before', 'ram_after', 'ram_min',
                                        'psram_before', 'psram_after', 'psram_min', 'cycle', 'timeouts',
                                        'rssi_n', 'early_floor','late_floor','weak_half','strong_half',
                                        'packets', 'crc', 'min_wait_us', 'max_wait_us'}
            check(len(v) == len(pairs) and set(v) == required, msg + 'incomplete or duplicate result')
            for key, count in EXPECTED.items():
                check(v[key] == count, msg + key)
            check(v['cycle'] > 0 and (cycle is None or v['cycle']==cycle+1),msg+'cycle gap')
            cycle=v['cycle']
            check(min(v['timeouts'],v['packets'],v['crc'])>=0 and
                  v['timeouts']+v['packets']+v['crc']==v['irq'],msg+'IRQ totals')
            if v['timeouts']:
                check(24000<=v['min_wait_us']<=v['max_wait_us']<=120000,msg+'RX timeout')
            else:
                check(v['min_wait_us']==v['max_wait_us']==0,msg+'spurious timeout')
            check(-255<=v['weak_half']<=v['last_rssi_half_dbm']<=v['strong_half']<=0,msg+'RSSI encoding')
            check(0<=v['late_floor']<=v['rssi_n']<=64 and 0<=v['early_floor']<=64,msg+'RSSI totals')
            check(v['elapsed_us'] > v['worst_spi_us'] > 0, msg + 'invalid timing')
            check(v['stack_min'] >= 1024, msg + 'stack floor')
            minima['stack'] = min(minima['stack'], v['stack_min'])
            for name, floor in FLOORS.items():
                before, low, after = (v[name + '_' + f] for f in ('before', 'min', 'after'))
                check(min(before, low, after) >= floor, msg + name + ' floor')
                check(after + 1024 >= max(baseline.setdefault(name, before), before),
                      msg + name + ' drift above 1 KiB')
                reserve = (144 if name=='ram' else 720)*1024
                check(before-low>=reserve, msg + name + ' missing stress load')
                minima[name] = min(minima[name], before, low, after)
            complete += 1
            active = observed = False
            clocks, ready = 0, None
            continue
        m = STATUS.fullmatch(line)
        check(m is not None, msg + 'unrecognized or incomplete diagnostic')
        utc, gnss, pps, cell, rf = m.groups()[:5]
        n, bad, other, checksum, overflow, e, ram, low, ext, errors = map(int, m.groups()[5:])
        check(checksum+overflow<=bad, msg+"NMEA accounting")
        check(n >= frames and e >= edges and bad >= rejected and n>=other and not errors, msg + 'counter reset or display error')
        check(min(ram, low) >= 96 and ext >= 819, msg + 'status memory floor')
        check(cell in ('WAIT GNSS', 'WAIT PPS', 'BENCH', 'UNASSIGNED'), msg + cell)
        check((cell == 'BENCH') == (rf == 'rx-test'), msg + 'unexpected radio state')
        if cell == 'BENCH':
            active = True
        else:
            check(not active, msg + 'missing bench result')
            observed = True
        if (cell == 'UNASSIGNED' and gnss.startswith('FIX ') and pps == '1 HZ'
                and utc != '--:--:--' and e >= 4 and n >= 2):
            if ready is None:
                clocks = 1
            else:
                def seconds(v):
                    h,m,s=map(int,v.split(':'))
                    check(h<24 and m<60 and s<60, msg+'invalid UTC')
                    return 3600*h+60*m+s
                delta=(seconds(utc)-seconds(ready[0]))%86400
                progressing=(0<delta<=5 and e>ready[1] and abs(e-ready[1]-delta)<=1 and n>ready[2])
                clocks=clocks+1 if progressing else 1
            ready = (utc, e, n)
        else:
            clocks, ready = 0, None
        edges, frames, rejected = e, n, bad
    check(complete >= runs, f'{complete} complete runs, need {runs}')
    check(observed and not active, 'missing final idle status or interrupted test')
    return complete, minima, clocks >= 2


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--runs', type=int, default=3, help='minimum consecutive runs on a single boot')
    args = parser.parse_args()
    try:
        with args.log.open(encoding='utf-8', errors='replace') as source:
            count, minima, clock = analyze(source, args.runs)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'CHECK FAILED {exc}\n')
    print(f'BENCH PASS runs={count} minimum sampled bytes {minima}')
    if not clock:
        parser.exit(2, 'CLOCK PENDING need two advancing GNSS/PPS status lines after last run\n')
    print('CLOCK OBSERVED advancing UTC and pulse count. Timing precision and RF performance untested.')
