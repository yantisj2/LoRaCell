#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Size one proposed HTV4 core board. Static planning budgets, no firmware."""
import argparse
import csv
from dataclasses import asdict, dataclass
import sys

K = 1024
SRAM, PSRAM, FLASH = 512*K, 2048*K, 16*K*K
MAX_CELLS, PREFIXES, HOME_IDS = 256, 512, (1 << 15)-1
REGION_IDS = PREFIXES * HOME_IDS
# Separate reserves. PSRAM cannot repair an internal DMA allocation failure.
INTERNAL_RESERVE = 96*K
PSRAM_LIMIT = PSRAM*3//5
FLASH_LIMIT = FLASH*3//4
LINK_LIMIT = 8


@dataclass(frozen=True)
class Core:
    cells: int = 32
    clients: int = 2048
    networks: int = 64   # includes self
    links: int = 8       # direct scheduled neighbors across all radios
    ble: bool = False
    padding: int = 0     # additional bytes per stored message
    runtime_kib: int = 0 # additional internal driver / stack pressure

    def __post_init__(self):
        if not (1 <= self.cells <= MAX_CELLS and 1 <= self.clients <= HOME_IDS
                and 1 <= self.networks <= PREFIXES and 0 <= self.links <= self.cells+self.networks-2
                and min(self.padding, self.runtime_kib) >= 0):
            raise ValueError("Counts outside address space or impossible distinct next-hop count")
        if not self.links and self.cells+self.networks > 2:
            raise ValueError("Nonlocal destinations need a next hop")

    def internal(self):
        return dict(cache_system=64*K, iram=112*K, static_dram=64*K,
                    task_stacks=56*K, wifi_ip=64*K, radio_pps_dma=24*K,
                    keys_crypto=16*K, diagnostics=8*K, ble_runtime=48*K*self.ble,
                    extra_runtime=self.runtime_kib*K)

    def external(self):
        item = 80 + self.padding
        return dict(
            bulk_runtime=160*K, site_ip=32*K, multicast_sensor=32*K,
            admission=16*K, indexes_slack=32*K,
            serving=128*192, visitors=128*128,
            downlinks=2048*item, feedback=256*item,
            recovery=192*(item+16), optional=128*item, receipts=512*item,
            duplicates=4096*32 + 8192*2,
            home=self.clients*64,
            local_routes=(self.cells-1)*8, remote_routes=(self.networks-1)*16,
            cell_state=self.cells*64, peer_policy=(self.networks-1)*64,
            outgoing=self.links*256*item,
            link_windows=self.links*(2*8*256+K))

    def flash(self):
        # Prospective storage requirement only. Two complete copies, page rounded.
        bank = 128*(self.clients+self.networks+self.cells)
        return dict(app_slots=2*2560*K, system_config_logs=1024*K,
                    journal=1024*K, credentials=2*((bank+4095)//4096)*4096)

    def report(self, name):
        s, p, f = self.internal(), self.external(), self.flash()
        internal, external, storage = map(sum, (s.values(), p.values(), f.values()))
        # The optional second MCU stages frames. The primary owns every queue.
        helper_psram = p["bulk_runtime"] + p["site_ip"] + p["link_windows"]
        helper_flash = storage - f["credentials"] + 2*4096
        return dict(profile=name, **asdict(self), **s, **p, **f,
                    internal_bytes=internal, psram_bytes=external, flash_bytes=storage,
                    internal_left=SRAM-internal, psram_left=PSRAM-external,
                    flash_left=FLASH-storage,
                    memory_margin=(SRAM-internal >= INTERNAL_RESERVE
                                   and external <= PSRAM_LIMIT and storage <= FLASH_LIMIT),
                    within_link_plan=(self.links <= LINK_LIMIT),
                    helper_internal=internal, helper_psram=helper_psram, helper_flash=helper_flash,
                    license="CC BY 4.0, Jonathan Yantis")


PROFILES = {
    "ring": Core(6, 256, 4, 7),
    "direct": Core(6, 256, 4, 8),
    "planning": Core(),
    "planning_ble": Core(ble=True),
    "planning_pressure": Core(padding=16, runtime_kib=32),
    "all_prefixes": Core(32, 2048, 512),
    "expanded": Core(64, 4096, 512),
    "expanded_pressure": Core(64, 4096, 512, padding=16),
    "all_routes": Core(256, 4096, 512),
    "flat_star": Core(32, 2048, 64, 33),
    "all_home_ids": Core(256, 32767, 512),
}


def export(stream):
    rows = [model.report(name) for name, model in PROFILES.items()]
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_subparsers(dest="mode", required=True)
    mode.add_parser("csv", help="export all reference profiles in bytes")
    custom = mode.add_parser("size", help="show per-pool cost for one primary")
    for key, default in asdict(Core()).items():
        flag = "--"+key.replace("_", "-")
        if key == "ble":
            custom.add_argument(flag, action="store_true")
        else:
            custom.add_argument(flag, type=int, default=default)
    args = vars(parser.parse_args())
    if args.pop("mode") == "csv":
        export(sys.stdout)
        return
    try:
        model = Core(**args)
    except ValueError as exc:
        parser.error(str(exc))
    result = model.report("custom")
    for label, pools in (("Internal", model.internal()), ("PSRAM", model.external()),
                         ("Flash", model.flash())):
        print(f"\n{label} (KiB)")
        for key, size in pools.items():
            print(f"  {key:22s} {size/K:10.2f}")
        print(f"  {'total':22s} {sum(pools.values())/K:10.2f}")
        print(f"  {'left':22s} {result[label.lower()+'_left']/K:10.2f}")
    print("\nMeets planning reserves", result["memory_margin"])
    print("Within direct link plan", result["within_link_plan"])
    print("Separate second board (KiB)")
    for key in ("helper_internal", "helper_psram", "helper_flash"):
        print(f"  {key:22s} {result[key]/K:10.2f}")
    print("Addressable identities per region", REGION_IDS)
    print("No RF or hardware capacity implied.")


if __name__ == "__main__":
    main()
