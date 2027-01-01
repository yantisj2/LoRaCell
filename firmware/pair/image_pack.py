#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Verify and package an independently approved local 2G pair app. No device access."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
import zipfile

import build


BOARDS = {'htv4': 0x140000, 't096': 0x50000 - 0x26000}
FIELD = {'field-5': 5, 'field-10': 10, 'field-18': 18, 'full-22': 22}
LICENSES = ('LICENSE', 'firmware/pair/vendor/LICENCE.md',
            'firmware/pair/vendor/provenance.md', 'firmware/pair/t096/ptob/Apache-2.0.txt')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_file(path, limit):
    require(path.resolve(strict=True) == path.absolute(), 'Use direct paths without symlinks')
    require(stat.S_ISREG(path.lstat().st_mode), 'Expected a regular file')
    with path.open('rb') as f:
        raw = f.read(limit + 1)
    require(0 < len(raw) <= limit, 'File empty or too large')
    return raw


def unique_fields(items):
    result = dict(items)
    require(len(result) == len(items), 'Duplicate receipt key')
    return result


def source_hashes(board):
    sources = {}
    for rel in build.selected_sources(board):
        require(not rel.is_absolute() and '..' not in rel.parts and str(rel) not in sources,
                'Unexpected build source path')
        sources[str(rel)] = digest(read_file(build.ROOT / rel, 2**21))
    require('firmware/pair/pair.c' in sources and f'firmware/pair/{board}/CMakeLists.txt' in sources,
            'Incomplete build sources')
    return sources


def check_app(board, profile, app, receipt):
    marker = f'LC2G:PAIR:{board}:{profile}'.encode() + b'\0'
    require(app.count(b'LC2G:') == 1 and marker in app, 'Missing or ambiguous board/profile marker')
    if board == 't096':
        sp, reset = struct.unpack_from('<II', app)
        require(0x20020000 < sp <= 0x20040000 and sp % 8 == 0 and reset % 2 == 1
                and 0x26000 < reset < 0x26000 + len(app), 'Invalid T096 application vectors')
        tags = set(re.findall(rb'[0-9a-f]{64}\x00', app))
        require(len(tags) == 1 and tags.pop()[:16].decode() == receipt['startup_id'],
                'Wrong T096 startup ID')
    else:
        # ESP32-S3 app image, first segment starts with esp_app_desc_t.
        require(len(app) >= 288 and app[0] == 0xe9 and 1 <= app[1] <= 16
                and app[12:14] == b'\x09\x00' and app[32:36] == b'\x32\x54\xcd\xab'
                and app[80:112].split(b'\0')[0] == b'loracell_htv4',
                'Invalid HTV4 application header')
        require(app[23] == 1 and hashlib.sha256(app[:-32]).digest() == app[-32:],
                'Invalid HTV4 application checksum')


def verify(board, profile, directory, approved_sha256):
    require(board in BOARDS and profile in FIELD, 'Expected a supported 2G field pair profile')
    require(build.PROFILES.get(profile) == FIELD[profile], 'Profile definition changed')
    require(re.fullmatch('[0-9a-f]{64}', approved_sha256), 'Expected an approved SHA-256')
    # Reject mixed workspaces. Never copy logs, configuration or adjacent files.
    allowed = {'app.bin', 'build.json', 'build.log'}
    expected = {'target', 'rf_profile', 'chip_dbm', 'size', 'sha256', 'sources'}
    if board == 't096':
        allowed.add('zephyr.config')
        expected.add('startup_id')
    require(not directory.is_symlink(), 'Use a direct build directory')
    directory = directory.resolve(strict=True)
    require(all(p.name in allowed and not p.is_symlink() and p.is_file() for p in directory.iterdir()),
            'Use a clean pair build directory')
    receipt = json.loads(read_file(directory / 'build.json', 65536), object_pairs_hook=unique_fields)
    require(type(receipt) is dict and set(receipt) == expected, 'Unexpected build receipt fields')
    require(receipt['target'] == board and receipt['rf_profile'] == profile
            and type(receipt['chip_dbm']) is int and receipt['chip_dbm'] == FIELD[profile],
            'Receipt does not match requested board and profile')
    app = read_file(directory / 'app.bin', BOARDS[board])
    require(type(receipt['size']) is int and receipt['size'] == len(app)
            and receipt['sha256'] == approved_sha256 == digest(app), 'Unapproved application or size')
    require(receipt['sources'] == source_hashes(board), 'Source manifest differs from local pair builder')
    check_app(board, profile, app, receipt)
    return app, receipt


def pack(board, profile, directory, output, approved_sha256):
    app, receipt = verify(board, profile, directory, approved_sha256)
    require(output.suffix == '.zip' and output.resolve().parent != directory.resolve(),
            'Choose a new ZIP outside the build directory')
    entries = {'app.bin': app, 'build.json': (json.dumps(receipt, sort_keys=True, indent=2) + '\n').encode()}
    for name in LICENSES + (('firmware/pair/t096/ptob/provenance.md',) if board == 't096' else ()):
        entries[name] = read_file(build.ROOT / name, 65536)
    entries['SHA256SUMS'] = ''.join(f'{digest(data)}  {name}\n' for name, data in sorted(entries.items())).encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as archive:
        for name, data in sorted(entries.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_STORED)
    raw = buf.getvalue()
    # Link only a complete archive, never replacing a previous review.
    with tempfile.NamedTemporaryFile(dir=output.parent) as tmp:
        tmp.write(raw)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, output)
    return digest(raw)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument('board', choices=BOARDS)
    cli.add_argument('profile', choices=FIELD)
    cli.add_argument('directory', type=Path)
    cli.add_argument('output', type=Path)
    cli.add_argument('--approved-sha256', required=True, help='Independently approved clean app.bin digest')
    args = cli.parse_args(argv)
    try:
        print(pack(**vars(args)), args.output)
    except (ValueError, OSError, RecursionError) as exc:
        cli.error(str(exc))


if __name__ == '__main__':
    main()
