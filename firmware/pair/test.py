# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Build the real scheduler on the host and replay both ends over a virtual radio."""
import json
from pathlib import Path
import tempfile
import subprocess

from build import check_idle_owners
from startup import response, admit
from capture import build_command,read_lines
from score import score,rf
import phase
import soak
import shadow
import test_carrier
import test_timing_check
import test_diagnostics
import test_field
import test_field_gate
import test_lab_recipe

HERE=Path(__file__).resolve().parent


def test_boot():
    kernel=' .text.idle     0x00030000 0x30 zephyr/kernel/libkernel.a(idle.c.obj)'
    helper=' .text.pair_idle\n                0x00031a4e 0x18 app/libapp.a(main.c.obj)'
    check_idle_owners(kernel+'\n'+helper)
    for bad in (kernel,helper,helper.replace('pair_idle','idle')+'\n'+helper):
        try:
            check_idle_owners(bad)
        except ValueError:
            continue
        raise AssertionError('kernel idle collision accepted')
    source='a'*16
    ok=b'QK2 T USB '+source.encode()+b' 0123456789abcdef 0 0 0 0'
    for bad in (ok[:-1]+b'1',ok.replace(b'a'*16,b'b'*16),
                ok.replace(b'0123456789abcdef',b'0'*16),ok+b' extra'):
        try:
            response(bad,source)
        except ValueError:
            continue
        raise AssertionError('invalid startup report accepted')

    class Port:
        dtr=True
        timeout=write_timeout=.2
        def reset_input_buffer(self):
            self.lines=iter([ok,ok,b'QK2 T BOOT'])
            self.sent=[]
        def readline(self,limit):
            return next(self.lines)+b'\n'
        def write(self,cmd):
            self.sent.append(cmd)
            return len(cmd)
    class Fragmented:
        chunks=iter([b'Q',b'K1 T',b'',b' IDLE\r\nARMED\nE',b' ND\n'])
        in_waiting=0
        def read(self,size):
            assert size>=1
            return next(self.chunks)
    serial=Fragmented()
    pending=bytearray()
    assert [line for _ in range(5) for line in read_lines(serial,pending)]==[
        'QK1 T IDLE','ARMED','E ND']
    assert not pending
    port=Port()
    admit(port,source)
    assert port.sent==[b'LC READY 0123456789abcdef\n']


def test_visit(tmp):
    exe=tmp/'test_durable'
    subprocess.run(['cc','-std=c11','-O2','-DTEST_DURABLE','-I.','-I../htv4/main',
                    '-I../../tools/loracell_r2','test_field.c','plan.c','vendor/monocypher.c',
                    '-o',exe,'-lm'],cwd=HERE,check=True)
    subprocess.run([exe],check=True)
    for name,extra in [('test_visit_store',['vendor/monocypher.c']),('test_visit_time',[])]:
        exe=tmp/name
        subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-I.',
                        f't096/{name}.c',*extra,'-o',exe],cwd=HERE,check=True)
        subprocess.run([exe],check=True)


