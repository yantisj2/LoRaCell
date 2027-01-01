# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""T096 bench handshake on an already identified, exclusively held CDC port."""
import re
import time


def response(report, source_id):
    """Accept only a well-formed, healthy report from the intended input set."""
    if not re.fullmatch(r'[0-9a-f]{16}', source_id):
        raise ValueError('expected a 16-digit build identifier')
    match = re.fullmatch(rb'QK2 T USB ([0-9a-f]{16}) ([0-9a-f]{16}) 0 0 0 0', report)
    if not match or match[1] != source_id.encode() or not int(match[2], 16):
        raise ValueError('unexpected build, boot or startup check failure')
    return b'LC READY ' + match[2] + b'\n'


def admit(port, source_id):
    """Acknowledge this boot once. The caller owns device selection and DTR."""
    if not port.dtr or port.timeout is None or not 0 < port.timeout <= 1:
        raise ValueError('assert DTR and choose a bounded read timeout')
    if port.write_timeout is None or not 0 < port.write_timeout <= 1:
        raise ValueError('choose a bounded write timeout')
    port.reset_input_buffer()
    sent = False
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        line = port.readline(256).rstrip(b'\r\n')
        if line.startswith(b'QK2 T USB '):
            ack = response(line, source_id)
            if not sent:
                if port.write(ack) != len(ack):
                    raise IOError('incomplete startup reply')
                sent = ack
            elif sent != ack:
                raise RuntimeError('boot changed while waiting for acknowledgement')
        elif line == b'QK2 T BOOT' and sent:
            return
    raise TimeoutError('T096 did not accept startup reply')
