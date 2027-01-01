# MIT. Copyright (c) 2026 Jonathan Yantis. Offline C overlap study.
"""Bounded handover and point repeats in assigned slots only."""

from loracell_atak_overlap import Measured, m, w, S, STEP
from loracell_atak_burst import BURST, H, EdgePipe


class CrossingPipe(EdgePipe):
    """Permit one more idle-slot repeat for newly crossed leaders while awaiting custody."""
    def __init__(self,c):
        super().__init__(c)
        self.second = set()

    def pack(self,now,p):
        parcel,retry = super().pack(now,p)
        if parcel or not 0<=now-self.crossed<15*S:
            return parcel,retry
        self.second.intersection_update(self.link.pending)
        for seq,item in self.link.pending.items():
            if seq not in self.repeated or seq in self.second or now-item.sent<1000000:
                continue
            if any(f.kind==w.FIX and m.leader(f.src) and f.born>=self.crossed for f in item.items):
                self.second.add(seq)
                self.stats['cross_copy'] += 1
                return item,True
        return None,False


class Improved(Measured):
    def setup(self):
        super().setup()
        self.handover = self.cal.policy in ('both','handover')
        self.points_enabled = self.cal.policy in ('both','points')
        self.repairs = {}
        self.early = {}
        self.cross = {}
        if self.handover:
            for t in range(3):
                self.trunks[2*t,True] = self.trunks[2*t+1,True] = CrossingPipe(self.c)

    def fanout(self,t,f,at):
        super().fanout(t,f,at)
        if self.points_enabled and f.kind==w.POINT:
            # Schedule at this receiving board only. No listener reports assumed.
            key = (t,f.src,f.seq)
            if key not in self.repairs and len(self.repairs)<64:
                self.repairs[key] = (f,at+5*S,at+20*S)

    def prepare(self,base):
        super().prepare(base)
        if self.points_enabled:
            for key,(f,first,second) in list(self.repairs.items()):
                if base>=f.expiry:
                    del self.repairs[key]
                elif base>=first:
                    t = key[0]
                    # Only normal echo room, after fresh parcels and before expiry.
                    if self.board(f.src)==t:
                        w.Inbox.add(self.echo[t],f,base)
                        self.c['point_reoffer'] += 1
                    self.repairs[key] = (f,second,f.expiry)
        if self.handover and base in self.mob.crossings:
            t = self.mob.crossings[base]
            self.cross[t] = base
            for sec in (2*t,2*t+1):
                u = self.sections[sec][0]
                if m.field.assignment(sec,base//STEP,3,True)==0:
                    # Release the same scheduled fix in an idle earlier message
                    # slot if possible. Keep its normal protected turn as well.
                    f = self.nodes[u].submit(w.FIX,m.ALL,base//S,base)
                    self.c['offers_fix'] += m.START<=base<m.END
                    self.early[u] = f
                    self.held_fix[u] = f

    def uplink(self,sec,j,at,base):
        u = self.sections[sec][0]
        if not self.handover or not 0<=base-self.cross.get(sec//2,-100*S)<15*S:
            return super().uplink(sec,j,at,base)
        if j==3 and u in self.early and self.early[u].born==base:
            f = self.early.pop(u)
            if self.granted[u]:
                self.transmit(m.pack(u),u,f,at,j)
            return
        old = self.held_fix.get(u)
        super().uplink(sec,j,at,base)
        # A just-crossed leader can spend up to two otherwise idle message
        # turns on the same fix, using distinct access slots. Fresh data wins.
        if old and u not in self.held_fix and old.born>=self.cross[sec//2]:
            if at-old.born<2*S:
                self.held_fix[u] = old

    def down(self,b,j,at,base):
        if (self.handover and self.cross.get(b)==base and base%H>=BURST and j in (0,1)):
            # Replace two 108-byte slots by a single redundant grant before the
            # second priority pass. No new slots and no channel assumptions.
            if j==0:
                tx = w.rf(9,160)
                assert tx+m.links.GUARD<=2*self.cal.dl
                self.c['grant_tx'] += tx
                self.c['cross_grant'] += 1
                self.tower_tx[2*b] += tx
                for u in self.members[b]:
                    if self.disabled[m.pack(u)]<=base and self.mob.access(u,at,9,2,1):
                        self.granted[u] = True
            return
        return super().down(b,j,at,base)


class PriorityPipe(CrossingPipe):
    """Use the second upstream slot per pass for fresh leaders or their repair."""
    priority = False

    def pack(self,now,p):
        if not self.priority or not 0<=now-self.crossed<45*S:
            return super().pack(now,p)
        link = self.link
        def fresh(f):
            return f.kind==w.FIX and m.leader(f.src) and self.crossed<=f.born and now<f.expiry
        # Alternate slots always retain ordinary service, including window repair.
        if not link.pending or link.seq-min(link.pending)<8:
            ready = [(w.order(f),key) for key,(f,at) in self.items.items() if at<=now and fresh(f)]
            if ready:
                batch = [self.items.pop(k)[0] for _,k in sorted(ready)[:4]]
                batch += self.take(now,4-len(batch))
                self.stats['leader_first'] += 1
                return link.insert(batch,24+48*len(batch),now),False
        due = [item for item in link.pending.values() if now-item.sent>=S//2 and any(map(fresh,item.items))]
        if due:
            item = min(due,key=lambda item:(item.sent,item.seq))
            item.sent = now
            self.stats['leader_retry'] += 1
            return item,True
        return super().pack(now,p)


class Priority(Improved):
    def setup(self):
        super().setup()
        self.handover = self.points_enabled = True
        self.source_copies = {}
        for t in range(3):
            self.trunks[2*t,True] = self.trunks[2*t+1,True] = PriorityPipe(self.c)

    def hop(self,i,j,up,base):
        if up:
            self.trunks[i,up].priority = j%2==1
        return super().hop(i,j,up,base)

    def transmit(self,i,u,f,at,j):
        if f.kind==w.POINT and not self.sent[f.seq] and len(self.source_copies)<64:
            self.source_copies[f.seq] = (f,at+35*S)
        return super().transmit(i,u,f,at,j)

    def uplink(self,sec,j,at,base):
        u = self.sections[sec][0]
        before = self.node_tx[u]
        super().uplink(sec,j,at,base)
        if j!=1 or base%H<180*S or before!=self.node_tx[u] or not self.granted[u]:
            return
        for key,(f,ready) in list(self.source_copies.items()):
            if at>=f.expiry:
                del self.source_copies[key]
            elif u==f.src and at>=ready:
                del self.source_copies[key]
                self.c['source_repeat'] += 1
                self.transmit(m.pack(u),u,f,at,j)
                break
