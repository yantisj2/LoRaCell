// Copyright (c) 2026 Jonathan Yantis. MIT.
"use strict";

const el = id => document.getElementById(id);
const value = id => el(id).value;
const html = (id, contents) => { el(id).innerHTML = contents; };
const count = n => n == null ? "—" : n.toLocaleString("en-US");
const pct = n => n == null ? "—" : n.toFixed(2) + "%";
const rate = (n, d) => d ? 100 * n / d : null;
const ratio = (n, d) => `${count(n)} / ${count(d)}`;
const loads = {
  event: "Four events", field: "Field", busy: "Busy", solo: "One event",
  sensors: "Sensor heavy", coastal: "Coastal"
};
const plans = {
  lean: "One rotating feeder lane per high site.",
  split: "Two rotating feeder lanes per high site.",
  reserved: "One feeder lane reserved for each town. The other serves four quiet sites.",
  wide: "Three rotating feeder lanes per high site.",
  town: "Each town gets a second radio. High sites rotate two feeder lanes.",
  fringe: "Split plus a second radio at each district’s weakest site.",
  mixed: "Split plus a second radio at each town and each district’s weakest site.",
  dual: "Split plus a second radio at all 20 extensions.",
  focus: "Split with one feeder lane reserved in the district hosting the event.",
  one: "Split plus a second radio at the lone event site."
};
const modes = {
  base: "Shared access and backbone slots.",
  phase: "Retime the backbone and SF9 feeder slots.",
  access: "Add two high-site access windows.",
  chain: "Retime the links and add two high-site access windows.",
  third: "Retimed links, extra access windows and an early SF9 exchange.",
  sync: "Move the final high-site downlink to 9.28 s using Third where available or Chain otherwise.",
  open: "Third without reserved access slots for extension clients.",
  pace: "Third with recent weak-client leases retained.",
  relay: "Third with two more SF9 exchanges.",
  pulse: "Relay with recent weak-client leases retained."
};
const metrics = {
  ten: ["Within 10 s", "Elapsed time starts when a message is generated. It can arrive across a beat boundary and still count."],
  same: ["Same beat", "Generation and arrival must fall in the same fixed ten-second window. This is stricter than ten seconds of elapsed time."],
  minute: ["Within 60 s", "Arrival must fall within one minute of message generation."],
  ok: ["By close", "Arrival must precede the one-hour conversation deadline."],
  proof10: ["Receipt ≤10 s", "The sender must receive confirmation within ten seconds of message generation."],
  proof60: ["Receipt ≤60 s", "The sender must receive confirmation within one minute of message generation."],
  proof: ["Receipt by close", "The sender must receive confirmation before the conversation closes."]
};
const title = word => word[0].toUpperCase() + word.slice(1);
const model = r => ({loracell: "LoRaCell", meshcore: "MeshCore", meshtastic: "Meshtastic"})[r.network];
const preset = r => ({us: "US", longfast: "LongFast", mediumfast: "MediumFast"})[r.mode] || title(r.mode);
const nameOf = r => `${model(r)} · ${preset(r)}`;
const series = r => r.mode === "base" ? "base" : r.network;
const field = scope => `${scope}_${value("metric")}_pct`;
const trials = row => row.trials.map(i => study.trials[i]);

function options(id, pairs, preferred) {
  const select = el(id);
  const previous = select.value;
  select.replaceChildren(...pairs.map(([key, label]) => new Option(label, key)));
  const keys = pairs.map(p => p[0]);
  select.value = [previous, preferred].find(x => keys.includes(x)) || keys[0];
  select.disabled = keys.length === 1;
}

function table(headers, data, caption) {
  const body = data.map(([row, ...cells]) =>
    `<tr><th scope="row">${row}</th>${cells.map(c => `<td>${c}</td>`).join("")}</tr>`).join("");
  return `<p class="caption">${caption}</p><div class="scroll" tabindex="0" role="region" aria-label="${caption}">
    <table aria-label="${caption}">
      <thead><tr>${headers.map(c => `<th scope="col">${c}</th>`).join("")}</tr></thead>
      <tbody>${body}</tbody>
    </table></div>`;
}

const layouts = {
  star: [[0,1],[0,2],[0,3]],
  line: [[0,1],[1,2],[2,3]],
  ring: [[0,1],[1,2],[2,3],[3,0]],
  mesh: [[0,1],[1,2],[2,3],[3,0],[0,2],[1,3]]
};

// Coordinates are schematic. Each hub has one town followed by four quiet sites.
const routes = {
  star: {
    name: "Mountaintop", icon: [[22,14],[7,5],[37,5],[22,28]],
    description: "Hub 0 on the summit connects the other three hubs.",
    pilot: "For a mountaintop network, try a DM between two valleys. It has to go through the summit at hub 0. Include volunteers on both sides of the ridge.",
    hubs: [[210,103],[63,86],[357,86],[210,203]],
    sites: [
      [[210,26],[157,50],[263,50],[156,143],[264,143]],
      [[65,23],[18,48],[13,113],[49,155],[104,133]],
      [[355,23],[402,48],[407,113],[371,155],[316,133]],
      [[115,199],[153,233],[206,242],[267,233],[305,199]]
    ]
  },
  line: {
    name: "Valley", icon: [[4,21],[16,17],[28,13],[40,9]],
    description: "Four hubs follow the valley. End to end takes three hub links.",
    pilot: "Along a valley, check a short hop between neighbors and a DM from one end to the other. Hubs 1 and 2 must both forward the longer trip.",
    hubs: [[54,124],[158,124],[262,124],[366,124]],
    sites: [54,158,262,366].map((x,i) => [
      [x,i%2 ? 220 : 28],[x-37,62],[x+37,62],[x-37,186],[x+37,186]
    ])
  },
  ring: {
    name: "Linked towns", icon: [[8,5],[36,5],[36,27],[8,27]],
    description: "Each hub connects to two neighbors, forming a loop between towns.",
    pilot: "For linked towns, start with two neighbors. Then send across the loop and ask listeners in every town to record the same announcement.",
    hubs: [[117,75],[303,75],[303,177],[117,177]],
    sites: [
      [[40,45],[96,15],[155,19],[186,44],[27,97]],
      [[380,45],[324,15],[265,19],[234,44],[393,97]],
      [[380,207],[324,237],[265,233],[234,208],[393,155]],
      [[40,207],[96,237],[155,233],[186,208],[27,155]]
    ]
  }
};

// Fine contour lines give the schematic the PToB atlas backdrop. They carry no RF data.
function contours() {
  return Array.from({length: 19}, (_,i) => {
    const points = [];
    for (let x = 0; x <= 420; x += 5) {
      const u = x + 1.2*i;
      const ridge = 17*Math.cos(u/47) + 8*Math.sin(u/14) + 2*Math.cos(u/4);
      const height = (64 + ridge) * (1-i/19);
      points.push(x + "," + Math.round(254-height));
    }
    return `<polyline points="${points.join(" ")}"/>`;
  }).join("");
}
const terrain = contours();

function diagram(graph, cut = false, plan = "", fleet = false, hotspot = false) {
  const {hubs, sites} = routes[graph] || routes.ring;
  const hubCount = {range:1,range4:2,faster:3,expanded:5}[plan];
  const links = layouts[graph].map(([a,b]) => {
    const path = `d="M${hubs[a]} L${hubs[b]}"`;
    if (!cut || a !== 0 || b !== 1) return `<path class="path" ${path}/>`;
    const mid = hubs[0].map((n,i) => (n+hubs[1][i])/2);
    return `<path class="broken" ${path}/><path class="break" transform="translate(${mid})" d="M-8 -8l16 16m-16 0 16-16"/>`;
  });
  const nodes = hubs.map((hub,i) => {
    const extra = plan === "faster" || plan === "town" || plan === "expanded" || (plan === "one" && i === 0);
    const extensions = sites[i].map((site,j) => {
      const line = `<path class="branch${!j && extra ? " second" : ""}" d="M${hub} L${site}"/>`;
      if (j) return line + `<circle class="quiet" cx="${site[0]}" cy="${site[1]}" r="8"/>`;
      return line + `<g transform="translate(${site})">
        ${hotspot && i===0 ? '<title>Busiest town</title><circle class="hotspot" r="28"/>' : ""}
        ${extra ? '<rect class="upgrade" x="-22" y="-22" width="44" height="44" rx="6"/>' : ""}
        <rect class="town" x="-15" y="-15" width="30" height="30" rx="3"/>
        <text y="6">${plan==="expanded" ? 3 : extra ? 2 : 1}</text></g>`;
    });
    return extensions.join("") + `<g transform="translate(${hub})">
      <circle class="hub" r="21"/><text y="6">${fleet ? hubCount : i}</text></g>`;
  });
  const upgrades = {faster:"Two radios per town.",town: "Two radios per town.", one: "Two radios in the town at hub 0.", expanded:"Three radios per town."}[plan];
  return `<svg viewBox="0 0 420 252" role="img" aria-label="${graph} backbone with four hubs, each serving one town and four quiet sites. ${cut ? "Link 0 to 1 is cut." : "All links intact."} ${upgrades || "One radio per town."} ${fleet ? hubCount+" per hub, one per quiet site." : ""}">
    <g class="contours" aria-hidden="true">${terrain}</g>
    ${links.join("")}${nodes.join("")}
    </svg>
    <div class="key"><span>4 hubs</span><span>4 towns</span><span>16 quiet sites</span></div>`;
}

function graphIcon(graph) {
  const points = routes[graph]?.icon || routes.ring.icon;
  const paths = layouts[graph].map(([a,b]) => `<path d="M${points[a]}L${points[b]}"/>`);
  const nodes = points.map(([x,y]) => `<circle cx="${x}" cy="${y}" r="3.7"/>`);
  return `<svg aria-hidden="true" viewBox="0 0 44 32">${paths.join("")}${nodes.join("")}</svg>`;
}

function choices(id, pairs, selected, render = showStory) {
  html(id, pairs.map(([key,label]) =>
    `<label><input type="radio" name="${id}" value="${key}" ${key === selected ? "checked" : ""}><span>${label}</span></label>`
  ).join(""));
  el(id).addEventListener("change", render);
}

const scenarios = [["field","Everyday"],["solo","One busy town"],["event","Four busy towns"],["plus","Busy region"]];
const hourly = (row,key) => count(Math.round(row[key]/row.hours));

const fleetNames = {range:"LoRaCell · 24",range4:"LoRaCell · 28",faster:"LoRaCell · 36",
  expanded:"LoRaCell · 48",us:"MeshCore US",mediumfast:"Meshtastic MediumFast",longfast:"Meshtastic LongFast"};
const fleetNotes = {
  range:"Each hub shares one radio between clients, nearby sites and the backbone.",
  range4:"Each hub gets a second radio. Towns still use one radio each.",
  faster:"Each hub has three radios. Towns dedicate a second radio to backhaul and keep one for clients.",
  expanded:"Each hub has five radios. Each town has three, with two downlinks for private messages."
};
const service=study.service.map(r=>({...r,mode:r.plan,passes:r.passed,
  local_proof:r.lag_local_proof,remote_proof:r.lag_remote_proof,
  ...Object.fromEntries(Object.entries({
    all_verified:["all_verified","all_planned"],all_delivered:["all_delivered","all_planned"],
    regional60:["regional60","regional_wanted"],local_proof:["lag_local_proof","lag_local_n"],
    remote_proof:["lag_remote_proof","lag_remote_n"],local_ten:["lag_local_ten","lag_local_n"],
    remote_ten:["lag_remote_ten","lag_remote_n"],landed:["landed","samples"],
    all_proof60:["proof60","all_planned"],return6:["return6","dialogs"]
  }).map(([key,[a,b]])=>[key+"_pct",rate(r[a],r[b])]))
}));
const fleet=service.filter(r=>r.policy==="service");
const shifting=fleet.filter(r=>r.traffic==="dynamic");
const mainLoads=["eighth","event","plus"].map(load=>[load,hourly(shifting.find(r=>r.load===load),"all_planned")]);

const selected = id => el(id).querySelector(":checked").value;

