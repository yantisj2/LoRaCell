// Copyright (c) 2026 Jonathan Yantis. MIT.
"use strict";

const links = [...document.querySelectorAll(".service-tabs a")];
const panels = links.map(link => document.querySelector(link.hash));

function showService() {
  const hash = location.hash;
  // Keep bookmarks into the original studies working, including offline file URLs.
  if (/^#[a-z][a-z0-9_-]*$/i.test(hash) && !document.getElementById(hash.slice(1))) {
    // Finish pending local font requests before navigating away in WebKit.
    document.fonts.ready.then(() => {
      if (location.hash === hash) location.replace("compare.html" + location.search + hash);
    });
    return;
  }
  const selected = Math.max(0, links.findIndex(a => a.hash === hash));
  links.forEach((link, i) => {
    if (i === selected) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
    panels[i].hidden = i !== selected;
  });
  if (hash === links[selected].hash) {
    document.getElementById("services").scrollIntoView({ block: "nearest" });
  }
}

window.addEventListener("hashchange", showService);
showService();
