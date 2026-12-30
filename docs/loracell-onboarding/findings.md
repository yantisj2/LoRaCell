# Client onboarding and restart recovery

**Keep the identity through a restart. Recheck the device before reopening data.** Let existing residents use their recorded roster positions while new registrations wait. A populated control channel can preserve almost every submitted DM while preventing many replies from being created. Count both planned messages and actual submissions.

## Topology and measurement

The integrated experiment replays 468 four-hour simulations of 352 residents. Four dual-radio MR hubs connect four busy SR towns and 16 SR home extenders. The backbone is a LoRa ring. Co-located radios use local Wi-Fi. There is no Internet backhaul, BLE, added link budget or legacy traffic. The busy load averages 8,392 planned DMs per scored hour in the 24-seed panels. There are 7,040 routine readings and 192 critical reports per scored hour, plus group and event chat. The 0–3 backbone link fails for 15 minutes. Shared backup, timed routing, short receipt records and selective repeated downlinks are active in every arm.

The opening hour warms the system. The next two hours contribute conversation openers and group and sensor events. The last hour allows unfinished work to drain. The incident starts 135 minutes into the run. This leaves **105 minutes to observe a burst**. Every uncompleted request remains in the denominator. Applicants contribute registration traffic. They do not create extra chat, sensors, subscribers or guaranteed seats after claiming an ID. These experiments measure protection of a fixed load and the rate of completing registration, not added application capacity.

For each seed the simulator checks identical planned conversations, subscriber populations and sensor counts. The primary comparison counts all six planned turns of conversations opened within the 15-minute incident, including replies prevented by earlier losses. The separate submitted measure counts generated messages during those 15 minutes, including unsent uplinks. Both require the recipient's proof at the sender within one hour of the opener. Sensor and group figures use events generated within the incident. An alarm has a three-minute deadline. Group reach counts intended listeners, with separate 60-second and eventual scores. An entire group post can fail together.

## Findings

| Incident during backbone cut | Planned DMs confirmed | Submitted DMs confirmed | Routine sensors | Critical ≤180 s | Group ≤60 s | Group eventual | Resident return p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| No onboarding | 99.802% | 99.929% | 98.660% | 100.000% | 84.653% | 99.353% | — |
| One new client per site over two hours | 99.792% | 99.929% | 98.620% | 100.000% | 84.213% | 99.405% | — |
| 500 open claims | 99.824% | 99.941% | 98.667% | 100.000% | 84.472% | 99.767% | — |
| 500 invitations | 99.763% | 99.934% | 98.497% | 100.000% | 82.893% | 99.327% | — |
| 500 scheduled invitations | 99.792% | 99.909% | 98.447% | 100.000% | 84.472% | 99.327% | — |
| One 48-client hub restarts | 99.771% | 99.929% | 98.558% | 100.000% | 83.282% | 99.224% | 80 s |
| One 24-client town restarts | 99.730% | 99.901% | 98.615% | 99.913% | 84.239% | 99.327% | 180 s |
| Hub and town restart plus 500 open claims | 99.685% | 99.882% | 98.426% | 99.913% | 79.710% | 99.275% | 160 s |
| Eight restart together plus 500 open claims | 99.752% | 99.904% | 98.255% | 99.826% | 77.510% | 99.224% | 100 s |
| Eight restart in sequence plus 500 open claims | 99.575% | 99.839% | 98.158% | 99.826% | 79.167% | 99.172% | 140 s |

Use the [pooled counts](summary.csv) to see denominators, local results and the worst run. For the ten principal arms, 12 initial seeds and 12 further seeds are also shown separately. These panels overlap the pooled counts. Exploratory arms have only the first 12 seeds. [Paired intervals](paired.csv) resample matched whole seeds 2,000 times. They are descriptive and do not establish a field guarantee or equivalence between policies.

### Where the network loses service

