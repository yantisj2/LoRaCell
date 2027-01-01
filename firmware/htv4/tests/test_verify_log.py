# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
import unittest
from verify_log import BOOT, analyze

ACTIVE = ('LC --:--:-- gnss=WAIT GGA pps=WAIT cell=BENCH rf=rx-test nmea=0 bad=0 other=0 tag=NONE reject=NONE checksum=0 overflow=0 '
          'edges=0 ram_k=115 low_k=103 psram_k=1200 screen_err=0')
RESULT = ('LC BENCH PASS core=PASS radio=PASS rounds=64 first=131072 duplicates=438272 '
          'packed=98304 fifo_bytes=16384 irq=64 err=0000 worst_spi_us=309 last_rssi_half_dbm=-210 '
          'loaded=81 rssi_n=64 early_floor=62 late_floor=1 weak_half=-255 strong_half=-194 '
          'cycle=1 timeouts=64 packets=0 crc=0 min_wait_us=32300 max_wait_us=42200 '
          'ram_before=287000 ram_min=106000 ram_after=287000 psram_before=1800000 '
          'psram_min=960000 psram_after=1800000 stack_min=5048 elapsed_us=4988820')
END = ('LC 02:52:0{0} gnss=FIX 11 SAT pps=1 HZ cell=UNASSIGNED rf=off nmea=4{0} bad=0 other=0 tag=NONE reject=NONE checksum=0 overflow=0 '
       'edges={0} ram_k=124 low_k=103 psram_k=1757 screen_err=0')
LOG = [BOOT] + [v for k in range(1,4) for v in (ACTIVE,RESULT.replace('cycle=1',f'cycle={k}'))] + [END.format(5),END.format(7)]


class LogTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(analyze(LOG), (3,dict(ram=106000,psram=960000,stack=5048),True))

    def test_clock(self):
        for seq in (LOG[:-1], LOG[:-1]+[LOG[-2]], LOG+[LOG[-1].replace('FIX 11 SAT','STALE')]):
            self.assertFalse(analyze(seq)[2])

    def test_failures(self):
        cases = [LOG[1:],LOG[:-2],LOG+[BOOT],LOG+[ACTIVE],LOG[:3]+LOG[5:],
                 LOG[:3]+LOG[4:],LOG[:2]+LOG[3:],LOG+[RESULT],LOG+[RESULT[:-24]]]
        for old, new in (('PASS','FAIL'),('irq=64','irq=63'),('loaded=81','loaded=80'),('ram_min=106000','ram_min=280000'),('late_floor=1','late_floor=65'),('timeouts=64','timeouts=63'),
                         ('min_wait_us=32300','min_wait_us=50'),('cycle=2','cycle=1'),('wifi_init=1','wifi_init=0'),
                         ('psram_min=960000','psram_min=800000'),('err=0000','err=0010'),
                         ('screen_err=0','screen_err=1'), ('low_k=103','low_k=95'),
                         ('stack_min=5048','stack_min=980'),('fifo_bytes=16384','irq=64')):
            cases.append([s.replace(old,new) for s in LOG])
        drift = LOG.copy()
        drift[4] = LOG[4].replace('ram_after=287000','ram_after=286100')
        drift[6] = LOG[6].replace('287000','286100').replace('ram_after=286100','ram_after=285600')
        cases.append(drift)
        for seq in cases:
            with self.subTest(seq=seq), self.assertRaises(ValueError):
                analyze(seq)


if __name__ == '__main__':
    unittest.main()
