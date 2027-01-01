# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Exercise the real authenticated air path, including both report sizes."""
import json
import time
import sqlite3
import controller_diagnostics as history
from pathlib import Path
import subprocess
import tempfile

import diagnostics as diag
import field
import link_losses
import field_series
from copy import deepcopy
from test_diagnostics import rejected


def five_calendar(root):
    import passive
    from carrier import TRAIN, audit, calendar, score, uplink
    path=root/'five'
    field.virtual(path,60,50,pattern='five',last=True)
    doc=diag.capture(path,{},'virtual')
    p=doc['events'][0][1]
    watch=passive.listen(p)
    assert watch==passive.listen(dict(p,pattern='base')) and len(watch)==81
    seen=['W12 OBS '+p['id']+f' {i} 00000001 {i+1}' for i in range(3)]
    seen+=['W12 OBS '+p['id']+' 3 08400000 5']
    a=passive.observe(p,seen)
    assert a['uplink']==a['downlink']==1 and a['pilot']==3 and a['missing_rows']==59
    assert a['planned']==1803 and a['hits']==5 and a['status']=='missing'
    rejected(passive.observe,p,seen+seen[-1:])
    rejected(passive.listen,dict(p,pattern='invalid'))
    order=p['order']
    schedule=calendar(60,order,'five')
    original=calendar(60,order)
    assert [r[:1]+r[2:] for r in schedule]==[r[:1]+r[2:] for r in original]
    assert audit(schedule)['max_center_10s_us']<=400000
    for j in (7,12):
        times=[t for t,role,ch,air,n,k in schedule if not k and n%15==j]
        assert len(times)==120 and all(b-a==5000000 for a,b in zip(times,times[1:]))
        assert all(uplink(15*w+j,'five')==(j==7) for w in range(2*TRAIN,126))
    result=diag.replay(doc,{})
    assert result['five_seconds']==dict(planned=120,snapshots=120,echo_eligible=119,
        downlinks_echoed=119,round_trips=119,next_window=119,final_without_return_window=1)
    assert score(path)['counts']['confirmed']==1740
    assert diag.verify(doc,{},path)['reports_matched']==59
    assert link_losses.analyze([doc],{})['data']['successful_signal']['n']==900
    def modified(probes):
        copy=dict(doc,probes=probes)
        copy['sha256']=diag.digest({k:v for k,v in copy.items() if k!='sha256'})
        return copy
    assert field_series.series([doc],{})[0]['maps']['five']['confirmed']==1711
    probes=doc['probes']
    missing=diag.replay(modified(probes[:-1]),{})['five_seconds']
    assert missing['next_window']==118 and missing['planned']==120
    rejected(diag.replay,modified(probes+[probes[-1]]),{})
    rejected(diag.replay,modified([probes[0].replace('255 255','0 0')]),{})
    skipped=diag.replay(modified([*probes[:2],probes[2].replace(' 1 1 ',' 0 0 ')]),{})
    assert skipped['five_seconds']['round_trips']==1
    compact=root/'five-compact'
    field.virtual(compact,2,16,pattern='five')
    a=diag.capture(compact,{},'virtual')
    assert diag.verify(a,{},compact)['reports_matched']==1
    assert diag.replay(a,{})['five_seconds']['next_window']==3
    fault=root/'five-faults'
    field.virtual(fault,8,50,pattern='five',faults=True)
    a=diag.capture(fault,{},'virtual')
    b=score(fault)
    assert b['holdover']['beats']==[5] and b['muted_beats']==[6]
    assert b['counts']==dict(planned=232,data_tx=217,delivered=200,receipt_tx=200,confirmed=199)
    assert diag.verify(a,{},fault)['reports_matched']==5
    assert diag.replay(a,{})['five_seconds']==dict(planned=16,snapshots=13,echo_eligible=15,
        downlinks_echoed=11,round_trips=11,next_window=9,final_without_return_window=1)
    a=passive.observe(p,seen+['W12 TIMEOUT 22 7 00000020 12 34 56',
                              'W12 REJECT 25 9 1 00440170 98 98','W12 OBS END'])
    assert a['timeouts']==a['rejects']==1 and a['hits']==5 and a['missing_rows']==59
    print('PASS authenticated holdover, consecutive loss, corrupt snapshots and lost return')
    print('PASS 120 five-second snapshots, 119 echoes, unchanged airtime and stale / missing probes')