const deadlines = {10:"10 s",60:"1 min",180:"3 min",600:"10 min"};
const outcomes = {
  listeners:["Group listeners","regional_wanted","First reception across all intended listeners"],
  everyone:["All 103","posts","Posts heard by everyone in the group"],
  dm:["DM arrived","all_planned","Planned DMs that reached the recipient"],
  proof:["DM confirmed","all_planned","Planned DMs with a receipt back at the sender"]
};
const deliveryNames = fleetNames;

function poolDelivery(data,plan,load) {
  const rows=data.filter(r=>r.load===load && r.plan===plan);
  if (rows.length!==3) throw Error("Missing layout for "+plan);
  const pooled={};
  for (const key of Object.keys(rows[0])) {
    if (typeof rows[0][key]==="number") pooled[key]=rows.reduce((n,r)=>n+r[key],0);
  }
  return {...pooled,rows,plan};
}

function showDelivery() {
  const load=selected("deliveryLoad"), clock=selected("deliveryClock"), metric=selected("deliveryMetric");
  const [,den,caption]=outcomes[metric];
  const plans=Object.keys(fleetNames);
  const rows=plans.map(plan=>poolDelivery(shifting,plan,load));
  const focus=rows.find(r=>r.plan===(load==="eighth"?"range":"range4"));
  const timely=metric+clock, final=metric+"3600";
  html("deliveryLead",`<b>${deliveryNames[focus.plan]}</b> · ${caption.toLowerCase()} rose from
    <b>${pct(rate(focus[timely],focus[den]))}</b> by ${deadlines[clock]} to
    <b>${pct(rate(focus[final],focus[den]))}</b> by close. ${count(focus[den]-focus[final])} of ${count(focus[den])} missed the final deadline.`);
  html("deliveryChart",`<div class="deadlineRow deadlineHeader"><span>${caption}</span>
    <span>By ${deadlines[clock]}</span><span>By 1 h</span><span>Missed</span></div>`+
    rows.map(r=>{
      const first=rate(r[timely],r[den]), last=rate(r[final],r[den]);
      return `<div class="deadlineRow" data-plan="${r.plan}">
        <span>${deliveryNames[r.plan]}</span>
        <span class="deadlineBar" aria-hidden="true"><i style="width:${first}%"></i><i style="width:${last-first}%"></i></span>
        <span>${pct(first)}</span><b>${pct(last)}</b><span>${pct(100-last)}</span></div>`;
    }).join(""));
  html("deliveryNote",`Dark green shows success by ${deadlines[clock]}. Light green shows later arrivals by close. Gray shows what was still missing. Each row pools ${count(focus.posts)} group posts and ${count(focus.all_planned)} planned DMs. Numbers at left are LoRaCell radio counts. Each other network has 24 repeaters.`);
  html("deliveryCounts",table(["Network","By "+deadlines[clock],"By close","Total","Posts reaching ≥98","All 103","All six DMs confirmed","Readings collected"],
    rows.map(r=>[deliveryNames[r.plan],count(r[timely]),count(r[final]),count(r[den]),
      ratio(r.reach953600,r.posts),ratio(r.everyone3600,r.posts),ratio(r.return6,r.dialogs),pct(rate(r.landed,r.samples))]),
    caption+" · group completeness and conversations use the full hour"));
}

function initRecovery() {
  choices("recoveryLoad",mainLoads,"plus",showRecovery);
  choices("recoveryGraph",[["all","All"],["star","Mountaintop"],["line","Valley"],["ring","Linked towns"]],"all",showRecovery);
  showRecovery();
  choices("restartSites",[["safe_eight","Eight sites"],["safe_pair","Two sites"]],"safe_eight",showRestart);
  showRestart();
}

function showRestart() {
  const rows=study.restart.filter(r=>r.panel===selected("restartSites"));
  const [base,,reserved]=rows;
  const names=["Protected restart","Staggered query","One reserved retry","Reserved + query","Two reserved + query"];
  const fraction=(r,k,n="pending_n")=>pct(rate(r[k],r[n]));
  html("restartLead",`Of <b>${count(base.pending_n)} pending DMs</b>, a reserved retry raised three-minute confirmations from <b>${fraction(base,"pending_180")}</b> to <b>${fraction(reserved,"pending_180")}</b>. By conversation close, ${count(reserved.pending_n-reserved.pending_ok)} still lacked a receipt.`);
  html("restartTable",table(["Recovery policy","3 min","5 min","By close","Receipts in 3 min"],
    rows.map((r,i)=>[names[i],fraction(r,"pending_180"),fraction(r,"first_300"),fraction(r,"pending_ok"),ratio(r.pending_180,r.pending_n)]),
    `${base.runs} paired restarts per policy · time starts at power loss · conversation closes an hour after the first DM`));
  html("restartTradeoff",`In the first three minutes, ${ratio(reserved.early_new_10,reserved.early_new)} new DMs arrived within ten seconds with one reserved retry, versus ${ratio(base.early_new_10,base.early_new)} with the protected restart alone. A successful delivery lets the next person reply, so the number submitted can change.`);
  html("restartTraffic",table(["Policy","Planned DMs confirmed","Readings","Critical reports","Group ≤60 s"],
    rows.map((r,i)=>[names[i],fraction(r,"opened_proof","opened_n"),fraction(r,"cut_landed","cut_samples"),
      ratio(r.cut_alarm_ok,r.cut_alarms),fraction(r,"cut_region60","cut_listeners")]),"Traffic generated during the 15-minute incident · planned DMs include blocked replies"));
}

function showRecovery(){
  const graph=selected("recoveryGraph"), load=selected("recoveryLoad");
  const data=service.filter(r=>r.traffic==="dynamic" && r.load===load && (graph==="all" || r.graph===graph));
  const rows=["range","range4"].flatMap(plan=>["control","service"].map(policy=>{
    const matches=data.filter(r=>r.plan===plan && r.policy===policy);
    const total={label:matches[0].radios+(policy==="service"?" · Recovery":" · Standard")};
    for(const k in matches[0]) if(typeof matches[0][k]==="number") total[k]=matches.reduce((a,r)=>a+r[k],0);
    return total;
  }));
  const [,a,,b]=rows;
  const f=(r,k,n="all_planned")=>pct(rate(r[k],r[n]));
  html("recoveryLead",`With recovery, <b>24 radios</b> confirmed <b>${f(a,"all_verified")}</b> and <b>28 radios</b> confirmed <b>${f(b,"all_verified")}</b> of ${count(a.all_planned)} planned DMs. The four extra radios went to the hubs.`);
  html("recoverySummary",table(["Radios and policy","DM in 10 s","Confirmed","Runs ≥99%","All six confirmed","Sensors"],
    rows.map(r=>[r.label,f(r,"dm10"),f(r,"all_verified"),ratio(r.passed,r.hours/2),f(r,"return6","dialogs"),f(r,"landed","samples")]),
    "Same traffic, radio placement and conversation deadlines within each pair"));
  html("recoveryGroups",table(["Radios and policy","10 s","1 min","3 min","10 min","1 hour"],
    rows.map(r=>[r.label,...[10,60,180,600,3600].map(s=>f(r,"listeners"+s,"regional_wanted"))]),
    "First reception across "+count(a.regional_wanted)+" listener opportunities per row · 103 per post"));
  html("recoveryChecks",table(["Radios and policy","Receipts / planned","Readings / sent","Critical sensors"],
    rows.map(r=>[r.label,ratio(r.all_verified,r.all_planned),ratio(r.landed,r.samples),ratio(r.alarm_done,r.alarm_n)]),
    "Counts across the selected runs"));
}

function initDelivery(){
  choices("deliveryLoad",mainLoads,"eighth",showDelivery);
  choices("deliveryClock",Object.entries(deadlines),"60",showDelivery);
  choices("deliveryMetric",Object.entries(outcomes).map(([k,[label]])=>[k,label]),"listeners",showDelivery);
  showDelivery();
  const rows=Object.keys(fleetNotes).map(p=>poolDelivery(shifting,p,"plus"));
  const r=rows[1];
  html("deliveryVerdict",`At ${hourly(r,"all_planned")} DMs/h the four extra hub radios cleared 99% in <b>${ratio(r.passed,r.hours/2)} runs</b>. Of ${count(r.all_planned-r.all_verified)} missing confirmations, ${count(r.all_planned-r.submitted)} planned turns never reached submission, ${count(r.submitted-r.all_delivered)} missed delivery and ${count(r.all_delivered-r.all_verified)} arrived without a receipt.`);
  const after=study.order.find(x=>x.plan===r.plan);
  html("repairOrder",`<b>Does retry order matter?</b> Two requests to repair the same DM can tie. When we served the oldest transmission first, the 28-radio layout confirmed ${pct(rate(after.verified,after.planned))} overall and reached 99% in ${ratio(after.passed,after.n)} runs. A small shift can move a run across the threshold. <a href="loracell-repair-order.csv" download>Paired results (CSV)</a>`);
  html("deliveryChecks",table(["Radios",...Object.values(routes).map(r=>r.name),"Total","Lowest run","Runs ≥99%","Group ≤60 s"],
    rows.map(r=>[fleetNames[r.plan],...Object.keys(routes).map(g=>pct(r.rows.find(t=>t.graph===g).all_verified_pct)),
      pct(rate(r.all_verified,r.all_planned)),pct(Math.min(...r.rows.map(t=>t.low))),ratio(r.passed,r.hours/2),pct(rate(r.regional60,r.regional_wanted))]),
    "Busy regional demand · pooled receipts by conversation close"));
}

function initFleet() {
  choices("fleetGraph",Object.entries(routes).map(([k,r])=>[k,graphIcon(k)+r.name]),"star",showFleet);
  choices("fleetRadios",Object.keys(fleetNotes).map(k=>[k,fleetNames[k].split(" · ")[1]+" radios"]),"range",showFleet);
  choices("fleetMix",[["dynamic","Shifting demand"],["steady","Four busy towns"]],"dynamic",showFleet);
  el("fleetLoad").addEventListener("change",showFleet);
  showFleet();
}

