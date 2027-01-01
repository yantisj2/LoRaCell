# Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Offline synthetic app fixtures only. No SDK, board, credentials or serial ports."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
import zipfile

import image_pack as packer


class PackageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.build = self.root / 'build'
        self.build.mkdir()
        self.out = self.root / 'release.zip'

    def fixture(self, board='t096', profile='field-5', marker=None):
        app = bytearray(512)
        if marker is None:
            marker = f'LC2G:PAIR:{board}:{profile}\0'.encode()
        app[340:340+len(marker)] = marker
        self.meta = dict(target=board, rf_profile=profile, chip_dbm=packer.build.PROFILES[profile],
                         sources=packer.source_hashes(board))
        if board == 't096':
            struct.pack_into('<II', app, 0, 0x20040000, 0x26011)
            app[120:185] = b'a'*64 + b'\0'
            self.meta['startup_id'] = 'a'*16
        else:
            app[0:2] = bytes((0xe9, 2))
            app[12] = 9
            app[23] = 1
            app[32:36] = bytes.fromhex('3254cdab')
            app[80:93] = b'loracell_htv4'
            app.extend(hashlib.sha256(app).digest())
        self.sha = packer.digest(app)
        self.meta.update(size=len(app), sha256=self.sha)
        (self.build / 'app.bin').write_bytes(app)
        self.write_receipt()

    def write_receipt(self):
        (self.build / 'build.json').write_text(json.dumps(self.meta))

    def reject(self, board='t096', profile='field-5', sha=None):
        with self.assertRaises(ValueError):
            packer.pack(board, profile, self.build, self.out, sha or self.sha)
        self.assertFalse(self.out.exists())

    def test_both_boards_all_field_profiles(self):
        (self.build / 'build.log').write_text('excluded')
        for board in packer.BOARDS:
            for profile in packer.FIELD:
                with self.subTest(board=board, profile=profile):
                    self.fixture(board, profile)
                    one = self.root / f'{board}-{profile}.zip'
                    two = one.with_suffix('.second.zip')
                    digest = packer.pack(board, profile, self.build, one, self.sha)
                    self.assertEqual(digest, packer.pack(board, profile, self.build, two, self.sha))
                    self.assertEqual(one.read_bytes(), two.read_bytes())
                    with zipfile.ZipFile(one) as archive:
                        names = {'SHA256SUMS', 'app.bin', 'build.json', *packer.LICENSES}
                        if board == 't096':
                            names.add('firmware/pair/t096/ptob/provenance.md')
                        self.assertEqual(set(archive.namelist()), names)
                        self.assertEqual(json.loads(archive.read('build.json')), self.meta)
                        self.assertEqual(packer.digest(archive.read('app.bin')), self.sha)
                        for line in archive.read('SHA256SUMS').decode().splitlines():
                            sha, name = line.split('  ')
                            self.assertEqual(packer.digest(archive.read(name)), sha)
                    with self.assertRaises(FileExistsError):
                        packer.pack(board, profile, self.build, one, self.sha)

    def test_refuse_targets_and_unapproved_images(self):
        self.fixture(profile='lab')
        self.reject(profile='lab')
        self.fixture()
        self.reject(board='w12')
        self.reject(board='htv4')
        self.reject(profile='full-22')
        self.reject(profile='custom')
        self.reject(sha='0'*64)
        (self.build / 'app.bin').write_bytes(b'wrong')
        self.reject()
        self.fixture()
        (self.build / 'enrollment.json').write_text('{}')
        self.reject()

    def test_receipt(self):
        for change in (dict(startup_id='b'*16), dict(chip_dbm=5.0), dict(size=513),
                       dict(sources={}), dict(secret_injected=True), dict(target='standalone')):
            self.fixture()
            self.meta.update(change)
            self.write_receipt()
            self.reject()
        self.fixture()
        self.meta['sources']['firmware/pair/pair.c'] = '0'*64
        self.write_receipt()
        self.reject()
        self.fixture()
        p = self.build / 'build.json'
        p.write_text('{"target":"t096",'+p.read_text()[1:])
        self.reject()

    def test_markers_headers_and_links(self):
        good = b'LC2G:PAIR:t096:field-5\0'
        for marker in (b'',good+good,good+b'LC2G:PAIR:w12:lab\0',good[:-1]+b'X',
                       b'LC2G:PAIR:t096:lab\0',b'LC2G:STANDALONE:t096:field-5\0'):
            self.fixture(marker=marker)
            self.reject()
        for board in packer.BOARDS:
            self.fixture(board)
            app = self.build / 'app.bin'
            data = bytearray(app.read_bytes())
            data[0] ^= 1
            app.write_bytes(data)
            self.sha = self.meta['sha256'] = packer.digest(data)
            self.write_receipt()
            self.reject(board)
        self.fixture()
        real = app.rename(self.root / 'elsewhere.bin')
        app.symlink_to(real)
        self.reject()


if __name__ == '__main__':
    unittest.main()
