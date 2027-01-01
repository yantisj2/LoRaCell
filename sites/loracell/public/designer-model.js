// Copyright (c) 2026 Jonathan Yantis. MIT.
// A planning exercise. Reference rates come from the saved experiments.
// See PUBLISH.md for the workload split and the limits of this approximation.
"use strict";

const DesignerModel = (() => {
  function create() {
    const network = (id, name) => ({id, name, count: 3, edges: [[1, 2], [1, 3]]});
    // This planner creates managed regions. Region 1 is local/private.
    const code = Math.floor(Math.random() * 255);
    return {
      id: code === 0 ? 0 : code + 1, name: "Blue Ridge",
      networks: [network(17, "West Fork"), network(34, "East Ridge")],
      peers: [], down: null, radios: {}, profile: "regional",
      policy: {dm: true, roaming: false, groups: 0, blocked: []}
    };
  }

  function resize(state, side, count) {
    const net = state.networks[side];
    if (!Number.isInteger(count) || count < 2 || count > 6) return;
    for (let i = net.count + 1; i <= count; i++) net.edges.push([1, i]);
    net.count = count;
    net.edges = net.edges.filter(([a, b]) => a <= count && b <= count);
    const failed = state.peers[state.down];
    state.peers = state.peers.filter(pair => pair[side] <= count);
    state.down = state.peers.includes(failed) ? state.peers.indexOf(failed) : null;
    prune(state);
  }

  function toggleEdge(state, side, a, b) {
    const net = state.networks[side];
    if (a === b || ![a, b].every(i => Number.isInteger(i) && i >= 1 && i <= net.count)) return;
    const edge = net.edges.find(pair => pair.includes(a) && pair.includes(b));
    if (edge) net.edges.splice(net.edges.indexOf(edge), 1);
    else net.edges.push([a, b]);
    prune(state);
  }

  // Number the regional authorities separately. Leading zeros cannot
  // circumvent a block and a bare client ID is ambiguous between operators.
  function client(text) {
    const match = /^(17|34)\s*\/\s*(\d{1,5})$/.exec(String(text).trim().replace(/^0+/, ""));
    if (!match || +match[2] < 1 || +match[2] > 32767) return null;
    return match[1] + "/" + Number(match[2]);
  }

  function distances(adjacency, start) {
    const distance = Array(adjacency.length).fill(Infinity);
    distance[start] = 0;
    const queue = [start];
    for (const a of queue) for (const b of adjacency[a]) {
      if (distance[b] !== Infinity) continue;
      distance[b] = distance[a] + 1;
      queue.push(b);
    }
    return distance;
  }

  const tag = (i, n) => (i ? "B" : "A") + n;
  const linkKey = (side, a, b) => [tag(side,a),tag(side,b)].sort().join("-");
  const units = (state, key) => state.radios[key] || 1;

  function inventory(state) {
    const ids = [];
    for (const [side, net] of state.networks.entries()) {
      for (let a = 1; a <= net.count; a++) ids.push(tag(side,a));
      for (const [a,b] of net.edges) ids.push(linkKey(side,a,b));
    }
    for (const [a,b] of state.peers) ids.push("A" + a + "-B" + b);
    return ids;
  }

  function prune(state) {
    const existing = new Set(inventory(state));
    for (const key of Object.keys(state.radios)) if (!existing.has(key)) delete state.radios[key];
  }

  function rates(state, key) {
    const n = units(state,key);
    const ref = designerReference;
    return state.profile === "venue" ? ref.venue[n] : [ref.sameSite*n, ref.otherSite*n];
  }

  function budget(state, key) {
    if (key.includes("-")) return units(state,key) * designerReference.link;
    const [same, remote] = rates(state,key);
    return same + remote;
  }

  // Protect local traffic first. Each site pair can use the smaller end's
  // off-site budget, divided equally among the other sites. Split equal paths.
  function district(net, side, state) {
    const neighbors = Array.from({length: net.count + 1}, () => []);
    const free = neighbors.map(() => neighbors.map(() => 0));
    const offsite = neighbors.map((_, i) => rates(state,tag(side,i))[1]);
    for (const [a,b] of net.edges) {
      neighbors[a].push(b);
      neighbors[b].push(a);
      free[a][b] = free[b][a] = budget(state,linkKey(side,a,b));
    }
    const home = distances(neighbors, 1);
    const sites = neighbors.map((_,i) => i).filter(i => Number.isFinite(home[i]));
    let local = sites.reduce((sum,i) => sum + rates(state,tag(side,i))[0], 0);
    const paths = [];
    for (const a of sites) {
      const d = distances(neighbors,a);
      for (const b of sites) if (b > a) {
        const rate = Math.min(offsite[a],offsite[b]) / (sites.length - 1);
        function addPath(x, amount, edges) {
          if (x === a) return paths.push({amount, edges});
          const prev = neighbors[x].filter(y => d[y] === d[x]-1);
          for (const y of prev) addPath(y, amount / prev.length, [...edges,[x,y]]);
        }
        addPath(b,rate,[]);
      }
    }
    // Share each bottleneck proportionally, then release its unused budget
    // to the remaining routes. Never charge a local message twice for hops.
    while (paths.length) {
      const used = neighbors.map(() => neighbors.map(() => 0));
      for (const path of paths) for (const [x,y] of path.edges) {
        used[x][y] += path.amount;
        used[y][x] += path.amount;
      }
      let fraction = 1;
      for (const [x,y] of net.edges) if (used[x][y])
        fraction = Math.min(fraction, free[x][y] / used[x][y]);
      for (const [x,y] of net.edges)
        free[x][y] = free[y][x] = Math.max(0, free[x][y] - used[x][y]*fraction);
      for (let i = paths.length-1; i >= 0; i--) {
        const path = paths[i];
        local += path.amount * fraction;
        path.amount *= 1 - fraction;
        if (fraction === 1 || path.edges.some(([x,y]) => free[x][y] < 1e-6)) paths.splice(i,1);
      }
    }
    return {sites, free, offsite, local: Math.round(local)};
  }

  // One flow unit pays for a DM and its returning receipt. Orient all pairs
  // west to east for accounting only. The budget covers both directions.
  function exchange(areas, pairs, state) {
    const {link} = designerReference;
    const capacity = new Map();
    function add(a, b, amount) {
      if (!capacity.has(a)) capacity.set(a, new Map());
      capacity.get(a).set(b, amount);
    }
    function lane(a, b, amount) {
      add(a, b, amount);
      add(b, a, 0);
    }
    for (const [side, {sites, free, offsite}] of areas.entries()) {
      const key = side === 0 ? "A" : "B";
      for (const a of sites) {
        // The base radio is shared. Each added pair is dedicated to one edge.
        const extra = pairs.reduce((sum, [u,v]) => sum + ([u,v][side] === a
          ? units(state, "A" + u + "-B" + v) - 1 : 0), 0);
        const budget = link * (1 + extra);
        if (side === 0) {
          lane("in", key + a, offsite[a]);
          lane(key + a, "out" + a, budget);
        } else {
          lane(key + a, "end", offsite[a]);
          lane("in" + a, key + a, budget);
        }
        for (const b of sites) if (free[a][b] > 0) add(key + a, key + b, free[a][b]);
      }
    }
    for (const [a, b] of pairs) lane("out" + a, "in" + b, link * units(state, "A" + a + "-B" + b));
    // Augment through the residual graph until a tower or link limits traffic.
    let total = 0;
    for (;;) {
      const parent = new Map([["in", null]]);
      const queue = ["in"];
      for (const a of queue) for (const [b, room] of capacity.get(a)) {
        if (room < 1e-6 || parent.has(b)) continue;
        parent.set(b, a);
        queue.push(b);
      }
      if (!parent.has("end")) return Math.floor((total + 1e-6) / 10) * 10;
      let amount = Infinity;
      for (let b = "end"; b !== "in"; b = parent.get(b))
        amount = Math.min(amount, capacity.get(parent.get(b)).get(b));
      for (let b = "end"; b !== "in"; b = parent.get(b)) {
        const a = parent.get(b);
        add(a, b, capacity.get(a).get(b) - amount);
        add(b, a, capacity.get(b).get(a) + amount);
      }
      total += amount;
    }
  }

  function estimate(state) {
    const {networks, peers, policy, down} = state;
    const areas = networks.map((net,i) => district(net,i,state));
    const usable = peers.map((pair, i) =>
      i !== down && areas.every((area, side) => area.sites.includes(pair[side])));
    const pairs = peers.filter((_, i) => usable[i]);
    const local = areas.map(area => area.local);
    const cross = pairs.length && policy.dm ? exchange(areas, pairs, state) : 0;
    const radios = networks.reduce((sum, net, i) =>
      sum + net.count + new Set([1, ...peers.map(pair => pair[i])]).size, 0);
    const added = inventory(state).reduce((n, key) =>
      n + (units(state, key) - 1) * (key.includes("-") ? 2 : 1), 0);
    return {
      local, cross, total: local[0] + local[1] + cross, radios: radios + added, added, usable,
      reachable: areas.map(area => area.sites),
      connected: areas.map((area, i) => area.sites.length === networks[i].count),
      active: pairs.length,
      independent: pairs.length === 2 && pairs[0].every((n, i) => n !== pairs[1][i]),
      visitors: pairs.length && policy.roaming ? areas.reduce((n, a) => n + a.sites.length - 1, 0) : 0,
      groups: pairs.length ? policy.groups : 0
    };
  }

  function check(state, address, service, group = 1) {
    const id = client(address);
    const deny = reason => ({allowed: false, reason});
    if (!id) return deny("Use network 17 or 34 and a client number from 1 to 32,767.");
    if (state.policy.blocked.includes(id)) return deny(id + " is on the block list.");
    const plan = estimate(state);
    if (!plan.active) return deny("No working link connects the networks.");
    if (service === "dm") return state.policy.dm
      ? {allowed: true, reason: "Policy allows the DM and its return receipt."}
      : deny("Direct messages stay on the home network.");
    if (service === "roaming") {
      if (!state.policy.roaming) return deny("Roaming is off.");
      const host = id.startsWith("17/") ? 1 : 0;
      return plan.reachable[host].length > 1
        ? {allowed: true, reason: "The host network accepts roaming requests from this client."}
        : deny("No tower with visitor capacity has a route to the host hub.");
    }
    if (service === "group" && Number.isInteger(group) && group >= 1 && group <= 4)
      return group <= plan.groups
        ? {allowed: true, reason: "Group " + group + " can reach subscribers on both networks."}
        : deny("Group " + group + " stays local under this limit.");
    return deny("This service is not shared.");
  }

  return Object.freeze({create, resize, toggleEdge, estimate, client, check, units, inventory, budget, linkKey, prune});
})();
if (typeof window !== "undefined") window.DesignerModel = DesignerModel;
