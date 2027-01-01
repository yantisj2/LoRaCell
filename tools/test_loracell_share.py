# Copyright (c) 2027 Jonathan Yantis. MIT.
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import loracell_config as config
import loracell_share as share
import loracell_twin as twin


class Sharing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.plans = config.book()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.kit = self.root / 'issue.json'
        self.path = self.root / 'original.json'
        self.doc = twin.desired('private-plan', self.raw, self.plans['solo'])
        self.doc['nodes']['private-name'] = self.doc['nodes'].pop('solo')
        self.doc['nodes']['private-name'].update(site=98, node=54321, home='3/112')
        share.write(self.path, self.doc)

    def cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, '-B', share.__file__, *args],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0 if ok else 2, result.stderr)
        self.assertNotIn('private', result.stderr)
        return result.stdout

    def test_examples(self):
        for label, nodes in self.plans.items():
            with self.subTest(label=label):
                source = twin.desired(label, self.raw, nodes)
                if label in ('gateways', 'peered'):
                    self.assertRaises(ValueError, share.sanitize, source)
                    continue
                plan, _ = share.sanitize(source)
                self.assertEqual(share.sanitize(plan)[0], plan)
                if label == 'fast':
                    _, rebuilt = twin.compile_plan(plan)
                    self.assertEqual(config.setup(nodes), config.setup(rebuilt['shared']))
        for preset in config.PRESETS:
            raw = dict(config.preset_files(preset))
            plan = twin.desired('private', raw, config.preset_nodes(preset))
            shared, _ = share.sanitize(plan)
            self.assertEqual(set(shared['nodes']), set(raw))
            self.assertEqual(share.sanitize(shared)[0], shared)

    def test_round_trip(self):
        report = self.cli('create', self.kit, '--twin', self.path)
        self.assertEqual(report, self.cli('verify', self.kit))
        output = self.cli('inspect', self.kit)
        self.assertEqual(output, self.kit.read_text())
        for name in ('private', '54321', '3/112', '"site": 98'):
            self.assertNotIn(name, output)
        target = self.root / 'new'
        self.cli('import', self.kit, target)
        self.assertEqual(list(target.iterdir()), [target / 'twin.json'])
        self.cli('import', self.kit, target, ok=False)
        self.cli('create', self.kit, '--twin', self.path, ok=False)
        second = self.root / 'second.json'
        self.cli('create', second, '--twin', target / 'twin.json')
        self.assertEqual(second.read_bytes(), self.kit.read_bytes())

    def test_invalid(self):
        self.doc['nodes']['private-name']['router'].append('password private-key')
        self.path.write_text(json.dumps(self.doc))
        self.cli('create', self.kit, '--twin', self.path, ok=False)
        self.assertFalse(self.kit.exists())
        for text in ('{"format":1,"format":1}', 'x' * (share.LIMIT + 1)):
            self.kit.write_text(text)
            self.assertRaises(ValueError, share.read, self.kit)
        symlink = self.root / 'link'
        symlink.symlink_to(self.path)
        self.assertRaises(ValueError, share.read, symlink)

    def test_resealed(self):
        clean, _ = share.sanitize(self.doc)
        body = dict(format=share.FORMAT, twin=clean)
        for changed in (dict(body, format='loracell.share/2'), dict(body, **{'../usb': 1}),
                        dict(body, twin=self.doc)):
            self.assertRaises(ValueError, share.verify, share.seal(changed))
        corrupt = share.seal(body)
        corrupt['sha256'] = '0' * 64
        share.write(self.kit, corrupt)
        self.cli('import', self.kit, self.root / 'new', ok=False)
        self.assertFalse((self.root / 'new').exists())

    @unittest.skipUnless(shutil.which('cc'), 'C11 compiler required for virtual field scheduler')
    def test_full_watch(self):
        with patch.object(sys, 'path', [str(Path(share.__file__).resolve().parents[1] / 'firmware/pair'),
                                        *sys.path]):
            import diagnostics as diag
            import carrier
            import field
        path = self.root / 'virtual'
        field.virtual(path, 60, 50, pattern='five3')
        previous = diag.capture(path, diag.binding(self.path, 'private-name', 1), 'virtual')
        tower = self.root / 'tower.json'
        diag.write(tower, previous)
        self.assertLess(tower.stat().st_size, share.LIMIT)
        # Model the next activation with a synthetic closing record, as in test_field.py.
        later = deepcopy(previous)
        plan = later['events'][0][1]
        plan['start'] += 660
        old = plan['id']
        plan['id'] = 'abc0' + old[4:]
        def update(line):
            return line.replace(' ' + old + ' ', ' ' + plan['id'] + ' ')
        for event in later['events'][1:]:
            event[1] = update(event[1])
        for key in ('probes', 'radio'):
            later[key] = [update(line) for line in later[key]]
        counters = bytes(60 * carrier.uplink(j, 'five3') for j in range(30))
        later['closures'] = [f"Z {plan['id']} {old} {counters.hex()}"]
        later.pop('sha256')
        following = self.root / 'next/tower.json'
        following.parent.mkdir()
        diag.write(following, dict(later, sha256=diag.digest(later)))
        self.cli('create', self.kit, '--twin', self.path, '--tower', tower, '--following', following)
        body = share.read(self.kit)
        body.pop('sha256')
        d = body['diagnostics']
        self.assertEqual((d['confirmed'], d['outside_coverage']), (1711, 29))
        self.assertEqual(d['closed_watch'], dict(planned=1740, confirmed=1740,
                                               uplink_confirmed=900, downlink_confirmed=840))
        for name in ('sr', 'mr', 'lr'):
            share.verify(share.seal(dict(body, diagnostics=dict(d, calendar=name))))
        d['closed_watch']['confirmed'] -= 1
        self.assertRaises(ValueError, share.verify, share.seal(body))
        self.cli('create', self.root / 'bad', '--twin', self.path, '--tower', tower,
                 '--following', tower, ok=False)

    def test_missing_watch(self):
        with patch.object(sys, 'path', [str(Path(share.__file__).resolve().parents[1] / 'firmware/pair'),
                                        *sys.path]):
            import diagnostics as diag
            import carrier
        target = diag.binding(self.path, 'private-name', 5)
        plan = dict(start=100, id='cafeabcd', version=5, beats=2, watch=True, field_bytes=50,
                    client_dbm=-9, order=list(range(32)), client_mode=6,
                    timing_fixture=carrier.FIXTURE, pattern='five3')
        plan.update(carrier.audit(carrier.calendar(2, plan['order'], 'five3')))
        capture = dict(schema=diag.SCHEMA, origin='virtual', binding=target,
                       local_client=dict(label='private-label'),
                       events=[[1, plan], [2, 'ARMED'], [3, 'END cafeabcd 58 OK']])
        tower = self.root / 'tower.json'
        share.write(tower, dict(capture, sha256=diag.digest(capture)))
        args = ('--twin', self.path, '--tower', tower)
        self.cli('create', self.kit, *args)
        text = self.kit.read_text()
        for secret in ('private', 'local_client', 'cafeabcd', 'events', 'order', target['desired_sha256']):
            self.assertNotIn(secret, text)
        body = json.loads(text)
        body.pop('sha256')
        d = body['diagnostics']
        self.assertEqual((d['calendar'], d['reports_received'], d['outside_coverage']), ('five3', 0, 58))
        self.assertEqual(d['five_seconds']['echo_eligible'], 3)
        for change in (dict(confirmed=1), dict(confirmed=False), dict(events=[]), dict(origin='local')):
            self.assertRaises(ValueError, share.verify,
                              share.seal(dict(body, diagnostics=dict(d, **change))))
        bad = deepcopy(body)
        bad['diagnostics']['five_seconds']['next_window'] = 4
        self.assertRaises(ValueError, share.verify, share.seal(bad))
        self.cli('import', self.kit, self.root / 'new')
        self.assertEqual(share.read(self.root / 'new/diagnostics.json'), d)
        capture['origin'] = 'bench'
        tower.write_text(json.dumps(dict(capture, sha256='0' * 64)))
        self.cli('create', self.root / 'bad', *args, ok=False)
        target['site'] = 2
        tower.write_text(json.dumps(dict(capture, sha256=diag.digest(capture))))
        self.cli('create', self.root / 'bad', *args, ok=False)


if __name__ == '__main__':
    unittest.main()
