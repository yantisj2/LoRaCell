// Copyright (c) 2026 Jonathan Yantis. MIT.
(() => {
  "use strict";
  const model = window.DesignerModel;
  const byId = id => document.getElementById(id);
  const buttons = [...byId("steps").querySelectorAll("button")];
  const editor = byId("editor");
  const tag = (side, number) => (side ? "B" : "A") + number;
  const format = n => n.toLocaleString("en-US");
  const escape = value => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;");
  const plus = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M10 3v14M3 10h14"/></svg>';
  const arrow = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M2 10h15M11 4l6 6-6 6"/></svg>';
  let state = model.create();
  let step = 0;
  let start = null;
  let testClient = "34/1207";
  let testAction = "dm";
  const name = i => escape(state.networks[i].name);
  const coords = [[32, 26], [11, 47], [30, 77], [13, 13], [11, 85], [39, 52]];
  function point(side, n) {
    const [x, y] = coords[n - 1];
    return [side ? 100 - x : x, y];
  }
  function svgPoint(side, n) {
    const [x, y] = point(side, n);
    return [x * 8, y * 3.4];
  }

  const isPeer = key => key.includes("-B") && key.startsWith("A");
  const options = key => key.includes("-") ? [1,2,3] : [1,2,4];
  const linkText = key => key.replace("-", " ↔ ");
  const signed = n => n > 0 ? "+" + format(n) : format(n);
  const capTitle = "Capacity planning";
  let planning = location.hash === "#capacity";
  let selected = "A1";
  // A direct visit has no prior layout. Start with a busy single crossing.
  if (planning) {
    model.resize(state,0,6);
    model.resize(state,1,6);
    // Three sites share the A1–A2 backhaul. Upgrading the peer first
    // exposes that route as a second bottleneck.
    state.networks[0].edges = [[1,2],[2,4],[2,5],[1,3],[1,6]];
    state.peers.push([1,1]);
    selected = "A1-B1";
  }

  function layout() {
    document.body.classList.toggle("planning", planning);
    byId("steps").hidden = planning;
    document.querySelector(".skip").onclick = event => {
      event.preventDefault();
      (planning ? byId("profile") : buttons[step]).focus();
    };
    document.querySelector(".designer-title h1").textContent = planning ? capTitle : "Regional network designer";
    document.querySelector(".designer-title p").textContent = planning
      ? "Compare access radios at a cell with extra radios on a backhaul or peering link."
      : "Plan tower links, estimate DM capacity and set roaming and traffic policies for two networks.";
    document.title = (planning ? capTitle : "Regional network designer") + " · LoRaCell 2G (TDMA)";
    for (const link of document.querySelectorAll("nav a[data-view]")) {
      if ((link.dataset.view === "capacity") === planning) link.setAttribute("aria-current","page");
      else link.removeAttribute("aria-current");
    }
  }

  function pick(key) {
    selected = key;
    draw("", '[data-tower="' + key + '"]');
  }

  function capacity() {
    const keys = model.inventory(state);
    const paired = selected.includes("-");
    const current = model.estimate(state);
    const baseline = model.estimate({...state, radios:{}});
    const count = model.units(state,selected);
    const projected = n => ({...state, radios:{...state.radios,[selected]:n}});
    const role = key => isPeer(key) ? "Peering" : key.includes("-") ? "Backhaul" : "Cell";
    const label = key => role(key) + " " + linkText(key);
    const candidates = options(selected);
    const plans = candidates.map(n => model.estimate(projected(n)));
    const gain = plans.at(-1).total - plans[0].total;
    const idle = isPeer(selected) && !current.usable[state.peers.findIndex(([a,b]) => selected === "A"+a+"-B"+b)];
    let effect;
    if (idle) effect = "This peering link is offline or has no route to a hub.";
    else if (isPeer(selected) && !state.policy.dm) effect = "Peering policy restricts DMs to the home network.";
    else if (!gain) effect = "Extra radios here add no DMs at the current traffic mix. Check the other links and the cells they serve.";
    else effect = paired
      ? "One extra link uses two radios, one at each end. The estimate includes both."
      : "Access radios share one cell ID. Clients stay on the same cell when the tower adds a radio.";
    const variants = plans.map((r,i) => {
      const n = candidates[i];
      const delta = r.total - current.total;
      return `<tr class="${count === n ? "chosen" : ""}">
        <td><button data-size="${n}" aria-label="Set ${n} ${paired ? "radio pairs" : "access radios"}" aria-pressed="${n === count}">${n}</button></td>
        <td>${format(model.budget(projected(n),selected))}</td><td>${format(r.total)}</td>
        <td>${n === count ? "Current" : signed(delta)}</td></tr>`;
    }).join("");
    const groups = ["Cell","Backhaul","Peering"].map(type => {
      const list = keys.filter(k => role(k) === type);
      return list.length ? `<optgroup label="${type}">${list.map(k =>
        `<option value="${k}" ${k === selected ? "selected" : ""}>${label(k)} · ${model.units(state,k)}${type === "Cell" ? "×" : " pair" + (model.units(state,k)>1 ? "s" : "")}</option>`).join("")}</optgroup>` : "";
    }).join("");
    const changes = keys.filter(k => model.units(state,k)>1);
    const bottleneck = keys.filter(k => k.includes("-") && model.units(state,k)<3)
      .map(k => {
        const radios = {...state.radios, [k]: model.units(state,k)+1};
        return {key:k, gain:model.estimate({...state,radios}).total-current.total};
      }).sort((a,b) => b.gain-a.gain)[0];
    return `<h2 id="step-heading">Radio allocation</h2>
      <label>Traffic profile<select id="profile">
        <option value="regional" ${state.profile === "regional" ? "selected" : ""}>Regional mix</option>
        <option value="venue" ${state.profile === "venue" ? "selected" : ""}>Busy short-range cells</option>
      </select></label>
      <label>Cell or link<select id="target">${groups}</select></label>
      <table class="capacity-table">
        <caption>Estimated DMs per hour</caption>
        <thead><tr><th scope="col">${paired ? "Pairs" : "Radios"}</th>
          <th scope="col">${paired ? "Link" : "Cell"}</th><th scope="col">Region</th><th scope="col">Change</th></tr></thead>
        <tbody>${variants}</tbody>
      </table>
      <p class="aside">${effect}</p>
      <div class="radio-summary" role="status">
        <strong>${current.radios} radios · ${format(current.total)} DMs/hour</strong>
        <p>${current.added ? `${signed(current.added)} ${current.added === 1 ? "radio" : "radios"} and ${signed(current.total-baseline.total)} DMs/hour compared with the base layout.` :
          "Base layout with one access radio per cell and one pair per link. Links can share a radio."}</p>
      </div>
      ${bottleneck?.gain > 0 ? `<button class="suggested" data-select="${bottleneck.key}">Add a pair on ${linkText(bottleneck.key)} for +${format(bottleneck.gain)} DMs/hour</button>` :
        !state.peers.length ? '<a class="suggested" id="add-peer" href="#design">Configure a peering link</a>' : ""}
      ${changes.length ? `<div class="upgrades">${changes.map(k => `<button data-select="${k}">${linkText(k)} ×${model.units(state,k)}</button>`).join("")}</div>` : ""}
      <div class="actions"><a href="#design">Edit layout</a>
      <button id="base" ${changes.length ? "" : "disabled"}>Reset radios</button></div>`;
  }

  function drawMap() {
    if (!model.inventory(state).includes(selected)) selected = "A1";
    const { networks, peers } = state;
    const { reachable, usable, active } = model.estimate(state);
    byId("districts").innerHTML = networks.map(({ count }, side) => `
      <div class="district">
        <div><strong>${name(side)}</strong><span>${side ? "B" : "A"} · ID ${networks[side].id} · ${count} towers</span></div>
        <button data-add="${side}" aria-label="Add tower to ${name(side)}" ${count === 6 ? "disabled" : ""}>
          ${count === 6 ? "At limit" : plus + " Tower"}
        </button>
      </div>`).join("");
    const routes = [];
    const nodes = [];
    networks.forEach(({ edges, count }, side) => {
      for (const [a, b] of edges) {
        const key = model.linkKey(side,a,b);
        const d = `M${svgPoint(side,a)} L${svgPoint(side,b)}`;
        const classes = (model.units(state,key)>1 ? "added " : "") + (planning && selected === key ? "selected" : "");
        routes.push(`<path class="${classes}" d="${d}"/>`);
        if (planning) routes.push(`<path class="pick-link" data-link="${key}" d="${d}"/>`);
      }
      for (let n = 1; n <= count; n++) {
        const [x, y] = point(side, n);
        const id = tag(side, n);
        const pressed = planning ? selected === id : start?.side === side && start.n === n;
        const linked = edges.filter(edge => edge.includes(n))
          .map(edge => tag(side, edge.find(other => other !== n)));
        peers.forEach((pair, i) => {
          if (pair[side] === n && usable[i]) linked.push(tag(1-side, pair[1-side]));
        });
        const isolated = !reachable[side].includes(n);
        const label = `${id}, ${name(side)}${n === 1 ? ", hub" : isolated ? ", no route to hub" : ""}. ${linked.length ? "Linked to " + linked.join(", ") : "No active links"}`;
        nodes.push(`<button class="tower ${n === 1 ? "hub" : isolated ? "isolated" : ""}" data-tower="${id}"
          style="left:${x}%;top:${y}%" aria-label="${label}" title="${label}" aria-pressed="${pressed}">${id}${model.units(state,id)>1 ? `<small>×${model.units(state,id)}</small>` : ""}</button>`);
      }
    });
    peers.forEach(([a, b], i) => {
      const [x, y] = svgPoint(0, a);
      const [u, v] = svgPoint(1, b);
      const lane = i ? 248 : 92;
      const path = `M${x},${y} C${x+75},${y} 290,${lane} 400,${lane} S${u-75},${v} ${u},${v}`;
      const key = "A" + a + "-B" + b;
      routes.push(`<path class="clear" d="${path}"/><path class="${usable[i] ? "peer" : "failed"} ${model.units(state,key)>1 ? "added" : ""}" d="${path}"/>`);
      const element = planning ? "button" : "span";
      if (planning) routes.push(`<path class="pick-link" data-link="${key}" d="${path}"/>`);
      nodes.push(`<${element} data-link="${key}" class="link-no ${usable[i] ? "" : "cut"}" style="top:${lane/3.4}%" ${planning ? `aria-label="Peering link P${i+1}" aria-pressed="${selected === key}"` : ""}>${usable[i] ? "P" + (i + 1) : "Off"}</${element}>`);
    });
    byId("nodes").innerHTML = nodes.join("");
    byId("routes").innerHTML = routes.join("");
    byId("peer-count").textContent = peers.length ? `(${active} of ${peers.length} up)` : "(none)";
  }

  function hint() {
    if (planning) return "Select a cell or link on the map to compare radio counts.";
    if (start) {
      const id = tag(start.side, start.n);
      return step === 2 ? `Select a tower in the other network to peer with ${id}.`
        : `Select another tower in this network to add or remove a link to ${id}.`;
    }
    if (step === 2) return state.peers.length < 2 ? "Select one tower in each network or use the suggested link."
      : "Both peering links are configured. Remove a link to change its towers.";
    if (step === 1) return "Select two towers in one network to add or remove a backhaul link.";
    return "Select a tower to edit its links. A1 and B1 are the local hubs.";
  }

  function estimates() {
    const result = model.estimate(state);
    const isolated = state.networks.flatMap(({count},i) =>
      Array.from({length:count}, (_,n) => n + 1)
        .filter(n => !result.reachable[i].includes(n)).map(n => tag(i,n)));
    const values = [...result.local, result.cross];
    byId("estimate").innerHTML = `
      <div class="estimate-title"><h2>Estimated DM capacity</h2>
        <strong>${format(result.total)} <span>DMs/hour</span></strong></div>
      <div class="estimate-bar" aria-hidden="true">${values.map(n =>
        `<i style="flex:${n}"></i>`).join("")}</div>
      <div class="estimate-labels">${["Local A", "Local B", "Between networks"].map((text, i) =>
        `<span>${text} <b>${format(values[i])}</b></span>`).join("")}</div>
      ${isolated.length ? `<p class="warning">Reconnect ${isolated.join(", ")}. Only towers that can reach their local hub count.</p>` : ""}`;
  }

  function region() {
    return `<h2 id="step-heading">Region and networks</h2>
      <p>A region assigns each network a unique ID. Clients keep their home network and client IDs when they roam.</p>
      <label>Region <small>Auto-assigned ID ${state.id}</small>
        <input type="text" maxlength="28" data-name="region" value="${escape(state.name)}">
      </label>
      ${state.networks.map(({ id, count }, i) => `
        <div class="name-row"><label>Network ${i ? "B" : "A"} <small>ID ${id}</small>
          <input type="text" maxlength="24" data-name="${i}" value="${name(i)}">
        </label><label>Towers<select data-count="${i}">
          ${[2,3,4,5,6].map(n => `<option ${count === n ? "selected" : ""}>${n}</option>`).join("")}
        </select></label></div>`).join("")}
      <p class="aside">New towers link to their network’s hub by default. Reducing the count removes the highest-numbered towers and their links.</p>`;
  }

  function backhaul() {
    const {connected} = model.estimate(state);
    return `<h2 id="step-heading">Network backhaul</h2>
      <p>Backhaul links connect towers within a network. A tower needs a working route to its hub to carry regional traffic.</p>
      ${state.networks.map(({edges}, i) => `<div class="link-list">
        <h3>${name(i)}</h3>
        <span class="${connected[i] ? "" : "warning"}">${connected[i] ? "All towers reach" : "Missing route to"} ${tag(i,1)}</span>
        <div>${edges.map(([a,b], j) => `<button data-remove-edge="${i}-${j}" aria-label="Remove ${tag(i,a)} to ${tag(i,b)}">
          ${tag(i,a)} – ${tag(i,b)}<span aria-hidden="true">${plus}</span></button>`).join("") || "No links"}</div>
      </div>`).join("")}`;
  }

  function peering() {
    const {independent, active, usable, cross} = model.estimate(state);
    const {peers,down} = state;
    const suggestion = suggestPair();
    let guidance = "A second link provides failover. Using separate towers at both ends also avoids a shared radio bottleneck.";
    if (peers.length === 2 && down == null) guidance = independent ?
      "Both links are active and use separate towers. Either link can carry traffic if the other fails."
      : "The two links share a peering tower and its radio capacity. A failure at that tower affects both links.";
    if (down != null) {
      if (!active) guidance = "No active peering link. Local service continues, but roaming and inter-network traffic are unavailable.";
      else if (!state.policy.dm) guidance = "One peering link remains active. Policy limits DMs to the home network.";
      else {
        const normal = model.estimate({...state, down: null}).cross;
        guidance = cross === normal
          ? "The remaining link supports the full estimated DM load."
          : `The remaining link supports about ${format(cross)} of ${format(normal)} DMs per hour. Local capacity is unchanged.`;
      }
    }
    if (usable.some((ok,i) => !ok && i !== down)) guidance = "A peering tower has no route to its hub. Restore the backhaul link or select a different tower.";
    return `<h2 id="step-heading">Peering points</h2>
      <p>These towers enforce the peering policy between networks 17 and 34. It determines who can roam, exchange DMs or receive shared group messages.</p>
      ${[0,1].map(i => `<div class="peer-line">
        <h3>P${i+1} ${peers[i] ? " · A" + peers[i][0] + " to B" + peers[i][1] : " · Unassigned"}</h3>
        ${peers[i] ? `<div>
          <button data-cut="${i}" aria-label="${down === i ? "Restore" : "Take offline"} P${i + 1}" ${down != null && down !== i ? "disabled" : ""}>${down === i ? "Restore" : "Take offline"}</button>
          <button data-unpair="${i}" aria-label="Remove P${i + 1}">Remove</button></div>` :
          i === peers.length ? (suggestion ? `<button data-pair>Link ${suggestion.map((n,side) => tag(side,n)).join(" to ")}</button>` : "No other route available") : ""}
        </div>`).join("")}
      <p class="aside">${guidance}</p>`;
  }

  function suggestPair() {
    const {reachable} = model.estimate(state);
    const pairs = [];
    for (const a of [1,3,2,4,5,6]) {
      for (const b of [1,3,2,4,5,6]) {
        if (reachable[0].includes(a) && reachable[1].includes(b) &&
            !state.peers.some(([u,v]) => a === u && b === v)) pairs.push([a,b]);
      }
    }
    return pairs.find(([a,b]) => state.peers.every(([u,v]) => a !== u && b !== v)) || pairs[0];
  }

  function rules() {
    const policy = state.policy;
    return `<h2 id="step-heading">Peering policy</h2>
      <p>Both networks apply the same policy to both links. Blocked clients cannot use any shared service. Sensor traffic stays local.</p>
      <label class="check"><input type="checkbox" id="dm" ${policy.dm ? "checked" : ""}> Allow DMs and return receipts</label>
      <label class="check"><input type="checkbox" id="roaming" ${policy.roaming ? "checked" : ""}> Allow roaming</label>
      <label class="inline">Shared multicast groups
        <select id="groups">${[0,1,2,3,4].map(n =>
          `<option value="${n}" ${n === policy.groups ? "selected" : ""}>${n === 0 ? "None" : n === 1 ? "Group 1" : "Groups 1–" + n}</option>`).join("")}</select>
      </label>
      <h3>Check client access</h3>
      <div class="test-fields">
        <label>Network/client<input type="text" id="client" maxlength="12" value="${escape(testClient)}"></label>
        <label>Request<select id="request">${["DM","Roam","Group 1","Group 2","Group 3","Group 4"].map((v,i) => {
          const value = ["dm","roaming"][i] || "group" + (i-1);
          return `<option value="${value}" ${value === testAction ? "selected" : ""}>${v}</option>`;
        }).join("")}</select></label>
      </div>
      <p id="decision" role="status"></p>
      <div class="acl"><h3>Block list (ACL)</h3><button id="block">Block client</button></div>
      <div id="blocked">${policy.blocked.map((value,i) =>
        `<button data-allow="${i}">Unblock ${escape(value)}</button>`).join("") || "No blocked clients"}</div>`;
  }

  function checkClient() {
    const client = model.client(testClient);
    byId("block").disabled = !client || state.policy.blocked.includes(client);
    const verdict = byId("decision");
    if (!client) {
      verdict.textContent = "Use network 17 or 34 and client 1–32767, e.g. 34/1207.";
      return;
    }
    const group = testAction.startsWith("group");
    const result = model.check(state,client,group ? "group" : testAction,group ? Number(testAction.slice(-1)) : 1);
    verdict.innerHTML = `<strong>${result.allowed ? "Allowed" : "Denied"}</strong> · ${escape(result.reason)}`;
  }

  function review() {
    const r = model.estimate(state);
    const {policy,networks,peers} = state;
    const row = (label,value) => `<dt>${label}</dt><dd>${value}</dd>`;
    return `<h2 id="step-heading">${escape(state.name)} · ID ${state.id}</h2>
      <p>${!r.connected.every(Boolean) ? "Check local backhaul for isolated towers." :
        !r.active ? "No active route between the networks. Check peering." :
        r.independent ? "Two active peering links use separate towers on both sides." :
        r.active === 1 ? "One link carries all traffic between networks." : "The links share a peering tower."}</p>
      <dl>
        ${networks.map(({count,id},i) => row(name(i)+" · "+id,count+" towers")).join("")}
        ${row("Total radios",r.radios)}
        ${row("Active peering links",r.active+" of "+peers.length)}
        ${row("DMs between networks",!policy.dm ? "Off" : r.active ? "Permitted" : "No route")}
        ${row("Roaming",policy.roaming ? r.visitors + " visitor seats" : "Off")}
        ${row("Multicast groups",!policy.groups ? "Local only" : !r.active ? "No route" : r.groups+" shared")}
        ${row("Blocked clients",policy.blocked.length)}
      </dl>
      <p class="aside">The base layout includes a second radio at each hub and peering tower. Each connected tower outside the hubs can serve one visiting client.</p>`;
  }

  function drawEditor() {
    if (planning) {
      editor.innerHTML = capacity();
      return;
    }
    editor.innerHTML = [region,backhaul,peering,rules,review][step]() + `
      <div class="actions">
        ${step ? '<button id="back">Back</button>' : ""}
        ${step < 4 ? `<button id="next" class="primary">${["Configure backhaul","Configure peering","Set policy","Review plan"][step]} ${arrow}</button>` :
          '<button id="reset">Start a new region</button>'}
      </div>`;
    if (step === 3) checkClient();
  }

  function draw(message, focusSelector) {
    const focused = document.activeElement;
    buttons.forEach((button, i) => {
      if (i === step) button.setAttribute("aria-current","step");
      else button.removeAttribute("aria-current");
    });
    drawMap();
    drawEditor();
    estimates();
    byId("hint").textContent = message || hint();
    const next = focusSelector && document.querySelector(focusSelector);
    if (next && !next.disabled) next.focus({preventScroll:true});
    else if (!focused.isConnected) (planning ? byId("target") : buttons[step]).focus({preventScroll:true});
  }

  function go(i) {
    step = i;
    start = null;
    draw();
    const editMap = i === 1 || i === 2;
    const target = editMap ? byId("steps") : editor;
    if (!editMap) {
      const heading = byId("step-heading");
      heading.tabIndex = -1;
      heading.focus({preventScroll:true});
    }
    if (target.getBoundingClientRect().top < 0 || target.getBoundingClientRect().top > innerHeight * .6) {
      target.scrollIntoView({block:"start"});
    }
  }
  buttons.forEach((button, i) => button.addEventListener("click",() => go(i)));

  function tower(id) {
    const side = Number(id[0] === "B");
    const n = Number(id[1]);
    let message = "";
    if (step !== 2) step = 1;
    if (!start) {
      if (step === 2 && state.peers.length === 2) message = "To change endpoints, remove a link in the Peering step first.";
      else start = {side,n};
    } else if (start.side === side && start.n === n) {
      start = null;
    } else if (start.side === side) {
      if (step === 2) start = {side,n};
      else {
        const other = start.n;
        model.toggleEdge(state,side,other,n);
        const on = state.networks[side].edges.some(edge => edge.includes(other) && edge.includes(n));
        message = `${tag(side,other)} to ${id} ${on ? "connected" : "removed"}.`;
        start = null;
      }
    } else {
      step = 2;
      const [a,b] = side ? [start.n,n] : [n,start.n];
      if (state.peers.some(([u,v]) => u === a && v === b)) message = "This peering link already exists.";
      else if (state.peers.length < 2) state.peers.push([a,b]);
      start = null;
    }
    draw(message,`[data-tower="${id}"]`);
  }

  function resize(i, count, selector) {
    start = null;
    model.resize(state,i,count);
    draw(`${state.networks[i].name} now has ${count} towers. ${hint()}`,selector);
  }
  byId("nodes").addEventListener("click",event => {
    const button = event.target.closest("button");
    if (button && planning) pick(button.dataset.link || button.dataset.tower);
    else if (button) tower(button.dataset.tower);
  });
  byId("routes").addEventListener("click", event => {
    if (planning && event.target.dataset.link) pick(event.target.dataset.link);
  });
  byId("districts").addEventListener("click",event => {
    const button = event.target.closest("button");
    if (!button) return;
    const i = Number(button.dataset.add);
    resize(i,state.networks[i].count+1,`[data-add="${i}"]`);
  });
  editor.addEventListener("input",event => {
    const field = event.target;
    const key = field.dataset.name;
    if (key !== undefined) {
      const owner = key === "region" ? state : state.networks[Number(key)];
      if (field.value.trim()) owner.name = field.value.trim();
      drawMap();
    }
    if (field.id === "client") {
      testClient = field.value;
      checkClient();
    }
  });
  editor.addEventListener("change",event => {
    const field = event.target;
    if (field.id === "profile" || field.id === "target") {
      if (field.id === "target") selected = field.value;
      else state.profile = field.value;
      draw("", "#" + field.id);
      return;
    }
    const key = field.dataset.name;
    if (key !== undefined) {
      field.value = key === "region" ? state.name : state.networks[Number(key)].name;
    } else if (field.dataset.count !== undefined) {
      const i = Number(field.dataset.count);
      resize(i,Number(field.value),`[data-count="${i}"]`);
    } else if (step === 3) {
      if (field.id === "request") testAction = field.value;
      if (field.id === "groups") state.policy.groups = Number(field.value);
      if (field.id === "dm" || field.id === "roaming") state.policy[field.id] = field.checked;
      checkClient();
      estimates();
    }
  });

  editor.addEventListener("click",event => {
    const button = event.target.closest("button");
    if (!button) return;
    const {id,dataset:d} = button;
    if (planning) {
      if (d.select) {
        if (button.classList.contains("suggested")) state.radios[d.select] = model.units(state,d.select) + 1;
        return pick(d.select);
      }
      if (d.size) state.radios[selected] = Number(d.size);
      if (id === "base") state.radios = {};
      draw("", d.size ? `[data-size="${d.size}"]` : "#target");
      return;
    }
    if (id === "next") return go(step+1);
    if (id === "back") return go(step-1);
    if (id === "reset") {
      if (window.confirm("Discard this plan and start a new region?")) {
        state = model.create();
        selected = "A1";
        testClient = "34/1207";
        testAction = "dm";
        go(0);
      }
      return;
    }
    start = null;
    let selector;
    if (d.removeEdge !== undefined) {
      const [i,j] = d.removeEdge.split("-").map(Number);
      model.toggleEdge(state,i,...state.networks[i].edges[j]);
    } else if (d.pair !== undefined) {
      state.peers.push(suggestPair());
      selector = state.peers.length === 1 ? "[data-pair]" : "#next";
    } else if (d.unpair !== undefined) {
      const index = Number(d.unpair);
      state.peers.splice(index,1);
      model.prune(state);
      if (state.down != null) state.down = state.down === index ? null : 0;
      selector = "[data-pair]";
    } else if (d.cut !== undefined) {
      const index = Number(d.cut);
      state.down = state.down === index ? null : index;
      selector = `[data-cut="${index}"]`;
    } else if (id === "block") {
      state.policy.blocked.push(model.client(testClient));
      selector = `[data-allow="${state.policy.blocked.length-1}"]`;
    } else if (d.allow !== undefined) {
      state.policy.blocked.splice(Number(d.allow),1);
      selector = "#client";
    }
    draw("",selector);
  });
  editor.addEventListener("click", event => {
    if (event.target.id === "add-peer") step = 2;
  });
  window.addEventListener("hashchange", () => {
    if (!["#capacity","#design",""].includes(location.hash)) return;
    planning = location.hash === "#capacity";
    if (planning && state.peers.length && selected === "A1") {
      const [a,b] = state.peers[0];
      selected = "A" + a + "-B" + b;
    }
    start = null;
    layout();
    draw();
    window.scrollTo(0,0);
  });
  layout();
  draw();
})();
