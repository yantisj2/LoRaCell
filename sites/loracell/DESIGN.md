---
name: LoRaCell 2G (TDMA)
description: Compare tower upgrades for existing networks and inspect simulated delivery.
colors:
  forest: "#224d3e"
  pine: "#286853"
  tint: "#cce7d8"
  base: "#617b73"
  meshcore: "#a86a3f"
  meshtastic: "#776797"
  ink: "#24342e"
  muted: "#52655d"
  line: "#d0ddd6"
  route: "#93aea0"
  control: "#83998e"
  branch: "#719484"
  quiet: "#608573"
  broken: "#a95d4b"
  break: "#943b28"
  mist: "#eaf1ed"
  paper: "#f7f8f4"
  white: "#ffffff"
typography:
  display:
    fontFamily: "Schibsted Grotesk, sans-serif"
    fontSize: "clamp(2.75rem, 5.4vw, 4.625rem)"
    fontWeight: 500
    lineHeight: 1.08
    letterSpacing: "-.035em"
  body:
    fontFamily: "Schibsted Grotesk, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.65
  section:
    fontFamily: "Schibsted Grotesk, sans-serif"
    fontSize: "clamp(1.8125rem, 3.2vw, 2.625rem)"
    fontWeight: 500
  subheading:
    fontFamily: "Schibsted Grotesk, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 550
  legend:
    fontFamily: "Schibsted Grotesk, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 550
  label:
    fontFamily: "Schibsted Grotesk, sans-serif"
    fontSize: ".88rem"
    fontWeight: 550
rounded:
  track: "2px"
  action: "3px"
  segment: "6px"
  select: "7px"
  context: "8px"
  map: "12px"
spacing:
  filters: "1.25rem"
  section: "clamp(2.6rem, 5vw, 5.5rem)"
components:
  navigation:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.muted}"
  select:
    backgroundColor: "{colors.white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.select}"
    padding: ".7rem 2.2rem .7rem .85rem"
  select-disabled:
    backgroundColor: "{colors.mist}"
    textColor: "{colors.muted}"
  track:
    rounded: "{rounded.track}"
    height: ".85rem"
  map:
    backgroundColor: "{colors.mist}"
    textColor: "{colors.ink}"
    rounded: "{rounded.map}"
    padding: "1.4rem 1.6rem 1.6rem"
  disclosure:
    textColor: "{colors.pine}"
    padding: ".85rem .2rem"
---

# Design System: LoRaCell 2G (TDMA)

## Overview

**A shared radio landscape**

Keep the approved green peaks, LoRaCell wordmark and Schibsted Grotesk. Set 2G on the wordmark baseline with (TDMA) as a smaller subscript. The homepage uses the radio valley as the edge of the introduction. Its four service links pair a small line drawing with a text label. Each opens one planning decision and one bounded example. On phones, the valley spans the screen under the introduction.

The mesh comparison begins with a four-site handset table. Align counts, percentages and short bars under both receipt deadlines so the one-minute result never hides a slow return. Keep the earlier 24-site model separate. Open the detailed studies on request and preserve their links.

Keep the numbers in daylight. Pale backgrounds and aligned values let readers follow a model across columns and check the counts behind a percentage.

- Paired bars with printed percentages
- Numbered routes with a shape key
- Flat sections with thin rules

## Colors

Forest marks the current section and selected results. Pine squares mark towns, with an extra outline for a second radio. Pine marks LoRaCell comparisons and links. The base schedule uses gray-green, MeshCore uses rust and Meshtastic uses violet. Use ink for values and muted green for supporting text.

## Typography

Use locally hosted Schibsted Grotesk with its default proportional numerals. Balance headings, keep ordinary paragraphs within 74ch and reserve monospace for file hashes. Right-align numeric cells so values scan vertically.

## Layout

Center the content up to 1184px wide with 56px desktop gutters. Give the schematic 35% of the comparison and leave a 3.5% gap. Tighten spacing at 1060px. At 920px stack the two scenario controls and put the map below the chart. At 1110px move navigation to its own row. Use two rows of three links below 650px. At 640px repeat the metric labels for each network.

## Elevation & Depth

Alternate paper and mist bands without shadows. On phones, pin the first table column within its own scroll region.

## Shapes

Use fine horizontal rules between records. Give maps the softest corners. Show hubs as circles numbered by site ID, towns as pine squares labeled with their radio count and quiet sites as open circles. A double outline marks each two-radio town.

## Components

- **Navigation** uses stronger green text for the current section. Hover underlines links. Keyboard focus has a 2px pine outline.
- **Scenarios** pair three labeled route diagrams with three traffic levels. Use native radio groups with a pine selection and visible keyboard focus.
- **Earlier studies** use labeled native selects at least 46px tall. Hover adds a pine border. A single choice stays legible on mist with the arrow removed.
- **Delivery bars** use a common scale with quarter marks. Print the percentage beside the track and the population in the caption or note.
- **Route maps** pair a dashed line and a cross with the link cut checkbox. Reveal routes over 400ms only when the reader allows motion.
- **Roaming** pairs a permanent address with an example visiting assignment. Prefixes identify operators in the ring. Filled and outlined marks show the same opening messages under each routing choice, with counts in text.
- **Routing memory** pairs cell and network counts with the estimated cost at one hub, across a network and across all networks. Highlight the single-hub total in mist. Label estimates separately from simulation results.
- **Disclosures** group counts and assumptions under summaries that underline on hover. Keep table regions keyboard accessible.

## Do's and Don'ts

### Do:
- **Do** keep both population labels visible at phone widths.
- **Do** show planned counts alongside delivery rates.

### Don't:
- **Don't** substitute zero for an unavailable percentile.
- **Don't** rely on color alone to show a failed link.
