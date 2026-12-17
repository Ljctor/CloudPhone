# Known bugs

## Soul Weapon slow list readback

- [ ] Verify the bounded list observation wait during a supervised setup with
  slow capture/analysis. An entry-point regression reproduces a stale frame
  followed by two-second reads: select and Equip must each confirm with two
  matching changed observations, without repeating either gesture. An unchanged
  selection still stops after the observation deadline; user input interrupts
  before another capture. This simulation does not establish the cause of every
  production selection failure or certify an in-game setup.

## Active acceptance checklist

### Waiting on the user (2026-11-21)

- [ ] Bond of Friendship in Battle settings (new in game 700.0.6): needs a
  real capture of Battle settings showing it and the wanted value per mode.
  Nothing is tapped there until then (no gesture on a screen never seen).

### Companion bond per mode (2026-11-23)

- [ ] Bond of Friendship (companions) arrives with game 700.0.7; the phone
  still runs 700.0.6 (last update 2026-11-05), so its screen has never been
  seen and nothing can be calibrated. Android is handled by another session:
  no update or adb from here. Needs: the update, one capture of the bond
  screen, and the wanted bond per mode (Gear, Gold, Soul Farming).

### Battle controls failures (2026-11-27)

- [ ] « checking preset III on the badge » (60 in 4 days, the preset read
  flipping III/IV/I), « opening Battle settings », « right-hand controls
  unreadable »: since 3e58912 each failure keeps failures/<name>.png;
  calibrate on the first one kept.

### Gear Farming's automatic stage (2026-12-11)

- [x] Auto by default: red/green 18-per-wave weapon stages, 1 h of L3/h
  each, down from about 40 under the highest until it drops (711c8c9,
  4b2d40e, dcaefd9). 1129: 2.9 L3/h (21:13).
- [x] 2026-12-12: the first search found 1079 (13.3 L3/h), then searches
  restarted at once all day: fixed (c9b3fea, kept 24 h); measures pooled,
  2 h for Gear.
- [x] 2026-12-13: Gold Farming (gold/h, 4 per wave) and Soul Farming
  (souls/h of the farmed colour) searched too (c9b3fea).
- [x] 2026-12-13: gold counted where the scroll is unreadable (20364c7);
  first live gold/h measure: stage 1112, 2.48e22/h (16:41).
- [x] 2026-12-13: the wanted soul colours are a setting per mode
  (dabfed4): Gear red+green, Gold all, Souls red by default; Soul Farming
  sums the wanted colours.
- [ ] See a first live gold/h and souls/h measure, and each mode's alert
  naming its best stage. Gold Farming farmed 1112 from 2026-12-13 12:09
  with the counted time rising (20364c7: the scroll was unreadable on the
  parked screen); its first full measure is due about 13:15.
- [ ] Attendance check closed by its X (4af2ce5): not seen live yet.
- [ ] Engraving re-drop of a piece left off its target: b862164 learned
  the offset after the correction drag and blocked Gear Farming
  2026-12-17 03:26-11:40; df44b78 learns it from the drop (new state key).
  See a live re-drop succeed.
- [ ] Closed Mine floor list left open by the user (2026-12-17 15:20):
  farming leaves it by its back arrow (e8613fb); not seen live yet.
- [ ] Select Region stuck at 1088 twice (21:31, 21:33) on the way to 1099:
  calibrate on failures/stage_scroll_stuck.png once kept (78b9265).

### Bond of Friendship, Miho first (2026-11-24)

- [x] Screens captured by the user (manual captures 11-24 01:55-01:56):
  the hub (player in the centre, four companions), a companion's pairs
  (three partner tabs, two slots each: item -> enhanced skill), and the
  « Enhance Bond » picker (nine skills, a minus badge on the chosen one,
  a Select button).
- [x] Miho with the player: Gold Rush (Total Gold +101%) and Gold Rush II
  (Total Gold +224%). Already gold, nothing to change.
- [x] Read-only check: screens recognised, Miho ↔ Lictor read gold or not
  whenever that pair screen shows, one alert when it stops being gold.
- [x] Gold Farming sets Miho <> Lictor to gold itself (e82d6bf, the user
  2026-12-09), every 6 h, never a gate on farming.
- [ ] First live runs (2026-12-11 03:37, 04:42) stopped on « Miho's pairs
  not recognised » (the player's tab portrait changed); fixed in f472c6b.
  Watch the next run; the picker and Select are still unseen live.

### Plugin host cost (2026-11-23, `b86db42`)

- [ ] Compare the gateway's cores while farming before/after: unattended
  capture every 3 s (was 1.5 s), parked Soul Weapon OCR every 30 s (was
  10 s). Not measured yet: the game was in free play, not in front.

### Frame rate (2026-11-22)

- [ ] Steady state is 13.3–13.8 fps on a fresh emulator (30.6 on 2026-10-19),
  main thread bound. Waiting on the user: may the game's own graphics
  options be lowered? Nothing in the game's settings is tapped until then.
- [ ] Server lag (2026-11-22): no host bottleneck found (4 GHz, no throttling,
  35 % free, no swap); the descriptor trace, vCPU priority and llvmpipe
  priority change nothing measurable (12–14 fps every run). Waiting on the
  user: lower the game's graphics options, and/or 6 guest cores (Android
  restart); and whether the lag is the picture or the touch delay.
- [x] Stuck-game restarts back off (30, 60, 120, 240 min): every restart
  costs the game's slow first minutes.
- [ ] Soul Weapon "weapons list unreadable": the failing screen is now kept
  (plugin data, failures/soul_weapon_list.png); recalibrate from it.

### Robustness batch (2026-11-21, `3215403`)

- [x] Close an ordinary weapon card left open (Enhance with a cube cost) by
  its red X; verified in production (back to battle, complete setup).
- [x] Held touches count as input for their whole length; 8 s pause.
- [ ] Observe the stuck-farming restart (10 min, at most every 30 min) in
  production; it has not triggered yet.

This list tracks requested outcomes, not the number of patches or captures.
An unchecked item stays open until its whole user-visible path is verified.
Implementation, automated tests, deployment and in-game verification are
separate milestones. Historical checked items below do not close a new regression.

### Configuration comparison and visual inventories

The account-history section is named **Progression** in both languages.
**Game state** means the current screen, selected stage and selected/equipped
Soul Weapon; keep that transient state separate from account progression.
Options and plugin dialogs must render above every toolbar placement, keep
their close control reachable, and use narrow outer margins and left padding.
Overlay precedes Resources in the root menu. Progression menu symbols use
clean base sprites: Growing Knowledge for Enhance, the yellow Awaken Latent Power
entry symbol for Growth, Common Grade 4 for Accessories,
and the black weapon on parchment from the Soul Weapon entry button.
Stars, element badges, awakening, selection and counters are data-driven
layers on item visuals, never baked into their base sprites or menu symbols.

- [ ] Verify account progression presentation end to end: flat Overview,
  Enhance - Growing Knowledge, Growth - Latent Power, Companions, Beasts, Weapons, Soul Weapons, Accessories,
  Classes, Black Orb, Spirit, Familiars, Skills, Constellations, Memory Tree,
  Relics and Summon. Overview contains level, promotion and
  observed lower bounds for stage, Forest of Circulation and Training Cave.
  Current selections, equipped loadouts, menu paths and full screenshot
  previews stay out of this view; object art and dated evidence remain.
  Growing Knowledge needs its own calibrated progression reading inside Enhance;
  an unread row does not establish knowledge of its current grade or bonuses.
  Audit Superhuman, Training Diary and Sealed Shrine / Statue of Dragon against
  current account evidence; lack of a reader does not mean a feature is locked.
- [ ] Verify narrow-phone usability: root plugin sections aligned, Options and
  configuration dialogs use available viewport width, no horizontal scrolling
  for three-, four- or six-item rows, and Overlay has no menu icon.
- [ ] Replace the four missing resource icons with identified game art:
  Crystals, Dice, Black Mana and Black Feathers. The first three original sprites
  are identified; the Black Feather still needs a verified visual. Installing
  an icon does not validate its balance reader or its automatic visit.
- [ ] Verify the common Configure dialog with five public-mode tabs, identical
  two-row hourly-rate positions, automatic configuration saving and dated last
  measurements keyed by the exact accepted configuration. Agent mode is an
  explicit agent-only control with a finite timer, never an automatic default.
  Current measured-history implementation covers the three farming modes;
  Free play and Closed Mine measurement provenance remain to implement.
- [ ] Complete weapons, accessories and classes: best/Immortal beside cumulative
  bonuses, then Mythic/Legendary/Epic rows with actual captured art and awakening.
  Historical Legendary crops do not establish all rarities or current ownership.
- [ ] Complete spirits: Loar/Sala/Noah, Zappy/Mum/Todd, then
  Luga/Kart/Radeon/Ark/Herb/Bo; Legendary/Epic reserves below. Show their measured
  total bonuses and actual awakening visuals. These are spirits, not familiars.
- [ ] Complete familiars: six Altar members, then reserves sorted by stars.
  Identify the six from real Altar evidence; do not infer membership from order.
- [ ] Complete Black Orb visuals and bonuses for every element with current
  evidence. Historical item details must remain tied to their own capture.
- [ ] Verify Relics: Extra Dmg/Crit/HP first, remaining relics three per row.
  Preserve exact game text, signs, units and numeric formatting: primary bonus
  white, inheritance bonus blue, never combined. Date archived observations;
  historical transcription does not imply a working continuous reader.

### Navigation review and resource coverage acceptance

- [x] Voice feedback starts microphone recording directly in the browser, with
  visible recording state, stop, playback, send and cancel. Do not route the
  primary action through a file picker or another app. Preserve the screenshot
  and overlay version from recording start; offer the existing secure review
  origin when browser microphone APIs are unavailable on plain HTTP.
- [x] Check the annotation editor exposes distinct Action (orange, already
  implemented) and Forbidden action (red) choices without duplicating Action
  or granting gameplay authority to a feedback proposal.
- [x] Replace the generic scannable-element annotation with three explicit
  rectangular tools: Mark a progression value, Mark a resource value and
  Mark a screen identifier. Persist their distinct roles in feedback and use
  the same definitions in live and archived overlays.

- [ ] Replace the navigation review dashboard with an inert full-screen phone
  simulator: no screen search or picker in the normal view, screenshot navigation
  through actual hotspots, slides and recorded drags. Action taps give only a
  brief fading allowed/forbidden effect and never send inputs to the live game.
  Keep the Cloud Phone-style toolbar on the right by default, with bottom and
  floating/full-screen placement, Options and the plugin debug overlay toggle.
  Preserve developer feedback, screenshots and oral reports behind Options.