- **A busy hub cannot recover by asking everyone to contend again.** In the 12 exploratory seeds, only 37 of 576 residents returned in 105 minutes without throttling. Planned DM confirmation involving that hub fell to 2.49%. Throttling alone returned everyone with a 33-minute p95, but incident sensor success was only 91.83% across the region. A scheduled roster without the five-beat pause took 14 minutes 40 seconds at p95. The proposed recovery frame reduced that to 80 seconds in both panels.
- **Watch the affected sites.** Across 24 trials of a single restarting hub, 1,101 of 1,152 clients were back at 80 s and 1,145 within 15 minutes. The slowest took 46 minutes 10 seconds. Planned confirmation involving this hub was 98.35% against its 98.73% baseline. Routine reports originating there fell from 97.92% to 97.26%. A 99% regional score can hide weaker local service.
- **Protect late retries for the entire incident.** In 12 initial tests of simultaneous eight-site restart plus 500 applicants, a burst with admission reopened to both classes eventually left 17 of 3,456 residents without a grant. Planned confirmations fell to 95.65%. The protected variant reached 99.69% on those seeds and 99.81% on the additional 12. Pooled, 6,910 of 6,912 residents returned by the end. Two clients still lacked a decoded grant. Every simultaneous eight-site trial exceeded 99% planned confirmations, yet the two-site version had one trial at 97.91%. Neither a larger incident nor a smaller one is uniformly harder.
- **The interruption costs real service.** In the eight-site simultaneous case, routine delivery fell by 0.405 percentage points (paired 95% interval −0.613 to −0.232), from 41,674 to 41,503 of 42,240 reports. Critical reports lost two of 1,152. Eventual regional group reach slipped from 3,839 to 3,834 of 3,864 listener opportunities. Within 60 seconds, reach fell by 7.14 points (−11.30 to −3.30). Event chat within one minute fell from 80.75% to 77.01%. Only 93.44% of incident submissions had proof before the link recovered. A 100 s stagger during the same incident improved one-minute group reach by 1.66 points but reduced planned DM confirmation and routine sensor delivery. Defer elective work until the backbone is healthy. The stagger experiment does not justify triggering simultaneous reboots.

### How quickly new users get in

| 500 applicants across four SR towns | Registered by 15 min | By 60 min | By 105 min | First-attempt policy |
|---|---:|---:|---:|---|
| Open registration | 28.3 | 118.5 | 210.8 | Adaptive public gate |
| Pre-issued device credentials | 87.6 | 361.4 | 500.0¹ | Adaptive public gate |
| Pre-issued credentials with a roster position | 309.2 | 499.9 | 500.0 | Assigned request, then shared retries |

These are means per run. ¹ One of 12,000 invited clients had no decoded grant at the cutoff. Scheduled invitations completed 12,000 of 12,000, with a median of 12 minutes 10 seconds, p95 of 33 minutes 50 seconds and maximum of 69 minutes 20 seconds. This requires a roster or invitation order known ahead of time. It does not reserve ongoing client service. The scheduler stores at most eight live public exchanges, in addition to the provisioned roster. Claimants that have not yet been called wait on the client side.

At 500 applicants, estimated direct admission cost fell from 500.7 s of summed RF airtime across all radios for open registration to 189.4 s for scheduled invitations. These are totals per four-hour run, including signed control allowance, every colliding client TX, grant TX and marginal feeder cost. Retransmission and traffic shifts elsewhere can change total network TX. The signal allowance is conservative for active beats and assumes no extra idle broadcast. The busiest observed queue was 107/192 and the peak rolling site TX was 999.9 s. Extra airtime in a different calendar position cannot serve a client without an authorized turn.

Ordinary onboarding completed 574/576 new registrations, with 140 s median and 600 s p95. Small exploratory bursts with a fully open initial gate completed 598/600 at 50 arrivals and 2,301/2,400 at 200. Concentrating 500 at one site completed only 626/6,000. With no adaptive throttle across four towns, 18/6,000 finished. In the separate all-at-once renewal trial, all 4,224 credentials renewed, with a 30 minute 40 second p95. These results motivate a signed wait indication, pacing scheduled migrations in advance and avoiding a common renewal deadline.

