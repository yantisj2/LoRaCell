# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Synthetic four-edge exchange. No client PPS and no device I/O."""
import json
from carrier import layout
from timing_check import FIXTURE, LINK, diagnose, _screen, verify_recording


def trace(late=0,flight=0,omit=(),bad=0,one=None):
    rows=[]
    def put(role,msg):
        rows.append(json.dumps([0,role,msg]))
    order=list(range(32))
    put('plan',dict(version=5,id='cafefeed',start=10,order=order,beats=1))
    for r in 'HT':
        put(r,'ARMED')
    put('H','C cafefeed 3 1 0 0 0 80000000 0 0 0 0 0 0')
    # Independently phased counters. Both roll over during the beat.
    def h(us):return round(80*(us-35000000))%2**32
    def t(us):return round(16.000032*(us-36000000))%2**32
    for n in range(91,120):
        if n in omit:continue
        at,sf,size,a,b,air,ack=layout(n,order)
        i=n%2
        lag=late if one is None or one==n else 0
        f,r=LINK[sf,'T' if i else 'H',size]
        hu=at+i*(air+30000)
        tu=at+(1-i)*(air+30000)
        tx_h=hu+(ack if i else air)+210
        tx_t=tu+(air if i else ack)+210
        first=[1,1,1,2]
        second=[1,1,2,1]
        H=[sf,size,a,b]+(second if i else first)+[0,0,h(hu),0,0,1,0,0]
        T=[sf,size,a,b]+(first if i else second)+[0,0,t(tu),t(tu),0,1,0,0]
        H[8+i],T[8+i]=h(tx_h),t(tx_h+f+flight-lag)
        T[9-i],H[9-i]=t(tx_t),h(tx_t+r+flight+lag)
        if n==bad:H[13]=7
        for role,values in [('H',H),('T',T)]:
            put(role,f'L cafefeed {n} '+' '.join(map(str,values)))
    for r in 'HT':
        put(r,'END cafefeed 29 OK')
    return rows


def run():
    def check(data):return diagnose(data,FIXTURE)['windows'][0]
    for peak,status in ((3,'PASS'),(3.000001,'RECHECK'),(3.335652,'RECHECK'),
                        (7,'RECHECK'),(7.000001,'FAIL')):
        assert _screen(dict(peak_us=peak,status='RECHECK'),2)['status']==status
    for x in (-8,-6.5,-5,-3.5,-2.5,0,2.5,3.5,5,6.5,8):
        w=check(trace(late=x))
        assert len(w['samples'])==29 and abs(w['median_us']-x)<.04
        assert w['status']==('PASS' if abs(x)<=3 else 'FAIL' if abs(x)>7 else 'RECHECK')
    assert check(trace(late=8,one=119))['status']=='FAIL'
    assert check(trace(flight=2))['status']=='RECHECK'
    assert check(trace(omit=[96]))['status']=='RECHECK'
    assert check(trace(bad=99))['status']=='RECHECK'
    # A signed 3.34 us estimate used to clear a synthesized 5.125 us error.
    current=diagnose(trace(late=-3.34,one=115),FIXTURE)
    assert current['reserve_us']==2 and current['decisions']=={'RECHECK':1}
    verify_recording(current,current)
    prior=json.loads(json.dumps(current))
    del prior['reserve_us']
    prior['decisions']={'PASS':1}
    row=prior['windows'][0]
    row['status']='PASS'
    del row['reason']
    verify_recording(current,prior)
    assert current['windows'][0]['status']=='RECHECK'
    row['samples'][0][1]+=1
    try:verify_recording(current,prior)
    except ValueError:pass
    else:raise AssertionError('tampered prior evidence accepted')
    data=trace()
    assert check(data)==check(data[:4]+[json.dumps([9,'T','P invalid'])]+data[4:])
    for invalid in [data[:-1],data[:7]+data[5:],data[:6]+[data[6].replace('cafefeed','bad')]+data[7:]]:
        try:check(invalid)
        except ValueError:continue
        raise AssertionError('invalid run accepted')
    print('PASS two-way offset signs, single excursion, ambiguity, path change, counter wraps and missing evidence')


if __name__=='__main__':
    run()