function showFleet() {
  const graph=selected("fleetGraph"), plan=selected("fleetRadios"), mix=selected("fleetMix");
  const dynamic=mix==="dynamic";
  const panel=fleet.filter(r=>r.graph===graph && r.traffic===mix);
  const levels=panel.filter(r=>r.plan==="range").sort((a,b)=>a.all_planned-b.all_planned);
  options("fleetLoad",levels.map(r=>[r.load,hourly(r,"all_planned")+" DMs/h"]),"event");
  const rows=Object.fromEntries(panel.filter(r=>r.load===value("fleetLoad")).map(r=>[r.plan,r]));
  const r=rows[plan], all=Object.keys(fleetNames).map(k=>rows[k]).filter(Boolean);
  const names=["Delivered/h","Confirmed/h","Group in 1 min"];
  const delta=Math.round(r.all_verified/r.hours)-Math.round(rows.range.all_verified/r.hours);
  const lead=plan==="range" ? `With a second radio at each hub, LoRaCell confirmed ${hourly(rows.range4,"all_verified")} per hour (${pct(rows.range4.all_verified_pct)}).` :
    delta===0?"The same hourly count as 24 radios after rounding.":`That’s ${count(Math.abs(delta))} ${delta>0?"more":"fewer"} per hour than with 24 radios.`;
  html("fleetLead",`<b>LoRaCell confirmed ${hourly(r,"all_verified")} of ${hourly(r,"all_planned")} DMs per hour</b> (${pct(r.all_verified_pct)}). ${lead}`);
  const perHour=k=>count(Math.round(2*r[k]/r.hours));
  html("fleetSummary",dynamic ? `<strong>${perHour("calm")} → ${perHour("busy")} DMs</strong> from the first hour to the second` :
    `<strong>${hourly(r,"all_planned")} DMs/h</strong> across 24 sites with four equally busy towns`);
  html("fleetChart",`<div class="axis"><span>Simulation</span>${names.map(n=>`<span>${n}</span>`).join("")}</div>`+
    [r,rows.us,rows.mediumfast,rows.longfast].map(t=>{
      const network=t===r?"loracell":t.plan==="us"?"meshcore":"meshtastic";
      return `<div class="series ${network}" data-plan="${t.plan}">
        <div><strong>${model({network})}</strong><small>${t===r?"QK-TDMA":preset({mode:t.plan})} · ${t.radios} radios</small></div>
        <div><span class="narrow">${names[0]}</span><b>${hourly(t,"all_delivered")}</b><strong class="delivered">${pct(t.all_delivered_pct)}</strong></div>
        <div><span class="narrow">${names[1]}</span><b>${hourly(t,"all_verified")}</b>${bar(t.all_verified_pct)}</div>
        <div><span class="narrow">${names[2]}</span><b>${Math.round(103*t.regional60/t.regional_wanted)} of 103</b>${bar(t.regional60_pct)}</div>
      </div>`;
    }).join(""));
  html("fleetTitle",`LoRaCell · ${r.radios} radios`);
  html("fleetMap",diagram(graph,false,plan,true,dynamic));
  html("fleetBudget",`<b>Numbers show radios per site.</b> ${dynamic?"The dashed circle marks the busiest town. ":""}${fleetNotes[plan]} The 16 small dots each keep one radio.`);
  const split=(t,k)=>pct(rate(t[k+"_ok"],t[k]));
  const other=fleet.find(t=>t.load===r.load && t.graph===graph && t.plan===plan && t.traffic!==mix);
  html("fleetFinding",(dynamic ?
    `<b>One town accounts for ${pct(rate(r.hot,r.all_planned))} of planned DMs.</b> With ${r.radios} radios LoRaCell confirms ${split(r,"hot")} there and ${split(r,"rest")} across the other 23 sites. ${r.passes} of 4 runs reach 99% overall. ` :
    `<b>With ${r.radios} radios</b> LoRaCell confirms ${pct(r.local_proof_pct)} of local DMs and ${pct(r.remote_proof_pct)} between sites. `)+
    `With ${dynamic?"four busy towns":"shifting demand"} the same radios confirmed <b>${pct(other.all_verified_pct)}</b>. `+
    `Across the region, the 24, 28, 36 and 48 radio layouts confirm <b>${[rows.range,rows.range4,rows.faster,rows.expanded].map(t=>pct(t.all_verified_pct)).join(" → ")}</b>.`);
  const label=t=>t===r?`<b>${fleetNames[t.plan]}</b>`:fleetNames[t.plan];
  html("fleetRows",table(["Network","Confirmed/h","Confirmed","Receipt ≤60 s","All six confirmed","Sensors collected"],
    all.map(t=>[label(t),hourly(t,"all_verified"),pct(t.all_verified_pct),pct(t.all_proof60_pct),pct(t.return6_pct),pct(t.landed_pct)]),
    `${routes[graph].name} · ${hourly(r,"all_planned")} planned DMs and 8,320 routine sensor readings per hour`)+
    (dynamic ? table(["Network","First hour","Second hour","Busiest town","Other sites","Lowest run","Runs ≥99%"],
      all.map(t=>[label(t),...["calm","busy","hot","rest"].map(k=>split(t,k)),pct(t.low),t.passes+" of 4"]),
      `Confirmed by close · ${count(r.calm)} and ${count(r.busy)} planned DMs by hour, ${count(r.hot)} and ${count(r.rest)} by area across four runs`) : "")+
    table(["Network","Local ≤10 s","Between sites ≤10 s","Local confirmed","Between sites confirmed","Receipts / planned"],
      all.map(t=>[label(t),pct(t.local_ten_pct),pct(t.remote_ten_pct),pct(t.local_proof_pct),pct(t.remote_proof_pct),ratio(t.all_verified,t.all_planned)]),
      "DM arrival within ten seconds and confirmation by close across four runs")+
    table(["DMs/h",...Object.keys(fleetNames).map(k=>fleetNames[k])],levels.map(level=>{
      const set=panel.filter(t=>t.load===level.load);
      return [hourly(level,"all_planned"),...Object.keys(fleetNames).map(k=>pct(set.find(t=>t.plan===k)?.all_verified_pct))];
    }),"Share of planned DMs confirmed at each load"));
}

function scaling(graph, models) {
  const headings = models.map(t => t.network === "loracell" ? "LoRaCell" : nameOf(t));
  const data = scenarios.map(([key,label]) => {
    const rows = study.stories.filter(t => t.graph === graph && t.load === key);
    const rates = models.map(m => hourly(rows.find(t => m.network==="loracell" ? t.network==="loracell" : t.mode===m.mode), "all_verified"));
    return [label, hourly(rows[0],"all_planned"), ...rates];
  });
  return table(["Scenario","Planned",...headings], data,
    `${routes[graph].name} · confirmed DMs per hour with 32, 33, 36 and 36 LoRaCell radios respectively, versus 24 for each mesh`);
}

function showStory() {
  const graph = el("topology").querySelector(":checked").value;
  const load = el("demand").querySelector(":checked").value;
  el("stressGraph").querySelector(`[value="${graph}"]`).checked = true;
  if (load==="plus") el("stressLoad").value="plus";
  showLimits();
  const rows = study.stories.filter(r => r.load === load && r.graph === graph);
  const r = rows.find(row => row.network === "loracell");
  const planned = hourly(r,"all_planned");
  const audience = r.regional_wanted / r.regional_posts;
  const core = rows.find(row => row.network === "meshcore");
  html("lead", `<a href="#storySummary">LoRaCell confirmed ${hourly(r,"all_verified")} DMs per hour</a> in this simulation. MeshCore confirmed ${hourly(core,"all_verified")} on ${r.radios-core.radios} fewer radios.`);
  const names = ["Delivered/h", "Confirmed/h", "Group in 1 min"];
  html("storySummary", `<strong>${planned} planned DMs</strong> and ${hourly(r, "regional_posts")} regional posts per hour`);
  html("storyChart", `<div class="axis"><span>Simulation</span>${names.map(n => `<span>${n}</span>`).join("")}</div>` +
    rows.map(item => `<div class="series ${series(item)}" data-mode="${item.mode}">
      <div><strong>${model(item)}</strong><small>${item.network === "loracell" ? "QK-TDMA" : preset(item)} · ${item.radios} radios</small></div>
      <div><span class="narrow">${names[0]}</span><b>${hourly(item,"all_delivered")}</b><strong class="delivered">${pct(item.all_delivered_pct)}</strong></div>
      <div><span class="narrow">${names[1]}</span><b>${hourly(item,"all_verified")}</b>${bar(item.all_verified_pct)}</div>
      <div><span class="narrow">${names[2]}</span><b>${Math.round(item.regional60/item.regional_posts)} of ${audience}</b>${bar(item.regional60_pct)}</div>
    </div>`).join(""));
  const extra = {
    split: "Each town uses one radio for both clients and its hub link.",
    one: "The busy town at hub 0 gets a second radio for its hub link.",
    town: "All four towns get a second radio for their hub links."
  };
  html("routeName", `LoRaCell · ${r.radios} site radios`);
  html("storyMap", diagram(graph,false,r.plan));
  html("budget", `${routes[graph].description} Each hub has three radios. Quiet sites have one each.
    <b>Squares show radios per town.</b> ${extra[r.plan]} ${load==="plus"?"Town clients get three chances to send per ten seconds, with selective repeats on the downlink.":""}`);
  html("pilotRoute", routes[graph].pilot);
  html("tradeoff", `<b>The trade-off.</b> LoRaCell uses ${r.radios-24} extra radios across the same 24 sites. The mesh models assume every local pair can use a direct link. <a href="#peerDetail">Check that assumption</a>. Within ten seconds, MeshCore delivered ${pct(core.local_ten_pct)} of local DMs and LoRaCell delivered ${pct(r.local_ten_pct)}. These simulations predict neither field coverage nor firmware performance.`);
  const label = item => item.network === "loracell" ? model(item) : nameOf(item);
  html("storyCounts", scaling(graph, rows) +
    `<p>Compare messages people exchange across the region. A repeater’s packet counter can include retries and several forwards of one message.</p>
    <p>Each network had ${r.hours} scored hours across ${r.trials.length} trials. Random conversation starts shift the planned rate slightly from the ${count(r.target_h)} messages per hour target. Rates round to whole messages. Each conversation plans six messages. A missed message blocks later replies before submission. An unconfirmed DM was submitted but lacks a receipt. It may have arrived.</p>` +
    table(["Network","Planned/h","Submitted/h","Delivered/h","Confirmed/h","Confirmed per radio/h"],
      rows.map(t => [label(t),planned,hourly(t,"submitted"),hourly(t,"all_delivered"),hourly(t,"all_verified"),(t.all_verified/t.hours/t.radios).toFixed(2)]),
      "Average private messages per hour across all sites") +
    table(["Network","Planned","Blocked","Undelivered","Delivered without receipt","Confirmed by close"],
      rows.map(t => [label(t),count(t.all_planned),count(t.all_planned-t.submitted),count(t.submitted-t.all_delivered),count(t.all_delivered-t.all_verified),count(t.all_verified)]),
      "Outcomes for planned DMs · undelivered counts only submitted messages") +
    table(["Network","All confirmed in 1 min","Local in 10 s","Between sites in 10 s","Local confirmed","Between sites confirmed"],
      rows.map(t => [label(t),pct(t.all_proof60_pct),pct(t.local_ten_pct),pct(t.remote_ten_pct),pct(t.local_proof_pct),pct(t.remote_proof_pct)]),
      `DM delivery and receipts by close · ${count(r.local_n)} local and ${count(r.remote_n)} between sites`) +
    table(["Network","Intended","Heard in 10 s","Heard in 1 min","Heard by expiry","Final reach"],
      rows.map(t => [label(t),count(t.regional_wanted),count(t.regional10),count(t.regional60),count(t.regional_heard),pct(t.regional_heard_pct)]),
      `${count(r.regional_posts)} regional posts · one copy per intended listener per post · expiry after one hour`) + copiesTable(rows));
  html("storySeeds", table(["Network","Seed","DM receipts / planned","Confirmed","Heard in 1 min / intended","Group reach in 1 min"],
    rows.flatMap(row => row.trials.map(i => {
      const t = study.storyTrials[i];
      return [label(row),t.seeds,ratio(t.all_verified,t.all_planned),pct(t.all_verified_pct),ratio(t.regional60,t.regional_wanted),pct(t.regional60_pct)];
    })), "Each seed gives one matched trial per network"));
}

function bar(n) {
  return `<span class="bar"><span class="track"><i style="width:${n ?? 0}%"></i></span><strong>${pct(n)}</strong></span>`;
}

function loadPlans() {
  const rows = study.runs.filter(r => r.load === value("load") && r.network === "loracell");
  const names = [...new Map(rows.map(r => [r.plan, title(r.plan)]))];
  options("plan", names, "town");
  loadModes();
}

function loadModes() {
  const rows = study.runs.filter(r => r.load === value("load") && r.plan === value("plan"));
  options("mode", rows.map(r => [r.mode, title(r.mode)]), rows.some(r => r.mode === "third") ? "third" : "chain");
  compare();
}

let current;
function compare() {
  const rows = study.runs.filter(r => r.load === value("load"));
  const selected = rows.find(r => r.plan === value("plan") && r.mode === value("mode"));
  const base = rows.find(r => r.plan === value("plan") && r.mode === "base");
  current = [...new Set([selected, base, ...rows.filter(r => r.network !== "loracell")].filter(Boolean))];
  const r = selected;
  html("summary", `<strong>${count(r.target_h)} planned messages/h</strong> · ${count(r.clients)} clients · ${r.trials.length} seed${r.trials.length === 1 ? "" : "s"}`);
  html("chart", `<div class="axis"><span>Network</span><span>Within a cell</span><span>Between cells</span></div>`
    + current.map(item => `<div class="series ${series(item)}">
        <div><strong>${model(item)}</strong><small>${preset(item)} · ${item.radios} radios</small></div>
        ${["local","remote"].map(scope =>
          `<div><span class="narrow">${scope === "local" ? "Within a cell" : "Between cells"}</span>${bar(item[field(scope)])}</div>`).join("")}
      </div>`).join(""));
  html("meaning", metrics[value("metric")][1] + " Bars span 0–100% of planned messages, including blocked replies.");
  el("meaning").textContent += ` ${count(r.local_n)} messages were local and ${count(r.remote_n)} were between cells.`;
  html("ring", diagram("ring", false, r.plan));
  html("design", `<b>${title(r.plan)}.</b> ${plans[r.plan]} <b>${title(r.mode)}.</b> ${modes[r.mode] || ""}`);
  options("network", current.map(item => [item.network + "-" + item.mode, nameOf(item)]));
  variation();
  html("counts", table(["Model", "Planned", "Submitted", "≤10 s", "≤60 s", "Delivered", "Verified"],
    current.map(item => [nameOf(item), ...["all_planned","submitted","all_ten","all_minute","all_delivered","all_verified"].map(k => count(item[k]))]),
    "Private chat messages across all seeds")
    + table(["Model", "Verified ≤60 s", "Regional ≤60 s", "Routine collected", "Alarms ≤180 s"],
      current.map(item => [nameOf(item), ...["all_proof60_pct","regional60_pct","landed_pct","alarm_done_pct"].map(k => pct(item[k]))]),
      "Shares of planned chat, regional listener copies, routine readings and alarms"));
}