The outage comparison for the adaptive open storm had a +0.022 point change in planned confirmations (−0.008 to +0.054), +0.007 points for routine readings (−0.149 to +0.154), and −0.181 points for one-minute group reach (−2.976 to +2.635). A few favorable pooled rates are insufficient evidence of improvement. Scheduled invitations reduced routine sensor success by 0.213 points (−0.518 to +0.021).

## How the scheduler works

1. **Keep ownership separate from service.** Devices have distinct claim transactions. A permanent home ID is assumed available. The home side commits once after the final proof. A completed exchange also requires a decoded response. Old attempts and duplicate fragments cannot complete a new step. An unacknowledged home commit can outlive a lost final grant. A free number does not entitle a new client to displace a resident.
2. **Borrow only the unused LR control period in this topology.** There are 332.288 ms on compact beats and 369.152 ms on full beats. Use the smaller on both. Account for 30 ms of extra signed signaling on each busy admission beat and 30 ms of guard per packet. The signal allowance is a planning charge against an already signed page. No access or backbone turn is removed during ordinary operation. A site with an active LR grant needs a different reservation.
3. **Use SF9 for open requests.** Budget six alternating transmissions of 48, 112, 128, 64, 48 and 48 bytes for initial registration. Pre-issued credentials and ordinary renewal use one 48-byte proof and one 48-byte response. These are candidate sizing assumptions. For non-hub clients each direction actually traverses the local feeder in 48-byte records using the compiled R2 queues. A long request or response requires every fragment. The hub checks its own clients locally.
4. **Throttle public contention.** In the storm profile the initial draw is one in 16. An occupied turn without a successful decode halves the next attempt probability down to one in 1,024. Idle doubles it up to one. A successful decode holds it steady. Contenders have a random 50–80 s retry timer. Collisions have no capture credit. Further steps use a bounded reservation after each response. A maximum of eight pending public transactions per site is independent of the existing roster. The public gate and the resident gate have separate histories after restart. A signed close is appropriate if the controller cannot serve new arrivals. No individual denial packets are required.
5. **Fence the old boot.** Simulate a 30 s blackout of both access and all links touching the failed site. Hold application queues and the durable roster through restart. Disable resident data until a fresh proof is processed and the client decodes a grant. A time-limited exception is never used to continue the old authorization. During the next five ten-second beats the site replaces normal access with SF9 proof slots from 1.60 to 3.84 s and grant slots from 8.20 to 9.60 s. Physical feeder and ring turns are checked for conflicts and continue. Each station can use a preassigned 24-byte proof position. Return up to five individually protected 26-byte grants per packet, with a blind later copy when time permits. Rank is implicit, and the previous allocation must be recoverable. Known alarm clients lead the initial order. Retry polls use actual proof reception. A public join cannot substitute for resident recovery.
6. **Protect stragglers.** At the end of that pause, poll clients for which a grant was never sent. Keep public first requests closed for six minutes after radio return, then keep one turn in four for returning residents. Hold queued private downlinks for the affected client until the tower sends authorization. Releases occur on beat boundaries. A bad fade can still last for minutes. For planned maintenance, the rolling experiment separates the eight site starts by 100 s and defers each affected town's enrollment queue until that site's restart. All new applicants are timed from the original common start.

## Thirty-day renewal calendar

The [calendar](calendar.csv) uses 32 rosters of 352 residents and a common initial registration time. A stable device selects one renewal start uniformly between days 24 and 27, with hard expiry on day 30. All 11,264 renewed in time, including all 2,526 weak clients. Median completion was 30 s, p95 was 110 s and the slowest took 7,390 s. Peak offered renewal count was 12 in an hour across all sites. The model spent 136.1 s of combined control TX per network over that first month, including client, grant, signal and modeled feeder airtime.

Closing all renewal service from day 25 through the start of day 27 still let every client finish in time. It raised mean combined TX to 218.1 s. A cliff test that started everyone 15 minutes before expiry completed only 7,534 of 11,264. A later outage that spans the hard deadline must stop affected service until a fresh grant is received. These runs do not justify extending expired credentials.

