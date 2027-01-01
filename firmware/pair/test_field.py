# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Exercise the real authenticated air path, including both report sizes."""
import json
import time
import sqlite3
import controller_diagnostics as history
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import Mock, patch
from types import SimpleNamespace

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
    moved=root/'five3'
    field.virtual(moved,60,50,pattern='five3')
    trial=diag.capture(moved,{},'virtual')
    assert score(moved)['counts']['confirmed']==1740
    assert diag.verify(trial,{},moved)['reports_matched']==59
    assert diag.replay(trial,{})['five_seconds']==result['five_seconds']
    assert field_series.series([trial],{})[0]['maps']['five3']['confirmed']==1711
    assert passive.listen(trial['events'][0][1])==watch
    trial_slots=calendar(60,order,'five3')
    assert audit(trial_slots)['max_center_10s_us']==366464
    for a,b in zip(trial_slots,schedule,strict=True):
        assert a[:1]+a[2:]==b[:1]+b[2:]
        assert (a[1]!=b[1])==(a[4]%30 in (3,18))
    # Simulate the next activation in the same visit. Only its first
    # authenticated snapshot can complete the earlier watch.
    later=deepcopy(doc)
    q=later['events'][0][1]
    q['start']+=660
    old=q['id']
    q['id']='abc0'+old[4:]
    for event in later['events'][1:]:
        event[1]=event[1].replace(' '+old+' ',' '+q['id']+' ')
    for key in ('probes','radio'):
        later[key]=[m.replace(' '+old+' ',' '+q['id']+' ') for m in later[key]]
    def closure(counts):
        later['closures']=[f"Z {q['id']} {old} {bytes(counts).hex()}"]
        later['sha256']=diag.digest({k:v for k,v in later.items() if k!='sha256'})
        return later
    counters=[60*int(uplink(j,'five3')) for j in range(30)]
    assert diag.closed_watch(trial,closure(counters),{})['confirmed']==1740
    counters[18]-=1
    assert diag.closed_watch(trial,closure(counters),{})['confirmed']==1739
    counters[3]=1
    rejected(diag.closed_watch,trial,closure(counters),{})
    counters[3]=0
    counters[18]=61
    rejected(diag.closed_watch,trial,closure(counters),{})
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


def profile_trials(root):
    import carrier
    import loracell_active
    import loracell_virtual
    assert carrier.SPREAD=={k.lower():v for k,v in loracell_active.SPREAD.items()}
    for index,pattern in enumerate(('sr','mr','lr')):
        rejected(loracell_virtual.radio_positions,dict(pattern=pattern))
        path=root/pattern
        field.virtual(path,60,50,-6,pattern,True)
        doc=diag.capture(path,{},'virtual')
        plan=doc['events'][0][1]
        assert plan['pattern']==pattern and plan['last_visit']
        result=diag.replay(doc,{})
        assert result['received']==59 and result['five_seconds']['next_window']==119
        assert result['phy_trial']['probe_turns']==1440
        assert result['phy_trial']['diagnostic_turns']==300
        assert plan['max_beat_us']==(1869408,2961920,4918912)[index]
        assert plan['max_center_10s_us']<=400000
        checked=diag.verify(doc,{},path)
        assert checked['counts']['confirmed']==1740 and checked['reports_matched']==59
        assert checked['timing_pairs']==0 and checked['full_screen']=={'RECHECK':60}
        for row in result['rows']:
            t=row['timing']
            assert t['status']=='RECHECK' and len(t['receipt_intervals'])==5
            for interval in t['receipt_intervals']:
                seq=interval['seq']
                # Fixture sets TxDone +210 us, RxDone +250 us, client +2 ppm.
                expected=30040+carrier.layout(seq,plan['order'],pattern)[-1]
                observed=interval['tx_done_to_rx_done_ticks']*1e6/interval['nominal_hz']
                assert abs(observed-expected)<.4
        for n in range(90,120):
            _,sf,size,*_=carrier.layout(n,plan['order'],pattern)
            if n%30 in (0,1,7,12,22,27):
                assert sf==(8 if n%30 else 7)
            else:
                assert sf==carrier.SPREAD[pattern][2-n%3] and size==(40 if n%3 else 64)
        first=next(m for _,m in doc['events'][1:] if m.startswith('D ')).split()[-1]
        assert int(first[:2],16)==20+index
        rejected(diag.record,121,first,dict(plan,pattern='five'))
        bad=deepcopy(doc)
        bad['probes'][0]=bad['probes'][0][:-32]+'11'+bad['probes'][0][-30:]
        bad['sha256']=diag.digest({k:v for k,v in bad.items() if k!='sha256'})
        rejected(diag.replay,bad,{})
    path=root/'lr-summary'
    field.virtual(path,2,16,pattern='lr')
    result=diag.replay(diag.capture(path,{},'virtual'),{})
    assert result['received']==1 and result['rows'][0]['timing']['status']=='unmeasured'
    print('PASS SR/MR/LR authenticated PHY trials, bounds, raw intervals and report validation')