function variation() {
  const r = current.find(item => item.network + "-" + item.mode === value("network"));
  const scope = value("scope");
  const metric = field(scope);
  const bounds = (r.bounds[metric] || []).map(i => study.trials[i]);
  const [low, high] = bounds;
  const context = scope === "remote" ? "Between cells" : "Within a cell";
  html("extremes", low ? `<b>${nameOf(r)}</b> · ${context} · ${metrics[value("metric")][0]}<br>
    Lowest <strong>${pct(low[metric])}</strong> (seed ${low.seeds}). Highest <strong>${pct(high[metric])}</strong> (seed ${high.seeds}).` : "No trial reports this measure.");
  const data = trials(r).sort((a,b) => (a[metric] ?? Infinity) - (b[metric] ?? Infinity));
  const delay = n => n == null ? "—" : n + " s";
  html("trials", `<div class="${series(r)}">` + table(["Seed","Planned",metrics[value("metric")][0],"Median delay","90th percentile","Receipts"],
    data.map(t => [t.seeds, count(t[scope+"_n"]), bar(t[metric]), delay(t[scope+"_p50_s"]), delay(t[scope+"_p90_s"]), pct(t[scope+"_proof_pct"])]),
    `${count(r[scope+"_n"])} planned messages across ${r.trials.length} trial${r.trials.length === 1 ? "" : "s"}`)
    + '</div><p class="note">Seeds vary the simulated conditions. The extremes describe observed trials. Delays round up to whole seconds. A dash means fewer than 50% or 90% of planned messages arrived, respectively. Receipts count confirmations by close.</p>');
}

function sensitivity() {
  const rows = study.sensitivity.filter(r => r.load === value("stress"));
  const setting = r => r.ideal_cad ? "Ideal sensing" : r.peers ? "Default" : "No direct peers";
  html("sensitivity", table(["Mesh preset","Assumption","Within a cell","Between cells","Receipts by close"],
    rows.map(r => [nameOf(r),setting(r),pct(r.local_ten_pct),pct(r.remote_ten_pct),pct(r.all_verified_pct)]),
    `Arrival within ten seconds · ${count(rows[0].all_planned)} planned messages · ${rows[0].seeds.split(" ").length} seeds`));
}

const graphName = g => g === "mesh" ? "Full mesh" : title(g);

function topologies() {
  const rows = study.backbones.filter(r => r.load === value("graphload"));
  const metric = value("graphmetric");
  const graphs = Object.keys(layouts);
  const models = rows.filter(r => r.graph === "ring");
  const lc = models.find(r => r.network === "loracell");
  const population = metric.startsWith("remote") ? "remote_n" :
    metric === "landed_pct" ? "samples" : metric === "alarm_done_pct" ? "alarm_n" : "all_planned";
  const headings = graphs.map(g => graphIcon(g) + graphName(g));
  html("topologies", table(["Network", ...headings], models.map(r =>
    [nameOf(r), ...graphs.map(g => {
      const point = rows.find(row => row.network === r.network && row.mode === r.mode && row.graph === g);
      return `<span class="${series(point)}">${bar(point[metric])}</span>`;
    })]), `${count(lc[population])} ${({remote_n:"inter-cell messages",all_planned:"planned messages",samples:"routine readings",alarm_n:"alarms"})[population]} per configuration · ${lc.seeds.split(" ").length} seeds`)
    + `<p class="note">LoRaCell uses the ${title(lc.plan)} plan with ${lc.radios} radios. The other three models each use ${models.find(r => r.network !== "loracell").radios} radios.</p>`);
}

function outage() {
  const [load,plan] = value("outage").split(" ");
  const graph = value("graph");
  const cut = el("cut").checked;
  const rows = study.tiers.filter(r => r.load === load && r.plan === plan && r.rf === "poor");
  const get = (g, state) => rows.find(r => r.graph === g && r.cut === state);
  const active = get(graph, cut);
  const intact = get(graph, false);
  const lost = intact.cut180 - active.cut180;
  const name = graphName;
  html("cutmap", `<h3>${name(graph)} · ${layouts[graph].length - Number(cut)} active links</h3>` + diagram(graph,cut,plan));
  html("impact", `<h3>${ratio(active.cut180, active.cut_requests)} arrived within three minutes</h3>
    <p>${cut ? (lost ? `${Math.abs(lost)} ${lost > 0 ? "fewer" : "more"} than with the ${name(graph).toLowerCase()} intact.` : "The count matched the intact backbone.") : "All backbone links are available."}
    By close, ${count(active.cut_done)} had arrived.</p>`
    + table(["Backbone","Intact ≤180 s","Cut ≤180 s","Groups ≤60 s"],
      Object.keys(layouts).map(g => {
        const on = get(g, false), off = get(g, true), row = get(g, cut);
        return [`<span class="${g === graph ? "active" : ""}">${name(g)}</span>`,
          bar(rate(on.cut180,on.cut_requests)),bar(rate(off.cut180,off.cut_requests)),pct(rate(row.cut_groups60,row.cut_groups))];
      }), `${active.cut_requests} first messages · ${active.cut_groups} group branches (${cut ? "cut" : "intact"})`)
    + '<p class="note">Groups count regional branches reaching towers in other districts within one minute for the selected link state.</p>');
}

function radioPlans() {
  const key = value("sort");
  const rows = study.tiers.filter(r => r.load === value("tier") && r.graph === "ring" && !r.cut && r.rf === "poor");
  rows.sort((a,b) => (a[key]-b[key]) * (key === "radios" ? 1 : -1));
  const r = rows.reduce((a,b) => a.landed_pct-a.town_landed_pct >= b.landed_pct-b.town_landed_pct ? a : b);
  html("planes", `<p><b>${title(r.plan)}</b> collected <strong>${pct(r.landed_pct)}</strong> of routine readings across the region and <strong>${pct(r.town_landed_pct)}</strong> in towns.</p>`
    + table(["Plan","Radios","Region","Towns","Quiet sites","Chat ≤10 s","Peak queue"],
      rows.map(row => [title(row.plan), row.radios,pct(row.landed_pct),bar(row.town_landed_pct),
        pct(row.quiet_landed_pct),pct(row.all_ten_pct),count(row.peak_queue)]),
      `${count(r.samples)} routine readings · ${count(r.all_planned)} planned messages · ${r.seeds.split(" ").length} seeds`)
    + '<p class="note">Collection counts readings that arrived by the end of the run. The peak is the largest queue observed in records, including warm-up and drain.</p>');
  html("legend", rows.map(row => `<dt>${title(row.plan)}</dt><dd>${plans[row.plan]}</dd>`).join(""));
}

const upgrades = [
  ["shared", "One each", "One radio at each site shares client traffic, nearby links and the mountain crossing. Each backbone link gets one exchange per 30 seconds."],
  ["lean", "Hilltops", "Each hilltop gets a second radio for the backbone. Each backbone link now gets two exchanges per ten seconds. One radio still handles both local clients and smaller sites."],
  ["boost", "Busy hubs", "Four hilltops add a third radio. They can now serve two smaller sites at once while their other radio handles the backbone. The busy towns still share one radio between clients and their hilltop."],
  ["ridge", "Towns too", "Each of the four busiest towns adds a second radio for the link to its hilltop. Its first radio can serve clients during those exchanges. The other 26 smaller sites still use one radio each."]
];

function valleyMap(r) {
  const centers = [[156,97],[161,208],[58,164],[364,97],[359,208],[462,164]];
  const parts = [[0,1],[1,2],[2,0],[3,4],[4,5],[5,3],[0,3]];
  if (r.graph === "bypass") parts.push([1,4]);
  const paths=parts.map(([a,b]) =>
    `<path class="path${b-a === 3 ? " pass" : ""}" d="M${centers[a]}L${centers[b]}"/>`).join("");
  const leaves=centers.map(([x,y],i)=>{
    const j=i%3, total=r["leaves"+i], busy=j!==2;
    const paired = r.mode==="six-fast" || (busy && ["four-fast","ridge"].includes(r.mode));
    const radios = r.mode==="shared" ? 1 : (paired || (busy && r.mode==="boost") ? 3 : 2);
    const town=paired ? 2 : 1;
    const satellites=Array.from({length:total},(_,k)=>{
      const [a,b,d]=[[-174,-16,78],[19,143,65],[126,235,47]][j];
      const theta=(a+(b-a)*k/Math.max(1,total-1))*Math.PI/180;
      const px=Math.round(x + (i<3 ? 1 : -1)*d*Math.cos(theta)), py=Math.round(y + d*Math.sin(theta));
      const line=`<path class="branch${!k && town===2 ? " second" : ""}" d="M${x} ${y}L${px} ${py}"/>`;
      return line+(k ? `<circle class="quiet" cx="${px}" cy="${py}" r="7"/>` :
        `<g transform="translate(${px} ${py})"><rect class="town" x="-13" y="-13" width="26" height="26" rx="3"/><text y="6">${town}</text></g>`);
    });
    return satellites.join("")+`<g transform="translate(${x} ${y})"><circle class="hub" r="19"/><text y="6">${radios}</text></g>`;
  });
  return `<svg viewBox="0 0 520 290" role="img" aria-label="Six hilltops linked by ${parts.length-6} mountain crossing${parts.length===7?"":"s"}. Each hilltop serves one town and up to eight other sites. ${r.radios} radios in total.">
    <g class="contours" transform="translate(0 30) scale(1.25 1)">${terrain}</g>${paths}${leaves.join("")}</svg>
    <div class="key"><span>6 hilltops</span><span>6 towns</span><span>24 quiet sites</span></div>`;
}

function copiesTable(rows) {
  return table(["Network","Relay sends","No new receiver","Repeat listener copies","First heard on a later try"],
    rows.filter(r=>r.network!=="loracell").map(r=>[nameOf(r),count(r.regional_relays),count(r.no_progress),count(r.listener_dupes),count(r.later_rx)]),
    `Regional broadcasts across ${rows[0].hours} scored hours · ${count(rows[0].regional_posts)} original posts`);
}

