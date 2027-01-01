#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Measurements CC BY 4.0.
"""Price additional provisioning symbols on an inert R2 link. No target operations."""
import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

INCLUDES = """
#include "loracell_join.c"
#include "protocomm.h"
#include "protocomm_security2.h"
#include "protocomm_httpd.h"
"""
JOIN = """
    root = lc_choose; root = lc_claim; root = lc_stage;
    root = lc_complete; root = lc_join_size;
"""
SESSION = """
    root = protocomm_new; root = protocomm_delete;
    root = protocomm_add_endpoint; root = protocomm_remove_endpoint;
    root = protocomm_set_security; root = &protocomm_security2;
    root = protocomm_req_handle;
"""
SERVER = """
    root = protocomm_httpd_start; root = protocomm_httpd_stop;
"""


def measure(root):
    sdk=Path(os.environ['IDF_PATH'])
    env=dict(os.environ, IDF_COMPONENT_MANAGER='0',IDF_CCACHE_ENABLE='0',
             PYTHONDONTWRITEBYTECODE='1',IDF_TARGET='esp32s3')
    env.pop('SDKCONFIG_DEFAULTS',None)
    def cmd(*args):
        return subprocess.check_output(args,text=True,env=env).strip()
    idf=cmd(sys.executable,sdk/'tools/idf.py','--version')
    gcc=cmd('xtensa-esp32s3-elf-gcc','-dumpfullversion')
    with TemporaryDirectory(prefix='lc-join-link-') as temp:
        work=Path(temp)/'probe'
        out=Path(temp)/'out'
        shutil.copytree(root,work,ignore=shutil.ignore_patterns('build','sdkconfig','__pycache__'))
        shutil.copy(Path(__file__).with_name('loracell_join.c'),work/'main')
        defaults=work/'sdkconfig.defaults'
        settings=defaults.read_text().replace('CONFIG_ESP_WIFI_STATIC_TX_BUFFER_NUM=4',
                                             'CONFIG_ESP_WIFI_STATIC_TX_BUFFER_NUM=5')
        for i in range(3):
            settings+='CONFIG_ESP_PROTOCOMM_SUPPORT_SECURITY_VERSION_%d=%s\n'%(i,'y' if i==2 else 'n')
        defaults.write_text(settings)
        cm=work/'main/CMakeLists.txt'
        cm.write_text(cm.read_text().replace('PRIV_REQUIRES ','PRIV_REQUIRES protocomm esp_http_server '))
        probe=work/'main/probe.c'
        body=probe.read_text().rstrip()
        assert body.endswith('}')
        baseline=None
        for name,refs in [('same-sdk',''),('assign',JOIN),('security2',JOIN+SESSION),
                          ('security2-http',JOIN+SESSION+SERVER)]:
            probe.write_text(INCLUDES+body[:-1]+refs+'}\n')
            args=[sys.executable,sdk/'tools/idf.py','-C',work,'-B',out,
                  '-G','Ninja' if shutil.which('ninja') else 'Unix Makefiles','app']
            result=subprocess.run(args,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
            if result.returncode:
                print(result.stdout[-3500:],file=sys.stderr)
                result.check_returncode()
            flags=(work/'sdkconfig').read_text().splitlines()
            assert 'CONFIG_ESP_PROTOCOMM_SUPPORT_SECURITY_VERSION_2=y' in flags
            assert 'CONFIG_ESP_WIFI_STATIC_TX_BUFFER_NUM=5' in flags
            elf=out/'r2_probe.elf'
            size=elf.with_suffix('.bin').stat().st_size
            symbols=cmd('xtensa-esp32s3-elf-nm',elf).splitlines()
            table={r.split()[-1]:r.split()[0] for r in symbols if len(r.split())==3}
            assert ('lc_choose' in table)==bool(refs)
            assert ('protocomm_security2' in table)==(SESSION in refs)
            assert ('protocomm_httpd_start' in table)==(SERVER in refs)
            heap=int(table['_heap_start'],16)
            if baseline is None:
                baseline=size,heap
            yield [idf,gcc,name,size,size-baseline[0],heap-baseline[1],'CC BY 4.0, Jonathan Yantis']


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    writer=csv.writer(sys.stdout,lineterminator='\n')
    writer.writerow(['idf','gcc','variant','image_bytes','delta_bytes','heap_start_delta','license'])
    writer.writerows(measure(Path(__file__).resolve().parent/'loracell_r2'))
