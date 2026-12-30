# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline fixed-layout QK policy. No scheduler, packet I/O or credentials."""

# Management full, management compact, data full, data compact.
REPRESENTATIVES = (0,9,6,1)
WIDTH = {'SR':7,'MR':6,'LR':5}


def shape_index(beat):
    """Geometry only. Always select the current grant and hop separately."""
    return 2*int(beat%9!=0)+int(beat%6!=0)


def selector_bytes(role,count,packed):
    width = WIDTH[role] if packed else 8
    return (count*width+7)//8


def pack_ids(role,ids):
    """One little-endian bit stream. The signed bitmap and counts give its length."""
    width = WIDTH[role]
    value = 0
    for i,seat in enumerate(ids):
        if not 0<=seat<1<<width:
            raise ValueError('seat out of range')
        value |= seat<<(i*width)
    return value.to_bytes(selector_bytes(role,len(ids),True),'little')


def unpack_ids(role,data,count):
    width = WIDTH[role]
    if count<0 or len(data)!=selector_bytes(role,count,True):
        raise ValueError('wrong selector length')
    value = int.from_bytes(data,'little')
    if value>>(count*width):
        raise ValueError('nonzero selector padding')
    return [(value>>(i*width))&((1<<width)-1) for i in range(count)]


def grant_size(role,history,winners,packed=False):
    """Byte budget with open-slot identities first. History is oldest first."""
    # Include one possible shared fallback. Exclusive assignments use just bits.
    limit,base,per_beat,max_open = {
        'SR':(152,103,12,19),'MR':(111,99,3,3),'LR':(111,99,3,2)
    }[role]
    if (not 0<=winners<=max_open or len(history)!=4 or
            any(not 0<=n<=per_beat for n in history)):
        raise ValueError('invalid grant demand')
    count = winners+sum(history)
    size = base+selector_bytes(role,count,packed)
    kept = 4
    for n in history:
        if size<=limit:
            break
        count -= n
        size = base+selector_bytes(role,count,packed)
        kept -= 1
    assert kept>=2 and size<=limit
    return size,kept


def repeat_delay(topic,sr,copies,cold,marginal,leased):
    """Blind repeats beyond the standard two group transmissions.

    Positive delays count from this beat. Zero means next eligible slot after
    the current packet ends. None returns to ordinary gap recovery.
    """
    if topic not in ('local','routed'):
        return 12 if topic=='regional' and not sr and copies==2 else None
    if cold:
        return {1:3,2:6}.get(copies)
    if copies==1 and sr and leased:
        return 0
    return {1:1,2:12}.get(copies) if marginal else None


def remember(history,peer,received,tick,limit,window=18):
    """A fixed number of peer records per client, ordered by last use.

    Expiry influences listening only. Never substitute this cache for a
    replay window, deduplication ledger or receipt record.
    """
    dropped = False
    if peer not in history and len(history)==limit:
        oldest = next(iter(history))
        dropped = max(history.pop(oldest))>=tick-window
    times = history.pop(peer,[-window-1,-window-1])
    reverse = times[not received]>=tick-window
    times[received] = tick
    history[peer] = times
    return reverse,dropped