function showScale() {
  const graph=el("crossing").querySelector(":checked").value;
  const mode=el("upgrade").querySelector(":checked").value;
  const region=study.passes.filter(r=>r.load==="uneven" && r.graph===graph);
  const find=(m,plan="main")=>region.find(r=>r.mode===m && r.plan===plan);
  const row=find(mode);
  const mesh=region.filter(r=>r.plan==="main" && r.network!=="loracell");
  const compare=[row,...mesh];
  const first=find("shared"), last=find("ridge");
  html("scaleSummary", `<strong>${hourly(row,"all_planned")} planned DMs per hour</strong> · ${hourly(row,"pass_n")} between valleys`);
  const names=["Confirmed/h","Across valleys/h","Group in 1 min"];
  html("scaleChart", `<div class="axis"><span>Simulation</span>${names.map(s=>`<span>${s}</span>`).join("")}</div>`+
    compare.map(r=>`<div class="series ${series(r)}" data-mode="${r.mode}">
    <div><strong>${model(r)}</strong><small>${r.network==="loracell" ? "QK-TDMA" : preset(r)} · ${r.radios} radios</small></div>
    <div><span class="narrow">Confirmed/h</span><b>${hourly(r,"all_verified")}</b><strong class="delivered">${pct(r.all_verified_pct)}</strong></div>
    <div><span class="narrow">Across/h</span><b>${hourly(r,"pass_proof")}</b>${bar(r.pass_proof_pct)}</div>
    <div><span class="narrow">Group in 1 min</span><b>${Math.round(r.regional60/r.regional_posts)} of 155</b>${bar(r.regional60_pct)}</div>
    </div>`).join(""));
  html("scaleScope", "Both DM columns count receipts. The second counts only messages between valleys. Group reach counts listeners per regional post. Each mesh uses one radio per site.");
  html("scaleName", `LoRaCell · ${row.radios} radios at 36 sites`);
  html("scaleMap",valleyMap(row));
  html("hardware", `<b>Numbers show radios at each site.</b> ${upgrades.find(([m])=>m===mode)[2]}`);
  const listenerCount=g=>{
    const r=study.passes.find(t=>t.load==="uneven" && t.graph===g && t.mode===mode);
    return Math.round(r.regional60/r.regional_posts);
  };
  html("scaleTakeaway", `<b>With the same 36 sites, LoRaCell went from ${hourly(first,"all_verified")} to ${hourly(last,"all_verified")} confirmed DMs per hour</b> as the region added 14 radios. With the selected radios, one crossing reached ${listenerCount("pass")} of 155 listeners in a minute. Two crossings reached ${listenerCount("bypass")}.`);
  html("radioSteps", table(["Where radios are added","Radios","Local DMs/h","Between sites/h","All confirmed/h","Readings collected"],
    upgrades.map(([m],i)=>{
      const r=find(m);
      const name=["One at each site","+ 1 at each of 6 hilltops","+ 1 at 4 busy hilltops","+ 1 at 4 busy towns"][i];
      return [m===mode ? `<span class="active">${name}</span>` : name,r.radios,hourly(r,"lag_local_proof"),hourly(r,"lag_remote_proof"),hourly(r,"all_verified"),pct(r.landed_pct)];
    }),`Confirmed DMs per hour · ${hourly(row,"lag_local_n")} planned locally and ${hourly(row,"lag_remote_n")} between sites`) +
    `<p class="note">The biggest gain is between sites. A second radio can carry traffic to the hilltop while the first serves local clients. A conversation inside one cell still uses the same local slots. All cases include ${hourly(row,"samples")} routine sensor reports per hour.</p>`);
  const layouts=study.passes.filter(r=>r.graph===graph && r.mode==="ridge");
  html("fanout", table(["Smaller sites per hilltop","DM receipts/h","Across valleys/h","Group in 1 min","Readings collected"],
    layouts.map(r=>[Array.from({length:6},(_,i)=>r["leaves"+i]).join(" · "),hourly(r,"all_verified"),hourly(r,"pass_proof"),pct(r.regional60_pct),pct(r.landed_pct)]),
    "Same 50 radios and six hilltops · the first three counts are in the western valley") +
    '<p class="note">Each hilltop has one town. Moving quiet sites changes how often each gets a link to the hilltop. Evenly splitting the sites leaves two of the smaller hilltops serving five sites on a single shared radio. The middle row matches the map above.</p>');
  html("duplicates",copiesTable(compare)+
    '<p class="note">A relay send can help another repeater or a listener. “No new receiver” counts sends that did neither. Repeat listener copies reached someone who already had the post. The last column counts people who missed an earlier chance and then heard the post. These counts can overlap on one transmission.</p>'+
    table(["Network","Standard model","One receiver per client","Perfect sensing","All routers"],
      mesh.map(r=>[nameOf(r),...["main","single","ideal","routers"].map(v=>pct(find(r.mode,v)?.pass_proof_pct))]),
      "Between-valley receipt rate when one mesh assumption changes")+
    '<p class="note">The standard model gives about a third of clients a second possible repeater. Perfect sensing gives the sender the time when every affected repeater will be free. It waits through that interval and adds backoff. All routers disables cancellation at the smaller Meshtastic sites. MeshCore already retains queued floods.</p>');
}

const venueLinks=[
  ["limited",1,1,"1 link","1 exchange"],
  ["parallel",3,1,"3 links","1 each"],
  ["spare",1,3,"1 link","3 exchanges"]
];
function sitePair(r) {
  const cells=r.cells, lanes=r.lanes;
  const ys=(n,gap)=>Array.from({length:n},(_,j)=>104+gap*(j-(n-1)/2));
  const towers=[0,1].map(side=>{
    const x=side ? 391 : 49, ip=side ? 341 : 99, radio=side ? 292 : 148;
    const parts=ys(cells,43).map(y=>
      `<path class="branch" d="M${x} ${y}L${ip} 104"/><circle class="hub" cx="${x}" cy="${y}" r="14"/>`);
    const back=ys(lanes,50).map(y=>
      `<path class="branch" d="M${ip} 104L${radio} ${y}"/><rect class="town" x="${radio-12}" y="${y-12}" width="24" height="24" rx="3"/>`);
    return `${parts.join("")}${back.join("")}<rect class="lan" x="${ip-18}" y="86" width="36" height="36" rx="18"/><text x="${ip}" y="110">IP</text><text x="${ip}" y="224">Venue ${side?"B":"A"}</text>`;
  });
  const links=ys(lanes,50).map(y=>`<path class="path" d="M148 ${y}H292"/>`);
  return `<svg viewBox="0 0 440 240" role="img" aria-label="Each site has ${cells} access radios and ${lanes} backhaul radios on a local IP network. Only LoRa connects the sites.">
    <g class="contours" transform="translate(0 -22) scale(1.06 1)">${terrain}</g>
    ${links.join("")}${towers.join("")}<text x="220" y="${lanes===1?82:32}">LoRa</text>
    </svg><div class="key"><span>Client cell</span><span>Backhaul radio</span></div>`;
}

function showVenues() {
  const cells=Number(el("accessCells").querySelector(":checked").value);
  const key=el("trunks").querySelector(":checked").value;
  const [,lanes,pairs]=venueLinks.find(v=>v[0]===key);
  const fixed=study.venues.filter(r=>r.clients===192);
  const find=(c,l,t=1)=>fixed.find(r=>r.cells===c && r.lanes===l && r.pairs===t);
  const row=find(cells,lanes,pairs);
  const compare=[row,...fixed.filter(r=>r.mode!=="cell")];
  html("venueSummary", `<strong>${hourly(row,"all_planned")} DMs per hour</strong> · 96 clients at each venue`);
  const names=["All receipts/h","Same venue/h","Other venue/h"];
  html("venueChart", `<div class="axis"><span>Simulation</span>${names.map(s=>`<span>${s}</span>`).join("")}</div>`+
    compare.map(r=>`<div class="series ${series(r)}" data-mode="${r.mode}">
    <div><strong>${model(r)}</strong><small>${r.network==="loracell" ? "QK-TDMA" : preset(r)} · ${r.radios_per_site} ${r.radios_per_site===1?"radio":"radios"}/site</small></div>
    <div><span class="narrow">All receipts/h</span><b>${hourly(r,"all_verified")}</b><strong class="delivered">${pct(r.all_verified_pct)}</strong></div>
    <div><span class="narrow">Same venue/h</span><b>${hourly(r,"area_proof")}</b>${bar(r.area_proof_pct)}</div>
    <div><span class="narrow">Other venue/h</span><b>${hourly(r,"bridge_proof")}</b>${bar(r.bridge_proof_pct)}</div>
    </div>`).join(""));
  html("venueScope", `All three columns count DMs with a receipt. ${hourly(row,"area_n")} DMs per hour stay at one venue. ${hourly(row,"bridge_n")} cross the link. Mesh clients at the same venue can communicate directly. LoRaCell routes every DM through a tower. Overlapping signals can prevent reception at clients and repeaters.`);
  html("venueName",`LoRaCell · ${row.radios_per_site} radios per site`);
  html("venueMap",sitePair(row));
  html("venueHardware",`<b>${96/cells} clients per cell.</b> Local Wi-Fi carries traffic between radios without internet. ${cells===1?"One cell handles every local exchange.":hourly(row,"lan_proof")+" confirmed DMs per hour travel between cells at the same venue."} ${pairs===3?"The link gets three two-way exchanges every ten seconds.":"Each link gets one two-way exchange every ten seconds."}`);
  const best=find(4,3), spare=find(4,1,3), single=find(4,1);
  const takeaway= cells<4 ? `With one constrained link, going from one to four cells takes local receipts from ${hourly(find(1,1),"area_proof")} to ${hourly(single,"area_proof")} per hour. Extra backhaul alone leaves the client radios busy.` :
    `Keeping four cells, three parallel links take receipts between venues from ${hourly(single,"bridge_proof")} to ${hourly(best,"bridge_proof")} per hour. One link with three exchanges reaches ${hourly(spare,"bridge_proof")} on two fewer radios per site.`;
  html("venueTakeaway", `<b>${cells<4?"Start with local traffic.":"Use spare airtime first."}</b> ${takeaway}`);
  html("venueSteps",table(["Network","Radios/site","Local in 10 s","Full conversations","Group in 1 min","Readings collected"],
    compare.map(r=>[r.mode==="cell"?model(r):nameOf(r),r.radios_per_site,pct(r.area_ten_pct),pct(r.return6_pct),pct(r.regional60_pct),pct(r.landed_pct)]),
    "Selected setup · full conversations require all six receipts")+
    table(["Cells","Links","Exchanges per link","Radios/site","Confirmed/h","Local in 10 s","Group in 1 min","Readings collected"],
    fixed.filter(r=>r.mode==="cell").sort((a,b)=>a.cells-b.cells||a.lanes-b.lanes||a.pairs-b.pairs)
      .map(r=>[r.cells,r.lanes,r.pairs,r.radios_per_site,hourly(r,"all_verified"),pct(r.area_ten_pct),pct(r.regional60_pct),pct(r.landed_pct)]),
    "192 clients · radio counts per site · exchanges per ten seconds")+
    table(["Clients/site","Cells","Links","Exchanges per link","Planned/h","Confirmed/h","Confirmed","Readings collected"],
      study.venues.filter(r=>r.clients===384).map(r=>[r.clients/2,r.cells,r.lanes,r.pairs,hourly(r,"all_planned"),hourly(r,"all_verified"),pct(r.all_verified_pct),pct(r.landed_pct)]),
      "384 clients · twice the offered traffic · a separate LoRaCell stress test")+
    table(["Model","Radios/site","Planned/h","Local receipts/h","Between venues/h","All confirmed/h"],
      study.venues.filter(r=>r.clients===48).map(r=>[r.mode==="cell"?model(r):nameOf(r),r.radios_per_site,hourly(r,"all_planned"),hourly(r,"area_proof"),hourly(r,"bridge_proof"),hourly(r,"all_verified")]),
      "48 clients · a quieter day at the same venues")+
    '<p class="note">Every model delivered messages between venues at the lighter load. With 192 clients the two Meshtastic presets returned no inter-venue receipts in the scored runs. This is a saturation result for one shared channel, sensitive to the assumed traffic, hidden transmitters and retry rules. It does not predict a field limit.</p>');
}

const curveModes = Object.keys(fleetNames);
const curves = {
  all_verified_pct:"Confirmed",
  throughput:"Confirmed/h",
  remote_proof_pct:"Between sites",
  landed_pct:"Readings"
};
const curveValue = (r,key) => key==="throughput" ? r.all_verified/r.hours : r[key];
const curveText = (n,key) => key==="throughput" ? rounded(n) : pct(n);
const curveLabel = r => fleetNames[r.mode] || ({selective:"Selective",triple:"Three chances",busy2:"Shared radio",us:"MeshCore",mediumfast:"MediumFast",longfast:"LongFast"})[r.mode];
const curveSwatch = m => `<svg class="swatch ${m}" viewBox="0 0 28 8" aria-hidden="true"><path d="M0 4H28"/></svg>`;
const perHour = r => r.all_planned/r.hours;