def fixed_profiles(root):
    import field_gate
    import lab_recipe
    key=bytes(range(32))
    assert field.DRIVES==(-9,-6,-3,0) and field.FIXED==(5,10,18,22)
    for drive in field.ALL_DRIVES:
        for ceiling in field.ALL_DRIVES:
            if drive==ceiling or drive<=ceiling<=0:
                field.check_drive(drive,ceiling)
            else:
                rejected(field.check_drive,drive,ceiling)
                rejected(field.run,None,None,(key,3,1800,ceiling),2,16,drive)
    rejected(field.run,None,None,(key,3,1800,5),2,16)
    rejected(field.step,5.0)
    port=Mock()
    port.write.side_effect=len
    for i,(drive,name,pattern) in enumerate(zip(field.FIXED,('field-5','field-10','field-18','full-22'),
                                               ('sr','mr','lr','five'))):
        assert field.step(drive)==i
        for durable in (False,True):
            cmd=field.listen_command(key,10,7,drive,1,durable=durable)
            assert cmd[:4]==(b'QF2 ' if durable else b'QF1 ')
            assert bytes.fromhex(cmd[4:].decode())[36]==(i<<6)|7
        cmd,plan=field.request(10,2,16,key,7,client_dbm=drive)
        assert cmd.startswith(b'QFA ') and plan['rf_profile']==name
        assert bytes.fromhex(cmd[89:].decode())[36]==(i<<6)|16
        visit=root/f'visit-{drive}'
        with patch.object(field.carrier,'read_lines',side_effect=[[f'LC2G:PAIR:t096:{name}'],['QL2 LISTEN']]):
            field.prepare(port,visit,{},drive,1,durable=True)
        assert port.write.call_args_list[-2].args==(b'LC PROFILE\n',)
        assert port.write.call_args.args[0].startswith(b'QF2 ')
        args=SimpleNamespace(visit=visit,client_label=None,run=[lab_recipe.Trial(pattern if i<3 else 'sr',1,16,drive)])
        prepared,_=lab_recipe.preflight(args,{},args.run)
        assert prepared[3]==drive
        rejected(lab_recipe.preflight,args,{},[lab_recipe.Trial('sr',1,16,field.DRIVES[i])])
        with patch.object(field.carrier,'read_lines',return_value=[f'LC2G:PAIR:htv4:{name}']):
            field.check_profile(port,'htv4',drive)
        with patch.object(field.carrier,'read_lines',return_value=['LC2G:PAIR:htv4:lab']):
            rejected(field.run,port,None,prepared,2,16,drive)
        assert port.write.call_args.args==(b'LC PROFILE\n',)
        data=json.loads(visit.read_bytes())
        data['ceiling']=field.DRIVES[i]
        visit.write_text(json.dumps(data))
        rejected(field.load_visit,visit,{})

        path=root/f'fixed-{drive}'
        doc=diag.collect_field('snapshot',{},path,50 if i%2 else 16,None,None,drive,pattern,last=True)
        result=diag.replay(doc,{})
        assert result['transport']=='QFA' and result['client_dbm']==drive
        assert result['received']==1 and result['five_seconds']['snapshots']==4
        assert result['calendar']['extra_rf_us']==0
        verified=diag.verify(doc,{},path/'witness.jsonl')
        assert verified['complete'] and verified['full_screen']=={'unmeasured':2}
        score=field_gate.score(path,{},calendar=pattern,client='demo',placement='fixture',issuer='test')
        assert score['confirmed']==score['planned']==58 and not score['timing_qualified']
        assert doc['events'][0][1]['timing_fixture'] is None
        if i%2:
            assert result['rows'][0]['timing']['reason']=='uncalibrated fixed drive'
        assert history.summarize(result,'demo','0'*64)['drive_dbm']==drive
        rejected(history.summarize,dict(result,transport='QKA'),'demo','0'*64)
        raw=next(m.split()[-1] for _,m in doc['events'][1:] if m.startswith('D '))
        assert bytes.fromhex(raw)[0]==(52,53,54,49)[i]
        assert bytes.fromhex(raw)[3]>>6==i
        # Same two-bit step but a different authenticated namespace.
        wrong=deepcopy(doc)
        p=wrong['events'][0][1]
        p['client_dbm']=field.DRIVES[i]
        del p['rf_profile']
        rejected(diag.record,121,raw,p)
        wrong['sha256']=diag.digest({k:v for k,v in wrong.items() if k!='sha256'})
        rejected(diag.replay,wrong,{})
        wrong=deepcopy(doc)
        parts=wrong['probes'][0].split()
        parts[-1]=f'{int(parts[-1][:2],16)-32:02x}'+parts[-1][2:]
        wrong['probes'][0]=' '.join(parts)
        wrong['sha256']=diag.digest({k:v for k,v in wrong.items() if k!='sha256'})
        rejected(diag.replay,wrong,{})
        wrong=deepcopy(doc)
        wrong['events'][0][1].pop('client_dbm')
        wrong['sha256']=diag.digest({k:v for k,v in wrong.items() if k!='sha256'})
        rejected(diag.replay,wrong,{})
    print('PASS four fixed profiles, explicit visit matching, QF1/QF2/QFA and authenticated report types')


