# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Full host scheduler replay including a client with no GNSS path."""
from pathlib import Path
import json
import subprocess
import tempfile
from carrier_options import repeat_budget, availability, withhold
from carrier import FIXTURE, arm, audit, calendar, build_command, score, tower_edge
from link_study import study, check_retries

HERE=Path(__file__).resolve().parent


def test_tower_edge():
    history=[]
    def sample(sec,phase=-.22,*,count=None,age=500000,fix=1,lag=1):
        count=sec if count is None else count
        utc=(sec-lag)%86400
        report=f'QK1 H IDLE {fix} {utc} {age} -110000 250000 14 {count} 1234 0'
        return tower_edge(history,report,sec+phase+age/1e6)
    # Fractional host offset is allowed. Navigation lags by one UTC label.
    assert sample(86399) is None and sample(86400,-.214) is None
    assert abs(sample(86401,lag=0)-(86401-.22))<1e-6
    assert sample(86402,fix=0) is None
    assert sample(86403) is None and sample(86404) is None
    assert sample(86405,-.17) is None  # excessive USB jitter
    assert sample(86406,count=86407) is None
    assert sample(86407,age=1000000) is None
    for kw in (dict(phase=-.4),dict(phase=.4),dict(lag=2),dict(lag=-1)):
        assert all(sample(i,**kw) is None for i in (10,11,12))


def test_study():
    assert arm.__kwdefaults__['client_mode']==6
    assert arm.__kwdefaults__['timing_fixture']==FIXTURE
    for name in ('wrong', ''):
        try:
            arm({'T':None,'H':None},None,1,timing_fixture=name)
        except ValueError:
            continue
        raise AssertionError('unknown timing fixture accepted')
    # Exact profile only. No retry of a retry or reuse of a later success.
    c=check_retries([(91,'A',False),(92,'B',False),(93,'C',False),
                     (121,'A',False),(122,'B',True),(123,'D',True),
                     (151,'A',True),(152,'B',False)])
    assert c==dict(originals=6,first_confirmed=2,retries=2,recovered=1,no_fit=2,eventual=3)


