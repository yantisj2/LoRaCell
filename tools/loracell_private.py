# Copyright (c) 2027 Jonathan Yantis. MIT.
"""Private network boundary policy for the current simulator.

The original interregion module is also evidence for a published paper.
Use its address format and leave its archived route selection unchanged.
"""

import loracell_interregion as managed

PRIVATE_REGION = 1


def lookup(
    site,
    destination,
    *,
    border,
    defaults,
    networks,
    regions,
    live,
    allowed,
    direct=None,
    crossed=0,
    service="dm",
    private_origin=False,
):
    """Only an authorized adjacent peer may terminate Region 1 traffic.

    The caller resolves both authenticated authorities and builds the permitted
    next hops for this service and the return path. No fallback to an aggregate.
    """
    if site == destination:
        raise ValueError("Resolve this operator's clients in its own directory")
    if private_origin and site.region != PRIVATE_REGION:
        return None
    if PRIVATE_REGION in (site.region, destination.region):
        if not border or crossed or service not in ("dm", "receipt") or not direct:
            return None
        return next((hop for hop in direct.get(destination, ()) if hop in live and hop in allowed), None)
    return managed.lookup(
        site,
        destination,
        border=border,
        defaults=defaults,
        networks=networks,
        regions=regions,
        live=live,
        allowed=allowed,
    )
