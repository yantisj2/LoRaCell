# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Host API for one mixed queue. Supply already authorized and classified work."""
import ctypes as ct

import loracell_r2 as r2


LOCAL, REGIONAL, GATEWAY, OUTSIDE, PROTECTED = range(5)
COPY = 4


class Queue:
    """The caller owns authorization, duplicate checks, custody and the clock.

    Supply the regional library from loracell_pools.board.library(build_path).
    Times are absolute microseconds. A turn is a new parcel, not a receipt.
    """

    def __init__(self, lib):
        self.lib = lib
        self.pool = r2.Queue()
        self._phase = r2.U8()
        self.batch = r2.Batch()
        self.lib.lc_qos_put.argtypes = [ct.POINTER(r2.Queue), ct.POINTER(r2.Record), r2.U32]
        self.lib.lc_qos_put.restype = ct.c_int
        self.lib.lc_qos_pack.argtypes = [ct.POINTER(r2.Queue), r2.U64, r2.U64, ct.c_int,
                                         r2.U32, ct.POINTER(r2.U8), ct.POINTER(r2.Batch)]
        self.lib.lc_qos_pack.restype = ct.c_int
        self.lib.lc_init(self.pool)

    @property
    def phase(self):
        return self._phase.value

    def put(self, token, service, ready, expires, kind=0):
        """Return False on refusal. No eviction, blocking or implicit retry."""
        if not (0 <= token < 2**32 and 0 <= service <= PROTECTED and
                0 <= ready < expires < 2**64 and 0 <= kind <= COPY):
            return False
        item = r2.Record(ready=ready, expires=expires, token=token, kind=kind)
        return self.lib.lc_qos_put(self.pool, item, service) >= 0

    def pack(self, now, cutoff, blocked=False, limit=216):
        """Return selected and expired tokens, including expiries on blocked turns."""
        if not (0 <= cutoff <= now < 2**64 and 48 <= limit <= 216):
            raise ValueError('Invalid queue clock or parcel limit')
        b = self.batch
        if not self.lib.lc_qos_pack(self.pool, now, cutoff, blocked, limit, self._phase, b):
            raise ValueError('Invalid queue phase or parcel limit')
        records = self.pool.records
        return ([records[i].token for i in b.taken[:b.n]],
                [records[i].token for i in b.expired[:b.discarded]])
