# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Local history of completed tower requests. No radio, timer or credential API."""
from collections import Counter
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import time


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def label(name):
    check(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,31}', name),
          'Use a local client label of 1 to 32 letters, digits, dots, dashes or underscores')
    return name


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def summarize(result, client, payload_sha256):
    """Project validated QKA or QFA replay output. Never persist the raw link or visit object."""
    drive = result.get('client_dbm', -9)
    check(type(drive) is int and drive in (-9,-6,-3,0,5,10,18,22)
          and result['transport'] == ('QFA' if drive > 0 else 'QKA')
          and result['record_bytes'] in (16, 50), 'Need a matching field request')
    rows = result['rows']
    complete = [r for r in rows if r['status'] == 'observed']
    statuses = Counter(r['status'] for r in rows)
    tower = result['tower']
    reported = result['reported_turns']
    check(len(rows) == result['expected'] and 1 <= len(rows) <= 59
          and len(complete) * 29 == reported['planned']
          and reported['planned'] + reported['outside_coverage'] == tower['planned'],
          'Inconsistent request coverage')
    errors = Counter(f['reason'] for r in complete for f in r['exceptions'])
    decisions = Counter(r['timing']['status'] for r in complete)
    peaks = [r['timing']['peak_us'] for r in complete if 'peak_us' in r['timing']]
    last = next((r for r in reversed(rows) if r['status'] != 'missing'), None)
    signal = {}
    if last:
        for where in ('last_rx', 'tower_rx'):
            if last.get(where):
                signal[where] = {k:last[where][k] for k in ('sf','rssi_dbm','snr_db')}
    # Every count is scoped to one explicit request. No implied current link state.
    return dict(schema=1, origin=result['origin'], client=label(client), session=result['session'],
                started=result['start'], evidence=result['sha256'], plan_sha256=digest(result['binding']),
                payload_sha256=payload_sha256, report_bytes=result['record_bytes'],
                **({'five_seconds': result['five_seconds']} if 'five_seconds' in result else {}),
                calendar=result.get('pattern','base'), drive_dbm=result.get('client_dbm',-9),
                reports=result['received'], requested=result['expected'], incomplete=statuses['partial'],
                confirmed=reported['confirmed'], covered=reported['planned'], outside=reported['outside_coverage'],
                uplinks=tower['uplink_received'], uplinks_planned=tower['uplink_planned'],
                receipts=tower['downlink_confirmed'], receipts_planned=tower['downlink_planned'],
                tower_logged=tower['logged'], timing=dict(decisions), peak_us=max(peaks,default=None),
                last_report_beat=last['beat'] if last else None, last_signal=signal,
                carrier=dict(Counter(r['carrier'] for r in complete)),
                errors=dict(errors), terminal_requested=result.get('last_visit',False))


def _open(path, create):
    path = Path(path).absolute()
    if create:
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        except FileExistsError:
            pass
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077,
          'Use a private history file owned by the operator')
    uri = path.as_uri() + ('?mode=rw' if create else '?mode=ro')
    return sqlite3.connect(uri, uri=True)


def initialize(path):
    """Check the destination before asking the owner to start an on-air visit."""
    with closing(_open(path, True)) as db, db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        check(tables <= {'request_v1'}, 'Select a dedicated client diagnostic history')
        db.execute('''CREATE TABLE IF NOT EXISTS request_v1(
            origin TEXT, plan TEXT, started INTEGER, session TEXT, client TEXT,
            evidence TEXT UNIQUE, summary TEXT, checksum TEXT,
            PRIMARY KEY(origin, plan, started, session))''')
        check([row[1] for row in db.execute("PRAGMA table_info(request_v1)")] ==
              'origin plan started session client evidence summary checksum'.split(), 'Unexpected history schema')
        db.execute('CREATE INDEX IF NOT EXISTS recent_v1 ON request_v1(origin,plan,client,started)')


def _identity(summary):
    # The host fixture deliberately reuses a single time and session token.
    return summary['evidence'] if summary['origin'] == 'virtual' else summary['session']


def record(path, result, client, payload_sha256, attribution='operator', deadline=None, *, durable=False):
    """A failed write can be retried by replaying the same capture, without more RF."""
    summary = summarize(result, client, payload_sha256)
    check(attribution in ('operator','prepared','virtual'), 'Invalid provenance')
    check(type(durable) is bool and (not durable or attribution == 'prepared'), 'Invalid visit mode')
    if deadline is not None:
        check(attribution == 'prepared' and result['received'] and not summary['terminal_requested']
              and type(deadline) is int and result['start'] < deadline <= result['start'] + (14400 if durable else 1800),
              'Invalid visit horizon')
    summary.update(attribution=attribution, listen_until_estimate=deadline)
    key = (summary['origin'], summary['plan_sha256'], summary['started'], _identity(summary))
    data = (*key, client, summary['evidence'], canonical(summary), digest(summary))
    initialize(path)
    with closing(_open(path, True)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        existing = db.execute('''SELECT * FROM request_v1 WHERE
            (origin,plan,started,session)=(?,?,?,?) OR evidence=?''', (*key, summary['evidence'])).fetchall()
        if existing:
            check(existing == [data], 'Conflicting evidence or client assignment')
            return False
        db.execute('INSERT INTO request_v1 VALUES (?,?,?,?,?,?,?,?)', data)
    return True


def history(path, binding, client, origin='bench', limit=20, now=None):
    """Read-only, newest first. Keep virtual and measured results separate."""
    check(type(limit) is int and 1 <= limit <= 100 and origin in ('bench','virtual'), 'Invalid scope')
    now = int(time.time()) if now is None else now
    scope = digest(binding)
    rows = []
    with closing(_open(path, False)) as db:
        for row in db.execute('''SELECT * FROM request_v1 WHERE origin=? AND plan=? AND client=?
                                  ORDER BY started DESC, rowid DESC LIMIT ?''',
                              (origin, scope, label(client), limit)):
            data = json.loads(row[6])
            check(row[7] == digest(data) and data['schema'] == 1 and
                  row[:6] == (data['origin'], data['plan_sha256'], data['started'], _identity(data),
                              data['client'], data['evidence']),
                  'Damaged request summary')
            rows.append(data)
    keys = ('requested','reports','incomplete','confirmed','covered','outside',
            'uplinks','uplinks_planned','receipts','receipts_planned','tower_logged')
    totals = {key:sum(row[key] for row in rows) for key in keys}
    for kind in ('timing', 'carrier', 'errors'):
        totals[kind] = dict(sum((Counter(r[kind]) for r in rows), Counter()))
    deadline = rows[0]['listen_until_estimate'] if rows else None
    return dict(schema=1, client=client, origin=origin, binding=binding, requests=len(rows),
                horizon='unknown' if deadline is None else ('elapsed' if now >= deadline else 'estimated'),
                totals=totals, recent=rows)
