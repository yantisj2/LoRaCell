# Copyright (c) 2026 Jonathan Yantis. MIT.
"""No devices. Compile the field controller and radio state machine with mock SPI."""
import argparse
from pathlib import Path
import subprocess
import tempfile
from preview import APP,SRC
cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument('--cc',default='cc')
cli.add_argument('--sanitize',action='store_true')
a=cli.parse_args()
with tempfile.TemporaryDirectory() as d:
    exe=Path(d)/'mock'
    flags=['-fsanitize=address,undefined','-fno-sanitize-recover=all'] if a.sanitize else []
    subprocess.run([a.cc,'-Wall','-Wextra','-Werror','-std=c11','-O2',*flags,'-I',APP,'-I',SRC,
                    APP/'bench.c',APP/'radio.c',APP/'check.c',SRC/'regional.c',SRC/'dormant.c',
                    SRC/'pools.c',Path(__file__).with_name('mock.c'),'-o',exe],check=True)
    subprocess.run([exe],check=True,timeout=60)
