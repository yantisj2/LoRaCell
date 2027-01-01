# LoRaCell 2G (TDMA) · Security review and key management

**Pilot proposal · 31 December 2026.** Give every client radio its own
credential with home. Require an independent pre-shared key (PSK) on
each backbone and inter-operator link. Give each private chat group a
separate key. A border operator can then change a link key without
contacting subscribers. Losing a radio never requires replacing other
clients' individual credentials.

[Findings](#what-the-prototype-checks) · [Enroll a radio](#enroll-a-radio) ·
[Peer two networks](#peer-two-networks) · [Multicast chat](#multicast-chat) ·
[Rotation and recovery](#rotation-and-recovery)

## What the prototype checks

The [diagnostic field visit](loracell-core/diagnostics.md#authenticated-field-visit) is a separate, short-lived pairwise test. A trusted USB session provisions a temporary key for authenticated activation and encrypted test traffic. It grants no enrollment, directory, routing or configuration privileges. The results below describe the network design and offline tools.

| Priority | Observation in the offline tools | Decision before carrying private traffic |
|---|---|---|
| Blocking | [Border eligibility](../tools/loracell_border_plan.py#L16-L45) defaults to verified and current. The handshake counts four transmissions. | Require a successful session for the exact authorized endpoints and key version. Missing verification denies service. |
| Blocking | [Invited admission](../tools/loracell_onboarding/admission.py) budgets a proof and reply. [Roaming](../tools/loracell_roam_proof.py#L87) receives a validity decision. | Implement first trust, confidential grant delivery, durable replay protection and revocation. |
| Blocking | The [config signer](../tools/loracell_config_sign.mjs) generates a new review key on each run. The [decoder](../tools/loracell_config_binary.py#L124) expects external verification. | Pin the operator authority independently. Reject development signer slot zero in production. |
| High | The [reader](../tools/loracell_config.py#L65-L86) includes invalid input in exceptions. A rejected line containing a synthetic PSK marker echoed the marker. | Keep secrets out of the parser entirely. Report only the source, line number and error category before using it in an operator console or CI. |
| High | [Regional chat](loracell-groups/findings.md#reading-the-evidence) fixes membership for a run. | Authenticate the publisher, change keys on membership changes and charge for key delivery. |

An offline check used both pairs in the [example plan](loracell-core/configuration.md#peering).
With default arguments, substituting a different remote node or an unlisted,
unblocked domain in the input to `grants()` still returned roaming and home
DM service. Explicit `verified=False` returned no services. The helper
assumes a caller has already verified delegation. This is a simulation
boundary. The [envelope fixture](../tools/test_qk_envelope.mjs) exercises
real cryptographic operations with disposable keys. The [two-radio bench](two-node-test.md)
exercises synthetic traffic. Neither establishes deployed authentication.

## Who holds what

| Credential | Holders and authority | When it changes |
|---|---|---|
| Operator trust | Offline signing authority, pinned public roots on enrolled devices. Delegate narrowly scoped configuration, admission and tower signing rights. | Replace a delegate independently. Plan root rollover separately. |
| Client PSK | One radio and its home admission service, including the protected directory replica. Only for admission and establishing sessions. | Reprovision that radio on exposure, replacement or scheduled credential retirement. |
| Access session | Radio and its current serving cell, limited to the authorized lease. | Fresh admission, renewal, handoff, reset or uncertain state. |
| Infrastructure link | Two named boards. Each has a distinct device private key. Each pair has its own PSK. | Refresh session keys on reconnect and at usage or age limits. Replace PSKs per link. |
| Native DM and receipt | The two verified endpoint radios, with separate encryption and receipt keys. | Reverify changed endpoint keys or ownership. A link change preserves the conversation. |
| Private group | One trusted home group service and the current enrolled member radios. | New, independent key for each membership change or planned rotation. |

Use a cryptographically secure generator for independent 32-byte secrets.
Never derive a fleet from a master key installed on every board. A short
code, network name, Wi-Fi password or hopping sequence cannot authorize
a device. [RFC 9257 §§6–8](https://www.rfc-editor.org/rfc/rfc9257.html#section-6)
provides useful guidance on pairwise PSKs, entropy and identity exposure
in TLS. These are design principles for the radio protocol.

## Enroll a radio

**First establish trust off air.** A blank radio cannot authenticate its
first network from a beacon alone. For the pilot, use
an operator-controlled provisioning station and a direct USB connection
under physical supervision. The station, cable and device firmware are
inside the trust boundary. An arbitrary USB host gets no enrollment rights.

1. **Approve.** Verify the person and radio locally. Have the radio generate
   its private endpoint key locally and prove possession. Bind a single-use
   invitation to its public key, intended home, allowed role, random claim ID
   and expiry. Confirm the key fingerprint on the device or via a trusted
   inventory. An optional QR contains the signed invitation and public
   profile only. A copied QR cannot redeem itself. Keep first claims
   invitation-only. A phone pairing gives local UI access only.
2. **Provision.** Home generates the radio's PSK once. Install it and the
   independently verified public trust profile through the controlled local
   connection. Store the matching pending record sealed at home. Verify
   possession with a fresh challenge, then erase temporary copies. Never
   type, print, photograph or export the PSK to the phone. For remote setup
   later, require a preinstalled operator trust anchor and a previously
   verified radio provisioning public key. The phone can relay a signed,
   device-encrypted package bound to the claim and version. Otherwise use USB.
3. **Join.** Use [public discovery](loracell-site-beacons.md#how-a-client-requests-access)
   only to find current signed bootstrap control. A client must be able to
   locate and verify it without a group or data hopping key. Require valid timing and
   an authorized request slot. Send a rotating lookup hint and a fresh
   [individual proof](qk-cell.md#registration-and-renewal) bound to home,
   target network, cell, boot context and durable transaction. The PSK
   stays off RF. Bound lookups, pending requests, retries and error traffic.
4. **Commit once.** Home verifies the proof, checks invitation and ownership,
   then records consumption and the resulting binding in one recoverable
   transaction. In a [directory pair](loracell-core/findings.md#failure-and-replacement)
   wait for durable replication before granting permanent ownership.
   A lost reply lets the same device prove the same claim again and get
   the same assignment with fresh protection. Reject competing claims.
   Expire unclaimed reservations. A permanent ID alone grants no airtime.
5. **Serve.** Home protects the grant for the radio and separately releases
   only the scoped access session to the authorized serving board over a
   confidential authenticated path. Bind both to the same serving identity,
   generation, rights and expiry. Fence the old binding. Require mutual
   confirmation before normal traffic. Keep a separate client-to-home
   session for confidential key updates and group submissions. The serving
   board never receives its keys. A visiting operator forwards proof to home
   and receives only visitor session rights. Suspend new visits without home
   authorization. Never replicate the directory to a peer.

If the cell needs a shared page or hopping secret, deliver the current
version privately after admission. Keep it separate from chat. A member
who has that secret still cannot sign schedules. For a cell rekey use the
same individual update path and leave signed bootstrap control available
to clients that slept through the switch.

Keep the [radio's endpoint keys](loracell-client-messaging.md#first-conversation)
independent of the home PSK. Verify contacts out of band for a private
pilot and require explicit approval on a key change. Relays rewrap the
same encrypted DM. Preserve its ID, deadline and duplicate history across
rotations. Only the sender checking the recipient's [receipt for that exact
DM](qk-delivery.md#what-the-sender-learns) confirms it. A legacy gateway
that translates text can read it. Label that route and require opt-in.

## Peer two networks

Use **one link implementation** for a feeder, a backbone hop and a border.
Only the authorization policy differs. In the example, Ridge to North
and Valley to South need two unrelated PSKs.
Keep `trust-profile county` as a reference. Resolve it against a signed
inventory of allowed pairs and opaque local key references. A channel
slot, profile match or `peer-mode open` only selects an opportunity to talk.

1. The two operators independently confirm board public-key fingerprints,
   domains, roles, direction, prefixes, services, limits and expiration.
   Each signs its own delegation. One designated issuer generates the
   link PSK once. Provision the same value at both ends through a separate
   authenticated confidential channel. Keep it outside startup files, twins
   and image manifests. Disable the link if the reference cannot be resolved.
2. For fixed links evaluate a maintained implementation of
   [Noise KKpsk0](https://noiseprotocol.org/noise.html#pre-shared-symmetric-keys)
   with pinned X25519 static keys, ephemeral exchange, ChaChaPoly and
   SHA-256. Require both device authentication and the PSK. Bind protocol
   version, link purpose, ordered domains and node IDs, link ID, key version
   and agreed policy identifiers into the handshake context. Each side
   enforces its own policy floor. Use protected finish and acknowledgment
   before enabling forwarding. No early routes, algorithm downgrade or
   keyless fallback. Check packet sizes and lossy delivery before adoption.
3. Enforce the [bilateral policy](loracell-peering.md#bilateral-policy)
   on every direction, including cached handles. Permit only the exact
   source prefixes and agreed visitor services. Verify the return path.
   Default deny transit, third-party routes, management, directory sync,
   priority changes, sensors, groups and legacy bridging. Bound sessions,
   route changes, queue depth and airtime per neighbor. Withdraw expired
   routes and reauthorize queued work. A backup must qualify independently.
4. Isolate site Wi-Fi. Authenticate board identities and roles above the
   LAN. Enforce end-to-end confidentiality and authentication between
   directory holders and between management endpoints across all hops.
   A relay can drop packets or observe timing. Keep client PSKs, contact
   lists and portable backups off ordinary forwarding boards.

## Multicast chat

**Multicast the post. Unicast the key.** Start with one opt-in, private,
24-member group inside one operator. Use signed public announcements
for open channels where anyone may listen. Public announcements need
publisher authorization and replay checks but no listener key distribution.

For private chat, the pilot trusts the home operator to read posts and
attest who submitted them. Tell members this at join. A radio can be
admitted to the network without belonging to any group.

1. **Join.** The owner approves a particular enrolled radio and generation
   as reader, poster or administrator. Keep these permissions separate.
   Name the group by origin region, network and group ID. Store its roster
   at home. For each addition, stage a new group version. Send the new key
   and its validity to each eligible reader in a separate message protected
   by that radio's home session. Never give a newcomer the previous key.
   Verify installation separately from ordinary post delivery.
2. **Publish.** The radio submits the text over an individually authenticated
   confidential channel to the group service. That service checks current
   posting rights and rate limits, takes the author from the verified
   session, deduplicates submissions and assigns a durable group sequence.
   Only this service encrypts new multicast posts. Bind origin, group,
   key version, sequence, author, enrollment generation and expiry to the
   protected post. Use a unique nonce for every encryption under that key.
3. **Verify origin.** Any reader with the group key could construct a valid
   group tag. Require [source authentication](https://www.rfc-editor.org/rfc/rfc4046.html#section-2).
   Accept only service-approved ciphertext at towers, via an
   authenticated path from the group service. For the local pilot, test
   the [signed page commitment](qk-delivery.md#three-subscription-groups)
   over the exact protected post and transmission context. Receivers must
   verify the tower signature, matching commitment, group tag, version,
   freshness and replay window before display. A missed commitment means
   wait for a valid repeat. This authenticates the operator's attribution.
4. **Forward.** Route one protected copy per interested branch and multicast
   in each participating cell, with bounded repeats. Reuse immutable inner
   ciphertext and refresh outer hop protection. Deduplicate by group,
   version and sequence. Report acceptance and expiry. Never infer that
   everyone received a post. Use individual DMs for required check-ins.
5. **Change membership.** Generate fresh random material on joins to keep
   history private, and on removals to protect future posts. On removal
   immediately stop old-key publication, cancel old repeats and pending
   grants, and discard any staged key the removed radio might know. Rekey
   only the remaining members. Never send the new key encrypted under the
   old group key. Resume only under the new version. A member who missed
   several changes reauthenticates and fetches just the current version
   after a fresh membership check. No old-key fallback or automatic history.
   A lost radio may retain past plaintext. Existing members can copy it.

For example, removing one radio from a 24-member group requires **23
individual key deliveries once**, then ordinary multicast resumes. A tower
handoff by a continuing member changes access keys only. An offline reader
can miss posts without blocking the other 22. Batch planned additions at
an announced cutover. Never delay a removal to fill a batch.

**Across networks**, leave group exchange closed for the pilot. A later
exception needs explicit origin export, host import and recipient opt-in
for that exact group. Keep membership and key issuance at home. Foreign
relays get ciphertext only. Require a verifiable origin signature on the
post or a signed batch before relying on an untrusted serving tower. A
peer PSK cannot establish authorship. Keep translating gateways out of
private groups. For privacy even from home, evaluate endpoint-controlled
group keys and author signatures in a separate study, including the
recovery and state costs of [MLS](https://www.rfc-editor.org/rfc/rfc9420.html#section-16.6).

### Airtime and lost updates

The [saved group trials](loracell-groups/runs.csv) show why a broadcast
cannot establish that everyone has a new key. In the light `range4`,
`spread`, `spare`, 104-member case, **72,413/76,323** listener opportunities
succeeded within 60 seconds. Only **249/741** posts reached all 103 intended
listeners by then. **492** missed at least one listener. At one hour,
**77/741** still fell short. These are post decodes with fixed membership,
including missed uploads. They do not measure key delivery.

The model used 416 clients at 24 sites with four extra hub radios, star,
line and ring, seeds 61305, 61319, 61330 and 61342, two scored hours per
trial. See the [study limits](loracell-groups/findings.md#reading-the-evidence).

| Group size before removal | 24 members | 104 members |
|---|---:|---:|
| Individual deliveries after removing one | 23 | 103 |
| Aggregate downlink TX with one 88-byte SF10 packet each | 6.23 s | 27.90 s |

This is arithmetic only. The [earlier 88-byte grant](qk-delivery.md#three-subscription-groups)
costs [270.848 ms](../tools/qk_cell.py#L14) at SF10, BW500, 4/6. Multiply
by remaining radios. The totals exclude routing, retries, guards,
acknowledgments and waiting. The key grant **exceeds** the 209.408 ms
of airtime in a [64-byte SF10 appointment](../tools/loracell_shared.py#L314).
Test a longer reservation or fragmentation. Charge separately
for the 32-byte page commitment. Appending a [64-byte Ed25519 signature](https://www.rfc-editor.org/rfc/rfc8032.html#section-5.1.6) to
a 64-byte packet would take 369.152 ms at that PHY. Neither approach can
inherit the published chat rates without a new schedule and matched run.

## Rotation and recovery

**Rotate sessions routinely. Replace roots deliberately.** Keep one small
record per scope with an active key reference, one spare reference, version,
state, activation and hard expiry. Persist a minimum acceptable version
and revocation status independently of the two slots. Track policy, owner,
lease and key generations separately. A routine renewal never changes
who owns an address.

| Event | Procedure |
|---|---|
| Client renewal | Stagger starts over days 24–27 of a 30-day grant. Make a fresh session. A radio asleep past day 30 has to rejoin with its still-valid device credential before sending data. It can skip missed session generations. |
| Planned link PSK change | Stage the same fresh link PSK at both ends. Test mutual possession and read back durable readiness before scheduling cutover. Rotate the backup first, verify traffic both ways, then change the primary. |
| Client PSK replacement | For the pilot use the trusted provisioning station again for just that client. Stage and test the new credential on the radio and at home. A future signed, device-encrypted package can automate planned changes. A retired or lost root without independent recovery trust requires local re-enrollment. |
| Planned group rotation | Pace individual deliveries over ordinary service. Repeat authenticated cutover notices. Track readiness per radio, cap retries and stagger catch-up. Lagging members lose only that group's traffic until resynchronized. |
| Signing authority rollover | Use the offline authority to sign successor keys with higher versions. Distribute before activation and keep a verifiable recovery path for sleepers. If the only trusted root is compromised, re-pin independently. |

Before a planned switch, only the active key carries normal traffic.
Use the spare for proof under a pending version. Persist the agreed
activation, then transmit under one version. For routine link changes
only, allow a bounded receive window for already outstanding old traffic.
Keep separate replay windows. No new grants, policy changes or extension
under the retiring key. Erase it at cutoff. If readiness is uncertain,
defer before commit while old authority remains valid. After commit,
reconcile using authenticated installed-state reports or use an independent
recovery path. Never switch back on silence. Use a higher version for repair.
Treat the same version with different material as a conflict. Refuse
another rotation while the spare slot is occupied unless revoking it.

The [saved renewal calendar](loracell-onboarding/calendar.csv) supports
staggering. With early starts, 11,264/11,264 grants renewed by day 30.
Starting everyone in the last 15 minutes renewed 7,534/11,264 and missed
3,730. Both use the same [32 seeds](loracell-onboarding/month.csv), 352
residents per seed, 24-site ring geometry and four extra hub radios.
This [control-only model](../tools/loracell_onboarding/month.py) approximates
unloaded feeders. It tests neither PSK replacement nor live application load.

### Suspected compromise

**Skip overlap.** Revoke locally immediately, persist the revocation,
invalidate any staged material accessible to the affected party, terminate
sessions, withdraw associated bindings and notify every relevant authority.
Never rely solely on a suspect key to deliver its replacement.

- **Lost client radio.** Revoke the enrollment generation and pending
  invitations. Retire its endpoint binding, rotate affected groups and
  any shared cell secrets it knew. Reverify its replacement with contacts.
  A lost paired phone alone calls for removing its pairing and assessing
  cached messages and access to the radio.
- **Lost tower or border.** Revoke its board identity and delegations.
  Replace the PSK on every link touching that board, site credentials and
  exposed signing or group material. Reauthenticate affected clients. Keep
  an independently authorized alternate running. If the board also held
  the home directory, assess every client credential it could read.
- **Disconnected site.** Revocation cannot arrive during a partition.
  Bound stale service by a signed revocation freshness deadline independent
  of the 30-day client lease. Stop new admissions, sensitive publication
  and route expansion when authority is unavailable. Stop cached service
  at the earliest applicable expiry or freshness deadline. Require current
  revocations before resume. Set and test this outage tolerance per service.

### Keep the implementation small

- Use one protected keystore, one version/activation state machine and
  one policy check before releasing work. Expose **enroll, stage, verify,
  activate, revoke** and a status view showing scope, version, expiry,
  readiness and last authenticated contact. Log the operator, change and
  outcome locally. [Exclude secrets](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)
  from logs, crash dumps, CLI arguments, Git and support bundles.
- Use reviewed libraries. Follow [QK key separation](qk-cell.md#trust-time-and-channel-hopping)
  with [HKDF](https://www.rfc-editor.org/rfc/rfc5869.html#section-3.2)
  for distinct purposes and directions. Use full authenticated encryption
  tags, unique [nonces per key](https://www.rfc-editor.org/rfc/rfc8439.html#section-4)
  and bounded receive windows. Advance replay state only after verification.
  Reserve sender counters durably before use. After a crash, skip uncertain
  reservations or establish fresh keys. Halt on rollback or wrap. See
  [RFC 8613 Appendix B](https://www.rfc-editor.org/rfc/rfc8613.html#appendix-B.1).
  Static PSK derivation alone offers no forward secrecy.
- Protect firmware boot and updates, local storage and debug access.
  Verify platform support separately on the [ESP32-S3](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/security/security.html)
  and client hardware. Seal removable media and [backups](https://csrc.nist.gov/pubs/sp/800/57/pt1/r5/final).
  Keep recovery keys and current generation floors separately offline.
  Practice restoring a standby without reviving revoked credentials.

## Checks before a pilot

1. Reject missing credentials, wrong board or prefix, stale policy, wrong
   link PSK, replayed proofs, duplicate claims and an unauthorized backup.
   Drop each rotation message in turn. Cut power at each durable transition.
   Verify no fallback, counter reuse, double owner or secret in diagnostics.
2. Test a dormant client missing multiple versions, a lost final grant,
   an isolated directory, a revoked visitor and a stale backup. Require
   signed control and valid timing after reset. Tower page signatures alone
   leave [timing source authentication](qk-cell.md#trust-time-and-channel-hopping)
   open.
3. Test an unauthorized poster with the group key, a removal after staging,
   a stale queued repeat, a late joiner, a missed commitment and offline
   catch-up. Measure actual key installations, listener reach and whole-post
   delivery separately. Verify zero unauthorized admissions and displays.
4. Serialize and measure real frames, including the 48-byte proof and
   reply, 24/26-byte restart budget, four-frame peer exchange, key grants
   and signed pages. Four 48-byte objects plus the 24-byte envelope fill
   a [216-byte parcel](../tools/loracell_interregion.py#L26) exactly.
   Recheck storage against the [96-byte sealed directory record](loracell-core/findings.md#storage-per-directory-holder).
   Run matched workloads and preserve the [verification limits](loracell-simulator-verification.md)
   before making capacity claims. Keep model, compiled controller and
   authorized radio measurements separate.