- [x] Deploy the private navigation review application on the requested port;
  verify screenshot navigation, recorded slides, overlay toggle and saved feedback
  from a browser. Keep configured routes distinct from observed transitions.
- [x] Classify archived screenshots, manual annotations and passive edges into
  explicit reviewed, ambiguous or rejected evidence without granting gestures.
  A passive thumbnail does not constitute a full screenshot or calibration.
- [ ] Resolve ambiguous archived evidence through real captures and developer
  review. Mechanical classification, deduplication or a `processed` disposition
  does not prove navigation or close the user's requested correction. Keep
  received, triaged, needs-evidence, fixed and rejected-with-reason outcomes
  distinct; a completed fix needs its change and regression/acceptance evidence.
- [x] Remove the cumulative trace-count status from the game plugin while
  preserving the original captures, clicks and recorded gestures for review.
  Removing a counter does not mean its underlying evidence has been resolved.
- [ ] Capture spoken feedback with an immutable screenshot reference and hash,
  the exact rendered overlay snapshot/version, screen identity and capture time.
  Include each rendered zone's ID, kind, geometry, provenance and conditional
  state. Retain the recording, any transcript and selected zone/gesture context
  privately. Later captures, reclassification or overlay updates must not rewrite the
  report's original context. Verify recording, saved replay/review and developer
  disposition end to end; feedback never replays a game input by itself.
  The capture/upload implementation preserves PNG, rendered SVG/DOM and hashes;
  browser checks cover HTTP attachments, secure-origin recording and navigation
  after capture. Direct recording requires HTTPS. Optional offline transcription
  remains separate and produces machine drafts requiring developer review.
- [x] Show display names only in the screen picker; keep technical IDs, paths
  and provenance in developer details. Optional category tabs may organise the
  choices without exposing internal paths or submitting an invisible selection.
  Desktop/mobile browser checks cover category filtering, readable labels and
  clearing a hidden selection when the active category changes.
- [x] Distinguish navigation, actions, forbidden rectangles and recognition-only
  landmarks in the shared live and archived debug renderer.
- [x] Persist user zone edits separately from navigation authority and share them
  between live debug and screenshot review. Reserve dots for user additions,
  double outlines for configured conditions, and transparent long dashes for
  proposed removals. Live correction mode consumes holds without game input.
- [ ] Review and resolve pending zone proposals as developer changes; feedback
  alone never modifies navigation permissions, readers or farming behavior.
- [ ] Complete the live acceptance of calibrated Character > Promotion recovery
  through the lit Character tab, freshly recognised plain battle and Soul Weapon
  parking. The guarded implementation and scripted tests do not certify the
  first real recovery; unknown panels must still refuse blind input.
- [ ] Reproduce and resolve the Equipment > Accessories red-badge failure during
  resource visits. Preserve the actual blocker until its reader/route cause is
  fixed; prove the resulting status, dated resource reads and safe return rather
  than making an unresolved failure appear healthy.
- [x] Separate screen identity (Combat Interface / Interface de combat) from
  battlefield size (champ de bataille), measured bounds and shading. Unmeasured
  layouts stay unknown; a menu displaying combat is not Combat Interface.
- [x] Hide Quit, Quest and Adventure in game-state presentation; retain only
  Shop > Summon and preserve global resources and recognition/navigation data.
- [x] Retain current-session equipment proof during periodic engraving checks
  when the selected equipped weapon's list cell is offscreen. Revalidate after
  user input or a relaunch and always verify the grid and its locks.
- [x] Reserve autonomous resource tours for stable farming; failed or incomplete
  setup keeps priority even when an old engraving receipt remains verified.
- [ ] Verify the extended common resource visit in Soul Farming, mpw18 and mpw4:
  never-read values first, then unverified/old values, independent unread fields,
  input/loadout/recovery cancellation and a freshly recognised Soul Weapon return.
  Historical supervision of the original Cube/L3 tour does not certify this
  expanded eight-resource circuit or its current hourly measurement windows.
- [ ] Complete all 21 resources. Beyond the baseline eight, integrate the isolated
  seven passive readers for four stones and white/green/purple feathers through
  ReaderRegistry and timestamped fact publication. Their reviewed 480×1040
  crops have offline tests; other resolutions remain unread. Preserve
  `refresh_route: false` until their real routes are proven.
  Keep passive reading, automatic visiting and complete coverage separate. The
  other six balances still need reader evidence: crystals, dice, black feathers,
  Dragon Power, Dragon Spark and Black Mana. All thirteen additional routes
  remain an acceptance task; no balance may be guessed or a forbidden entry used.
- [x] Put game readiness before the farming setup lease: join an existing
  launcher or run the bounded launcher before inspecting stage or equipment.
  Preserve interruption ownership and refuse uncertain process/focus evidence.
- [ ] Verify the new entry-readiness ordering on a real HOME-to-farming return.
- [ ] Complete a fresh automatic relaunch and target-setup acceptance after
  silent process death; interruption testing must yield to recent user input.

### Menu-return timing acceptance

- [ ] Make the post-input return respect the requested five-second quiet period.
  Calibrated Latent Power and Character Growth/Promotion now use the existing
  watcher loop to acquire two fresh observations after the five-second pause,
  without another sixty-second grace. Real startup-loop regressions cover new
  input between the observations, capture latency, startup observation and
  backoff/lease exclusions. Verify the visible countdown and actual return in
  production; other menus still need calibrated return coverage. Recognition
  alone does not prove prompt recovery.

### Architecture refactor acceptance

- [x] Keep reader registry, fact storage, observation scheduling and capture
  producer separate, with explicit composition and cached composition-root loads.
- [x] Separate target receipts and setup evidence from mode/timer orchestration;
  preserve rejection after newer input, a changed target or a game relaunch.
- [x] Bound explicit scans even when callers repeatedly cancel; an action must
  still receive readings from its own frame, never an unrelated newer frame.
- [x] Recheck the input lease after native UI discovery and invalidate captured
  pixels across game starts/relaunches before any direct reader can reuse them.
- [x] Retain frame provenance through queue waits and OCR; missing acquisition
  metadata on timestamp-aware ports must never become a wall-clock-now reading.
- [x] Verify debug `/screen?quick=1` acquisition timestamps under slow
  classification and lost capture metadata. The handler regression simulates
  two seconds of capture and five of classification: dated metadata retains its
  original acquisition time and increasing age on cached responses; missing
  metadata on timestamp-aware ports stays unknown, including after caching.
  This is automated API evidence, not a gameplay acceptance test. Display
  geometry grants no gesture.
- [x] Recover an already-open engraving screen under the action lease before
  stage/preset navigation. Verify identity and eight locks before closing;
  allow a bounded transition delay without treating timeout as success.
- [x] Verify the refactored installed pipeline in Agent mode and the unchanged
  farming target, with fresh gameplay evidence and no extra gesture permissions.
  Acceptance exercised an already-correct engraving: recovery, target verification
  and parking completed in 31 seconds, with eight closed locks. No replacement
  or relocking-after-removal is covered by that result.
- [ ] Remove remaining private module loaders in legacy readers and inject their
  shared dependencies. Composition-root caching does not eliminate these copies.

### Engraving completion and motion acceptance

- [x] Verify an unchanged Soul setup retry through the calibrated Character
  Growth return. Acceptance of source `8248076` completed in 38.5 seconds with
  the original revision and Ambition 32 / Gold-maxed / stage 970 / preset IV.
  Two fresh grid captures confirm the exact four I pieces, levels 47/47/49/49
  and eight closed locks; the current full receipt followed those readings.
  Soul Weapon parking was observed before and after the separate resource tour.
  This was an API retry of an already correct engraving, not a new Equip,
  lower-level replacement or live interruption/fault-injection acceptance.
- [ ] Reproduce the receipt-publication interruption scenarios in authorised
  gameplay: input during the last readback and readiness relaunch. Offline
  regressions cover these paths; the successful
  unchanged retry above does not prove them in game.
- [x] Exercise mode cancellation and real Android input during setup on source
  `8248076`. Finite Agent mode drained the Soul operation, cleared its current
  receipt and released its lease; returning to Soul produced a fresh complete
  receipt for the unchanged accepted target. A separate volume down/up sequence
  restored the original volume and restarted the five-second quiet period:
  the next Soul lease began 5.031 seconds after the last input request.
  No ready receipt was observed during the hold. The new complete receipt
  followed 62.386 seconds after that input. Independent reading of the retained
  engraving frame confirms Ambition, the exact four I columns, selected levels
  47/47/49/49 and eight closed locks. Evidence is archived privately with hashes.
  This covers ordinary cancellation and input retry, not input at the final
  readback, explicit Resume, a new Equip or lower-level piece replacement.
- [x] Clear the expired input hold when its owner actually resumes setup and
  report active movement without publishing readiness. The live input test
  exposed a stale zero-second hold during approximately 57 seconds of work;
  the correction preserves live holds and foreign ownership.
- [x] Confirm the corrected resumed status and explicit Resume followed by new
  input in production on source `15686e8`. Real volume down, Resume, then volume
  up restored the original volume and reinstated the approximately five-second
  quiet period. All 46 sampled active-retry states were moving with no hold;
  the complete matching-revision receipt followed the second input by 39.6 s.
  Independent post-input pixels confirm Ambition Gold-maxed, I levels
  47/47/49/49 and eight locked cards. This is an unchanged-target verification,
  not replacement of a lower piece. The separate fast preset observer retained
  91 frames and hit its two-minute deadline during a final capture; its timeout
  is not a setup failure or evidence of completion. The receipt comes from the
  scenario's own sampler, with separate final parking observations.
- [x] Verify the published configuration dialog at 390 px on source `15686e8`:
  four I pieces, automatic-placement capability and inventory uncertainty are
  visible; the dialog, panel and document have no horizontal overflow. Real
  published modules loaded successfully with no JavaScript error, no gameplay
  input and no configuration POST.
- [ ] Reject false preset numerals from non-game overlays or unrelated panel
  controls, and require adequate confirmation before a persistent preset
  refusal. The real volume-input acceptance retained three frames where the
  reader returns I from Android's volume panel while no game badge is visible.
  Earlier genuine IV frames and the completed setup do not prove why an older
  III refusal occurred after relaunch: its original reader frames are missing.
  Preserve this distinction and never change action permissions to hide it.
