# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Host-only QK9 round trip, missing evidence, replay boundaries and routing."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile

import diagnostics as diag
import loracell_config as config
from loracell_twin import desired


def rejected(fn,*args,**kwargs):
    try:
        fn(*args,**kwargs)
    except ValueError:
        return
    raise AssertionError('Invalid evidence accepted')


def seal(doc):
    doc['sha256']=diag.digest({k:v for k,v in doc.items() if k!='sha256'})
    return doc


def run():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        raw,plans=config.book()
        plan=root/'solo.json'
        diag.write(plan,desired('solo',raw,plans['solo']))
        target=diag.binding(plan,'solo',1)
        image=diag.desired_image(plan,target)
        assert image['sites']==1 and image['installed_generation'] is None
        wrong=root/'wrong.json'
        diag.write(wrong,dict(schema=1,generation=2))
        rejected(diag.desired_image,plan,target,wrong)
        folder=root/'clean'
        doc=diag.collect('watch',target,folder)
        report=diag.replay(doc,target)
        assert report['received']==report['expected']==6
        assert report['tower']['downlink_confirmed']==98
        assert report['calendar']['busy_us']==34998528
        assert all(not r['exceptions'] and r['timing']['status']=='RECHECK' for r in report['rows'])
        check=diag.verify(doc,target,folder/'witness.jsonl')
        assert check['timing_pairs']==30 and check['max_offset_difference_us']<.005
        (folder/'witness.jsonl').unlink()
        assert diag.replay(json.loads((folder/'tower.json').read_bytes()),target)==report
        plan24=diag.planning(doc,target,24,24)
        assert plan24['shared_sf9']['simultaneous_site_batch_us']==1955328
        assert not plan24['changes_authorized']
        assert all(row['over_budget_beats']==7 for row in plan24['dedicated_access'])
        for name in config.PRESETS:
            path=root/(name+'.json')
            diag.write(path,desired(name,dict(config.preset_files(name)),config.preset_nodes(name)))
            cost=diag.regional(path,24,1,6,900)
            good,cut=cost['scenarios']
            assert not good['unreachable_sites'] and cost['radios']==28
            assert len(cut['unreachable_sites'])==(0 if name=='ring24' else 6)
        rejected(diag.replay,doc,diag.binding(plan,'solo',2))
        rejected(diag.replay,doc,dict(target,site=2))
        rejected(diag.replay,doc,diag.binding(plan,'solo',1,2))
        rejected(diag.desired_image,plan,target,None,2)
        i=next(i for i,(_,m) in enumerate(doc['events']) if str(m).startswith('D '))
        # Unsampled position 5. Conditional receipt transmitted late on the tower.
        bad=deepcopy(doc)
        row=next(row for row in bad['events'] if str(row[1]).startswith('L cafeabcd 215 '))
        fields=row[1].split()
        fields[15:17]=['4','9']
        row[1]=' '.join(fields)
        changed=diag.replay(seal(bad),target)
        assert changed['rows'][4]['timing']['reason']=='tower trigger'
        assert changed['tower']['trigger_exceptions']==[[215,4,9]]
        assert changed['rows'][4]['timing']['status']=='RECHECK'
        bad=deepcopy(doc)
        del bad['events'][i]
        rejected(diag.replay,bad,target)
        incomplete=diag.replay(seal(bad),target)
        assert incomplete['received']==5 and incomplete['rows'][0]==dict(beat=3,status='missing')
        assert not diag.planning(bad,target,1)['complete']
        bad=deepcopy(doc)
        bad['events'].insert(i,doc['events'][i])
        rejected(diag.replay,seal(bad),target)
        bad=deepcopy(doc)
        bad['events'].pop()
        rejected(diag.replay,seal(bad),target)
        for field in (0,1,2,5,8,13,16,20,25,26):
            bad=deepcopy(doc)
            prefix,data=bad['events'][i][1].rsplit(' ',1)
            raw=bytearray.fromhex(data)
            raw[field]^=1
            bad['events'][i][1]=prefix+' '+raw.hex()
            rejected(diag.replay,seal(bad),target)
        # Lost ACK after the client received a valid downlink and transmitted a reply.
        loss=deepcopy(doc)
        row=next(row for row in loss['events'] if str(row[1]).startswith('L cafeabcd 92 '))
        fields=row[1].split()
        fields[8]=fields[10]='0'
        row[1]=' '.join(fields)
        lost=diag.replay(seal(loss),target)
        assert lost['rows'][0]['exceptions'][0]['reason']=='receipt not received'
        assert lost['tower']['downlink_confirmed']==97
        # A lost return on an uplink is visible only in aggregate at the tower.
        bad=deepcopy(doc)
        prefix,data=bad['events'][i][1].rsplit(' ',1)
        raw=bytearray.fromhex(data)
        raw[14]-=1
        bad['events'][i][1]=prefix+' '+raw.hex()
        missed=diag.replay(seal(bad),target)
        assert missed['rows'][0]['exceptions']==[dict(position=None,reason='uplink receipt not received')]
        # Missing pilot request prevents a response even with valid later carriers.
        silent=diag.collect('snapshot',target,root/'no-request',fault=9)
        assert diag.replay(silent,target)['received']==0
        missed=diag.collect('watch',target,root/'hold',fault=6)
        assert diag.replay(missed,target)['rows'][2]['carrier']=='holdover'
        for count in (0,1,3,6,8,60):
            rejected(diag.carrier.arm,{},None,count,watch=True)
        print('PASS QK9 compiled radio bytes, counters, missing request, holdover, twin binding and route cuts')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    run()
