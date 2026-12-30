// Copyright (c) 2026 Jonathan Yantis. MIT.
(() => {
  "use strict";
  const el = id => document.getElementById(id);
  const text = (id, value) => el(id).textContent = value;
  const num = n => Math.round(n).toLocaleString("en-US");
  const pct = n => n == null ? "No native DMs" : n.toFixed(2) + "%";
  const delta = n => (n > 0 ? "+" : "") + n.toFixed(2);
  const query = new URLSearchParams(location.search);
  const choose = (id, key) => {
    if ([...el(id).options].some(o => o.value === key)) el(id).value = key;
  };

  const paths = {
    tunnel: ["MeshCore", "Gateway",
      "Both clients stay on MeshCore. Two gateways carry the original packet across the LoRaCell backbone. The same arrangement works between two Meshtastic areas.",
      "Only the destination client can return the original receipt. The tunnel carries encrypted content without reading it.",
      "Compare two routes", "#gateways"],
    contact: ["LoRaCell", "Tower",
      "A MeshCore user sends a DM to the gateway contact with @1207 at the start. The gateway looks up the approved LoRaCell user and forwards the text. A Meshtastic user can use the same format.",
      "The gateway can read translated messages. A checkmark from the gateway confirms the first hop. Ask for a report to check delivery to the recipient.",
      "See the addressing examples", "#chat"],
    group: ["Meshtastic", "Gateway",
      "Map one MeshCore event channel to one Meshtastic channel. An operator can also include a LoRaCell group. Members keep their usual app and channel.",
      "The gateway reads a group post and sends one copy to each approved destination. Members send no receipts. Each operator controls which direction is open.",
      "Review group permissions", "#chat"]
  };
  function selectPath() {
    const active = document.querySelector('input[name="path"]:checked');
    const [client, site, copy, trust, link, hash] = paths[active.value];
    text("path-title", active.parentNode.textContent.trim());
    text("path-desc", copy);
    text("right-client", client);
    text("right-site", site);
    text("path-copy", copy);
    text("trust", trust);
    text("path-link", link);
    el("path-link").href = hash;
    el("paths").dataset.path = active.value;
  }
  document.querySelectorAll('[name="path"]').forEach(r => r.addEventListener("change", selectPath));
  selectPath();
  choose("gwMode",query.get("network"));
  el("gwMode").dispatchEvent(new Event("change"));
  choose("gwPlan",query.get("route") || "shortcut");
  el("gwPlan").dispatchEvent(new Event("change"));

  function compareRoute() {
    const options = gatewayStudy.filter(r => r.mode === el("gwMode").value &&
      r.case === el("gwCase").value && r.engine === el("gwEngine").value);
    const before = options.find(r => r.plan === "parallel");
    const after = options.find(r => r.plan.replace("-paced","") === el("gwPlan").value);
    const group = after.plan.startsWith("groups");
    const key = group ? "group60_pct" : "hot_pct";
    const label = group ? "Remote group listeners reached within one minute" : "Busiest route DMs confirmed within one minute";
    text("busy-route", `${label} · ${before[key].toFixed(1)}% to ${after[key].toFixed(1)}%`);
  }
  for (const id of ["gwMode","gwCase","gwPlan","gwEngine"]) el(id).addEventListener("change",compareRoute);
  compareRoute();

  const {stages, direct, midpoint} = adoptionStudy;
  const stage = (level, plan, share) =>
    stages.find(r => r.level === level && r.plan === plan && r.share === share);
  const reasons = {
    native:"native receipts", sensor:"routine sensors", alarm:"alarms", group:"eventual group reach",
    minute:"regional reach in a minute", admission:"gateway admission"
  };
  let share = Number(query.get("share") ?? 50);
  function show(r) {
    share = r.share;
    for (const btn of el("flow").children) btn.setAttribute("aria-pressed", btn.dataset.share === String(share));
    text("selection", `${r.adopted} of 352 users on LoRaCell`);
    text("throughput", r.gateway_planned_h ?
      `Of ${num(r.gateway_planned_h)} planned gateway DMs per hour, ${num(r.gateway_started_h)} were sent and ${num(r.gateway_delivered_h)} reached the recipient.` :
      share === 0 ? "Existing routes still carry every conversation. The gateways have no chat traffic." :
      "The entire region uses LoRaCell. No chat traffic needs the gateways.");
    const rows = [
      ["Native DMs confirmed", pct(r.native_pct)],
      ["Sensors collected", pct(r.sensors_pct)],
      ["Alarms within 3 min", pct(r.alarm_pct)],
      ["Regional group within 1 min", pct(r.region_60)],
      ["Event group within 1 min", pct(r.event_60)]
    ];
    el("outcomes").innerHTML = rows.map(([k,v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
    text("guardrails", r.native_pct == null ? "No native conversation was available to score." :
      `${r.pass_runs} of ${r.runs} runs exceeded 99% native confirmation. ${r.all_checks_runs} of ${r.runs} passed all service checks.`);
    const result = r.gate === "pass" ? "Pooled results meet the service checks." :
      !share ? "Before the first upgrade." : "Below target on average for " +
        r.gate.split(" ").map(k => reasons[k]).join(", ") + ".";
    const other = stage(r.level, el("strategy").value === "phased" ? "shared" : "phased", share);
    const peak = other && share < 100 ?
      `Moving all routes first puts ${num(stage(r.level,"shared",share).gateway_planned_h)} DMs/h through gateways. Gradual transfer puts ${num(stage(r.level,"phased",share).gateway_planned_h)} DMs/h through them.` :
      "The two rollout plans reach the same fully native network. Any missing receipts now arise within LoRaCell.";
    el("operator-note").innerHTML = `<strong>${result}</strong> ${peak}`;
    const mixed = r.mixed_h ? ` Between LoRaCell and existing clients, ${num(r.mixed_delivered_h)} DMs/h arrived. That is ${pct(r.mixed_rx)} of messages sent and ${pct(r.mixed_all)} of messages planned.` : "";
    text("missing", `${num(r.native_h)} planned DMs/h stayed on LoRaCell. ${num(r.mixed_h)} crossed protocols, ${num(r.legacy_backbone_h)} connected two legacy areas through gateways and ${num(r.legacy_local_h + r.incumbent_h)} stayed on existing paths.` +
      mixed + (r.gateway_notice == null ? "" : ` Across gateway routes, ${pct(r.gateway_notice)} of requested reports returned in three minutes.`));
    text("control-results", `Compared with the same native workload without gateways, changes in percentage points were ${delta(r.sensor_delta)} for routine readings, ${delta(r.alarm_delta)} for alarms and ${delta(r.minute_delta)} for regional reach in one minute. Regional reach by expiry was ${pct(r.region_pct)}.` +
      (r.native_worst == null ? "" : ` The lowest native confirmation rate was ${pct(r.native_worst)}.`));
  }

  function draw() {
    const level = el("demand").value, strategy = el("strategy").value;
    const rows = stages.filter(r => r.level === level && r.plan === (r.share === 100 ? "shared" : strategy));
    text("strategy-description", strategy === "phased" ?
      "As more people upgrade, more pairs of existing users opt in to LoRaCell backhaul. Mixed conversations always use a gateway." :
      "Every conversation between legacy areas uses LoRaCell backhaul from the start. Local messages stay on the existing mesh.");
    const buttons = rows.map(r => {
      const b = document.createElement("button");
      b.type = "button";
      b.dataset.share = r.share;
      const counts = [r.native_h, r.mixed_h, r.legacy_backbone_h, r.legacy_local_h + r.incumbent_h];
      const labels = ["LoRaCell only", "between protocols", "two gateways", "original mesh"];
      b.setAttribute("aria-label",`${r.share}% upgraded, ${num(r.gateway_planned_h)} DMs per hour via gateways. ` +
        counts.map((n,i) => num(n)+" "+labels[i]).join(", "));
      b.innerHTML = `<span>${r.share}%</span><span class="stack">${counts.map(n =>
        `<i style="width:${100*n/r.total_h}%">${n/r.total_h > .24 ? num(n) : ""}</i>`).join("")}</span><b>${num(r.gateway_planned_h)}</b>`;
      b.addEventListener("click", () => show(r));
      return b;
    });
    el("flow").replaceChildren(...buttons);
    show(rows.find(r => r.share === share) || rows.find(r => r.share === 50));
  }
  function table(id, title, headings, rows) {
    el(id).innerHTML = `<div class="scroll" role="region" tabindex="0" aria-label="${title}">
      <table><thead><tr>${headings.map(k => `<th scope="col">${k}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(([label,...row]) => `<tr><th scope="row">${label}</th>${row.map(v => `<td>${v}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  }
  const directions = [];
  for (const r of direct) {
    if (r.mode) {
      const mesh = r.mode === "us" ? "MeshCore" : "Meshtastic";
      for (const side of ["into","out"]) {
        directions.push([side === "into" ? mesh+" to LoRaCell" : "LoRaCell to "+mesh,
          pct(r[side+"_rx10_pct"]),pct(r[side+"_rx60_pct"]),pct(r[side+"_notice180_pct"]),
          pct(side === "into" ? r.in_group_pct : r.out_group_pct)]);
      }
    } else {
      directions.push([r.origin === "mc" ? "MeshCore to Meshtastic" : "Meshtastic to MeshCore",
        pct(r.delivered10_pct),pct(r.delivered60_pct),pct(r.notice180_pct),pct(r.group60_pct)]);
    }
  }
  table("direction-results","Gateway delivery by direction",
    ["Message path","DM in 10 s","DM in 60 s","Report in 180 s","Group in 60 s"],directions);
  table("midpoints","Combined results with all routes on LoRaCell",
    ["Planned DMs/h","Gateway DMs/h","Delivered via gateway/h","Native confirmed","All checks"],
    midpoint.filter(r => r.runs === 16).map(r => [num(r.total_h),num(r.gateway_planned_h),
      num(r.gateway_delivered_h),pct(r.native_pct),r.all_checks_runs+" of "+r.runs]));
  const area = stage("plus","zones",50), spread = stage("plus","shared",50);
  text("district-example",`At ${num(area.total_h)} DMs/h and 50% adoption, upgrading two complete districts reduced gateway demand from ${num(spread.gateway_planned_h)} to ${num(area.gateway_planned_h)} DMs/h compared with upgrading half of every site. Native confirmation fell from ${pct(spread.native_pct)} to ${pct(area.native_pct)}. Both plans moved existing routes first.`);
  for (const [id, key] of [["demand","load"],["strategy","strategy"]]) {
    choose(id, query.get(key));
    el(id).addEventListener("change", draw);
  }
  draw();
  el("roll-tools").hidden = false;
  el("roll-fallback").hidden = true;
  const links = [...document.querySelectorAll('nav a[href^="#"]')];
  function mark() {
    const active = links.filter(a => document.querySelector(a.hash).getBoundingClientRect().top <= 145).pop() || links[0];
    for (const link of links) {
      if (link === active) link.setAttribute("aria-current","location");
      else link.removeAttribute("aria-current");
    }
  }
  window.addEventListener("scroll",mark,{passive:true});
  mark();
})();