- [x] Keep automatic repair authority scoped through bounded child tasks.
  The old menu-return reproduction sent two more navigation gestures after a
  Free/Agent mode change. A shared context guard now rechecks mode epoch,
  accepted target and input before gestures and final equipment evidence,
  including menu return, parking, full repair and the Agent weapon endpoint.
  The regression also covers leaving and returning to the same mode, revocation
  during the final readback and context cleanup. These are execution tests,
  not a claim of a new live mode-change acceptance.
- [ ] Verify revocation of an already-running watchdog return in gameplay;
  ordinary setup cancellation and input retry are separate acceptance cases.

- [x] Distinguish a due equipment/engraving check from observed damage or a
  failed check. Pending verification is orange; an actual failure retains its
  reason, and an unresolved verification wait becomes an error after 120 s.
  Complete current setup receipts clear only their own old fault family,
  without acknowledging process, capture or progress incidents.
- [ ] Verify the periodic-check status in the installed plugin, including a
  fresh successful receipt without a transient old equipment error.
- [x] Require a complete farming receipt after every active loadout edit,
  including Soul Weapon-only changes. Remove the partial weapon shortcut;
  only `done` with `verified_setup: true` may announce readiness. The POST
  loadout regression uses the stage executor to correct a stale stage and
  preserve a preset-policy refusal after weapon verification. Partial and
  unexpected results cannot become a successful full setup.
- [x] Confirm this full-receipt path after a live Soul Weapon configuration
  edit. Ambition Gold-maxed → Gold-balanced → Gold-maxed produced a fresh
  target-bound full receipt each time, with stage 970, preset IV, complete
  engraving and eight locks. The two variants have identical piece targets:
  this verifies the real configuration-edit path, not replacement of pieces.
  The original Gold-maxed configuration was restored and verified.
- [x] Reject setup proof if user input or relaunch crosses the final asynchronous
  equipment readback; an input during the last return also defers the attempt.
  Require fresh equipment, full-grid and lock evidence for the full farm receipt.
- [ ] Confirm these publication guards during the next authorised live setup;
  capture/reader interruption replays do not replace in-game acceptance.

- [x] Require fresh engraving proof after startup, input and relaunch, with
  a bounded five-minute recheck even when no interruption marker exists.
  Repair before preset policy blockers and return farming to Soul Weapon.
- [x] Read native Lv.50 cards without weakening digit ambiguity thresholds.
- [x] Save valid mode configuration edits automatically and let the active
  mode follow the latest accepted revision; inactive edits do not switch modes.
- [x] Verify the newly detected empty grid is repaired automatically in farming,
  with the highest-level eligible pieces and eight locks, then left on Soul Weapon.
  Acceptance includes a rejected placement followed by automatic recovery of
  the remaining piece; the separate preset refusal must remain visible.
- [x] Persist the exact engraving recipe durably before Equip clears its pieces;
  refuse Equip if persistence or mandatory engraving actions are unavailable.
  Keep recovery pending across cancellation inside Equip and resume it before
  stage/preset work. The next game gesture after confirmed Equip opens engraving.
- [x] Require the same durable recipe write before repairing an already equipped
  weapon. A real filesystem write failure must refuse all engraving gestures;
  an interrupted removal must resume from the on-disk journal after restart.
- [ ] Confirm the strengthened direct-repair persistence path during the next
  authorised live setup. Offline journal/interruption replay is not live acceptance.
- [x] Verify the new pre-Equip durability path on an actual weapon switch,
  followed immediately by full placement and eight verified locks.
  Historical acceptance on 2026-11-04, source revision `9c80641`: the
  automatic Soul Farming entry equipped Ambition (weapon 32), then applied
  Gold-maxed with four I pieces, zero removals and eight verified locks.
  The recorded weapon result was `done` (actual Equip), not `equipped`
  or `cached`: 115.9 s and nine list/equip moves; engraving used 18 gestures
  in 72.4 s. The complete transaction then reached stage 970, preset IV
  and Soul Weapon parking. The retained source archive matches this revision;
  its executor requires the durable recipe write before sending Equip.
  This successful path does not prove a real write/fsync failure, replacement
  of an already placed lower-level piece, interruption during final readback,
  strengthened direct-repair persistence or another farming target. It is
  dated acceptance evidence, not proof of current readiness after new input
  or a restart. Remaining cases stay open below.
- [x] Separate the lower-left release anchor from the rotation pivot. Reviewed
  native captures calibrate T and L pivots at (1, 0), I at (2, 0), in each
  normalized base shape. Compute the initial drop before rotating; verify the
  actual preview cells before confirmation.
- [x] Recognise invalid red crystal pulses independently of the cancel button.
  Retain complete real-capture fixtures for the available T/L/I forms.
- [x] Keep the target recipe durable across failed and interrupted setup;
  recovery must finish coverage and verify all eight locks before closure.
- [x] Exercise interrupted Ambition Gold-maxed through the plugin's Agent
  entry point: fill the four I columns, select the highest-level eligible
  cards, verify the completion bonus and all eight locks.
- [x] Verify the entire farming setup after engraving recovery, including
  stage and preset; clear failure only after all requested conditions pass.
  Acceptance includes a complete placement followed by stage 970/preset IV,
  then a fresh full check after a gateway restart with a new grid/lock receipt
  and return to farming. This does not close interruption or live loadout-edit
  acceptance above.
- [x] Retry transient unreadable weapon names within a bounded observation
  window, without permitting gestures on unknown or mismatched identities.
- [x] Reuse matching engraving recovery within the same setup call, retaining
  a fresh equipment check and invalidation on user input or game relaunch.
- [x] Recover legacy records without a full recipe from an explicitly matching
  requested target; preserve existing durable recipes and refuse conflicts.
- [x] Verify service interruption during actual incomplete engraving, durable
  recipe survival, resumed placement and all eight locks after restart.
  Exercise both the Agent entry point and the farming repair worker; include
  an interrupted preview and a piece requiring relocking.
- [x] Keep preview navigation bounds aligned with the calibrated button reader,
  including a bar below the grid, while preserving strict action verification.
- [x] Treat observed preset-policy refusals as actionable blockers instead
  of retrying them like transient capture or animation failures. Verify repeated
  installed observation cycles without further actions/countdowns and the
  rendered exact blocker. Explicit retries remain available; target/input
  changes invalidate old refusals, and pending engraving still takes priority.
- [x] Show completed engraving recovery as dated verified grid/lock evidence,
  separately from current equipment and full farming-configuration readiness.
- [x] Explain an observed preset mismatch before forbidden preset changes;
  check before stage navigation when the preset is already readable.
- [x] Reject incomplete Gold-maxed recipes before Equip and explain the
  missing completion bonus; preserve selection and never substitute a variant.
- [ ] Calibrate O, mirrored L and both zigzag shapes when available. Their
  absence must not be replaced by an assumed pivot or an unverified gesture.
- [ ] Add a verified previous-loadout fallback if repeated target repair fails.
  An unequipped weapon cannot be prepared: the actual game hides its inventory.

### Immediate priorities

- [x] Reduce repeated native-counter CPU work with bounded palette/raster
  caches, shared Gold crop preparation and shared Soul candidate costs.
  Preserve pixel results, candidate ordering and all reading thresholds.
- [x] Persist bounded video performance evidence: monotonic browser sample
  time, receive/decode/presentation counts, losses, retransmissions, decode
  duration, jitter and buffer durations. Keep addresses and SDP out of logs.
- [ ] Establish the trigger and remedy for intermittent Firefox delivery
  collapse. Compare Android production and per-viewer receipt/decode/presentation
  with network and lifecycle evidence. Successful isolated or paired sessions
  do not establish that the intermittent issue is fixed. Do not disable TWCC,
  cap bitrate or change codecs without a reproducible controlled improvement.
- [ ] Validate actual Firefox Android background/foreground recovery;
  bringing a tab forward in a headless browser does not prove visibility changed.
- [ ] Validate independent server capture, priority recognition, bounded readers
  and deferred archives with the browser closed. Measure frame age and actual
  screen transitions; HTTP response time alone is not recognition latency.
- [x] Stop and drain plugin background work before shared capture/analysis
  services close, including shielded readers and in-flight commands. Verify
  with the app lifecycle and production gateway restart; Android stays running.
- [x] Give every non-default mode a finite deadline and return to the default
  on expiry. Verify the actual Agent countdown, expiry to mpw18 and enlarged
  lowercase default label in desktop and mobile browser views.

- [x] Keep mode and timer visible when Gold/soul readings are absent, stale
  or failing; verify the actual browser overlay with a running timed Agent mode.
- [ ] Observe Free play navigation with trustworthy before/after captures and
  refresh visible readers on user-driven screen changes, including fast visits.
- [ ] Supervised first run of Character Promotion menu recovery: the selected
  Promotion header and lit/unlit Character tab are calibrated on reviewed real
  crops. The guarded close-tab reaches a freshly confirmed plain battle, then
  the existing Soul Weapon parking route, under one shared lease and a 45 s
  total limit. Unknown panels are refused. Deterministic fixtures and scripted
  sequence tests pass; no live close-tab or recovery gesture has been run.
  Recovery only navigates: it does not verify or change stage, preset, weapon
  or engraving, and never runs in Free play, Agent or the mine. Soul Farming uses the same
  existing parking capability as mpw18 and mpw4.

- [x] Recognise the Title screen from a calibrated visual title landmark;
  distinguish screen-identification regions from navigation buttons.
  Static SLAYER LEGEND artwork is calibrated on reviewed real title captures
  with the prompt visible and hidden, at 480/720/360 display sizes. Sign-in,
  dimmed save notices, loading/login progress and version-check footers do
  not grant Start permission. The persistent archive entry previously named
  title was a Beast Mount false positive; it is negative evidence only.
  Post-save Loading is separately calibrated by its centered label and dragon
  gate. Launch waits without input through this state under the existing
  three-minute deadline; unrelated unknown screens retain their shorter limit.
- [x] Implement manual screen capture and wrong-screen-report controls/endpoints,
  preserving detected and user-declared identity with the archived screenshot.
- [ ] Verify a real wrong-screen report from capture through durable developer
  triage, corrected recognition and regression evidence. Control/endpoint tests
  and existing raw captures alone do not certify that full correction loop.
- [ ] Verify weapon/hour and accessory/hour eligibility through both observed
  drop-stage transitions, stale/unread stage evidence and rapid navigation.
  Preserve the implemented observed-stage guard and historical accessory-stage
  proof; mode selection alone must never establish either rate's eligibility.
