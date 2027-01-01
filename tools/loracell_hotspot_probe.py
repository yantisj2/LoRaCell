#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. MIT.
"""Link the optional GATT adapter in an ephemeral ESP-IDF project. No flash or RF."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main():
    sdk=Path(os.environ['IDF_PATH']).resolve()
    source=Path(__file__).resolve().parent/'loracell_r2'
    env=dict(os.environ,IDF_COMPONENT_MANAGER='0',IDF_CCACHE_ENABLE='0',
             PYTHONDONTWRITEBYTECODE='1',IDF_TARGET='esp32s3')
    env.pop('SDKCONFIG_DEFAULTS',None)
    with tempfile.TemporaryDirectory(prefix='lc-gatt-') as temp:
        root=Path(temp)
        main=root/'main'
        main.mkdir()
        for unit in ('hotspot','hotspot_ble','virtual'):
            for ext in ('.c','.h'):
                shutil.copy(source/(unit+ext),main)
        (root/'CMakeLists.txt').write_text("""cmake_minimum_required(VERSION 3.16)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
idf_build_set_property(MINIMAL_BUILD ON)
project(hotspot_probe)
""")
        (root/'sdkconfig.defaults').write_text("""CONFIG_BT_ENABLED=y
CONFIG_BT_NIMBLE_ENABLED=y
CONFIG_BT_BLUEDROID_ENABLED=n
CONFIG_BT_NIMBLE_MAX_CONNECTIONS=4
CONFIG_COMPILER_OPTIMIZATION_SIZE=y
""")
        (main/'CMakeLists.txt').write_text("""idf_component_register(
 SRCS "probe.c" "hotspot.c" "virtual.c" "hotspot_ble.c" PRIV_REQUIRES bt)
""")
        (main/'probe.c').write_text("""#include "hotspot_ble.h"
static hs_gateway state;
static void (*volatile root)(void);
void app_main(void) {
    hs_init(&state);
    root=(void(*)(void))hs_ble_register;
    root=(void(*)(void))hs_ble_send;
    root=(void(*)(void))hs_ble_reset;
    root=(void(*)(void))hs_ble_event;
    root=(void(*)(void))hs_permit;
    root=(void(*)(void))hs_pack;
    root=(void(*)(void))hs_finish;
    root=(void(*)(void))hs_unpack;
    root=(void(*)(void))hs_gate_check;
    root=(void(*)(void))hs_gate_policy;
    root=(void(*)(void))hs_gate_drop;
}
""")
        generator='Ninja' if shutil.which('ninja') else 'Unix Makefiles'
        subprocess.run([sys.executable,str(sdk/'tools/idf.py'),'-C',str(root),'-G',generator,'app'],
                       env=env,check=True)
        output=subprocess.check_output(['xtensa-esp32s3-elf-nm','-S',str(root/'build/hotspot_probe.elf')],text=True)
        for name in ('hs_ble_register','hs_ble_send','hs_pack','hs_finish','vc_next_ready','hs_gate_check','hs_unpack'):
            if not any(line.endswith(' '+name) for line in output.splitlines()):
                raise RuntimeError('Missing symbol '+name)
        size=next(int(line.split()[1],16) for line in output.splitlines() if line.endswith(' state') and line.split()[2]=='b')
        print(f"Linked ESP32-S3 GATT service and hotspot scheduler, gateway state {size} bytes")


if __name__=='__main__':
    main()