def durable_visits(root):
    import lab_recipe
    key=bytes(range(32))
    issued=1798761600
    for hours in (1,2,4):
        ram=field.listen_command(key,issued,3,-6,hours)
        assert ram.startswith(b'QL1 ') and field.listen_command(key,issued,3,-6,hours,durable=True)==b'QL2 '+ram[4:]
    for hours in (0,True,3,5,1.0):
        rejected(field.listen_command,key,issued,3,hours=hours,durable=True)
    rejected(field.listen_command,key,issued,3,hours=1,durable=1)
    path=root/'durable'
    port=Mock()
    def send(cmd):
        data=json.loads(path.read_bytes())
        assert not path.stat().st_mode & 0o077 and data['confirmed'] is False
        assert cmd==field.listen_command(bytes.fromhex(data['key']),issued,data['center'],-6,2,durable=True)
        rejected(field.load_visit,path,{})
        return len(cmd)
    port.write.side_effect=send
    with patch.object(time,'time',return_value=issued), patch.object(field.carrier,'read_lines',return_value=['LISTEN','REFUSED']):
        rejected(field.prepare,port,path,{},-6,2,durable=True)
        rejected(field.load_visit,path,{})
        assert path.exists()
    path=root/'confirmed'
    with patch.object(time,'time',return_value=issued+.9), patch.object(field.carrier,'read_lines',return_value=['QL2 LISTEN']):
        assert field.prepare(port,path,{},-6,2,client_label='demo',durable=True)==issued+7200
        assert not path.stat().st_mode & 0o077
        try:
            field.prepare(port,path,{},-6,2,durable=True)
        except FileExistsError:
            pass
        else:
            raise AssertionError('Overwrote an existing credential')
        assert port.write.call_count==2
    ram=root/'ram'
    port.write.side_effect=len
    with patch.object(time,'time',return_value=issued), patch.object(field.carrier,'read_lines',return_value=['LISTEN']):
        assert field.prepare(port,ram,{},-6,2)==issued+1800
        assert port.write.call_args.args[0].startswith(b'QL1 ')
    args=SimpleNamespace(visit=path,client_label='demo',run=[lab_recipe.trial('sr:1:16:-6')])
    with patch.object(time,'time',return_value=issued+3600):
        rejected(field.load_visit,ram,{})
        rejected(field.load_visit,path,{},client_label='other')
        assert field.load_visit(path,{})[2]==issued+7200
        field.note_visit(path,dict(events=[[0,dict(start=issued+10,last_visit=False)]]))
        visit,cooldown=lab_recipe.preflight(args,{},args.run)
        assert cooldown==12 and visit[2]==issued+7200
    with patch.object(time,'time',return_value=issued+7199):
        rejected(lab_recipe.preflight,args,{},args.run)
    with patch.object(time,'time',return_value=issued+7200):
        rejected(field.load_visit,path,{})
    with patch.object(time,'time',return_value=issued+3601):
        field.note_visit(path,dict(events=[[0,dict(start=issued+3600,last_visit=True)]]))
        rejected(field.load_visit,path,{})
    print('PASS durable visit consent, private staging, QL2 acknowledgement, absolute expiry and recipe limits')


def run():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        fixed_profiles(root)
        durable_visits(root)
        five_calendar(root)
        profile_trials(root)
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