- [x] Restore hourly counters end to end: gold, cubes, green/blue/red souls,
  L3 weapons and L3 accessories. Read real changes, calculate per hour, show
  correct values and icons; no stone or white-soul rates. Verify farming,
  resource-refresh navigation and stream reconnection.
  Installed acquisition now records dated Cube and L3 balances, retains
  their measured history across gateway restarts, and suppresses old-stage
  rates until fresh stage evidence agrees. Cube/hour and its extrapolated
  total were checked in a guarded browser: 28 valid rate polls, 29 distinct
  displayed totals, no browser errors or game inputs. Accessories increased
  from 72 to 74 and produced a measured hourly rate on the observed accessory
  stage; all 27 subsequent browser polls retained it. Analysis rows have
  aligned icons and right-hand grey timestamps. Independent reader completions
  preserve frame context and keep slow Soul OCR out of Gold updates.
  Longer runs exposed the actual failure: legacy game text changes its font
  size with the amount, and glyph ink overlaps its nominal advance. A shared
  independently extracted font geometry now handles those variations without
  guessing balances. Native Cube decoding passes all 75 independent real
  frames; Soul decoding matches distinct B/C/E and two new live balances,
  including a font-size change. L3 uses the complete independently validated
  raster family, with no lost reading across 510 real frames and a separate
  reviewed 74/5 held-out card. The installed font readers passed 45 browser
  polls with measured Gold, Cube and all three Soul rates, no browser errors
  or game inputs, including a viewer reconnect with the previous peer closed
  and new video frames decoding. Independent native captures confirm actual
  green, blue and red gains. The automatic resource circuit completed with
  no missing counter. Production also exposed a separate calculation defect:
  full-digit Souls inherited Gold's 60-second window and lost sparse gains.
  Counting and measurement now both retain 30 minutes for Souls; Gold stays
  at 60 seconds. Deployed revision d93a73f retained the same initial Soul
  sample across 195.8 seconds of live observations, preserving positive green
  and red rates between gains. Blue correctly measured zero while unchanged.
  Reader errors and queues were zero; Soul mode returned to status OK with
  no held navigation lease. The sparse-gain regression also passes.
  Resource-spending resets are checked without spending game resources;
  paid/action controls remain forbidden. Installed readings, calculations
  and browser output agreed on that verified farming path; this historical
  result does not certify later restarts, unread windows or new resource routes.
- [ ] Extend hourly-counter live coverage to rapid user-driven navigation,
  both weapon/accessory drop-stage transitions, and user-initiated spending.
  Do not spend game resources merely to exercise a reset; spending/reset
  calculation cases already pass focused regression checks.
- [ ] Extend the verified engraving/recovery cases above beyond the recorded
  Ambition Gold-maxed weapon switch to the remaining farming targets and
  variants through the durable pre-Equip path.
  Prove highest-level eligible same-shape selection and replacement of an
  already placed lower-level piece; an option bonus cannot outrank level.
  Preserve identity, relock removed pieces and verify eight locks throughout
  interruption/restart. Existing successful repairs cover their recorded
  weapons/shapes, not every target or still-uncalibrated shape.
  Historical candidate evidence exists beyond Ambition: Relax Gold-balanced
  needs two I pieces out of four readable levels, and old Vision captures
  show a lower L placed beside a higher free L. Neither is current acceptance:
  possession and all eight cards must be reread; a new Equip clears the grid,
  so an old lower-piece conflict cannot be assumed to survive a weapon switch.
  A later accepted-target Relax trial selected the highest current T/I/I/L
  cards correctly, but its first placement failed: the L preview remained
  one column left while the same endpoint was repeated. Recovery completed
  Relax, then restored the full original Soul target with eight locked cards.
  Keep the first attempt recorded as failed. Recheck the local preview-drag
  response correction in-game; a successful recovery alone is not first-pass
  acceptance, nor proof of lower-level placed-card replacement.
  The first trial of the landing correction stopped before Equip because
  the list chose a whole-cell scroll point outside its calibrated lane.
  Full original Soul setup was restored. Filter both scroll endpoints
  against the existing navigation geometry and visible tags, then repeat
  the complete Relax/Gold Farming acceptance; the early refusal did not
  exercise the landing correction.
- [x] Obtain real Equip/Unequip calibration evidence: owned, unequipped
  Relax supplies Equip; equipped Ambition supplies Unequip. Read-only
  navigation produced the evidence; no Equip or engraving action was run.

### Mode, interface and notifications

- [ ] Separate the persistent mode/consigne, execution status and current
  intention (destination and purpose). A scan excursion is normal activity,
  followed by a planned return; it is not itself a failure of the mode.
- [ ] Show the complete calculated path for a new redirection. Notifications
  name destination, reason and outcome without opaque "repair" wording. Avoid
  per-frame/attempt spam while repeating unresolved blocking faults every
  120 seconds; changed fault families and failed deliveries must not disappear.
- [x] Implement the bounded 120-second reminder path, including independent
  reminders during long operations and read-only observation during entry.
  An isolated installed-runtime test with simulated static progress obtained
  two retained ntfy receipts 121 seconds apart. That test proves transport and
  timing, not real-fault sensing, phone display or mobile background delivery.
- [ ] Verify real blocked-game/stalled-progress reminders, recovery and phone
  receipt with the viewer closed, around a restart and after recent user input.
  Free play retains user control and suspends automatic actions/reminders.
- [ ] Simplify plugin options: editable target and one actionable status,
  nested game menus, separate resources/analysis/display, technical details
  folded. Avoid duplicate confirmations and implementation jargon.
- [ ] Keep the game overlay to mode plus timer/default: white/green when
  stable, blue during user control and the renewed five-second pause, orange
  while returning to the target, red only for an actual blocking condition.
- [ ] Confirm an expected overlay failure is visible in the web app and ntfy.
- [ ] Distinguish local draft, server-accepted target and observed result;
  handle rejected writes, deadlines and concurrent viewers without false success.
  The mobile configuration preview now hides the duplicate accepted-target
  summary after a confirmed save, keeps it during edits or save uncertainty,
  and shows automatic-placement capability only when unknown or unsupported.
  Required pieces remain visible as counts. Pending recovery messages identify
  whether the weapon and variant match this tab. Published acceptance remains
  pending; browser preview uses read-only production data with the local module.

### Exhaustive screen and resource coverage

- [ ] Audit every reachable authorised screen with separate evidence for
  archived capture, recognition, navigation, scroll positions and live readers.
  Keep explicit reasons for unavailable data; a capture alone is not coverage.
- [ ] Complete Companion including Beasts, Advancement and all three passive
  panels for each companion; Skill; Adventure and region selection; Character
  EXP; Equipment, weapons, accessories, classes and Black Orb/Obtain feathers.
- [ ] Complete the requested resource catalogue with real icons and readings;
  compact one-line rows, aligned icons, timestamps on the right in grey,
  freshness white to light blue. Keep unknown values as `never read`.
- [ ] Schedule guarded data refresh excursions during farming and observe user
  navigation; persist examples and return to the mode's intended idle screen.
- [ ] Verify annotation capture for allowed/forbidden taps, scannable rectangles,
  vertical/horizontal sliders, before/after previews and visible feedback.
  Track which annotations have actually improved recognition/navigation.
- [ ] Verify fast screen-change detection, full/minimised/dimmed Battle,
  implicit return via combat, separate settings-arrow positions, and zones
  tracking scroll. Debug controls remain movable and minimisable.
- [ ] Preserve the prohibition on the top-right menu, Mailbox, Settings,
  Rankings, AUTO and other forbidden navigation/actions.

### Setup verification findings

- [x] Verify the native-height Unequip tag after the automatic route reaches
  Ambition. Calibrate the real nine-row tag with a reviewed crop, retain
  strict Equip/Unequip separation and verify the installed automatic path.
- [x] Inspect the live server observation metrics after deployment: bounded
  reader lanes, no recorded analysis/archive errors in the sampled interval.
  The browser remained connected; the browser-closed acceptance stays open.

- [x] Calibrate an additional real Ambition engraving header and cards:
  distinguish the narrower m, neutral level text over coloured crystals,
  the narrow 7 and the red T facets. Keep name/digit confidence thresholds.
- [x] Verify the calibrated Ambition reader through the installed automatic
  setup pipeline: stage 970, preset IV, Ambition Gold-maxed, eight closed
  locks and final Unequip proof. Recorded acceptance: 17.1 seconds for Soul
  Weapon, including 10 seconds engraving inspection and two navigation taps.
  No piece needed moving; removal, replacement and relocking acceptance
  remains open and must not be inferred from this already-correct setup.
- [x] Calibrate actual Soul Weapon name glyphs from Honor, Ecstasy, Friendship,
  Skilfulness and Relax. Keep ownership-zero refusal and identity ambiguity gates.
- [ ] Verify complete live list search and scroll endpoints before certifying
  automatic equipment selection; the first whole row can lie above the scroll lane.
- [x] Retry an unchanged accepted configuration explicitly through `/mode/setup`,
  under the current mode/revision and existing input lease. The recorded
  `8248076` retry above produced a fresh complete receipt. A queued attempt is
  not readiness; UI retry after failure and revision conflicts remain tracked
  separately in SW10 of the session audit.

- [x] Reproduce stale weapon identity during engraving: a changed name
  previously allowed further gestures and a ready result. Bind every raw
  reading, gesture and final verification to the expected weapon; stop with
  recovery required on missing or changed identity.
- [x] Require a fresh Soul Weapon/selected-target/Unequip read after engraving
  before publishing equipment facts or caching a successful setup.
- [x] Reject a red dragged piece as evidence of preview controls. The real
  negative capture is retained with its corrected identity, and both valid
  and invalid preview bars remain recognized.
- [x] Expose actual configuration blockers in the existing status row.
  Bind current attempt results to mode, target revision, timestamp and
  unchanged input/relaunch context; a saved target is not observed readiness.
- [x] Verify release `8386455`: 691 Python tests pass without skips, seven
  browser-module suites pass, exact-commit build and shell checks pass.
  Installed backend/browser files match the commit; live browser options
  show the real disabled-engraving blocker and no successful attempt.

### Calibration follow-up

- [x] Keep the Cube number at the fixed average Gold anchor; regression
  coverage checks that Gold width changes do not move it, and that a valid
  rate advances the Cube total on each one-second tick.
