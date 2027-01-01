# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Exercise the compiled T096 reset vector. Optional dependency unicorn==2.1.4.

Registers are memory-backed. The CPU executes real Thumb code, but the reset
cause, RAM retention and watchdog expiry are inputs, not hardware evidence.
"""
import argparse
from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_MSP, UC_ARM_REG_PC

FLASH = 0x26000
RAM = 0x20020000
SIZE = 0x20000
WDT = 0x40010000
REASON = 0x40000400
REQUEST = 0x4000051C
AIRCR = 0xE000ED0C
DEVICE = 0x10000060


def word(n):
    return struct.pack('<I', n)


def execute(image, retained=None, reason=0, board=1, reserved=0, running=False):
    sp, reset = struct.unpack_from('<II', image)
    assert RAM < sp <= RAM + SIZE and sp % 8 == 0
    assert reset & 1 and FLASH < reset < FLASH + len(image)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((FLASH, 0xaf000), (RAM, SIZE), (0x10000000, 4096),
                       (0x40000000, 4096), (WDT, 4096), (0xe000e000, 4096)):
        cpu.mem_map(base, size)
    cpu.mem_write(FLASH, image)
    if retained is not None:
        cpu.mem_write(RAM, retained)
    cpu.mem_write(DEVICE, word(board) + word(42))
    cpu.mem_write(REASON, word(reason))
    cpu.mem_write(REQUEST, word(reserved))
    cpu.mem_write(WDT + 0x400, word(running))
    cpu.reg_write(UC_ARM_REG_MSP, sp)
    writes = []

    def observe(cpu, access, addr, size, value, context):
        if RAM <= addr < RAM + SIZE:
            return
        writes.append((addr, value))
        if addr == AIRCR:
            cpu.emu_stop()

    cpu.hook_add(UC_HOOK_MEM_WRITE, observe)
    # The first call in the pinned Zephyr Cortex-M4 reset vector is the hook.
    after = (reset & ~1) + 14
    cpu.emu_start(reset, after, count=3000)
    if not writes or writes[-1][0] != AIRCR:
        assert cpu.reg_read(UC_ARM_REG_PC) == after
        assert cpu.reg_read(UC_ARM_REG_MSP) == sp
    return bytes(cpu.mem_read(RAM, SIZE)), writes


def verify(image):
    arm = [(WDT + 0x50c, 1), (WDT + 0x504, 30 * 32768 - 1),
           (WDT + 0x508, 1), (WDT, 1)]
    dfu = [(REASON, 2), (REQUEST, 0x57), (AIRCR, 0x05fa0004)]
    ram, writes = execute(image)
    assert writes == arm
    consumed, writes = execute(image, ram, reason=2)
    assert writes == dfu
    assert execute(image, consumed, reason=2)[1] == arm
    assert execute(image, ram, reason=1)[1] == arm
    assert execute(image, ram, reason=2, board=2)[1] == arm
    assert execute(image, ram, reason=2, reserved=0x22)[1] == []
    assert execute(image, ram, reason=2, running=True)[1] == []
    assert execute(image, reason=2)[1] == arm
    marker = ram.index(word(0x4c435535))
    restart = bytearray(ram)
    restart[marker:marker+4] = word(0)
    fresh, writes = execute(image, bytes(restart), reason=2)
    assert writes == arm and execute(image, fresh, reason=2)[1] == dfu
    assert execute(image, ram, reason=4, running=True)[1] == []
    for offset in range(80):
        stale = bytearray(ram)
        stale[marker + offset] ^= 1
        assert execute(image, bytes(stale), reason=2)[1] == arm
    print('Reset vector passed. Checked watchdog, DFU, replay, reset cause, '
          'board, retained register, busy watchdog, lost RAM and 80 corruptions.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    verify(parser.parse_args().app.read_bytes())