def run():
    if not __debug__:
        raise RuntimeError('Assertions required')
    test_tower_edge()
    test_study()
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'qk'
        subprocess.run(['cc','-O2','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-parameter',
                        '-I../htv4/main','-I../../tools/loracell_r2','carrier_replay.c','plan.c','vendor/monocypher.c',
                        '../htv4/main/status.c','-o',exe,'-lm'],cwd=HERE,check=True)
        cmd,order=build_command(10,'D',60,0xcafeabcd,b'host only',version=5)
        air=calendar(60,order)
        assert audit(air)['max_center_10s_us']==271104
        assert sum(a[3] for a in air if a[4]>=90)==299988096
        budget=repeat_budget()
        assert budget['additional_s']==2.802816 and budget['removed_bytes']==1953
        assert budget['reduced_pct']<=50<budget['repeat_pct']
        assert availability(.02,.25)['one_miss']>availability(.02,.25)['two_opportunities']
        assert availability(.02,.02)['one_miss']<availability(.02,.02)['two_opportunities']
        def trial(role,mode,policy=5):
            text=subprocess.check_output([exe,role,str(mode),f'QK{policy}'+cmd.decode().strip()[3:]],text=True)
            return [line.split() for line in text.splitlines()]
        log=Path(tmp)/'replay.jsonl'
        plan=dict(start=10,id='cafeabcd',version=5,order=list(order),beats=60)
        rows=[[0,'plan',plan]]
        for role in 'HT':
            baseline=trial(role,0)
            rows.extend([0,role,' '.join(row)] for row in baseline)
            assert baseline[-1]==['END','cafeabcd','1740','OK']
            assert len([r for r in baseline if r[0]=='C'])==63
            assert all(r[7:9]==['1','1'] for r in baseline if r[0]=='L')
        def check(records):
            log.write_text(''.join(json.dumps(row)+'\n' for row in records))
            return score(log)
        result=check(rows)
        formats=result['by_carrier_encoding']
        assert {k:(g['planned'],g['received'],g['air_us']) for k,g in formats.items()}=={
            'SF8_BW500_CR47_108B':(4,4,112768),
            'SF8_BW500_CR46_76B':(3,3,73856),
            'SF7_BW500_CR46_76B':(56,56,41536)}
        # No preceding PPS pair for the acquisition packet.
        assert formats['SF8_BW500_CR47_108B']['header_residual_us']['n']==3
        assert sum(g['rx_minus_tx_done_us']['n'] for g in formats.values())==62
        probe=withhold(log)
        assert probe['eligible']==58 and probe['target']['within_1']==58*29
        assert probe['unscored']==0
        assert result['complete'] and result['counts']['confirmed']==1740
        assert result['pps']['within_1']==600 and result['compare']['within_1']==1740
        assert result['sent_model_rf_s']==299.988096 and result['pilots']==63
        assert result['replay']['offline_one_miss']['within_1']==590
        clean=study([log])
        check([[0,'plan',dict(plan,timing_fixture='other')]]+rows[1:])
        try:study([log])
        except ValueError:pass
        else:raise AssertionError('wrong recorded timing fixture accepted')
        check(rows)
        assert clean['above_999'] and clean['first_pct']==100
        assert clean['sent_model_pct']==clean['scheduled_model_pct']==49.998016
        assert clean['links']['T>H']==dict(sent=1740,missed=0)
        assert not clean['rx_failures']
        assert all(abs(x['median']-210)<.1 for x in clean['tx_done_minus_model_us'].values())
        try:study([log,log])
        except ValueError:pass
        else:raise AssertionError('duplicate block accepted')
        side=log.with_suffix('.timing.json')
        side.write_text('{}')
        try:study([log])
        except ValueError:pass
        else:raise AssertionError('incorrect timing sidecar accepted')
        side.unlink()
        assert not check(rows[:-1])['complete']
        try:study([log])
        except ValueError:pass
        else:raise AssertionError('partial block accepted')
        def changed(role,kind,slot,column,value):
            out=[]
            hit=0
            for stamp,r,m in rows:
                fields=m.split() if role==r else []
                if fields[:3]==[kind,'cafeabcd',str(slot)]:
                    fields[column]=str(value)
                    m=' '.join(fields)
                    hit+=1
                out.append([stamp,r,m])
            assert hit==1
            return out
        lost=changed('T','L',91,8,0)
        loss=check(lost)
        assert loss['missing_receipt']==[91] and not loss['missing_data']
        assert loss['counts']==dict(planned=1740,data_tx=1740,delivered=1740,
                                   receipt_tx=1740,confirmed=1739)
        analysis=study([log])
        assert analysis['counts']==loss['counts']
        assert analysis['offline_replacement']['recovered']==1
        assert analysis['links']['H>T receipt']['missed']==1
        missed,=analysis['rx_failures']
        assert missed['leg']=='receipt' and missed['channel']==order[20]
        assert missed['src']=='H' and missed['reason']=='payload mismatch'
        for invalid in [changed('T','C',6,8,212345),changed('T','P',33,5,177),
                        changed('T','L',91,13,0),rows+rows[-1:]]:
            try:
                check(invalid)
            except AssertionError:
                continue
            raise AssertionError('inconsistent trace accepted')
        tower=[x for x in rows if x[1]!='T']
        for mode in (1,2):
            change=trial('T',mode)
            measure=check(tower+[[0,'T',' '.join(row)] for row in change])
            assert measure['counts']==result['counts']
            if mode==1:
                assert measure['pps']['outside_5']==600 and measure['compare']['outside_5']==1740
            else:
                assert measure['unscored_pps']==600 and measure['unscored_commands']==1740
            for old,row in zip(baseline,change,strict=True):
                if row[0]!='P':
                    assert row==old
                elif int(row[2])>30:
                    if mode==1:
                        assert 79900<int(row[5])<80100
                    else:
                        assert row[4]=='0'
        miss=trial('T',3)
        assert miss[-1][-1]=='OK'
        muted=[int(r[2]) for r in miss if r[0]=='L' and r[7:9]==['0','0']]
        assert muted==list(range(121,150))
        # The tower continues to send its downlinks during a muted beat.
        # There is no uplink, reception or return by the client in that beat.
        lost_carrier=[]
        for stamp,role,line in tower:
            if role=='H' and line.startswith('L '):
                values=line.split()
                n=int(values[2])
                if n in muted:
                    values[8]=values[10]='0'
                    if n%2:
                        values[7]=values[9]='0'
                    line=' '.join(values)
            lost_carrier.append([stamp,role,line])
        drop=check(lost_carrier+[[0,'T',' '.join(row)] for row in miss])
        assert drop['by_carrier_encoding']['SF7_BW500_CR46_76B']['received']==55
        assert drop['blocked_exchanges']==29 and drop['missed_carriers']==drop['muted_beats']==[4]
        assert drop['counts']['confirmed']==1711 and drop['muted_pps']['within_1']==10
        assert not drop['rx_failures'] and len(drop['unsent'])==15
        assert trial('T',4)[-1][-2:]==['29','CARRIER']
        assert trial('T',5)[-1][-2:]==['0','CARRIER']
        def policy_run(policy,fault=0,blocked=()):
            client=trial('T',fault,policy)
            assert client[-1]==['END','cafeabcd','1740','OK']
            logrows=[[0,'plan',dict(plan,client_mode=policy)]]
            for stamp,role,line in tower[1:]:
                if line.startswith('L '):
                    values=line.split()
                    n=int(values[2])
                    if n//30 in blocked:
                        values[8]=values[10]='0'
                        if n%2:values[7]=values[9]='0'
                        line=' '.join(values)
                logrows.append([stamp,role,line])
            report=check(logrows+[[0,'T',' '.join(row)] for row in client])
            assert report['muted_beats']==list(blocked)
            assert report['counts']['confirmed']==1740-29*len(blocked)
            return report,client
        assert policy_run(6,6)[0]['holdover']['beats']==[5]
        assert not policy_run(6,7,[5])[0]['holdover']['beats']
        assert policy_run(6,8,[6])[0]['holdover']['beats']==[5]
        assert not policy_run(6,3,[4])[0]['holdover']['beats']  # still acquiring
        assert trial('T',4,6)[-1][-2:]==['29','CARRIER']
        single,reference=policy_run(7)
        assert single['injected']==single['holdover']['beats']==list(range(5,63,7))
        assert single['holdover']['counts']['confirmed']==261
        for fault in (1,2):
            shifted,client=policy_run(7,fault)
            assert [r for r in client if r[0]!='P']==[r for r in reference if r[0]!='P']
            assert shifted['unscored_pps']==(600 if fault==2 else 0)
        double,_=policy_run(8,blocked=[6])
        assert double['injected']==[5,6] and double['holdover']['beats']==[5]
        studied=study([log])
        assert studied['blocks'][0]['muted']==[6] and not studied['above_999']
        assert studied['counts']['confirmed']==1711
        print('PASS study of model timing, common bench defaults, missed receipts, retry cost and silent beats')
        print('PASS one-beat holdover, 9 isolated losses, second miss silent, conflicting session rejected')
        print('PASS 1740 exchanges, client PPS shifted/absent, carrier erasure, malformed report, no acquisition')


if __name__=='__main__':
    run()
