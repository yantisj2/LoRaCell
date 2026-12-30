// Copyright (c) 2026 Jonathan Yantis. MIT.
(() => {
  "use strict";
  const get = id => document.getElementById(id);
  const plans = {
    groups: ["One group only", "Route the selected group through four gateways. Keep DMs on the original repeaters."],
    shortcut: ["One DM route", "Move DMs between the two busiest areas to two gateways. Leave groups and all other DMs on the existing network."],
    shortcut2: ["One route + 2 radios", "Move DMs between the busiest areas to two gateways with one extra backhaul radio at each end. All group posts stay on the existing network."],
    corridor2: ["Route + group + 2 radios", "Move the busiest DM route and a group spanning four areas. Add one backhaul radio at each end of the busy route."],
    shared: ["Full · shared radios", "Move DMs and a selected group across all four areas. Use spare space on the existing LoRaCell backhaul."],
    pair: ["Full · 2 extra radios", "Move all four areas to LoRaCell backhaul. Reinforce the busiest link with one more radio at each end."],
    ring: ["Full · 4 extra radios", "Add one backhaul radio at each hub. The four areas can use both the original LoRaCell links and the new ring."],
    quickpair: ["Short turns · 2 radios", "One additional pair serves the busiest route with twenty two-way exchanges per beat. Other traffic shares the existing backbone."],
    quickring: ["Short turns · 4 radios", "Give the new four-radio ring ten exchanges per link every ten seconds. Legacy frames can also share native backhaul turns."],
    isolated: ["Short dedicated ring", "Move legacy traffic to four dedicated backhaul radios. Each link has ten two-way exchanges every ten seconds, with up to 128 bytes per frame."],
    "isolated-bundled": ["Short ring · bundled Wi-Fi", "Use four dedicated radios with shorter turns and combine up to four waiting records per local Wi-Fi transfer."],
    "quickring-bundled": ["Shared · bundled Wi-Fi", "Use shorter turns on four additional radios, allow sharing and combine up to four records per waiting Wi-Fi transfer."],
    dedicated: ["Full · dedicated ring", "Keep legacy traffic on four dedicated backhaul radios, one per hub. Native traffic keeps its original links."]
  };
  const num = n => n.toLocaleString("en-US", {maximumFractionDigits: 1});
  const pct = n => n.toFixed(1) + "%";
  const marks = [
    ["Arrived within 60 s", "arrived_pct"],
    ["Receipt by first timeout", "first_pct"],
    ["Receipt within 10 s", "proof10_pct"],
    ["Receipt within 60 s", "proof60_pct"],
    ["Group reach within 60 s", "group60_pct"]
  ];
  function draw() {
    const load = get("gwCase").value, mode = get("gwMode").value;
    const stress = get("gwEngine").value === "joint";
    const subset = gatewayStudy.filter(r => r.mode === mode && r.case === load && r.engine === get("gwEngine").value);
    const rows = new Map(subset.filter(r => r.plan === "parallel" || (/-(paced|bundled)$/.test(r.plan)) === stress)
      .map(r => [r.plan.replace("-paced", ""), r]));
    const picker = get("gwPlan"), last = picker.value;
    const choices = Object.keys(plans).filter(k => rows.has(k));
    picker.replaceChildren(...choices.map(k => new Option(plans[k][0], k)));
    picker.value = choices.includes(last) ? last : choices.includes("isolated") ? "isolated" : "ring";
    const a = rows.get("parallel"), b = rows.get(picker.value);
    const text = (row, name, key, color) => `
      <div class="${color}"><span class="narrow">${name}</span>
        <div class="bar"><div class="track" aria-hidden="true"><i style="width:${row[key]}%"></i></div>
        <strong>${pct(row[key])}</strong></div></div>`;
    const network = mode === "us" ? "MeshCore" : "Meshtastic";
    const total = b.radios === a.radios ? (b.added_boards === 4 ? "Four new radios replace four intermediate repeaters. Both layouts use 36 radios." : "Both layouts use " + b.radios + " infrastructure radios.")
      : "Infrastructure radios change from " + a.radios + " to " + b.radios + ".";
    const hardware = b.added_boards ? b.added_boards + " extra backhaul radios" : "existing backhaul radios";
    get("gwReading").innerHTML = `
      <p>${plans[picker.value][1]}</p>
      <p class="note">${num(b.remote_h)} DMs/hour cross between areas. The network also carries ${num(b.groups_h)} group posts/hour.</p>
      <div class="gwChart">
        <div class="axis"><div>Between areas</div><div>Existing ${network}</div><div>With gateways</div></div>
        ${marks.map(([label,key]) => `<div class="series"><div>${label}</div>
          ${text(a,"Existing",key,network.toLowerCase())}${text(b,"With gateways",key,"")}</div>`).join("")}
      </div>
      <p class="context"><strong>${num(a.confirmed_h)} → ${num(b.confirmed_h)} confirmed DMs/hour</strong>
      within 60 seconds.
      The pilot uses ${b.gateways} gateways and ${hardware}. ${total}
      Gateway traffic adds ${num(b.tunnel_s_h)} transmit seconds/hour across the backbone. Legacy transmit time changes from ${num(a.legacy_s_h)} to ${num(b.legacy_s_h)} seconds/hour.</p>
      <p class="note">Native LoRaCell traffic · Confirmations ${a.native_pct.toFixed(2)}% → ${b.native_pct.toFixed(2)}%.
      Sensor delivery ${a.native_sensor_pct.toFixed(2)}% → ${b.native_sensor_pct.toFixed(2)}%.
      ${stress ? "The gateway dropped " + num(b.pacing_drop) + " transfers at the four-second wait limit across all runs." : ""}</p>`;
  }
  for (const id of ["gwMode","gwCase","gwEngine","gwPlan"]) get(id).addEventListener("change", draw);
  draw();
})();
