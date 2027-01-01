# Copyright (c) 2026 Jonathan Yantis. MIT.
from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import loracell_field_setup as setup
import loracell_pilot as pilot
import simulate


class Pilot(unittest.TestCase):
    def test_dispatch_and_profile(self):
        with patch.object(pilot, 'main', return_value=0) as run:
            self.assertEqual(simulate.dispatch([]), 0)
            run.assert_called_once_with(['run'])
        with patch.object(simulate, 'main') as original:
            simulate.dispatch(['--saved'])
            original.assert_called_once_with(['--saved'])
        self.assertEqual(pilot.profile(pilot.DEFAULT)['atak'], 'off')
        self.assertEqual(pilot.profile(pilot.DEFAULT)['window_seconds'], 5)
        self.assertEqual(pilot.FIXED_POLICY, 'idle')
        self.assertEqual(pilot.profile(pilot.DEFAULT.with_name('shared.json'))['atak'], 'shared')
        doc = pilot.profile(pilot.DEFAULT.with_name('mobile.json'))
        self.assertEqual((doc['dispatch'], doc['radios_per_tower']), ('direct', 2))

    def test_shared_success_does_not_hide_ordinary_failure(self):
        score = dict(dm99_runs=0, address_runs=1, tracking_runs=1, points_runs=1,
                     coexist_runs=1, all_runs=1, joint_runs=0)
        self.assertEqual(pilot.fixed_checks(score, False), {'ordinary_99_pass': False})
        checks = pilot.fixed_checks(score, True)
        self.assertTrue(checks['measured_tests_pass'])
        self.assertFalse(checks['ordinary_99_pass'])
        self.assertFalse(checks['joint_pass'])
        score.update(dm99_runs=1, points_runs=0, all_runs=0)
        checks = pilot.fixed_checks(score, True)
        self.assertTrue(checks['ordinary_99_pass'])
        self.assertFalse(checks['points_pass'])
        self.assertFalse(checks['measured_tests_pass'])
        self.assertFalse(checks['joint_pass'])

    def test_archive_requires_fixed_run(self):
        for argv in (['check'], ['run','--config',str(pilot.DEFAULT.with_name('mobile.json'))]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                pilot.main(argv+['--archive-control'])

    def test_malformed_configs(self):
        source = pilot.profile(pilot.DEFAULT.with_name('mobile.json'))
        with TemporaryDirectory() as root:
            path = Path(root) / 'profile.json'
            for change in (dict(schema=True), dict(window_seconds=10), dict(window_seconds=5.0),
                           dict(unknown=False), dict(atak='off'), dict(dispatch='auto'),
                           dict(radios_per_tower=2.0), dict(radios_per_tower=1), dict(atak='automatic')):
                with self.subTest(change=change):
                    path.write_text(json.dumps(dict(source, **change)))
                    with self.assertRaises(ValueError):
                        pilot.profile(path)
            for invalid in ('{}', '[]', '{"schema":1,"schema":1,"window_seconds":5,"atak":"off"}'):
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    pilot.profile(path)

    def test_invalid_cli_does_not_start_a_simulation(self):
        with patch.object(pilot, 'service') as service, redirect_stderr(StringIO()):
            for args in (['run','--scene','stress'], ['run','--seed','-1'],
                         ['commission','--config',str(pilot.DEFAULT)]):
                with self.assertRaises(SystemExit):
                    pilot.main(args)
            service.assert_not_called()

    def test_field(self):
        with TemporaryDirectory() as root:
            lib = setup.host(root)
            for radios in (2, 3):
                self.assertGreater(setup.calendar(radios).slack, 0)
                good = setup.campaign(lib, radios, 61305, sign=True)
                self.assertEqual(good['review_radios'], 3*radios)
                self.assertTrue(good['ready_for_simulation'])
                for case, reason in [('no-report','reconcile'), ('one-way','timeout')]:
                    failed = setup.campaign(lib, radios, 61305, case)
                    self.assertEqual(failed['reason'], reason)
                    self.assertEqual(failed['review_radios'], 0)
                    self.assertFalse(failed['ready_for_simulation'])

    def test_hold_blocks_mobile_service(self):
        settings = pilot.profile(pilot.DEFAULT.with_name('mobile.json'))
        with patch.object(pilot, 'commission', return_value={'ready_for_simulation': False}), \
                patch.object(pilot, 'build') as build, self.assertRaises(ValueError):
            pilot.mobile(None, settings, 61305, 'route')
        build.assert_not_called()
