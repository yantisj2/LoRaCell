#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Offline regression for the W12 A/B layout and USB-only acceptance gate."""
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

import ab_check
import replay

HERE = Path(__file__).resolve().parent


def table(rows):
    body = b''.join(struct.pack('<HBBII16sI', 0x50aa, typ, sub, offset, size,
                                label.encode(), 0)
                    for label, typ, sub, offset, size in rows)
    trailer = b'\xeb\xeb' + 14*b'\xff' + hashlib.md5(body).digest()
    return (body + trailer).ljust(0xc00, b'\xff')


class ABTests(unittest.TestCase):
    def test_heartbeat(self):
        one=[0,'H','C abc 0 1']
        end=[0,'H','END abc 58 OK']
        for tail in ([],[[0,'H','U abc 59 0 1']]):
            self.assertEqual(replay.tower_rows([None,None,one,*tail,end],'abc'),[one])
        for line in ('U foreign 59 0 1','U abc 59 0 2','U abc -1 0 1'):
            with self.assertRaises(ValueError):
                replay.tower_rows([None,None,one,[0,'H',line],end],'abc')

    def test_layout(self):
        layout = ab_check.LAYOUT
        self.assertEqual(ab_check.partitions(table(layout)), layout)
        self.assertEqual([r[3:] for r in layout[-3:]],
                         [(0x406000, 8192), (0x410000, 2097152), (0x610000, 2097152)])
        # Even with a freshly generated checksum these boundaries are invalid.
        for address in (0x600000, 0x611000, 0xff0000):
            changed = layout[:-1] + (('ota_1', 0, 17, address, 0x200000),)
            with self.subTest(address=address), self.assertRaises(ValueError):
                ab_check.partitions(table(changed))

    def test_corruption(self):
        data = table(ab_check.LAYOUT)
        for index in range(0, len(data), 7):
            broken = bytearray(data)
            broken[index] ^= 1
            with self.subTest(index=index), self.assertRaises(ValueError):
                ab_check.partitions(broken)

    def test_trial(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('trial.c', 'trial.h'):
                shutil.copyfile(HERE/'main'/name, root/name)
            # The fixture supplies just the IDF and radio APIs used by trial.c.
            for name in ('pair.h', 'radio.h', 'esp_ota_ops.h', 'esp_app_desc.h', 'esp_system.h'):
                (root/name).touch()
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', root,
                            HERE/'test_trial.c', '-o', root/'trial'], check=True)
            subprocess.run([root/'trial'], check=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions to run the A/B tests')
    unittest.main()
