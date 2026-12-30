#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Generated data CC BY 4.0.
"""Observe six-post exchanges in frozen QK Cell v1 without changing traffic."""
from collections import Counter, defaultdict
from unittest.mock import patch

from qk_cell_load import START, END, b, sb
from qk_simplify import GrantAudit, conv

SEEDS = (1710, 1711, 83171, 83172, 1953, 2492, 3781, 9440)


def observe(seed):
    sim = conv.scenario('dense', 'double', seed, simulation=GrantAudit)
    # demand() creates each exchange consecutively, then renumbers by time.
    # Preserve construction order without adding IDs or consuming random draws.
    posts = []
    original = b.Post

    def record(*args, **kwargs):
        p = original(*args, **kwargs)
        posts.append(p)
        return p

    with patch.object(b, 'Post', record):
        sim.select('resident', 'packed', 6)
    sim.run().summary()
    assert len(posts) % 6 == 0
    assert set(posts) == {p for p in sim.posts if p.topic in sb.PRIVATE}

    def first(p):
        return sim.done.get(p.serial, p.expires)

    def recipient(p):
        return next(iter(p.targets.values()))[0]

    def role(u):
        return sim.cells[sim.home[u]]['role']

    results = defaultdict(Counter)
    recipients = defaultdict(Counter)
    for p in posts:
        if START <= p.born < END:
            u = recipient(p)
            recipients[u].update(offers=1, late=first(p)-p.born > 60*b.SECOND,
                                 lost=first(p) >= p.expires)
    for u, counts in recipients.items():
        c = results[role(u)]
        c.update(counts)
        c.update(users=1, any_lost=counts['lost'] > 0,
                 none_in_minute=counts['late'] == counts['offers'],
                 none_at_expiry=counts['lost'] == counts['offers'])
    totals = sum(results.values(), Counter())
    reference = sum((Counter(r['counts']) for r in sim.result().values()), Counter())
    assert totals['offers'] == reference['offers']
    assert totals['offers'] - totals['late'] == reference['by60']
    assert totals['offers'] - totals['lost'] == reference['delivered']
    results['all recipients'] = totals

    for offset in range(0, len(posts), 6):
        group = posts[offset:offset+6]
        if not all(START <= p.born < END for p in group):
            continue
        pairs = list(zip(group, group[1:]))
        assert all(p.born < q.born and recipient(p) == q.sender and
                   p.sender == recipient(q) for p, q in pairs)
        path = '-'.join(sorted({role(group[0].sender), role(group[1].sender)}))
        key = group[0].topic + ' ' + path
        c = results[key]
        c.update(exchanges=1,
                 first60=first(group[0])-group[0].born <= 60*b.SECOND,
                 all60=all(first(p)-p.born <= 60*b.SECOND for p in group),
                 all_expiry=all(first(p) < p.expires for p in group),
                 before_next=all(first(p) <= q.born for p, q in pairs),
                 on_time_posts=sum(first(p)-p.born <= 60*b.SECOND for p in group))
    for topic in sb.PRIVATE:
        results[topic] = sum((v for k, v in results.items()
                              if k.startswith(topic+' ')), Counter())
    results['all exchanges'] = results['local'] + results['routed']
    return results


if __name__ == '__main__':
    totals = defaultdict(Counter)
    for seed in SEEDS:
        result = observe(seed)
        row = result['all exchanges']
        print(seed, 'all60', row['all60'], '/', row['exchanges'], flush=True)
        for key, row in result.items():
            totals[key].update(row)
    for key in sorted(totals):
        print(key, dict(totals[key]))
