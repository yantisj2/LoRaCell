# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Fast regression tests for the compiled municipal replay."""
from collections import Counter
import tempfile
import unittest
from unittest.mock import patch

import loracell_firmware_replay as replay
from loracell_neighbor import COPY, packet_types


class FirmwareReplayTests(unittest.TestCase):
    def test_missing_or_mistimed_outer_turn(self):
        w = replay.windows
        with patch.object(w, 'END', w.START + 2 * w.B):
            times = [w.START + j * 5 * w.S for j in range(4)]
            turns = {(i, up): times[:] for i in range(8, 24) for up in (True, False)}
            self.assertEqual(replay.audit_turns(turns), 128)
            turns[23, False][-1] += 1
            with self.assertRaises(AssertionError):
                replay.audit_turns(turns)
            turns[23, False].pop()
            with self.assertRaises(AssertionError):
                replay.audit_turns(turns)
            del turns[23, False]
            with self.assertRaises(AssertionError):
                replay.audit_turns(turns)

    def test_native_pack_and_idle_retry(self):
        w = replay.windows
        with tempfile.TemporaryDirectory() as folder:
            lib = replay.board.library(replay.board.build(folder))
            link = replay.Link(lib, lambda body: body == 'alarm')
            c = Counter()
            with (packet_types(), replay.driver.policy('idle'),
                  patch.object(w, 'pack', replay.r2.Link.next_packet)):
                link.put((0, w.t.tr.GROUP, 30*w.S, (1,), 'group'), c)
                link.put((0, COPY, 30*w.S, (1,), 'alarm'), c)
                packet = link.next_packet(0, 0, c)
                self.assertEqual([item[-1] for item in packet.items], ['alarm', 'group'])
                self.assertEqual(packet.size, 24 + 80 + 48)
                self.assertEqual(link.pool.used, 0)
                self.assertIsNone(link.next_packet(5*w.S, 5*w.S-1, c))
                self.assertIs(link.next_packet(5*w.S, 5*w.S, c), packet)
                self.assertEqual(c['fresh_frames'], 1)
