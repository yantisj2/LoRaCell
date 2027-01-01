# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Render handset comparisons offline, with the same denominator in every layout."""
import csv
import io
import re

PROTOCOLS = {"meshcore": "MeshCore US", "meshtastic": "Meshtastic MediumFast"}
LAYOUTS = {"0": "Original", "2": "2 radios", "3": "3 radios", "4": "4 radios"}
LOADS = ("normal", "surge", "packed", "event")
SEEDS = {"61305", "61319", "61330", "61342"}


def matched(assets):
    runs = {}
    for file in ("compat-before.csv", "compat-handsets.csv"):
        for r in csv.DictReader(io.StringIO(assets[file].decode())):
            if r["sites"] != "4":
                continue
            key = r["protocol"], r["load"], r["boards"]
            sample = runs.setdefault(key, {})
            if r["seed"] in sample or r["hours"] != "2" or (r["boards"] == "0") != ("before" in file):
                raise ValueError(f"Invalid handset run in {file} for {key}")
            sample[r["seed"]] = r

    totals = {}
    for protocol in PROTOCOLS:
        for load in LOADS:
            original = runs[protocol, load, "0"]
            for layout in LAYOUTS:
                key = protocol, load, layout
                sample = runs[key]
                if set(sample) != SEEDS:
                    raise ValueError(f"Missing handset trial for {key}")
                for seed, row in sample.items():
                    if any(row[col] != original[seed][col]
                           for col in ("trace", "remote", "local", "listeners", "legacy_n")):
                        raise ValueError(f"Unmatched handset traffic for {key} seed {seed}")
                    if not 0 <= int(row["proof10"]) <= int(row["proof"]) <= int(row["delivered"]) <= int(row["remote"]):
                        raise ValueError(f"Inconsistent receipt counters for {key} seed {seed}")
                totals[key] = {field: sum(int(row[field]) for row in sample.values())
                               for field in ("remote", "delivered", "proof10", "proof")}
    return totals


def summary(data):
    lines = ['<table aria-label="Cross-site receipts within 60 seconds">',
             '<thead><tr><th>Protocol</th><th>Original</th><th>2 radios/site</th></tr></thead><tbody>']
    for protocol, name in PROTOCOLS.items():
        lines.append(f'<tr><th scope="row">{name}</th>')
        for layout in ("0", "2"):
            r = data[protocol, "packed", layout]
            if r["remote"] != 18589:
                raise ValueError("Review the homepage handset denominator")
            lines.append(f'<td>{r["proof"] / r["remote"]:.2%}</td>')
        lines.append('</tr>')
    lines.append('</tbody></table>')
    return lines


def tables(data):
    for protocol, name in PROTOCOLS.items():
        for load in LOADS:
            offered = data[protocol, load, "0"]["remote"]
            rate = f"{offered / (2 * len(SEEDS)):,.0f}"
            yield f'<div data-protocol="{protocol}" data-load="{load}" data-rate="{rate}">'
            yield f'<table><caption>{name} · {rate} DMs/h · {offered:,} planned</caption>'
            yield ('<thead><tr><th scope="col">Per site</th><th scope="col">Delivered<br>≤60 s</th>'
                   '<th scope="col">Receipt<br>≤10 s</th><th scope="col">Receipt<br>≤60 s</th></tr></thead><tbody>')
            for layout, label in LAYOUTS.items():
                r = data[protocol, load, layout]
                yield f'<tr><th scope="row">{label}</th>'
                for field in ("delivered", "proof10", "proof"):
                    share = r[field] / offered
                    yield (f'<td><strong>{share:.2%}</strong><span>{r[field]:,}</span>'
                           f'<i aria-hidden="true" style="width:{share:.2%}"></i></td>')
                yield '</tr>'
            yield '</tbody></table></div>'


def render(html, stem, data):
    if stem not in ("index", "compare"):
        return html
    name, lines = ("handset comparison", summary(data)) if stem == "index" else ("tower results", tables(data))
    start, end = f"<!-- Generated {name} -->", f"<!-- End {name} -->"
    if html.count(start) != 1 or html.count(end) != 1:
        raise ValueError(f"Missing {name} block")
    rows = "\n          ".join([start, *lines, end])
    return re.sub(start + ".*?" + end, rows, html, flags=re.S)
