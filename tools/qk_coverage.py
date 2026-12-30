# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Synthetic paired catchments and bidirectional, correlated link margins."""
from collections import Counter, defaultdict
import math
import random
import qk_cell as q

# Scenario radii, log-distance slopes and power offsets. No measured coverage.
RADIUS = {'SR':60., 'MR':2500., 'LR':12000.}
SLOPE = {'SR':3.,'MR':2.65,'LR':2.3}


class Coverage:
    def __init__(self,sim):
        self.sim = sim
        self.balanced = sim.a.rf=='balanced'
        self.protected = sim.a.rf in ('protected','balanced')
        self.geom = g = random.Random(sim.a.seed+700)
        self.noise = random.Random(sim.a.seed+701)
        self.fade = random.Random(sim.a.seed+702)
        n = len(sim.home)
        self.steps = None
        if getattr(sim.a,'paired_shadow',False):
            self.steps = [random.Random((sim.a.seed+702)*10000+u) for u in range(n)]
            self.decay = .65**(1/18)
            self.innovation = 4*math.sqrt(1-self.decay**2)
        self.original = sim.home.copy()
        self.tier = ['']*n
        self.power = [0.]*n
        self.estimate = [0.]*n
        self.margin = sim.a.margin_db
        self.rx = sim.a.rx_db
        self.attenuation = sim.a.storm_db
        self.shadow = [g.gauss(0,4) for _ in range(n)]
        self.last = [-1]*n
        self.no_timing = [-1]*n
        self.stats = Counter()
        self.response = Counter()
        self.lat = defaultdict(list)
        self.sensors = Counter()
        self.sites = [list(u) for u in sim.users]
        for role,sites in sim.sites.items():
            for left,right in zip(sites[::2],sites[1::2]):
                self.pair(role,left,right)
        assert all(self.tier)
        if self.balanced:
            # Rebuild all address and group maps after the simulated admission.
            # Keep offered peer IDs and subscribers fixed, even across cells.
            sim.users = self.sites
            for batch in sim.traffic.values():
                for post in batch:
                    remap = defaultdict(list)
                    for listeners in post.targets.values():
                        for u in listeners:
                            remap[sim.home[u]].append(u)
                    post.targets = dict(remap)
                    if post.topic in ('local','routed'):
                        post.topic = 'local' if sim.home[post.sender] in remap else 'routed'
        for u,dbm in enumerate(self.power):
            sf = sim.cells[sim.home[u]]['sf']
            self.stats['final_margin_below_zero'] += min(dbm-3+self.rx-q.THRESH[sf],dbm-q.THRESH[7])<0
        for area,users in enumerate(sim.users):
            assert len(users)==sim.cells[area]['seats']
            assert all(sim.home[u]==area for u in users)
        self.reserve = set()
        if self.protected:
            sim.users = self.sites
            for i,users in enumerate(sim.users):
                # At most one protected primary per site per data row. Keep
                # an even distribution of marginal terminals across rows.
                order = sorted(users,key=lambda u:self.estimate[u])
                self.sites[i] = [v for j in range(16) for v in order[j::16]]
                self.reserve.update(u for u in order[:16] if self.estimate[u]<10)

    def pair(self,role,left,right):
        sim,g = self.sim,self.geom
        sf = sim.cells[left]['sf']
        candidates = [[],[]]
        radius = RADIUS[role]
        for side,i in enumerate((left,right)):
            for idx,u in enumerate(sim.users[i]):
                r = max(.04,math.sqrt(g.random()))
                theta = 2*math.pi*g.random()
                alt = math.hypot(1.30-r*math.cos(theta),r*math.sin(theta))
                # Set the reference median to 12 dB above the profile
                # threshold at radius R before terrain and wall losses.
                def path(x):
                    shadow = g.gauss(0,4)
                    obstruction = 12 if g.random()<.20 else 0
                    return q.THRESH[sf]+12-10*SLOPE[role]*math.log10(x)+shadow-obstruction
                serving,other = path(r),path(alt)
                # Client-to-tower power is 3 dB lower. QK must reach SF7.
                def margin(dbm):
                    return min(dbm-3-q.THRESH[sf],dbm-q.THRESH[7])
                before,after = margin(serving),margin(other)
                tier = 'weak' if before<6 else 'middle' if before<14 else 'strong'
                self.tier[u] = tier
                self.stats[tier+'_users'] += 1
                self.stats[role+'_users'] += 1
                self.stats[role+'_distance_m'] += round(r*radius)
                self.stats['initial_margin_below_zero'] += before<0
                # Keep original client strata fixed when testing an improvement.
                serving += self.margin
                other += self.margin
                def adjusted(dbm):
                    return min(dbm-3+self.rx-q.THRESH[sf],dbm-q.THRESH[7])
                before,after = adjusted(serving),adjusted(other)
                a = [before+g.gauss(0,2) for _ in range(3)]
                b = [after+g.gauss(0,2) for _ in range(3)]
                self.power[u] = serving
                self.estimate[u] = sum(a)/3
                # A full neighbor can accept a client only in a reciprocal
                # capacity-safe exchange. Require sustained two-way advantage.
                if all(y>x+3 for x,y in zip(a,b)) and min(b)>=6:
                    candidates[side].append((sum(a),idx,u,other,sum(b)/3))
        for v in candidates:
            v.sort()
            self.stats['eligible'] += len(v)
        if self.balanced:
            for a,b in zip(*candidates):
                for old,new,src,dst in ((a,b,left,right),(b,a,right,left)):
                    _,idx,u,power,estimate = old
                    self.sites[dst][new[1]] = u
                    sim.home[u] = dst
                    self.power[u] = power
                    self.estimate[u] = estimate
                    self.stats['moved'] += 1
                    self.stats[self.tier[u]+'_moved'] += 1

    def can_schedule(self,u):
        t = self.sim.tick
        if self.steps is not None:
            # Advance through silent periods too. Policy can change the check
            # times but cannot change the client's underlying slow fade path.
            prev = self.last[u] if self.last[u]>=0 else self.sim.first
            level = self.shadow[u]
            draw = self.steps[u].gauss
            for _ in range(t-prev):
                level = self.decay*level+draw(0,self.innovation)
            self.shadow[u] = level
        elif self.last[u]>=0 and self.last[u]!=t:
            r = .65**((t-self.last[u])/18)
            self.shadow[u] = r*self.shadow[u]+math.sqrt(1-r*r)*self.fade.gauss(0,4)
        self.last[u] = t
        c = self.sim.cells[self.sim.home[u]]
        self.stats['control_checks'] += 1
        # Approximate three missed QK observations at the current slow
        # shadow level. This is a link gate, not clock qualification.
        for back in range(3):
            if self.pass_rf(u,8 if (t-back)%9==0 else 7,False):
                break
        else:
            self.stats['timing_unavailable'] += 1
            self.no_timing[u] = t
            return False
        sf = self.sim.frame['grant_sf'][c['role']] if self.sim.plan else c['control_sf']
        heard = self.pass_rf(u,sf,False)
        self.stats['grant_unavailable'] += not heard
        return heard

    def pass_rf(self,u,sf,up):
        fade = self.noise.gauss(0,4)
        notch = 12 if self.noise.randrange(32)==0 else 0
        loss = 0.
        if self.attenuation and 18*360+90<=self.sim.tick<18*360+150 and self.sim.home[u] in self.sim.storm:
            loss = self.attenuation
        return self.power[u]+self.shadow[u]+fade-notch+(self.rx-3)*up-loss>=q.THRESH[sf]

    def report(self):
        self.response.clear()
        for p in self.sim.posts:
            if p.topic=='regional':
                for subscribers in p.targets.values():
                    for u in subscribers:
                        if u!=p.sender:
                            self.response[self.tier[u]+'_wanted'] += 1
                            self.response[self.tier[u]+'_heard'] += u in p.heard
        return self.stats+self.response+self.sensors