- [x] Add real native Cube glyph evidence for the previously unread zero
  variant, without relaxing ambiguous-digit rejection.
- [x] Verify the new Cube reader and dated hourly model together in production:
  release `b4dac8a`, two new acquired readings produce a positive rate;
  the browser displays five increasing estimates at the same fixed position.
  This does not certify the still-pending automatic refresh circuit.
- [ ] Complete fresh supervision of the expanded eight-resource circuit in
  all three farming modes before certifying that coverage. Preserve the original
  Cube/L3 circuit's recorded return evidence; its stored supervision flag alone
  does not prove the expanded circuit, partial OCR recovery or all-resource routes.
- [x] Complete Equip calibration on the real owned Relax capture, including
  the bright owned-cell border and rejection of a clipped top cell.

### Mini-jeu mode (2026-11-30)

- [x] Found with the user: Adventure → Guild → Mini Game (die) = « Single-Log
  Bridge Battle »; Start is free. Screens, opponent and buttons calibrated
  on real captures; one answer per round (answering twice lost hearts).
- [x] Live 2026-11-30 (e24196e): one Start per game, about 45 answers per
  90 s game, three hearts kept at 1,430 points and combo 13 mid-game.
- [x] 2026-12-01: mini-boss (scroll of four, one at a time), rage (bursts),
  back 0.5 s after the user, no notification on take-back, jittered taps.
- [ ] Faster rounds: the best manual score is 6,400; each answer waits for a
  fresh capture (about 0.15 s) plus the tap.
- [x] 2026-12-01 (80ded16), one answer at a time: 100,540 points, Time Over
  with the 3 hearts kept, combo 914, 6 min 16 s. The same-colour burst lost
  hearts (1,050 points) and is off. The game relaunches itself when closed
  and leaves the Soul Weapon parking first.
- [x] 2026-12-01 (da1fa6b): no heart lost in a whole game: 145,310, Time
  Over, combo 1,321, 415 answers in 448 s, 53 same-colour bursts. Before it
  (2864d4d): 169,960 (BEST) with 3 hearts lost, each traced on its kept
  screens (failures/minigame_lost_*): boss taps 70-120 ms apart hit the slot
  still being hit (now 300-400 ms); one opponent answered twice 1.1 s apart
  (the round is now the score and the opponents on the log).
- [x] Tried and reverted (b5bbcb9): the visible queue of different colours
  in one burst (300-400 ms between colours) lost 2 hearts in under 30 s.
- [x] 2026-12-02 (e7b4e0a), the rage in bursts as long as its gauge allows:
  161,040, Time Over, no heart lost, 464 answers in 454 s. Measured live
  on one game: ~110 points a hit whatever the combo; a rage (~6 s every
  ~25 s) gives ~5,500 points, the same as before the faster bursts
  (5,170): the game, not the taps, limits it; the ~18 s between two rages
  give ~2,000 (about one opponent a second: after a right answer the
  opponent stays ~0.9 s, then the buttons go dark ~0.3 s). 500,000 needs
  ~4,500 hits, about 10 a second over the whole game.
- [x] 2026-12-02, the time bar (y 684, red up to x ~400) measured each
  second over a whole game (159,830, no heart lost, 498 s): full for the
  first ~2.5 min, frozen during the rage, then empties in ~5.5 min with
  small refills (~15 px; cause not yet tied to the boss, the combo or the
  pace). Our reads take 0.07-0.15 s; the ~0.85 s per opponent is the
  game's own animation (~0.5 s) and dark buttons (~0.3 s). Lost-heart
  screens show a tap during that animation still counts: why the
  mixed-colour burst lost hearts. A user said a player made 430,000.
