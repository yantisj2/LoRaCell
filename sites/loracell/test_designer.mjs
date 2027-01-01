// Copyright (c) 2026 Jonathan Yantis. MIT.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";

const source = file => readFileSync(new URL("./public/" + file, import.meta.url), "utf8");
const m = runInNewContext(source("designer-data.js") + source("designer-model.js") + "\nDesignerModel");
const s = m.create();
const estimate = () => m.estimate(s);
const verdict = (action, group = 1, id = "34/1207") => m.check(s, id, action, group).allowed;

assert.ok(Number.isInteger(s.id) && s.id >= 0 && s.id <= 255 && s.id !== 1);
assert.equal(estimate().total, 1680);
assert.equal(estimate().radios, 8);
assert.equal(verdict("dm"), false);
s.peers.push([1, 1]);
assert.equal(estimate().cross, 420);
assert.equal(verdict("dm"), true);
assert.equal(verdict("group"), false);
assert.equal(verdict("roaming"), false);
s.policy.groups = 2;
s.policy.roaming = true;
assert.equal(estimate().visitors, 4);
assert.equal(verdict("roaming"), true);
assert.equal(verdict("group", 2), true);
assert.equal(verdict("group", 3), false);
assert.equal(verdict("sensor"), false);
s.policy.blocked.push(m.client(" 034 / 01207 "));
for (const action of ["dm", "group", "roaming"]) {
  assert.equal(verdict(action), false);
  assert.equal(verdict(action, 1, "17/1207"), true);
}
assert.equal(m.client("17/32767"), "17/32767");
for (const id of ["9/1207", "17/0", "34/32768", "17/1.1", "1207", "17/1207a", "17//1", "34/-1"])
  assert.equal(m.client(id), null);
s.policy.blocked.length = 0;
s.policy.dm = false;
assert.equal(estimate().total, 1680);
assert.equal(verdict("dm"), false);
assert.equal(verdict("group"), true);
s.policy.dm = true;
s.down = 0;
assert.equal(estimate().cross, 0);
assert.equal(estimate().visitors, 0);
assert.equal(estimate().groups, 0);
assert.equal(verdict("roaming"), false);
assert.equal(verdict("group"), false);
s.peers.push([3, 3]);
assert.equal(estimate().active, 1);
assert.equal(estimate().cross, 420);
s.down = null;
assert.equal(estimate().independent, true);
assert.equal(estimate().radios, 10);

m.toggleEdge(s, 0, 3, 1);
assert.equal(estimate().connected[0], false);
assert.equal(estimate().active, 1);
assert.equal(estimate().local[0], 560);
assert.equal(estimate().cross, 280);
m.toggleEdge(s, 0, 2, 3);
assert.equal(estimate().connected[0], true);
assert.equal(estimate().active, 2);
m.toggleEdge(s, 0, 2, 1);
assert.equal(estimate().local[0], 210);
assert.equal(verdict("roaming"), false);
assert.equal(verdict("roaming", 1, "17/1207"), true);
s.peers.reverse();
s.down = 0;
m.resize(s, 0, 2);
assert.equal(s.down, null);
assert.equal(s.peers.length, 1);
assert.equal(s.networks[0].edges.length, 0);
m.toggleEdge(s, 0, 1, 2);
for (const n of [0, 1, 7, 3.5, NaN]) m.resize(s, 0, n);
assert.equal(s.networks[0].count, 2);

for (let a = 2; a <= 6; a++) for (let b = 2; b <= 6; b++) {
  m.resize(s, 0, a);
  m.resize(s, 1, b);
  s.peers = [[1, 1], [2, 2]];
  const two = estimate();
  assert.equal(two.cross, 140 * Math.min(a, b));
  assert.equal(two.total, 280 * (a + b) + two.cross);
  assert.equal(two.radios, a + b + 4);
  s.down = 0;
  assert.equal(estimate().cross, Math.min(520, two.cross));
  assert.equal(estimate().radios, two.radios);
  s.down = null;
  s.peers[1] = [1, 2];
  assert.equal(estimate().independent, false);
  assert.equal(estimate().cross, Math.min(520, two.cross));
}

// Reachability alone does not remove contention on a shared interior bridge.
s.networks[0].edges = [[1,2],[2,3],[3,4],[4,5],[5,6]];
s.peers = [[1,1],[2,2]];
assert.equal(estimate().connected[0], true);
assert.ok(estimate().cross < 840);
m.toggleEdge(s, 0, 1, 6);
assert.equal(estimate().cross, 840);
console.log("Passed designer sizing, service policies, backhaul contention and link outages");

// The standalone capacity example exposes two bottlenecks in sequence.
const region = m.create();
for (const side of [0,1]) m.resize(region,side,6);
region.networks[0].edges = [[1,2],[2,4],[2,5],[1,3],[1,6]];
region.peers = [[1,1]];
const sizing = () => {
  const {total,radios} = m.estimate(region);
  return [total,radios];
};
assert.deepEqual(sizing(), [3880,14]);
region.radios["A1-B1"] = 2;
assert.deepEqual(sizing(), [4040,16]);
region.radios["A1-A2"] = 2;
assert.deepEqual(sizing(), [4200,18]);
region.radios.A2 = 2;
assert.deepEqual(sizing(), [4410,19]);
region.profile = "venue";
assert.deepEqual(sizing(), [14060,19]);
region.down = 0;
assert.equal(m.estimate(region).cross,0);
assert.equal(m.estimate(region).radios,19);
m.resize(region,0,2);
m.toggleEdge(region,0,2,1);
assert.equal(region.radios["A1-A2"],undefined);
assert.equal(region.radios.A2,2);
console.log("Passed capacity planning profiles, paired upgrades and equipment counts");