function plotLoads(series,selected,key) {
  const top = key==="throughput" ? 24000 : 100;
  const x = v => 53+v*538/24000;
  const y = v => 246-225*v/top;
  const rows = series[0];
  const active = x(perHour(selected));
  const ticks = top===100 ? [0,25,50,75,100] : [0,6000,12000,18000,24000];
  const axes = ticks.map(v=>`<path d="M53 ${y(v)}H591"/><text x="45" y="${y(v)+5}" text-anchor="end">${top===100?v+"%":v===0?"0":v/1000+"k"}</text>`).join("")+
    [0,6000,12000,18000,24000].map(v=>`<text x="${x(v)}" y="271">${count(v)}</text>`).join("");
  const lines = series.map(points=>{
    const path = points.map(r=>[x(perHour(r)),y(curveValue(r,key))].join(" ")).join("L");
    const dots = points.map(r=>`<circle cx="${x(perHour(r))}" cy="${y(curveValue(r,key))}" r="${r.load===selected.load?5.5:2.8}"/>`).join("");
    return `<g class="curveLine ${points[0].mode}"><path d="M${path}"/>${dots}</g>`;
  }).join("");
  html("curve",`<svg viewBox="0 0 606 315" role="img" aria-label="${curves[key]} by hourly demand. The full results table follows the plot.">
    <g class="curveAxes">${axes}<text x="320" y="304">Planned DMs per hour</text></g>
    ${key==="all_verified_pct"?`<path class="goal" d="M53 ${y(99)}H591"/>`:""}
    <path class="cursor" d="M${active} 9V246"/>${lines}</svg>`);
  el("curve").querySelector("svg").addEventListener("click",e=>{
    const box = e.currentTarget.getBoundingClientRect();
    const at = (e.clientX-box.left)*606/box.width;
    const distance = r => Math.abs(x(perHour(r))-at);
    el("stressLoad").value = rows.reduce((a,b)=>distance(a)<distance(b)?a:b).load;
    showLimits();
  });
}

function showLimits() {
  const graph = el("stressGraph").querySelector(":checked").value;
  const key = el("stressMetric").querySelector(":checked").value;
  const series = curveModes.map(mode=>shifting.filter(r=>r.graph===graph && r.mode===mode)
    .sort((a,b)=>perHour(a)-perHour(b)));
  const cell = series[0];
  options("stressLoad",cell.map(r=>[r.load,hourly(r,"all_planned")+" DMs/h"]),"plus");
  const rows = series.map(points=>points.find(r=>r.load===value("stressLoad")));
  const [row,regular] = rows;
  plotLoads(series,row,key);
  html("stressNumbers",`<table aria-label="Receipts per hour and selected measure">
    <thead><tr><th>Model</th><th>Local/h</th><th>Regional/h</th><th>${curves[key]}</th></tr></thead>
    <tbody>${rows.map(r=>`<tr data-mode="${r.mode}"><th scope="row">${curveSwatch(r.mode)}${curveLabel(r)}</th>
      <td>${hourly(r,"local_proof")}</td><td>${hourly(r,"remote_proof")}</td>
      <td><b>${curveText(curveValue(r,key),key)}</b></td></tr>`).join("")}</tbody></table>`);
  html("stressReadout",`Local and regional columns count receipts per hour. At this load <b>${pct(row.all_proof60_pct)}</b> of planned DMs on 24 radios got a receipt within one minute. With 28 radios, ${pct(regular.all_proof60_pct)} did.`);
  const clear=rows.filter(r=>r.passes===r.hours/2);
  html("stressFinding",clear.length?`<b>Every run cleared 99%</b> for ${clear.map(curveLabel).join(", ")} at ${hourly(row,"all_planned")} DMs/h.`:
    `<b>No layout cleared 99% in all four runs</b> at ${hourly(row,"all_planned")} DMs/h. The table below separates blocked replies from delivery and receipt failures.`);
  html("thresholdTables",table(["DMs/h",...series.map(s=>curveLabel(s[0]))],cell.map((r,i)=>[hourly(r,"all_planned"),
    ...series.map(s=>ratio(s[i].passes,s[i].hours/2))]),routes[graph].name+" · runs with at least 99% confirmed"));
  showRadios(graph);
  showBackground(graph);
  showPeers(graph);
  html("stressBreakdown",table(["Planned DMs/h",...series.map(s=>curveLabel(s[0]))],
    cell.map((r,i)=>[hourly(r,"all_planned"),...series.map(s=>curveText(curveValue(s[i],key),key))]),
    routes[graph].name+" · "+curves[key]+" at the twelve shared loads")+
    table(["Model","Blocked/h","Undelivered/h","No receipt¹/h","Confirmed/h","Confirmed ≤60 s","Readings","Group ≤60 s"],
      rows.map(r=>[curveLabel(r),rounded((r.all_planned-r.submitted)/r.hours),rounded((r.submitted-r.all_delivered)/r.hours),
        rounded((r.all_delivered-r.all_verified)/r.hours),hourly(r,"all_verified"),pct(r.all_proof60_pct),pct(r.landed_pct),pct(r.regional60_pct)]),
      hourly(row,"all_planned")+" planned DMs/h · blocked replies never reached submission. ¹ Delivered without a receipt."));
}

function showRadios(graph) {
  const levels=study.hardware.filter(r=>r.graph===graph && !r.added_loss && r.plan==="lean");
  options("radioLoad",levels.map(r=>[r.load,hourly(r,"all_planned")+" DMs/h"]),"plus");
  const load=value("radioLoad");
  const controls=study.hardware.filter(r=>r.graph===graph && r.load===load);
  const point=mode=>study.overload.find(r=>r.graph===graph && r.mode===mode && r.load===load);
  const names={lean:"One shared lane",split:"Two rotating lanes",reserved:"Town lane reserved",
    wide:"Three rotating lanes",town:"Town radio, shared access"};
  const tag=r=>r.mode==="busy2"?names[r.plan]:curveLabel(r);
  const rows=[...controls.filter(r=>!r.added_loss),point("triple"),point("selective")];
  const summary=table(["Radio placement","Radios","Confirmed/h","Overall","Between sites","Receipt ≤60 s","Readings"],
    rows.map(r=>[tag(r),r.radios,hourly(r,"all_verified"),pct(r.all_verified_pct),pct(r.remote_proof_pct),
      pct(r.all_proof60_pct),pct(r.landed_pct)]),routes[graph].name+" · same users, same messages, same locations");
  const losses=controls.filter(r=>r.added_loss);
  const damage=losses.length ? table(["Plan","Extra loss","Confirmed","Receipt ≤60 s","Readings"],
    losses.map(r=>[tag(r),"+"+r.added_loss+" points",pct(r.all_verified_pct),pct(r.all_proof60_pct),pct(r.landed_pct)]),
    "Stress test at 8,444 DMs/h · extra loss on every LoRa feeder and backbone transmission"):"";
  html("radioTable",summary+damage);
  html("radioResult",`<b>At 32 radios</b>, reserving one link to each busy town changed intersite confirmation from ${pct(rows[1].remote_proof_pct)} to ${pct(rows[2].remote_proof_pct)}. <b>At 36</b>, adding one radio per town with selective repeats confirmed ${hourly(rows.at(-1),"all_verified")} DMs/h. Adding the same four at the hubs with rotating service confirmed ${hourly(rows[3],"all_verified")}/h.`);
}

function showBackground(graph) {
  const data=study.dm.filter(r=>r.graph===graph);
  options("dmLoad",data.filter(r=>r.mode==="selective").map(r=>[r.load,hourly(r,"planned")+" DMs/h"]),"eighth");
  const load=value("dmLoad");
  const rows=data.filter(r=>r.load===load);
  html("dmTable",table(["Model","Mixed","DMs only","Local, DMs only","Between sites, DMs only","All six, DMs only"],
    rows.map(r=>{
      const base=study.overload.find(t=>t.graph===graph && t.load===load && t.mode===r.mode);
      return [curveLabel(r),pct(base.all_verified_pct),pct(rate(r.confirmed,r.planned)),pct(rate(r.local_confirmed,r.local)),
        pct(rate(r.regional_confirmed,r.regional)),pct(rate(6*r.all_six,r.planned))];
    }),routes[graph].name+" · confirmation by close with and without other application traffic"));
}

function showPeers(graph) {
  const rows = study.peerAudit.filter(r=>r.graph===graph);
  const levels = rows.filter(r=>r.reach==="open").sort((a,b)=>perHour(a)-perHour(b));
  options("peerLoad",levels.map(r=>[r.load,hourly(r,"all_planned")+" DMs/h"]),"quad");
  const names = {open:"All local pairs direct",
    split:"Two local groups",relay:"Via repeaters"};
  const at = key=>rows.find(r=>r.load===value("peerLoad") && r.reach===key);
  const r = at("open");
  html("peerResult",`In the ${routes[graph].name.toLowerCase()} layout, MeshCore confirmed <b>${pct(r.local_proof_pct)} locally</b> and <b>${pct(r.remote_proof_pct)} between sites</b> when every local pair could try a direct link.`);
  html("peerTable",table(["MeshCore US","Confirmed/h","Overall","Local","Between sites","All six confirmed"],
    Object.entries(names).map(([k,label])=>{
      const t=at(k);
      return [label,hourly(t,"all_verified"),pct(t.all_verified_pct),pct(t.local_proof_pct),pct(t.remote_proof_pct),pct(t.return6_pct)];
    }),routes[graph].name+" · receipts by the conversation deadline"));
}

function initLimits() {
  choices("stressGraph",Object.entries(routes).map(([k,r])=>[k,graphIcon(k)+r.name]),"star",showLimits);
  choices("stressMetric",Object.entries(curves),"all_verified_pct",showLimits);
  for (const [id,draw] of [["peerLoad",showPeers],["radioLoad",showRadios],["dmLoad",showBackground]]) {
    el(id).addEventListener("change",()=>draw(el("stressGraph").querySelector(":checked").value));
  }
  el("tradeoff").addEventListener("click",e=>{
    if (e.target.closest('a[href="#peerDetail"]')) el("peerDetail").open=true;
  });
  el("stressLoad").addEventListener("change",showLimits);
  showLimits();
}

const radioOptions = [
  ["shared","One each"],["ridge","Four towns"],["four-fast","4 fast towns"],["six-fast","6 fast towns"]
];
const scheduleNames = {
  shared:"One per site", lean:"Extra hilltop radios", boost:"Four busy hubs",
  two:"Two towns + fast links", ridge:"Four towns", four:"Four assigned",
  "four-feeders":"Four + faster town links", "four-fast":"Four + faster backbone",
  six:"Six assigned", "six-fast":"Six + faster links"
};
const regionalRow = mode => study.regional.find(r=>r.mode===mode);
const regionalLabel = r => scheduleNames[r.mode] || nameOf(r);
const percentOf = (row,key,total) => pct(rate(row[key],row[total]));
const rounded = n => count(Math.round(n));
const delivery = (r,area,time) => rate(r["lag_"+area+"_"+time],r["lag_"+area+"_n"]);