The long calendar is a separate event-driven control simulation, using the actual synthetic RF populations and an AR(1) shadow model. It budgets two complete light-load SF7 feeder packets on remote renewals and delays a round trip by at least one beat. It does not replay 30 days of application traffic. The four-hour integrated runs instead use compiled queues and real competition, including a synchronized 352-renewal stress case. The calendar is one initial authorization period. Continuous early renewal shortens the average interval to roughly 25.5 days.

## Verification and limits

The [independent endpoint observer](../../tools/test_loracell_e2e.py) followed the original receiver, reply dependency, forward hops, recipient-generated proof, reverse hops and final sender decode for seed 61305. Its counts matched all recorded scores for the [control](channel-audit.json), [open storm](storm-audit.json), [paired restart](pair-audit.json) and [eight-site restart](eight-audit.json). Across 75,231 optional transmissions the same-channel audit recorded zero conflicts. These runs use the corrected latest-channel check. The [verification report](../loracell-simulator-verification.md) documents the separate historical repeat and legacy gateway findings.

The simulator models successful cryptographic checks and freshness as state transitions. It does not implement key exchange, duplicate ID races, nonce persistence, cryptographic revocation or secure storage. A pre-issued appointment needs independent secure distribution. The on-air figures assume enough space for the current boot context on the signed page, unambiguous roster indexes and compact individual tags. Wakeup, PPS reacquisition, RF isolation, channel planning and CPU or flash costs still need separate verification. Registration begins after discovery. Recovery assumes clients detect the blackout within their standby cycle and can listen continuously for recovery. Existing queued data and controller state survive the modeled radio interruption. A cold reset losing custody state could perform worse.

The 192-record compiled controller handles relay queues, packing and Wi-Fi reservations with five TX and six RX buffers. Python handles enrollment, access and the receipt cache. Control-plane RF uses separate draws on the same synthetic link distribution. New clients sample local resident link conditions with replacement. Access control and full-schedule loss on weak paths, finite retry timers, group drops and blocked conversations remain in scope. The 30 ms guards, 400 ms individual TX bound and rolling 1,800 s site ceiling are checked in the model. Aggregate TX includes simultaneous transmissions on different radios. It is not elapsed wall time. No measurements of radios, clocks, regulatory compliance or field coverage are implied.

## Reproduction

Run from the LoRaCell repository with Python 3.11 and a host C compiler.

```sh
python3.11 -B tools/loracell_onboarding/replay_join.py
python3.11 -B tools/loracell_onboarding/replay_join.py --mode month
python3.11 -B tools/loracell_onboarding/replay_join.py --mode observe
python3.11 -B tools/loracell_onboarding/replay_join.py --mode full --jobs 10
python3.11 -B tools/loracell_onboarding/report.py
```

The default checks five scheduler tests and four full network replays. The month check compares all 96 calendar trials. The observer checks three full fault scenarios. Full replay checks all 468 rows of [integrated results](runs.csv), as well as the calendar and observer. The [raw calendar](month.csv) retains separate attempts and completions. All times in the raw wait lists are seconds. Blank network percentiles indicate no requests or an unreached percentile. The scripts stage the optional receipt and radio hooks under a temporary directory. They require no private keys, historical simulator artifacts or hardware.

The study includes a versioned copy of the six Python support scripts from the local selective receipt study. The access wrapper adds a most-recent-channel veto in addition to the earlier cache check. Historical results are preserved. The long-lived tracking dictionary is a simulator observer. A controller would keep only the last center for each live proof.

The arm names in [the runner](../../tools/loracell_onboarding/network.py) identify the comparisons. `base` has no admissions. `daily` has one new request per site over two scored hours. `wave` renews everyone together. `storm50`, `storm200` and `storm500` spread arrivals across four towns with a fully open initial gate. `town500` concentrates them in one town. `rush` removes adaptive throttling. `invited` supplies credentials. The restart controls include blackout-only `black`, unrestricted contention `queue`, adaptive contention `gate`, scheduled `roster` and compact `short`. The `recover` series tests a five-beat recovery without persistent retry isolation. The `safe_` series adds the protected policy above. Those names are experiment identifiers.

Jonathan Yantis. Study code and notes under MIT. Original simulation data under CC BY 4.0.
