#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original data CC BY 4.0.
"""Capacity, flash turnover and a two-bank crash model. No credentials or real flash."""
from dataclasses import dataclass, replace
from math import ceil
from loracell_r2_report import capacity
from loracell_memory import Core, FLASH, FLASH_LIMIT, K, PSRAM, PSRAM_LIMIT

R2 = capacity(5)
PAGE = 4096
RECORD = 128
SEALED = 96
TAIL = 64*K
ENTRIES = TAIL//RECORD
SYSTEM = Core().flash()
BASE = SYSTEM['app_slots']+SYSTEM['system_config_logs']
CONFIG = 2*8*K
FENCE = 2*PAGE
ROSTER = 2*PAGE
assert PAGE % RECORD == 0 and SEALED <= RECORD


def bank(n):
    """One manifest page, then fixed row slots. All units are bytes."""
    if n < 0:
        raise ValueError("Negative capacity")
    return PAGE+ceil(n*RECORD/PAGE)*PAGE


def layout(role, clients=0, peers=0, cells=0):
    if not (0 <= clients <= 32767 and 0 <= peers <= 511+255 and 0 <= cells <= 256):
        raise ValueError("Outside design space")
    directory = 2*(bank(clients)+TAIL) if clients else 0
    policy = 2*bank(peers) if peers else 0
    roster = cells*ROSTER
    state = CONFIG+FENCE+directory+policy+roster
    # Keep the original entire 1 MiB safety allocation as unused contingency.
    charged = BASE+state+SYSTEM['journal']
    # Stress budget from the 192-slot R2 border sizing. Cores cache only
    # handles. Reuse the existing key scratch space, stream through PSRAM.
    # This comparison assumes the FULL service profile even for a cold board.
    resident_psram = (PSRAM-R2["psram_free"])+64*(clients-2048)+8*K if clients else None
    return dict(role=role,clients=clients,policies=peers,local_cells=cells,
                config_fence=CONFIG+FENCE,roster=roster,registry=directory,border=policy,
                state=state,total_charged=charged,flash_free=FLASH-charged,
                flash_pass=int(charged<=FLASH_LIMIT),core_psram_free='' if not clients else PSRAM-resident_psram,
                internal_free=R2["internal_free"]-K,core_psram_pass='' if not clients else int(resident_psram<=PSRAM_LIMIT))


def sizes():
    yield layout("board")
    yield layout("serving", cells=1)
    yield layout("border64", peers=64)
    yield layout("border511", peers=511)
    yield layout("border766", peers=766)
    for n in (352, 2048, 4096, 32767):
        yield layout("cold",n)
        yield layout("primary",n,cells=1)
        yield layout("combined",n,766,1)


def turnover():
    """Five years. Full initial bank. Count writes and erase pressure separately."""
    for n in (352,2048,4096):
        for workload, daily in (("quiet",1),("churn",24),("storm_daily",500),
                                ("rewrite_renewals",24+n/30),("persist_24_roamers",24+24*720)):
            days = 5*365
            edits = ceil(days*daily)
            swaps = (edits-1)//ENTRIES
            erase = ceil(swaps/2)
            yield dict(clients=n,scenario=workload,days=days,changes=edits,compactions=swaps,
                       max_bank_erases=erase,bytes_programmed=edits*RECORD+swaps*bank(n),
                       bank_bytes=bank(n)+TAIL,tail_rows=ENTRIES)


@dataclass(frozen=True)
class Image:
    # A sealed manifest authenticates a complete, ordered image. A single
    # uncommitted tail write is ignored. Any detected corruption requires repair.
    seq: int
    snapshot: tuple
    tail: tuple = ()
    sealed: bool = True
    intact: bool = True

    def read(self):
        if not self.sealed or not self.intact:
            raise ValueError("Untrusted bank")
        state = dict(self.snapshot)
        seq = self.seq
        for revision, user, enabled in self.tail:
            if revision != seq+1:
                raise ValueError("Gap or rollback")
            state[user] = enabled  # False is a durable tombstone.
            seq = revision
        return seq, state


def recover(images, floor):
    eligible = [image.read() for image in images if image.sealed]
    if not eligible or max(s for s,_ in eligible) < floor:
        raise ValueError("Require current replica or authorized recovery")
    seq = max(s for s,_ in eligible)
    latest = [state for s,state in eligible if s==seq]
    if any(state != latest[0] for state in latest):
        raise ValueError("Conflicting banks")
    return seq, latest[0]


def crashes():
    # Cut a compaction after each complete row. A torn final commit is
    # represented by sealed=False. Revision 512 contains a revocation.
    base = tuple((i,True) for i in range(2048))
    tail = tuple((j+1, j, j != ENTRIES-1) for j in range(ENTRIES))
    old = Image(0,base,tail)
    seq, want = old.read()
    assert seq==512 and not want[511]
    snapshot = tuple(want.items())
    new = Image(seq,snapshot)
    checks = 0
    for k in range(len(base)+1):
        writing = Image(seq,snapshot[:k],sealed=False)
        assert recover([old,writing],seq) == (seq,want)
        checks += 1
    assert recover([old,new],seq) == (seq,want)
    assert recover([new],seq) == (seq,want)
    yield dict(scenario='compaction_interrupt_or_commit',cases=checks+2,outcome='current')
    for name, images, floor in (
            ('older_backup', [old],seq+1),
            ('flip_in_sealed_image', [old,replace(new,intact=False)],seq),
            ('divergent_same_revision',[new,Image(seq,base)],seq),
            ('missing_delta',[replace(new,tail=((514,511,True),))],seq),
            ('both_lost',[],0)):
        try:
            recover(images, floor)
        except ValueError:
            yield dict(scenario=name,cases=1,outcome='halt')
        else:
            raise AssertionError(name)


@dataclass(frozen=True)
class Standby:
    """Model authority gates, not keys, consensus or physical isolation."""
    epoch: int
    applied: int
    policy: int
    complete: bool = True

    def promote(self, *, retired, authorized, epoch, floor, policy, unlocked):
        # Inputs are independently established facts. Silence is not retirement.
        return (retired and authorized and self.complete and unlocked
                and epoch > self.epoch and self.applied >= floor and self.policy == policy)


def transfer_cases():
    """One final-proof transaction. A reply is permitted only after a durable copy."""
    gate = dict(retired=True, authorized=True, epoch=4, floor=100, policy=12, unlocked=True)
    for label,applied,ack in (('before_copy',100,False),('after_write_lost_ack',101,False),
                               ('after_ack',101,True)):
        b = Standby(3,applied,12)
        assert not ack or applied == 101
        # No final grant racing a stale replica. If the reply was lost, a
        # subsequent fresh proof for the same claim can recover ownership.
        assert b.promote(**(gate | dict(floor=101 if ack else 100)))
        assert not b.promote(**(gate | dict(retired=False)))
        yield dict(scenario=label,cases=1,outcome='retained' if ack else 'reconcile_claim')
    b = Standby(3,101,12)
    for name,override in (('partition',dict(retired=False)),('unsigned',dict(authorized=False)),
                         ('stale_epoch',dict(epoch=3)),('missing_commit',dict(floor=102)),
                         ('missing_deny',dict(policy=13)),('lost_recovery_key',dict(unlocked=False))):
        assert not b.promote(**(gate | override))
        yield dict(scenario=name,cases=1,outcome='halt')
    assert not replace(b,complete=False).promote(**gate)
    yield dict(scenario='interrupted_reseed',cases=1,outcome='halt')