def main(tmp):
    test_boot()
    test_visit(tmp)
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','htv4/test_watch.c',
                    '-o',str(tmp/'test_watch')],cwd=HERE,check=True)
    subprocess.run([tmp/'test_watch'],check=True)
    clock=shadow.build(tmp)
    def build(src):
        exe=tmp/src
        subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Wno-unused-parameter','-Werror',
                        '-I../htv4/main','-I../../tools/loracell_r2',src+'.c','plan.c','vendor/monocypher.c',
                        '../htv4/main/status.c','-o',str(exe)],cwd=HERE,check=True)
        return exe
    rows=subprocess.check_output([build('check')],text=True).splitlines()
    assert rows==[f'{sf} {rf(sf,40)} {rf(sf,16)}' for sf in range(5,11)]
    app=build('replay')
    for version,direction in ((3,'U'),(3,'D'),(4,'D')):
        cmd,order=build_command(10,direction,384,0x12345678,b'host fixture only',version=version)
        for fault in range(3):
            data=subprocess.check_output([app,cmd.decode().strip(),str(fault)],text=True)
            out=tmp/'trace'
            lines=[[0,'plan',dict(direction=direction,start=10,count=384,version=version,
                                  id='12345678',order=list(order))]]
            lines.extend([0,*line.split(' ',1)] for line in data.splitlines())
            out.write_text(''.join(json.dumps(row)+'\n' for row in lines))
            report=score(out)
            assert report['ended']==(fault!=2)
            assert report['missing_or_failed']==([], [6,7,8],list(range(6,384)))[fault]
            assert 29000<report['guard_us']['min']<30000
            if not fault:
                data=phase.read(out)
                assert soak.audit([out])['transmissions']==768
                f=next(row for row in lines if row[1]=='T' and row[2].startswith('F '))
                bad=tmp/'damaged'
                bad.write_text(''.join(json.dumps(row)+'\n' for row in lines if row is not f))
                try:
                    phase.read(bad)
                except AssertionError:
                    pass
                else:
                    raise AssertionError('lost physical timestamp accepted')
                assert len(data['anchors'])==768
                assert len(data['periods']['T'])==192
                assert all(abs(x.lag('header')-1920)<1e-4 for x in data['anchors'])
                cal={x.key:1920 for x in data['anchors']}
                assert phase.predict(data,cal,False)['within_1']==190
                if version==4:
                    # Exercise both full comparison entry points, including
                    # era separation, across counter and UTC-day boundaries.
                    later=tmp/'later'
                    held=[]
                    for stamp,role,line in lines:
                        if role=='plan':
                            line=dict(line,start=line['start']+86400,id='12345679')
                        else:
                            line=line.replace('12345678','12345679',1)
                        held.append(json.dumps([stamp,role,line])+'\n')
                    later.write_text(''.join(held))
                    result=phase.compare(out,later)
                    assert result['prediction_all']['within_1']==190
                    assert result['centered_prediction']['4']['within_1']==161
                    assert shadow.validate(out,later)['within_1']==161
                    assert phase.predict(data,cal,True)['within_1']==161
                    assert shadow.replay(data,cal,clock)['within_1']==161
                    # A ten-microsecond perturbation at one observed PPS must not
                    # cause the predictor to follow that correction.
                    stamps=data['pps']['T']
                    stamps[66]+=160
                    assert phase.predict(data,cal,True)['outside_5']==1
                    assert shadow.replay(data,cal,clock)['outside_5']==1
                    stamps[66]-=160
                    assert [x.air for x in data['anchors'] if x.carrier]==[
                        112768,*([41536]*8),73856,*([41536]*8),112768,41536]
            print('tight',version,direction,fault,len(report['missing_or_failed']),'misses')
    for direction in ('U','D'):
        cmd,order=build_command(10,direction,192,0x12345678,b'host fixture only')
        for fault in range(3):
            data=subprocess.check_output([app,cmd.decode().strip(),str(fault)],text=True)
            out=tmp/'trace'
            lines=[[0,'plan',dict(direction=direction,start=10,count=192,id='12345678',order=list(order))]]
            lines.extend([0,*line.split(' ',1)] for line in data.splitlines())
            out.write_text(''.join(json.dumps(row)+'\n' for row in lines))
            report=score(out)
            assert report['ended']==(fault!=2)
            assert report['guard_us']['min']>=30000
            if fault==0:
                assert not report['missing_or_failed'] and report['confirmed_grid']==192
                assert all(x['confirmed']==32 for x in report['by_sf'].values())
                assert not report['cs_5us_exceptions']
                sender='T' if direction=='U' else 'H'
                event=next(row for row in lines if row[1]==sender and row[2].startswith('E '))
                original=event[2]
                fields=original.split()
                for lo,late in [(5,False),(42,True)]:
                    fields[10:12]=[str(lo),'43']
                    event[2]=' '.join(fields)
                    out.write_text(''.join(json.dumps(row)+'\n' for row in lines))
                    changed=score(out)
                    exception,=changed['cs_5us_exceptions']
                    assert exception['outside']==late and exception['role']==sender
                    assert changed['confirmed_grid']==192
                event[2]=original
                out.write_text(''.join(json.dumps(row)+'\n' for row in lines if ' 0 10 5 ' not in str(row[2])))
                assert score(out)['missing_or_failed']==[0]
            if fault==1:
                assert report['missing_or_failed']==[6,7,8]
                assert sum(x['ack_tx'] for x in report['by_sf'].values())==190
            if fault==2:
                assert report['missing_or_failed']==list(range(6,192))
            print(direction,['clean','CRC, payload corruption, lost receipt','lost PPS'][fault],
                  'confirmed',report['confirmed_grid'],'of 192, min guard',report['guard_us']['min'],'us')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    with tempfile.TemporaryDirectory(prefix='lc-test-') as d:
        main(Path(d))
    test_carrier.run()
    test_timing_check.run()
    test_diagnostics.run()
    test_field.run()
    for suite in (test_lab_recipe,test_field_gate):
        with tempfile.TemporaryDirectory(prefix='lc-test-') as d:
            suite.run(Path(d))