- [x] 2026-12-02 (6427a9e, 1fc1900), the time to 20,000 points (game
  ended by its red arrow, GET /minigame sprints): three by three when the
  three opponents read, 100-142 ms after the capture (the user's minimum),
  a new answer as soon as a new opponent is in front. 132-143 s before the
  last fix, then 80-107 s, no heart lost in 8 runs. Where the time goes in
  a sprint (recent, 3 games): rage 20-35 %, the boss ~2 s a time, the rest
  rounds and the ejection of the opponents hit. The rage's length is the
  game's; its points came out the same at 25-55 ms and 100-142 ms gaps.
  The launch force-stop after 5 min worked live at 22:15.
- [x] The time bar (the user, 2026-12-02): only a right answer refills
  it and it falls faster and faster; past ~2.5 min we were too slow.
- [x] 2026-12-02 (0b18ab9), the rage played to its end: the end guessed
  from its gauge stopped the taps 4-5 s early (« ça arrête de frapper d'un
  coup »). Now bursts of 3 at a person's pace while the screen shows it;
  live: 6 rages of 7-8 s played whole, no heart lost.
- [x] 2026-12-02 (99ad9ff), every read opponent in one burst (up to three,
  never past a « ? »), 100-142 ms start to start. Live over 2 min: 40
  bursts of 2-3 in ~48 decisions, ~1.8 opponents a second outside the
  rage, no heart lost. Whole game (SPRINT None, 09d4a38): 130,020, Time
  Over after 387 s, max combo 1,182, 0 heart lost (best so far 169,960 at
  2864d4d; that game lasted longer).
- [x] 2026-12-02 (23e40b8), a launch stuck 5 min short of the battle
  screen (LOADING 99 % for 20 min) is force-stopped and opened again, once
  per launch (the user: « même le plugin peut »). Worked live at 22:15.
- [x] 2026-12-02, an « Allow USB debugging? » dialog with a new key each
  time opened over the game (14:38, ~21:00): another program connects to
  our emulator's adb. Not ours; reported to the user, nothing touched.
- [x] 2026-12-03, ntfy alerts of the day: Gear Farming blocked all day on
  « stage 1039 not opened by the game » (45 times). The game was on 1039;
  the plugin misread its heading « Frozen Fog Forest XIX »: the box cut
  the numeral (1c1058e) and the plain font read F and z as E and p
  (e58b15d, the stage list's font). Live 19:30: farming at 1039, setup
  9/9. Not yet re-run live: the Move path (the user had moved to 1039).
- [x] 2026-12-03 (630203c), leaving the Mini-jeu mid-game: red arrow,
  Confirm, the start screen's arrow, the Guild's back arrow. The end
  screen left up had blocked Gear Farming 2 h.
- [x] 2026-12-03 (1c1058e), the user: free play over with Slayer Legend
  closed here (likely open elsewhere) is one critical alert.
- [x] 2026-12-03 (e7128bb), Android's « Allow USB debugging? » prompt in
  front (another adb server on the host): blocked, one critical alert,
  never tapped, no game restart loop. Its cause is outside this repo.
- [x] Unknown screens are kept (failures/unknown_screen.png); the first one
  kept (2026-12-11 03:33) was the game's Exit game dialog, now closed by
  its X (3a83bc2). The 12-08 beast/mount panel is still to be caught.
- [ ] Engraving: the weapon's name under the title did not read on
  2026-12-08 01:02 (8 of 9 captures; Gold Farming blocked 33 min).
  da76f6c keeps the screen (failures/engraving.png or
  engraving_identity.png): calibrate the name reading on it once kept.
- [ ] Faster between bursts (the user, 2026-12-02: « les triplets doivent
  s'enchaîner, streamer l'arrivée de l'information »): ~1 s between two
  bursts is the game ejecting the opponents hit; the next ones are read
  only once they step up. Taps during the ejection cost hearts before
  (b5bbcb9): only with a reading that tracks each opponent.
- [ ] 500,000 (the user, 2026-12-01; a player made 430,000): hearts no
  longer limit it; the time bar does. Last whole game 130,020.
- [ ] Twice as fast (the user, 2026-12-01). Measured: a game ended at 10,040
  (Battle Completed) after the 3 hearts went during and right after a
  mini-boss; between two answers about 1.3 s, of which ~0.9 s the same
  opponent still shows; a capture costs ~0.5 s by adb screencap. Next, live
  only when the user is not playing: read GET /minigame `recent` around a
  heart lost, then answer the next opponents from `queue()` without waiting
  for each capture.
- [ ] A score that stops changing while rounds go on would be held as one
  round for 1 s.

### Counters (2026-11-29)

- [x] Memory Tree recognised again: its "Lv. N" label is right-aligned on the
  bar and moves with the level's digits (277b267). It had blocked farming.
- [x] Per-configuration rate history records again (none since 2026-11-09):
  the setup proof published inside its own repair is accepted (c8c952e); the
  resource refresh and our own checks pause the samples instead of ending the
  episode (652dcb7, 46d0bc0). `tracking.rejections` says why each reader's
  last completion was refused (031fae5). Live: green, blue and red soul rates
  measured over 1070–1250 s for mpw18 at 1019.
- [ ] Gold at 23 digits (≥ 10^22) is unread on 480×1040: the game switches to
  a 6-row font (5 % slimmer). Widened to it, the source-font decoder's best
  candidate was wrong (…267,810,…,680,… for …267,880,…,660,… on screen).
  Reading it would invent a balance and a rate. Gold/h therefore only exists
  below 10^22 or after a spend. Needs real 23-digit crops with known values
  (none yet) before any reader; never change the emulator resolution.

### Counter presentation and release evidence

- [ ] Finish Cube display acceptance on full, reduced and dimmed combat:
  actual game font and black outline, Gold-aligned fixed number anchor, icon
  between the Gold-icon positions, full separators and correct freshness colour.
  Preserve the recorded fixed-anchor/one-second-estimate proof; verify the
  remaining layouts and never extrapolate from an unread or invalid rate.
- [ ] Re-establish fresh Cube/L3 hourly windows after restart or changed-stage
  invalidation. An unread window must stay unread until real dated observations
  establish its baseline/rate; historical measured-rate evidence is not a fresh
  measurement. Link this acceptance to the repaired resource visit and return.
- [ ] Verify compact right-edge hourly rows with icons close to values, only
  on full/minimised combat, dimmed with the game. Abbreviate resources and
  hourly values; keep cube balance unabridged.
- [ ] Correlate stream connection failures/freezes with existing telemetry,
  including cases resumed by a hardware-key input, and verify the actual fix.
- [ ] Pass relevant unit/browser checks, build, push, deploy and check the
  served version. Keep live gameplay verification distinct from mocked tests.
- [x] Send ntfy for each production release with explicit sender
  **Agent Codex — déploiement**, version, shipped changes and verification
  outcome; report a failed release as failed. This is an agent announcement,
  not a CloudPhone or plugin alert.

Work stages for the current implementation batch:

- [x] Integrated regression suite passes after the final changes: 647 plugin
  tests (one real Equip calibration test still skipped), 20 gateway tests,
  browser-module suites and the additional fixed-cube regression.
- [x] Release containing the implementation commits `9bdd047` and `0c099a9`
  is built and deployed; app/plugin verification and served-source checks pass.
- [x] Browser behavior on that release is verified for rejected stop, complete
  target Apply, request deadline/reconciliation and dated lock evidence.
  Browser writes are intercepted; these checks do not validate live equipment changes.
- [ ] Soul Weapon/engraving, counters and mapping acceptance above are verified
  against actual gameplay, with remaining gaps still listed explicitly.

Follow-up release evidence:

- [x] `b4dac8a` passes 675 plugin tests (one missing Equip-fixture skip),
  seven browser-module suites, plus 31 focused tests after the acquisition-time
  and initial-sampling fixes. Shell checks and the exact-commit build pass.
- [x] Plugin deployment, read-only verification and served-source comparisons
  pass. Real Cube readings produce a new rate after restart; browser checks
  confirm a stationary number anchor and increasing one-second estimates.
- [x] Six additional private calibration examples are persisted; the weapon
  detail and Soul Weapon variants are referenced by the screen catalogue.
Historical limit of `b4dac8a`: its tests did not certify the first automatic
resource circuit or an actual Equip action. Later evidence above closes only
its explicitly exercised paths; it does not retrospectively expand that release's
acceptance or certify the new all-resource routine.

## CloudPhone Slayer Legend work in progress (2026-10-26)

- [x] Deploy five modes, with Free play first and Agent mode last.
- [x] Show `never read` for resources and screens without a reading.
- [x] Bind each engraving grid to the weapon read on that capture; discard old grids without an identity and verify Relax's pattern.
- [x] Show the highest observed stage as a lower bound; gray later stages while keeping them selectable.
- [x] Deploy and verify the engraving and stage fixes.
- [ ] Capture and persist one reviewed example for every reachable screen in the navigation graph.
- [x] Show archived examples and their observed details in the plugin's nested screen menus; remove empty `Données` rows.
- [ ] Turn the historical details into live readers where a changing value matters; a dated capture is not a current value.
- [x] Calibrate native full-digit Gold and restore the Gold/s pipeline, with
  the historical real-reader and installed-rate evidence recorded above. Fresh
  windows, layout variants and intermittent stream recovery remain separate checks.
- [ ] Replace remaining placeholder resource icons with verified game icons and add readers for the unread resources.
- [ ] Prove the expanded resource circuit on real captures in Soul Farming,
  mpw18 and mpw4: all eight calibrated resource fields plus both L3 counts,
  never-read/unverified/old priority, exact acquisition times, partial OCR,
  and a freshly recognised return to Soul Weapon. Synthetic circuit tests
  do not establish this real-game proof. Keep the first supervised gate.
- [ ] Complete the thirteen-resource extension described in the active
  acceptance checklist: integrate and live-test the seven isolated passive
  readers, calibrate the other six balances, and separately prove safe visits
  and returns for all thirteen. Exact feather glyphs outside the reviewed bank
  remain unread until real captures calibrate them; no approximate number or
  synthetic zero closes coverage. A catalogue entry grants no visit permission;
  `black_orb/obtain` and the Shelter reward choices remain forbidden.
- [ ] Alert in the web page and through ntfy when an expected overlay is absent.
- [ ] Let Agent mode explore approved screens between farming checks, then return to the selected mode under the navigation guard.

The 2026-10-26 tour has stored private full-screen examples for Character,
Skill, Equipment, Companion and Beast, including Promotion and equipment
scroll positions and all five Companion Advancement tiers. The `example`
paths in `screen_registry.json` identify those captures. A screen below may
still be listed as pending because its classifier crop has not been calibrated;
the full-screen image can already exist.
Classifier calibration inventory (a full-screen example may already exist;
this list grants no permission to enter a forbidden screen).

Screens pending capture: `skill`, `skill_refinement_grounds`, `skill_rave_mantra`, `familiar`, `equipment_relic`, `spirit`, `companion`, `companion_advancement`, `beast`, `beast_mount`, `beast_scouting`, `beast_scouting_info`, `adventure_map`, `adventure_quest`, `adventure_story_main`, `adventure_story_easy`, `adventure_story_sub`, `adventure_story_ellie`, `dungeon_map`, `dungeon_shelter`, `dungeon_rift`, `dungeon_forest`, `dungeon_kingdom`, `dungeon_training`, `raid_camp`, `mine_list`, `mine_area`, `mine_feathers`, `mine_fight`, `top_menu`, `shop_summon`, `shop_package`, `shop_goods`, `shop_golden_key`, `shop_event`, `guild`, `guild_divine_beast`, `guild_shop_normal`, `guild_shop_appearance`, `airfield`, `airfield_recipes_appetizer`, `airfield_recipes_main`, `airfield_recipes_dessert`, `airfield_boarding_status`, `guild_request`, `guild_info_basic`, `guild_info_members`, `promotion_bonus`, `black_orb`, `black_orb_accessory`, `top_ranking`, `top_settings`, `top_mail`, `minigame`, `character_growth_icon_1`, `character_growth_icon_2`, `character_class`, `equipment_weapon_icon`, `black_orb_obtain`, `equipment_relic_icon_1`, `equipment_relic_icon_2`, `raid_ranking`, `raid_bag`, `shop_summon_equipment`, `shop_summon_relic`, `quest_daily`, `quest_repeat`, `quest_achievement`, `scroll`, `event`, `top_achievements`, `top_collection`, `top_events`, `top_guild_entry`, `event_popup`, `daily_reward`, `offer_popup`, `maintenance`, `update_required`, `another_device`, `save_choice`.

Screens recognised without a fixture: `save_notice`, `panel`.

The Dungeon map's Dragon Valley label was checked twice on 2026-10-26: it
opens Airfield, whose red back arrow goes to Guild Hall. The old Raid camp
route is historical and remains unvisited until a current entry is found.
The later Adventure/Dungeon pass captured Story, quests, all five visible
dungeon destinations, and Closed Mine through the feather choice; no
episode, dungeon entry, or feather button was activated.
Audit of the 100 archived PNGs: each is referenced by `screen_registry.json`
and every `visit: true` node has an example. The Soul Weapon and Closed Mine
list scrolls still need before/after images in this archive; their gesture
coordinates come from the existing navigation graph.

Tests of the black-box suite (`tests/e2e`) that fail on the current code,
each with what is known. Owner: the agent maintaining the gateway and the
page; fix or explain each before the hexagonal refactor reaches its domain.

None at the moment.

## Game incidents

- 2026-10-21, Slayer Legend: a guarded tap meant for the small arrow on
  the battle screen's right edge landed on the AUTO gear and turned AUTO
  off. Cause: the arrow unfolds the preset badge and the AUTO gear, which
  fold away again after about 2 s; a guarded tap (guard, then the ssh/adb
  round trip) arrived after the fold, on the gear. AUTO was turned back
  on the same night (gear spinning, skills on cooldown). Fix: unfold and
  next tap in one adb call, both guarded first, only when a fresh capture
  reads the controls folded. Since 2026-10-22 (the user's order) the AUTO
  button is never tapped at all (forbidden in navigation.json): a stage
  progress bar that stops moving is an error alert instead.

- 2026-10-21, Slayer Legend: the plugin equipped the soul weapon Vision in
  mpw18 by itself (the user saw the result) while the Equip tag reader had
  never read a real tag (its two fixture tests were skipped). No supervised
  run up to Equip was recorded; the run's records were not collected. Fix:
  Equip is planned only once fixtures/sw_tag_equip.txt and
  sw_tag_unequip.txt exist from real captures; until then the step raises
  an error alert and does not equip.

## First real runs of opened gates

Each gate on a reading (`05-plugins/AGENTS.md`) has its first real run
made with the user present, recorded here: date, readings, result.

- Slayer Legend engraving lock and swap (`PADLOCK_LEARNED`,
  `POPUP_LEARNED`, `PREVIEW_LEARNED`, opened 2026-10-22 on the captures
  eg2–eg10): to run with the user present (Vision, Atk to Gold-balanced),
  then recorded here. Until then the engraving switch (`POST /farming`
  `{engraving}`) stays "off" (its default: no lock, removal, placing or
  preview, an error alert "engraving not set up: first supervised run
  pending", the weapon not ready); it goes to "real" only with the user
  present, for that run.
- Slayer Legend Equip tap (`TAG_LEARNED`): calibrated on the owned Relax
  Equip capture and Ambition Unequip captures (2026-10-28). No actual Equip
  tap has been made for this calibration; its first supervised action remains
  pending. The whole farming preflight still refuses setup while engraving
  is off. The red sword badge is not equipment proof: owned, unequipped
  Relax displays it too, so `BADGE_TELLS` remains false.

# Planned work

In order of value. One worktree per track; never two black-box suites on
the machine at once (wrap `cargo test` in `flock` on one shared lock file).

1. fps uptime run (planned for 2026-10-20, with the emulator up about 24 h):
   steady state first; then relaunch the game only, wait the settle time,
   measure; then restart the emulator, relaunch, wait, measure. Same scene,
   same regime, three numbers: they say whether a scheduled game relaunch
   or a scheduled emulator restart (with no viewer connected) restores the
   frame rate. A relaunch costs about 5 minutes near 20 fps plus sign-in.
   Step 1 on 2026-10-20 03:07 found the game in Power Saving Mode (emulator
   up 23 h 08, game 22 h 25), so the battle reading waits for one guarded
   hold. Read-only reading of that scene instead, 180 s from 03:08, no
   baseline: 20.8 fps mean, p50 20.7, worst 10 s 19.9, UnityMain 98.6 %,
   host idle 33 %.
2. fps B7: the game's 30 fps cap through Game Mode (`cmd game set --mode 3
   --fps 30`), measured in both regimes (the first 5 minutes, where the
   paced steps become 30/15/10, and steady state); the worst-10 s column
   decides.
3. What the viewer sees: the browser's inbound-rtp stats (framesReceived,
   framesDecoded, framesDropped, framesPerSecond) beside SurfaceFlinger
   timestats in the same 60 s, on a battle and on a light screen. Needs the
   page open in the user's browser.
4. Hexagonal refactor: gateway domains (display next, with
   `adapters/host_files.py`), then the page, then the plugin.

## Slayer Legend: every feature reads the game's state

The scan (`features/game.py`) is the one producer of game facts; each
feature should read the state (`game.get`, `game.require`, `scan(shot,
force)`) instead of its own pixels. Already on it: the gold and souls
rates, the highest stage, the watchdog's stage, numeral and progress bar,
`/screen`'s stage. Still reading pixels on their own, in this order:

1. the watchdog's screen naming (`screens.classify`, `known_name`,
   `plain_battle`, `other_name`) and its preset and AUTO read
   (`stage_change.read_controls`: two frames on one unfold, a reader of
   two captures to add to the scan);
2. the stage change's looks (`select.view`, `select.battle_stage`,
   `controls.badge`, `controls.selected`, `controls.controls`), each a
   check after its own tap: `scan(shot, force)` on the settled capture;
3. the soul weapon step (`soul_weapon.view`: name, owned, tag, rows,
   badge) and the engraving setup (`engraving_screen` grid, cards, popup,
   preview);
4. the mine (`mine.in_fight`, `repeat_ticked`, `gold_scroll`, `floors`,
   the pop-ups) once its screens are registered;
5. the launch (`screens.classify`, `sign_in`, the save notice) and the
   mode's gold scroll look (`gold_scroll.seen`);
6. `/screen`'s screen name and panel, `/emerald-mask`, the trace's
   signatures (kept apart: they serve the page and the trace, not the game
   state).

Game state values with no reader yet (schema entries marked pending in
`features/game_rules.py`): the emerald and diamond counts (the page reads
only the digits after the comma; a reader of the whole count in the pixel
font is to write from the top bar's crops), the mine's feathers
(`mine.feathers_left`, row 9 below), and the mine's floor and area read on
its screens (only noted by the mine's own entry until `mine_list` and
`mine_area` are registered).

# Pixel font: what is left

`05-plugins/slayer-legend/pixel_font.py` is cut from the fixtures by
`font_cut.py` (each glyph the average of at least two occurrences;
`fixtures/texts.json` holds the texts). `test_font.py` checks the lines
below; shrink them to nothing with the calibration captures (next
section), then run `python3 font_cut.py --write`.

Glyphs not cut yet: `B` `D` (drawn).

Read wrong at one size: `0` in `sw_owned_0` (reads O: the only small 0; capture 10's
Owned : 0 of another weapon gives a second one), `U` in `sw_tag_unequip` (reads u:
narrower than AUTO's two U; capture 10's tags give a second one).

Characters seen once: `1` `B` `H` `P` `b` `k` (a second occurrence cuts them).

Never seen: the capitals `F` `J` `L` `N` `Q` `Y` `Z`, lowercase `j` `x` `y`
`z`, the digits `5` `6` `8` `9`, and `-` `!` `?` `,`.

Not unified, on purpose: `stage.py`'s DIGITS (Power Saving Mode's "STAGE
920") are another face, 10 px high with 2 px strokes and no lowercase, so
they cannot share the font's CAP/ROWS grid, and no fixture of that screen
exists yet: capture 12 below gives one, and a second `font_cut.py`
texts file for that face can then cut them. `engraving_screen.py`'s
level digits (5 x 8, "Lv.NN") are the same case: the cards' crystals
overlap them in `eg_cards`, so they are not cut from it either.

The « Better Soul Weapon / Equip » toast's text (cap 7 px, a dark outline
merging the letters) is not read: the toast is told by its colours.

# Calibration captures (one session, about 20 minutes)

The plugin's readers that stay alert-only or plan-only until a real capture
calibrates them, and the pixel font's missing letters, all wait on the
captures below. One session takes them all, in this order, and ends with
the game back on mpw18 farming. Full screenshots stay in the scratchpad
and are deleted after; only small hex crops (`fixtures/*.txt`, the
`fixtures/` header format: screen size, crop origin, size) are committed,
each checked by eye: no account name, id, guild or chat in the crop.
All crops are at 480x1040, in pixels (left, top, width, height).

Before: the plugin on **Jeu libre** (free play), so that the watchdog
neither repairs nor alerts during the session; the game on the battle
screen, stage of mpw18, preset III, AUTO on. Two captures of the same
state, 0.5 s to 2 s apart, everywhere a reader needs two frames or a
glyph needs two occurrences.

| # | Screen to reach (how) | Crop(s) to take | Consumed by |
|---|---|---|---|
| 1 | Battle, plain, farming: the yellow progress bar in the middle of the screen | the bar's row, full width (0, y, 480, 16) with y measured on the first capture: 2 frames about 10 s apart while it advances → `battle_progress_1`, `_2`; and one while it is stalled, whenever it is seen stalled (opportunistic, never provoked: the AUTO button is never tapped) → `battle_progress_stalled` | the stalled-progress alert (another agent's work, replacing the AUTO tap) |
| 2 | Bottom panel **Character** (Enhance tab), then its **Growth** tab | each: menu labels (0, 1010, 480, 28) → `menu_labels_character`; panel tabs row (0, 548, 480, 22) → `panel_character_tabs`, `panel_character_growth_tabs` | `screens.open_tab()` per lit tab, the watchdog's `back_to_battle` (alert-only until every panel is classified); font: "Enhance Growth Promotion", "LEVEL UP" |
| 3 | Bottom panel **Skill** | menu labels → `menu_labels_skill`; the "Skill" title and Skill Proficiency line (0, 560, 480, 40) → `panel_skill_title` | same; font: k, f, y |
| 4 | Bottom panel **Equipment**, Weapon tab | menu labels → `menu_labels_equipment` (`sw_tabs` is already the tabs row) | same |
| 5 | Bottom panel **Companion** | menu labels → `menu_labels_companion`; tabs (0, 470, 480, 30) → `panel_companion_tabs` | same; font: B (Beast), k |
| 6 | Bottom panel **Shop** (Summon tab), look only | menu labels → `menu_labels_shop`; tabs (0, 445, 480, 30) → `shop_tabs` | `screens.open_tab()`; font: P, k, y, K |
| 7 | Bottom panel **Adventure** (Adventure tab) | menu labels → `menu_labels_adventure`; tabs row "Adventure Dungeon Guild" with the feathers count (0, 245, 480, 30) → `adventure_tabs` | `mine.adventure_open` (None until then: the mine's way back in stops before its first tap), `screens.open_tab()` |
| 8 | Adventure → **Dungeon** tab (wait 5 s) | tabs row again, Dungeon lit → `dungeon_tabs`; the "Closed Mine" label on the map (100, 640, 200, 30) → `dungeon_closed_mine` | `mine.dungeon_open` |
| 9 | Dungeon → **Closed Mine** → a floor row → **Area** pop-up → an Area → **feathers** pop-up; then close each with its X, **no feather tapped** | floor list title (180, 64, 120, 20) → `mine_list_title`; area row (60, 900, 360, 30) → `mine_area_row`; feathers pop-up buttons and count (48, 760, 384, 60) → `mine_feathers_2`, the same at another count when one is seen → `mine_feathers_1` | `mine.feathers_left` (None until then), `mine.feather_popup`, `test_mine` |
| 10 | Equipment → Weapon → **Soul Weapon**; select each of the 89 weapons in the left list one by one (a cell's upper part, never an orange tag), scrolling the list slowly | per weapon the card's name (199, 610, 207, 44) → one `sw_name_<name>` each; also once the "Equip Effect" line (199, 650, 207, 24) and the Craft/Harvest button text (150, 860, 150, 30); on an owned weapon not equipped: its orange Equip tag (0, 590, 90, 100) → `sw_tag_equip` and its card's sword badge (408, 608, 34, 42) → `sw_badge_owned_grey`; **never** Equip, Unequip, Craft, Harvest, Breakdown | the gates `soul_weapon.TAG_LEARNED` and `BADGE_TELLS` (`test_gates.py`), test A3 (render/read round trip on the real names), `soul_weapon.name()`, the font's remaining letters (every capital and most lowercase of `engravings.json`) |
| 11 | Close back to the battle; open **Select Region** (stage map button); browse the regions with the banner arrows (no Move), 39 regions | each banner (120, 307, 240, 31) → `banner_<region>`; the first row of a few regions (48, 429, 278, 29) | test A3 on real region names, `stage_select.banner()`; letters of `stages.json` names (B, D, F, H, K, L, M, P, U, Y, f, k, m, p, u, y, z, -) |
| 12 | **Power Saving Mode**, only if it appears naturally; never open the forbidden top-right menu or Settings. Capture, then hold the calibrated exit button 4 s to leave. | Power Saving stage number and name only → `saver_number`, `saver_name` | `stage.py` DIGITS |
| 13 | Toasts and pop-ups, whenever one shows during the session: the **Better Soul Weapon** toast (over the battle and over an open panel), event, offer, maintenance, update required | the toast (334, 328, 146, 60) → `toast_better_weapon_2`, `toast_over_panel`; a pop-up's title and buttons only, never its body if it shows an account | `screens.better_weapon_toast()` (second occurrence: its text is cap 7 and not read yet), part B's catalogue of named screens |
| 14 | Optional, the user's call: open the game on the user's own phone for a minute, then back here: the **connected on another device** screen and, after it, the **choice between two saves** | title and buttons only (no account, no save ids) → `other_another_device`, `other_save_choice` | part B's catalogue; **no move** on them until `05-plugins/AGENTS.md`'s precondition is validated by the user; the user resolves them on the device |
| 15 | The screens with no crop yet, look only, each reached by its allowed move in `navigation.json` and closed by its X: Character **Promotion** tab, a **weapon's detail** (a weapon cell in Equipment), Equipment **Accessories** and **Relic** tabs, **Black Orb** and an accessory's card in it, **Spirit**, **Beast**, Adventure's **quest** pop-up, **Dragon Valley** raid camp, **Guild**, the **Quest** panel; and whenever they show: **Loading**, the **title** screen and the **save notice** (both at a relaunch), the mine's **fight** (row 9), the **quit dialog**; **never** a Promotion bonus page (no move there) | each screen's title or tab row, full width, its y measured on the capture → `screen_<id>` (the `navigation.json` id); the title screen’s SLAYER LEGEND logo (bounds measured on an authentic capture), independently of TAP TO START → `screen_title`; the save notice's two buttons (100, 750, 280, 40) → `screen_save_notice` | `screens.look()` (`screen_registry.json`): each one registered from its crop, else pending capture and never matched |
| 16 | Back to the battle: every panel closed, stage of mpw18, preset III, AUTO on (the gear spinning); the plugin back on **mpw18 farming** | none | the watchdog says OK within a minute |

Historical calibration inventory (not a current capture/readiness checklist): `character_growth` `skill` `skill_refinement_grounds` `skill_rave_mantra` `familiar` `equipment_relic` `spirit` `companion` `companion_advancement` `beast` `beast_mount` `beast_scouting` `beast_scouting_info` `adventure_map` `adventure_quest` `adventure_story_main` `adventure_story_easy` `adventure_story_sub` `adventure_story_ellie` `dungeon_map` `dungeon_shelter` `dungeon_rift` `dungeon_forest` `dungeon_kingdom` `dungeon_training` `raid_camp` `mine_list` `mine_area` `mine_feathers` `mine_fight` `top_menu` `scroll` `shop_summon` `shop_package` `shop_goods` `shop_golden_key` `shop_event` `guild` `guild_divine_beast` `guild_shop_normal` `guild_shop_appearance` `airfield` `airfield_recipes_appetizer` `airfield_recipes_main` `airfield_recipes_dessert` `airfield_boarding_status` `guild_request` `guild_info_basic` `guild_info_members` `promotion_bonus` `quit_dialog` `black_orb` `black_orb_accessory` `black_orb_obtain` `top_ranking` `top_settings` `top_mail` `character_growth_icon_1` `character_growth_icon_2` `character_class` `equipment_weapon_icon` `equipment_relic_icon_1` `equipment_relic_icon_2` `raid_ranking` `raid_bag` `shop_summon_equipment` `shop_summon_relic` `quest_daily` `quest_repeat` `quest_achievement` `event` `top_achievements` `top_collection` `top_events` `top_guild_entry` `event_popup` `daily_reward` `offer_popup` `maintenance` `update_required` `another_device` `save_choice`.
`screen_registry.json`'s tree says how each is reached; `tour.py` visits the ones it may and the discovery mode saves the others when they show; `screens.look()` never names them until then.

Character → Enhance/Growth shows EXP as current / required at x≈110–278, y≈627–639 on the 480×1040 captures. `fixtures/character_exp_{enhance,growth}.txt` retain only the counter. Its tiny, touching digits defeat the existing pixel-font reader, so EXP remains `never read` until a reader validates both exact integers. Black feathers are reportedly under Equipment → Accessories → Black Orb → Obtain, but `black_orb/obtain` is forbidden because it may spend Black Orb; no Obtain capture exists, and `feather_black` remains `never read`.

Companion → Ellie, Zeke, Miho, Luna → PASSIVE, PASSIVE II, PASSIVE III holds nine passive levels per companion (36 values). Retained manual captures include Companion-detail and passive content, but do not prove all 12 tab identities or all 36 readings. The old generic `screenshots/companion.png` example is not sufficient panel evidence. Identify each actual page, map safe entry/return, and calibrate its exact level readings before closing this coverage task.

Quest is calibrated from privacy-reviewed title and tab-text crops of real manual annotations: `quest_title`, `quest_tabs_daily`, `quest_tabs_repeat`, `quest_tabs_achievement`. The named overlay is `quest_panel`; the scan reports its active tab as `quest_tab`. Opening animations, missing titles and ambiguous active tabs remain unidentified. Quest progress values, completed reward bars and Claim are not calibrated by these crops; no reward action was authorized or added. The separate tree entries `quest_daily`, `quest_repeat`, `quest_achievement` remain aliases beneath this panel, not standalone classifier screens.

Screens recognised without a fixture: `save_notice` `panel`.
Their areas were measured on real captures never committed; rows 2 and 15 take their crops.
`panel` checks the dark bottom-menu names and the absence of the blue battle mana bar. The plain battle also has grey menu names, so those names alone cannot identify a panel.

Already captured (2026-10-22, upstream): the engraving card with an open padlock
(`eg_cards_unlocked`, `eg_cards_relocked`), its piece pop-up and the drag
preview; nothing more to take there.

Not in the session (they come when they come): the maintenance and update
required screens, and the event and offer pop-ups if no relaunch shows
them; their crops go in on the next sighting, same rule.

- [ ] Validate configuration-specific historical rates in installed farming.
  The backend keeps the last six measured hourly rates for each exact
  mode/stage/preset/Soul Weapon/variant target. Each row retains its actual
  acquisition-window dates; a restored snapshot is history, never current
  farming proof. Same-target read-only checks retain sparse Cube/L3 samples;
  input, another mode/session, relaunch or a configuration-changing action
  starts a new active episode without erasing historical snapshots. Initial
  attribution supports Gear/Gold/Soul farming only, with a complete verified
  target. Free play, Mine and incomplete targets remain explicitly unsupported
  with unknown rows; reliable profiles for those cases are still open. Verify
  installed persistence/restart, editing and returning to a target, sparse
  visits, the correct weapon/accessory drop counter, and the date shown for
  each historical value. Offline tests alone do not close these acceptances.

Latent Power recovery: fixed title, instruction and bottom-left X are calibrated from reviewed real crops. The supervised close returned to Character Growth; the destination was reread and further input stopped while Growth lacked its own identity. The graph keeps `unknown` because each return must be identified from a fresh frame, not assumed. No Latent Power awakening or spending action is authorised.

Character Growth recovery: existing real selected-header and lit/unlit Character-tab crops identify the panel, independently validated on the newly observed return from Latent Power. One close-tab is guarded by that identity and reduced battle, followed by fresh plain-Battle verification. The supervised setup acceptance of source `8248076` observed close-tab returning to plain Battle, then verified the complete setup separately from parking. The navigation metadata records this observed transition; each execution still requires fresh plain-Battle verification.

Preset badge context: reviewed game-control and Android-volume-overlay crops prove that Roman-like strokes without the AUTO tile label are not a preset. The reader now requires that label (regardless of AUTO state); two badge reads must agree, and preflight mismatches require a second fresh observation. Discordant reads stay unknown and use only the existing Settings read, never permission to change a preset. The historical III mismatch remains unproven because its exact source frames were not retained.


Debug overlay visual contract (latest request): navigation uses rounded corners,
actions sharp corners. Allowed navigation is yellow, allowed actions orange;
both forbidden navigation and forbidden actions are red with diagonal hatching,
preserving their respective shapes. Progression values are blue, resources
turquoise, screen identifiers green; read-only regions have no visible captions.
Both slider directions use a single violet rectangle with directional chevrons,
without an internal transverse bar; draggable regions are pink with plain lines.
Fine double outlines apply only to conditional navigation/action buttons. User
additions remain dotted; proposed removals remain transparent dashed advisory
feedback. Live, capture preview and passive review must share these semantics.
Acceptance of `ea82f6a` and review-only follow-up `2c8de91`: Soul Weapon and
Repeat Quest each render one permanent violet viewport with two chevrons in
published Firefox/Chromium. Five specific manual annotations are associated
with these zones after source/render verification; original captures remain.
No gesture permissions changed. Other annotations remain individually pending.
Eight independent identification/navigation/reporting combinations passed on
the published live page; preferences were intercepted locally, so server-side
persistence is not certified by that QA. The review preferences persist.
The hatched-SVG voice regression passed a native synthetic Chromium recording,
replay and production upload, preserving screenshot/SVG hashes and initial
context. Firefox mobile microphone acceptance remains open.

Navigation geometry coverage remains partial: seven fixed Soul Weapon/Engraving controls have measured visible bounds and capture provenance, separate from conservative gesture permission envelopes. Other controls and dynamic preview states still need measurement. Passive review refresh now follows plugin upgrades only when already installed, keeping app and readers together without changing service configuration. Declared scrolls require a start inside their measured list; proven same-family visible close tabs remain available on processed scroll variants. Unknown variants still have no inferred return.

Full watchdog farming verification now starts a Mode attempt before the operation and commits its original target/input/session snapshot before publishing farming. Healthy frames and an unqualified success boolean cannot certify setup; a current successful receipt is retained for startup and periodic repairs. Release acceptance for source `f0af993` observed startup full verification complete with a current target-bound success receipt, farming status and a released lease. It did not test another Equip, a lower-level replacement or a new inventory conflict.

Release acceptance for source `f0af993` exercised the published passive review in a mobile browser: Promotion scroll → Character → Combat Interface, no Relic scroll from the Equipment footer, and a valid Relic list scroll. Exact colours, forbidden-action hatching and absence of visible scanning captions were checked. Remaining ledger processing and other screen geometry are not certified by these cases. Calibrated slider areas render as rectangles with direction chevrons; raw unmeasured recordings remain trajectory evidence.


HTTPS video acceptance: source `e605012` fixes a host-only Emulator URI that the SDK converted to insecure HTTP/WS even when the page used HTTPS. Both Firefox and Chromium reproduced the pre-fix failure; published acceptance then observed advancing decoded frames and media time initially and after Retry, a new connected peer with the old one closed, and accessible Options without Android inputs. The installed-bundle check now verifies preservation of the page protocol. This does not attribute every historical reconnect issue to the same cause or claim direct verification of the user's own phone.

Media recovery acceptance for source `4b67656`: published HTTPS Firefox and
Chromium both advanced decoded frames/media time before and after Retry;
Options and the five-mode configuration remained accessible with WebSockets
blocked in separate test viewers. A local presentation-track removal, after
healthy video, stopped native frame callbacks while RTC decoding continued.
Both browsers automatically reset only that viewer, closed its old peer and
resumed native decoded/presented frames. Firefox retained cached dimensions
while frozen; zero dimensions are not a valid cross-browser acceptance rule.
These cases sent no Android input or configuration writes. They validate an
injected presentation failure, not the user's exact mobile background incident.

- [ ] Validate long background/resume on the user's mobile Firefox path;
  desktop headless tab switching did not reproduce a real hidden transition.
- [ ] Exercise a genuine decoder stall separately from the verified injected
  presentation failure; deterministic evidence rules are not a mobile decoder test.
- [ ] Verify interrupted launch followed by a changed farming target in live
  use: `4b67656` retains unfinished launch intent and checks startup screens on
  retry, but its cancellation/retry regression is not a new live launch trial.

## Observation outage and emulator descriptors

- [ ] Soak-test continuous server capture and mode verification across a long
  idle session. Correlate capture attempts/errors, observation age, independent
  process probes and emulator descriptor growth. A successful mode setup does
  not establish that long-running observation or every descriptor leak is fixed.
- [ ] Identify remaining native emulator WebRTC descriptor accumulation paths,
  including interrupted SDP/ICE negotiation; preserve the 2048 soft limit and
  never use blind Android restarts as capture recovery.