function showRegional() {
  const scope = el("deadline36").querySelector(":checked").value;
  const seconds = scope==="ten" ? 10 : 60;
  const row = regionalRow(el("layout36").querySelector(":checked").value);
  const base = regionalRow("ridge");
  const matches = [row,...study.regional.filter(r=>r.network!=="loracell")];
  const accelerated = row.mode.endsWith("-fast");
  const towns = row.mode==="six-fast" ? 6 : 4;
  html("regionSummary",`<b>${hourly(row,"all_planned")} planned DMs/h</b> · ${hourly(row,"lag_remote_n")} between sites`);
  html("regionChart",`<div class="axis"><span>Simulation</span><span>Local ≤${seconds} s</span><span>Regional ≤${seconds} s</span><span>Confirmed/h</span></div>`+
    matches.map(r=>`<div class="series ${r.network}" data-mode="${r.mode}">
      <div><strong>${model(r)}</strong><small>${r.network==="loracell"?"QK-TDMA":preset(r)} · ${r.radios} radios</small></div>
      <div><span class="narrow">Local ≤${seconds} s</span>${bar(delivery(r,"local",scope))}</div>
      <div><span class="narrow">Regional ≤${seconds} s</span>${bar(delivery(r,"remote",scope))}</div>
      <div><span class="narrow">Confirmed/h</span><b>${hourly(r,"all_verified")}</b><strong class="delivered">${percentOf(r,"all_verified","all_planned")}</strong></div>
    </div>`).join(""));
  html("regionScope",`<b>Local</b> stays at one site. <b>Regional</b> goes to any other site. Both count arrivals within ${seconds} seconds, including blocked replies as misses. <b>Confirmed</b> counts receipts back by the one-hour deadline, across both routes. Overlapping signals can prevent reception at clients and repeaters.`);
  const original = study.passes.find(r=>r.mode==="ridge" && r.graph==="bypass" && r.load==="uneven");
  html("regionName",`${row.radios} LoRaCell radios · two passes`);
  html("regionMap",valleyMap({...original,...row}));
  html("regionHardware",`<b>Numbers show radios per site.</b> ${accelerated?
    `${towns===6?"All six towns":"The four busiest towns"} give each client three chances to send per ten seconds. A second radio talks to the hilltop. Each paired hilltop has a third radio for the backbone.`
    :upgrades.find(u=>u[0]===row.mode)[2]}`);
  html("regionTakeaway",`<b>${percentOf(row,"valley_quick_dm","pass_n")} crossed the mountains in ten seconds.</b>
    In the four busiest towns, ${percentOf(row,"busy_quick_dm","busy_planned_dm")} of local DMs arrived that fast.
    ${accelerated?`The 50-radio layout with four dual-radio towns reached ${percentOf(base,"valley_quick_dm","pass_n")} and ${percentOf(base,"busy_quick_dm","busy_planned_dm")} respectively.`:
    "Try the four fast towns to see what changes with 50 radios and more frequent transmissions."}
    Mesh clients can talk directly nearby. LoRaCell always goes through a tower.`);
  showAir(row,matches);
  html("protectionScope",`Of ${hourly(row,"samples")} routine readings per hour, LoRaCell collected <b>${hourly(row,"landed")}</b>. It also collected ${count(row.alarm_done)} of ${count(row.alarm_n)} priority alarms over ${row.hours} scored hours.`);
  html("protection",table(["Simulation","Readings","Groups","Receipts"],
    matches.map(r=>[r.network==="loracell"?"LoRaCell · "+r.radios:preset(r)==="US"?"MeshCore":preset(r),
      percentOf(r,"landed","samples"),percentOf(r,"regional60","regional_wanted"),
      percentOf(r,"lag_remote_proof","lag_remote_n")]),"Routine collection, group reach and regional DM receipts")+
    '<p class="note">Group reach counts the share of 155 subscribers who heard each regional post in a minute. Only private messages ask for individual receipts.</p>');
}

function showAir(row,matches) {
  const rows = row.mode==="shared" ? matches : [regionalRow("shared"),...matches];
  const peak = Math.max(...rows.map(r=>r.tx_s_h));
  const name = r => r.network==="loracell" ? "LoRaCell · "+r.radios+" radios" : nameOf(r);
  html("airChart",rows.map(r=>`<div class="airRow" data-mode="${r.mode}">
    <div><b>${name(r)}</b><strong>${rounded(r.tx_s_h)} s</strong></div>
    <div class="airBar" aria-hidden="true"><i style="width:${rate(r.station_s_h,peak)}%"></i><i style="width:${rate(r.client_s_h,peak)}%"></i></div>
    <div class="split"><span>${rounded(r.station_s_h)} tower</span><span>${rounded(r.client_s_h)} client</span><span>${pct(r.mean_tx_pct)} per tower radio</span></div>
  </div>`).join(""));
  const all = Object.keys(scheduleNames).map(regionalRow).concat(matches.slice(1));
  html("airSteps",table(["Layout","Radios","Tower s/h","Client s/h","Total s/h","Mean TX","Busiest TX"],
    all.map(r=>[regionalLabel(r),r.radios,...["station","client","tx"].map(k=>rounded(r[k+"_s_h"])),pct(r.mean_tx_pct),pct(r.max_tx_pct)]),
    "Transmissions over 32 hours per layout, including warm-up and drain")+
    '<p class="note">Mean TX is the fraction of each infrastructure radio’s time spent transmitting, averaged across radios. Busiest TX is the largest four-hour average for a single radio in any trial. Each mesh has 36 single-radio repeaters.</p>'+
    table(["LoRaCell layout","Timing","Control","Downlink","Town links¹","Backbone","Of which status"],
      all.filter(r=>r.network==="loracell").map(r=>[regionalLabel(r),
        ...["carrier","ctrl","down","feeder","triangle","status"].map(k=>rounded(r[k+"_s_h"]))]),
      "Tower radio-seconds per hour across all sites")+
    '<p class="note">¹ Town links include quiet sites. Status already counts toward the link and backbone columns. Timing adds the QK carrier transmission once per site. Totals use unrounded values.</p>');
}

function regionalSteps() {
  const rows = Object.keys(scheduleNames).map(regionalRow).concat(study.regional.filter(r=>r.network!=="loracell"));
  const ranges = (r,k) => r.range[k].map(n=>n.toFixed(1)).join("–")+"%";
  html("regionSteps",table(["Layout","Radios","Local ≤10 s","Regional ≤10 s","Across valleys ≤10 s","Confirmed/h","Readings"],
    rows.map(r=>[regionalLabel(r),r.radios,pct(delivery(r,"local","ten")),pct(delivery(r,"remote","ten")),
      percentOf(r,"valley_quick_dm","pass_n"),hourly(r,"all_verified"),percentOf(r,"landed","samples")]),
    "All schedules at the same load · "+count(rows[0].all_planned)+" planned DMs")+
    table(["Layout","All confirmed","Regional receipts ≤60 s","Six receipts","Group ≤60 s","Alarms collected"],
    rows.map(r=>[regionalLabel(r),percentOf(r,"all_verified","all_planned"),percentOf(r,"lag_remote_proof60","lag_remote_n"),
      percentOf(r,"return6","dialogs"),percentOf(r,"regional60","regional_wanted"),ratio(r.alarm_done,r.alarm_n)]),
    "Returning receipts and reaching subscribers")+
    table(["Layout","Local ≤10 s","Regional ≤10 s","Regional arrivals","Regional receipts"],
    rows.map(r=>[regionalLabel(r),ranges(r,"lag_local"),ranges(r,"lag_remote"),
      ratio(r.lag_remote_ten,r.lag_remote_n),ratio(r.lag_remote_proof,r.lag_remote_n)]),
    "Ten-second ranges across eight trials, total arrivals within ten seconds and receipts by close"));
}

function venueCadence() {
  const find = name => study.cadence.find(r=>r.plan===name);
  const quick = r => percentOf(r,"area_ten","area_n");
  const fast = find("triple"), old = find("reference");
  html("cadenceLead",`Local delivery within ten seconds rose from <b>${quick(old)} to ${quick(fast)}</b> at ${hourly(fast,"all_planned")} planned DMs per hour. The median local wait fell from ${old.area_p50_s} to ${fast.area_p50_s} seconds. The link between venues still carried ${hourly(fast,"bridge_proof")} confirmed DMs per hour.`);
  html("cadenceTable",table(["Schedule","Local ≤10 s","Weak pair¹ ≤10 s","Local p90","All confirmed","Readings"],
    [["reference","One shared window"],["three","Three shared"],["triple","Three assigned"],["triple-correlated","Fewer grant repeats"]].map(([key,label])=>{
      const r=find(key);
      return [label,quick(r),percentOf(r,"venue_weak_ten","venue_weak_n"),r.area_p90_s+" s",
        percentOf(r,"all_verified","all_planned"),percentOf(r,"landed","samples")];
    }),"¹ At least one weak endpoint. The last row blocks half the repeat grants with three assigned turns."));
}

function initRoaming() {
  const rows = Object.fromEntries(study.roaming.map(row => [row.case, row]));
  const paths = {
    "transit-one": ["Direct", "Network 17 sends the DM straight to 34."],
    single: ["Detour", "The direct link is down for 15 minutes. After 60 seconds, 17 can reach 34 through 263 and 511."],
    "partition-one": ["Isolated", "Both links to 34 are down for 15 minutes. DMs and receipts have to wait for a route home."]
  };
  function showPath() {
    const key = selected("roamPath");
    const row = rows[key];
    const edges = key === "transit-one" ? ["on","off","off","off"] :
      key === "single" ? ["cut","on","on","on"] : ["cut","off","off","cut"];
    function edge(i, x1, y1, x2, y2) {
      const cross = edges[i] === "cut" ? `<path class="breakMark" transform="translate(${(x1+x2)/2} ${(y1+y2)/2})" d="M-7 -7L7 7M-7 7L7 -7"/>` : "";
      return `<line class="${edges[i]}" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/>${cross}`;
    }
    const node = (x,y,id,label) => `<g transform="translate(${x} ${y})">
      <circle class="${id === 34 ? "homeNode" : ""}" r="24"/><text y="6">${id}</text>
      <text class="networkLabel" y="${y < 100 ? -35 : 46}">${label}</text></g>`;
    html("roamDiagram", `<svg role="img" viewBox="0 0 408 236" aria-label="Four networks in a ring. ${paths[key][1]}">
      ${edge(0,80,60,328,60)}${edge(1,80,60,80,176)}${edge(2,80,176,328,176)}${edge(3,328,176,328,60)}
      ${node(80,60,17,"Visiting")}${node(328,60,34,"Home")}${node(80,176,263,"Transit")}${node(328,176,511,"Transit")}
      <text x="204" y="114" class="networkLabel">${key === "transit-one" ? "Direct link" : key === "single" ? "Approved detour" : "Home isolated"}</text>
      <text x="204" y="136" class="routeText">${key === "transit-one" ? "17 → 34" : key === "single" ? "17 → 263 → 511 → 34" : "No path to 34"}</text>
    </svg>`);
    const marks = Array.from({length:row.first_n}, (_,i) =>
      `<i class="${i < row.first_proof180 ? "early" : i < row.first_verified ? "later" : "missing"}"></i>`).join("");
    html("roamOutcome", `<p>${paths[key][1]}</p>
      <div class="receiptMarks" aria-hidden="true">${marks}</div>
      <p><b>${row.first_proof180} of ${row.first_n}</b> opening DMs had a receipt within 3 minutes. <b>${row.first_verified} of ${row.first_n}</b> had one within an hour.</p>`);
  }
  choices("roamPath", Object.entries(paths).map(([key, [name]]) => [key,name]), "single", showPath);
  showPath();

  function sizeRoutes() {
    const cells = Number(value("routeCells")), networks = Number(value("routeCount"));
    const local = cells-1, remote = networks-1, core = local*4 + remote*8;
    const network = core + local*4; // One default route on each outlying tower.
    function range(bytes) {
      const [unit, scale] = bytes >= 1048576 ? ["MiB",1048576] : bytes >= 1024 ? ["KiB",1024] : ["B",1];
      const format = n => (n/scale).toLocaleString("en-US",{maximumFractionDigits:2});
      return `${format(bytes)}–${format(2*bytes)} ${unit}`;
    }
    html("routeEstimate", `Across <b>${count(cells*networks)} cells</b>, each core hub holds <b>${count(local+remote)} routes</b> covering ${local} local cells and ${remote} remote networks.`);
    const entry = (label,bytes) => `<div><dt>${label}</dt><dd title="${count(bytes)}–${count(2*bytes)} bytes">${range(bytes)}</dd></div>`;
    html("routeMemory", `<dl>
      ${entry("Local routes · 4–8 B each",local*4)}
      ${entry("Regional routes · 8–16 B each",remote*8)}
      ${entry("One core hub",core)}
      ${entry("All towers in one network",network)}
      ${entry("All towers in the region",network*networks)}
    </dl>`);
  }
  for (const id of ["routeCells","routeCount"]) el(id).addEventListener("change", sizeRoutes);
  sizeRoutes();
  const caps = ["closed","downlink-one","downlink-two","downlink-four"].map(k => rows[k]);
  const visitorRate = row => pct(rate(row.guest_verified,row.guest_planned));
  const homeRate = row => rate(row.home60,row.homePlanned);
  html("roamCapacity", table(["Visitors per cell","Admitted","Visitor receipts","Runs over 99%¹","Resident receipts","Home DMs in 60 s"],
    caps.map((r,i) => [
      ["Closed","One","Two","Four"][i], i ? ratio(r.admitted,r.requested) : "0",
      visitorRate(r), i ? ratio(r.guest_passes,r.runs) : "—", pct(rate(r.resident_verified,r.resident_planned)),
      pct(homeRate(r))
    ]), "A 15-minute link failure with 48 applicants across 12 quiet cells and resident-first downlinks"));
  const [base,,two] = caps;
  html("roamTradeoff", `With two per cell, senders got <b>${count(two.guest_verified)} receipts for ${count(two.guest_planned)} planned visitor DMs</b>. The other ${two.requested-two.admitted} applicants received no service. Residents on network 34 saw a ${(homeRate(base)-homeRate(two)).toFixed(2)} percentage point drop in one-minute delivery.`);
  html("roamDenominator", `¹ Runs over 99% count admitted visitors only. Residents and visitors both cleared 99% in ${two.joint_passes} of ${two.runs} runs at two visitors per cell. Residents alone passed ${base.resident_passes} of ${base.runs} with roaming closed.`);
}