def run():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        five_calendar(root)
        exe=root/'test'
        subprocess.run(['cc','-std=c11','-O2','-I../htv4/main','-I../../tools/loracell_r2',
                        'test_field.c','plan.c','vendor/monocypher.c','-o',exe,'-lm'],
                       cwd=field.HERE,check=True)
        subprocess.run([exe],check=True)
        key=bytes(range(32))
        for count,size,action in [(1,16,'snapshot'),(6,50,'watch')]:
            path=root/action
            doc=diag.collect_field(action,{},path,size,None,None)
            assert key.hex() not in json.dumps(doc)
            result=diag.replay(doc,{})
            assert result['transport']=='QKA' and result['record_bytes']==size
            assert result['received']==result['expected']==count
            assert result['tower']['downlink_confirmed']==14*(count+1)
            assert result['tower']['uplink_received']==15*(count+1)
            check=diag.verify(doc,{},path/'witness.jsonl')
            assert check['reports_matched']==count and check['complete']
            assert check['timing_pairs']==(0 if size==16 else 5*count)
            assert all((w['valid_map'] is None)==(size==16) for w in result['rows'])
            assert not check['changed_decisions']
            (path/'witness.jsonl').unlink()
            assert diag.replay(json.loads((path/'tower.json').read_bytes()),{})==result
            p=doc['events'][0][1]
            data=next(m for _,m in doc['events'][1:] if m.startswith('D ')).split()[-1]
            rejected(diag.record,121,data,dict(p,field_bytes=66-size))
        before=json.loads((root/'snapshot/tower.json').read_text())
        # One durable summary per tower request. The deterministic virtual
        # clock repeats the exact session ID across the two wire formats.
        db=root/'diagnostics.db'
        image={'payload_sha256':'0'*64}
        def log(data, label='demo'):
            return diag.log_request(db,data,{},image,label)
        assert log(doc) and log(before) and not log(doc)
        assert not db.stat().st_mode & 0o077
        rejected(log,doc,'different')
        assert history.history(db,{},'demo')['requests']==0
        assert history.history(db,{'other':1},'demo','virtual')['requests']==0
        rows=history.history(db,{},'demo','virtual')
        assert rows['requests']==2 and rows['totals']['reports']==7
        assert rows['totals']['confirmed']==203 and rows['totals']['outside']==58
        assert rows['totals']['timing']=={'RECHECK':6,'unmeasured':1}
        assert key.hex().encode() not in db.read_bytes()
        assert 'order' not in json.dumps(rows) and 'events' not in json.dumps(rows)
        suppressed=deepcopy(before)
        suppressed['events']=[row for row in suppressed['events']
                              if not str(row[1]).startswith('D ')]
        suppressed['sha256']=diag.digest({k:v for k,v in suppressed.items() if k!='sha256'})
        no_reply=diag.replay(suppressed,{})
        assert log(suppressed,'missing')
        status=history.history(db,{},'missing','virtual')
        assert status['totals']['reports']==status['totals']['covered']==0
        assert status['totals']['outside']==58 and status['horizon']=='unknown'
        rejected(history.record,db,no_reply,'missing',image['payload_sha256'],'prepared',1810)
        assigned=deepcopy(doc)
        assigned['local_client']={'label':'paired','listen_until_estimate':None}
        assigned['sha256']=diag.digest({k:v for k,v in assigned.items() if k!='sha256'})
        rejected(log,assigned,'wrong')
        assert log(assigned,'paired')
        rejected(log,dict(assigned,sha256='a'*64),'paired')
        # The local selector is bound before any radio request. No observer
        # can use a saved history as a visit credential.
        visit=root/'demo-visit'
        visit.write_text(json.dumps(dict(issued=int(time.time()),hours=1,client_label='demo',
                                         key=key.hex(),center=1,binding={})))
        visit.chmod(0o600)
        rejected(field.load_visit,visit,{},client_label='other')
        assert field.load_visit(visit,{},client_label='demo')[1]==1
        rejected(field.load_visit,db,{},client_label='demo')
        with sqlite3.connect(db) as damage:
            damage.execute("UPDATE request_v1 SET summary='{}' WHERE client='demo'")
        damage.close()
        rejected(history.history,db,{},'demo','virtual')
        print('PASS controller request history, labels, missing returns, scope and corruption checks')
        comparison=diag.compare(doc,before,{})
        assert comparison['current']['client_totals']['uplink']['receipts']==90
        assert comparison['reference']['client_totals']['downlink']['expected']==14
        assert set(comparison['current']['by_sf']['6'])=={'downlink_receipt'}
        assert not comparison['actions_enabled']
        assert comparison['current']['reported_turns']==dict(planned=174,confirmed=174,outside_coverage=29)
        assert comparison['reference']['reported_turns']==dict(planned=29,confirmed=29,outside_coverage=29)
        rejected(field.request,10,61,16,key,0)
        rejected(field.request,10,7,17,key,0)
        rejected(field.request,10,7,16,bytes(32),0)
        rejected(field.request,10,7,16,key,32)
        # Real compiled endpoints. The virtual SX1262 checks each SetTx and
        # checks the SetTxParams register value separately from the received echo.
        for drive in (-6,-3,0):
            path=root/f'drive{drive}'
            size=50 if drive==-3 else 16
            raised=diag.collect_field('snapshot',{},path,size,None,None,drive)
            r=diag.replay(raised,{})
            assert r['client_dbm']==drive and r['received']==1
            assert r['calendar']==diag.replay(before,{})['calendar']
            raw=next(m.split()[-1] for _,m in raised['events'][1:] if m.startswith('D '))
            assert bytes.fromhex(raw)[3]>>6==field.step(drive)
            rejected(diag.record,121,raw,dict(raised['events'][0][1],client_dbm=-9))
        rejected(field.request,10,7,16,key,0,client_dbm=1)
        rejected(field.listen_command,key,5,7,-10)
        rejected(field.run,None,None,(key,0,1800,-9),7,16,-6)
        rejected(link_losses.analyze,[doc,doc],{})
        rejected(link_losses.analyze,[doc,raised],{})
        rejected(field_series.series,[doc,doc],{})
        assert [v['client_dbm'] for v in field_series.series([doc,raised],{})]==[-9,0]
        lost=deepcopy(doc)
        # Make a tower CRC failure on the last unreported uplink. The
        # receiver edge survives, but no client TX witness can be inferred.
        for idx,(stamp,line) in enumerate(lost['events'][1:],1):
            if line.startswith('L ') and int(line.split()[2])==299:
                parts=line.split()
                parts[7:11]=['0','0','66','0']
                parts[12:15]=['0','0','0']
                lost['events'][idx]=[stamp,' '.join(parts)]
        lost['sha256']=diag.digest({k:v for k,v in lost.items() if k!='sha256'})
        rejected(link_losses.analyze,[lost],{})  # stale successful signal contradicts CRC error
        lost['radio']=[s for s in lost['radio'] if int(s.split()[2])!=299]
        lost['sha256']=diag.digest({k:v for k,v in lost.items() if k!='sha256'})
        a=link_losses.analyze([lost],{})
        assert a['data']['outcomes']==dict(ok=104,crc=1)
        assert a['data']['sf'][10]==dict(planned=35,missed=1,witnessed=30,witnessed_missed=0)
        assert a['data']['missed'][0]['sent'] is None
        summary,=field_series.series([lost],{})
        assert summary['tower_ul']['received']==104
        assert summary['maps']['base']['ul']==90
        assert summary['confirmed']['outside_coverage']==29
        assert abs(a['data']['missed'][0]['relative_done_us'])<.1
        assert a['receipt']['outcomes']==dict(ok=98)
        assert a['data']['sf_phase']['SF9 +80ms']['planned']==21
        assert a['data']['sf_phase']['SF9 +376ms']['planned']==7
        assert a['watches'][0]['covered_uplink']==90
        assert a['watches'][0]['covered_downlink_receipts']==84
        for pattern,n,last in [('swap',8,False),('alternate',10,True),('alternate',59,False)]:
            path=root/(pattern+str(n))
            doc=diag.collect_field('watch',{},path,50,None,None,-6,pattern,n,last)
            p,h,r=diag.events(doc,{})
            assert p['beats']==n+1 and len(r)==n
            for b in range(3,n+4):
                pair=[h['L',b*30+j][0] for j in (7,9)]
                assert pair==([9,8] if pattern=='swap' or b%2==0 else [8,9])
            assert len(doc['radio'])==29*(n+1)
            stats=link_losses.analyze([doc],{})
            assert stats['data']['successful_signal']['n']==15*(n+1)
            row,=field_series.series([doc],{})
            assert row['maps']['swap']['observed']==(n if pattern=='swap' else n//2)
            assert row['confirmed']['confirmed']==29*n
            if pattern=='alternate':
                assert row['maps']['base']['planned']==29*((n+1)//2)
                # A lost report must not relabel or shift the next exposure.
                partial=deepcopy(doc)
                first=next(i for i,(_,s) in enumerate(partial['events']) if isinstance(s,str) and s.startswith('D '))
                del partial['events'][first]
                partial['sha256']=diag.digest({k:v for k,v in partial.items() if k!='sha256'})
                row,=field_series.series([partial],{})
                assert row['maps']['base']['observed']==(n-1)//2
                assert row['maps']['swap']['observed']==n//2
                assert row['confirmed']['outside_coverage']==58
            assert diag.verify(doc,{},path/'witness.jsonl')['complete']
            assert diag.replay(doc,{})['received']==n
        rejected(field.listen_command,key,5,0,-9,5)
        rejected(field.request,10,60,16,key,0,pattern='random')
        print('PASS swapped and alternating calendars, variable duration, power, close and 59 reports')
        print('PASS authenticated duplex replay, power steps, completion timestamps and field limits')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    run()
