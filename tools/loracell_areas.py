#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Use the same receiver and ACK timing in the venue and mountain scenarios."""
import sys

import loracell_overlap as overlap
import loracell_pass as valley
import loracell_regional as regional
import loracell_site as venues
from loracell_receiver import Airspace

# Apply inside spawned workers, too. Normal imports keep the study defaults.
if __name__ in ('__main__','__mp_main__'):
    overlap.Overlap=regional.Overlap=venues.Overlap=Airspace

if __name__=='__main__':
    choices={'passes':valley,'regional':regional,'venues':venues}
    if len(sys.argv)<2 or sys.argv[1] not in choices:
        raise SystemExit('Specify passes, regional or venues and arguments for that simulator.')
    choices[sys.argv.pop(1)].main()