const outagePlans = {
  base: ["Scheduled retries", "Clients wait for the next scheduled retry."],
  slot: ["Spare slot", "Only the four hubs and four busy towns open a retry slot. Clients need the current grant and valid timing."],
  hybrid: ["Home rescue", "Hubs and towns use spare time at the end of each beat. Home sites listen when their radio is free. Only a home client can use the existing signed rescue broadcast to recover timing and retry."],
  drain: ["Queue first", "Home rescue skips an optional receipt query when a client has another packet waiting."],
  spread: ["Spaced queries", "Keep the same slots. Ask again after about 2, 8 and 27½ minutes."],
  map: ["Rescue broadcast", "Hubs and towns also accept one retry authorized by an existing signed rescue broadcast."],
  cover: ["More broadcasts", "Add rescue broadcasts at hubs and towns where a client reports a negative link margin."],
  home: ["All sites", "Home sites join the spare-slot plan. Every sender still needs a current grant and valid timing."],
  jitter: ["Random backoff", "At all sites each eligible sender tries with a 50% chance per beat."],
  early: ["Earlier queries", "Keep random backoff and ask for missing receipts after about 80, 200 and 450 seconds."]
};

function initOutage() {
  const sets=study.outages.filter(x=>x.option==="base").map(x=>[
    x.traces+"-"+x.level,
    count(x.dm_h)+" · "+(x.traces==="matched"?"matched traffic":"additional traffic")+" · "+x.runs+" runs"
  ]);
  options("outageLoad",sets,"matched-plus");
  el("outageLoad").addEventListener("change",showOutage);
  el("outagePlan").addEventListener("change",showOutage);
  showOutage();
}

function showOutage() {
  const rows=study.outages.filter(x=>x.traces+"-"+x.level===value("outageLoad"));
  const byName=Object.fromEntries(rows.map(x=>[x.option,x]));
  const names=Object.keys(outagePlans).filter(k=>byName[k]);
  options("outagePlan",names.slice(1).map(k=>[k,outagePlans[k][0]]),"hybrid");
  const a=byName.base, b=byName[value("outagePlan")], pair=[a,b];
  const name=x=>outagePlans[x.option][0];
  const weak=(x,k="cut_weak_verified")=>pct(rate(x[k],x.cut_weak_planned));
  const total=x=>pct(rate(x.resident_verified,x.resident_planned));
  const missed=x=>x.cut_weak_planned-x.cut_weak_verified;
  const delta=b.cut_weak_verified-a.cut_weak_verified;
  const change=delta ? `${count(Math.abs(delta))} ${delta>0?"more":"fewer"} receipts` : "the same number of receipts";
  html("outageLead",`At <b>${count(b.dm_h)} DMs per hour</b>, weak-client confirmation by the one-hour deadline went from <b>${weak(a)}</b> to <b>${weak(b)}</b>. Across ${count(b.cut_weak_planned)} planned weak-client DMs, senders got ${change}.`);
  html("outageRuns",pair.map(x=>`<div class="runPair"><span>${name(x)}</span>
    <span class="runMarks" aria-hidden="true">${x.passes.map(ok=>`<i class="${ok?"pass":"miss"}"></i>`).join("")}</span>
    <strong>${x.weak_pass} of ${x.runs} runs</strong></div>`).join(""));
  el("outagePlanText").textContent=outagePlans[b.option][1];
  html("outageResults",table(["Retry plan","Before restoration","Within 3 min","By close","Receipts / planned","Still missing"],
    pair.map(x=>[name(x),weak(x,"before_restore"),weak(x,"cut_weak_proof180"),`<b>${weak(x)}</b>`,
      ratio(x.cut_weak_verified,x.cut_weak_planned),count(missed(x))]),"Weak-client receipts for conversations opened during the outage"));
  html("outageWorst",`Weak-client confirmation improved in ${b.improved} runs and fell in ${b.worse}. The weakest run confirmed <b>${pct(rate(b.worst_verified,b.worst_planned))}</b> (${ratio(b.worst_verified,b.worst_planned)}, seed ${b.worst_seed}, ${b.worst_home.slice(-1)} devices per home). The three-minute clock starts with each DM. The restoration column stops when the link returns, including for conversations that started just before then.`);
  html("outageService",table(["Retry plan","DM in 10 s","Confirmed","Confirmed/h","Group reach","Sensor readings","Priority reports","Queue peak"],
    pair.map(x=>[name(x),pct(rate(x.resident_10,x.resident_planned)),total(x),count(Math.round(x.resident_verified/(2*x.runs))),pct(rate(x.heard,x.listeners)),
      pct(rate(x.landed,x.samples)),ratio(x.alarms_done,x.alarms),ratio(x.peak_queue,192)]),
    "All clients over both scored hours, including traffic outside the outage"));
  const mem=study.controller[0];
  html("outageMemory",`Each outbound link has <b>192 queue entries</b>. The HTV4 R2 budget with six Wi-Fi receive buffers and five transmit buffers leaves an estimated <b>${mem.internal_free/1024} KiB of internal RAM</b> under pressure, ${mem.internal_free/1024-96} KiB above the target. The selected plan recorded ${count(b.drops)} queue drops and ${count(b.bus_missed)} failed local transfers. The separate retry table reached ${b.retry_peak} of 192 entries at a beat boundary, with ${count(b.overflow)} missed opportunities to track a retry.`);
  html("outageCause",`Of ${count(missed(b))} unconfirmed weak-client DMs, ${count(b.blocked_reply)} were blocked replies. ${count(b.dm_ul+b.ack_ul)} stalled on the way up to a tower, ${count(b.dm_path+b.ack_path)} between towers and ${count(b.dm_dl+b.ack_dl)} on the way down to a client. These counts include the return path for receipts. Between the two districts normally connected by the failed link, senders got ${count(b.cross_ok)} receipts for ${count(b.cross_n)} weak-client DMs by close.`);
  html("outageOptions",table(["Retry plan","Weak DMs confirmed","Runs ≥99%","Worst run","All DMs confirmed","Retry TX time¹"],
    names.map(k=>byName[k]).map(x=>[name(x),weak(x),ratio(x.weak_pass,x.runs),pct(rate(x.worst_verified,x.worst_planned)),total(x),
      (x.tail_us/(4*x.runs*1e6)).toFixed(1)+" s/h"]),
    "¹ Extra-slot transmissions across all clients per simulated hour, including collisions"));
  html("outageProbe",`The simulator calls the C queue and transfer code on the host. It holds Wi-Fi buffers for an extra 500 ms after each transfer to test contention. A separate ESP32-S3 build linked the same module into a ${count(mem.app)}-byte test image. The RAM estimate includes 32 KiB of extra runtime demand and leaves ${(mem.psram_free/1024).toFixed(1)} KiB of PSRAM free. Live heap, radio timing and field delivery remain unverified.`);
}

function start() {
  initFleet();
  initDelivery();
  initRecovery();
  if (study.outages) initOutage();
  initRoaming();
  initLimits();
  choices("layout36",radioOptions.map(([key,name])=>[key,name+"<small>"+regionalRow(key).radios+" radios</small>"]),
    "six-fast",showRegional);
  choices("deadline36",[["ten","10 seconds"],["minute","1 minute"]],"ten",showRegional);
  showRegional();
  regionalSteps();
  venueCadence();
  choices("accessCells",["1","2","4"].map(k=>[k,k==="1"?"1 cell":k+" cells"]),"4",showVenues);
  choices("trunks",venueLinks.map(([k,,,n,d])=>[k,n+"<small>"+d+"</small>"]),"parallel",showVenues);
  showVenues();
  choices("upgrade", upgrades.map(([mode,name])=>[mode,name+"<small>"+study.passes.find(r=>r.mode===mode).radios+" radios</small>"]), "ridge", showScale);
  choices("crossing", [["pass","One pass"],["bypass","Two passes"]], "bypass", showScale);
  showScale();
  choices("topology", Object.entries(routes).map(([key,route]) => [key, graphIcon(key) + route.name]), "star");
  choices("demand", scenarios.map(([key,label]) => {
    const row = study.stories.find(r => r.load === key);
    return [key, label + `<small>${hourly(row,"all_planned")}/hour</small>`];
  }), "event");
  showStory();
  const workload = Object.entries(loads);
  options("load", workload.filter(([key]) => study.runs.some(r => r.load === key)));
  options("tier", workload);
  options("metric", Object.entries(metrics).map(([key,[name]]) => [key,name]));
  loadPlans();
  topologies();
  outage();
  radioPlans();
  sensitivity();
  html("holdout", table(["Workload · plan", "Schedule", "Local ≤10 s", "Between cells ≤10 s", "Verified / planned", "Readings collected"],
    study.holdout.map(r => [loads[r.load] + " · " + title(r.plan), title(r.mode),
      pct(r.local_ten_pct), pct(r.remote_ten_pct), ratio(r.all_verified, r.all_planned), pct(r.landed_pct)]),
    "Private chat arrivals, receipts by close and routine reading collection"));
  const primaryFile = file => /^loracell-(service|repair-order|air-|restart|outage|r2|routes)/.test(file.name);
  const files = [...study.files].sort((a,b) => Number(primaryFile(b)) - Number(primaryFile(a)));
  html("downloads", files.map(f => `<div><a href="${f.name}" download>${f.name}</a> · ${count(f.rows)} rows<code>${f.sha256}</code></div>`).join(""));
  const changes = {
    load: loadPlans, plan: loadModes, mode: compare, metric: compare,
    network: variation, scope: variation, stress: sensitivity, outage, graph: outage, cut: outage,
    graphload: topologies, graphmetric: topologies, tier: radioPlans, sort: radioPlans
  };
  for (const [id,handler] of Object.entries(changes)) el(id).addEventListener("change",handler);
  el("error").hidden = true;
}
start();

function towerTrials() {
  const samples = [...document.querySelectorAll("#upgrade-results [data-load]")];
  const controls = el("trial-controls");
  function update() {
    const protocol = controls.querySelector("input:checked").value;
    for (const panel of samples) {
      panel.hidden = panel.dataset.protocol !== protocol || panel.dataset.load !== value("offered");
    }
  }
  options("offered", samples.filter(p => p.dataset.protocol === "meshcore")
    .map(p => [p.dataset.load, p.dataset.rate]), "packed");
  controls.addEventListener("change", update);
  controls.hidden = false;
  update();
}

// An older bookmark can point into more than one nested disclosure.
function revealStudy() {
  const target = document.getElementById(location.hash.slice(1));
  if (!target) return;
  let changed = false;
  for (let node = target; node; node = node.parentElement) {
    if (node.tagName === "DETAILS" && !node.open) {
      node.open = true;
      changed = true;
    }
  }
  if (changed) target.scrollIntoView();
}
towerTrials();
window.addEventListener("hashchange", revealStudy);
revealStudy();
