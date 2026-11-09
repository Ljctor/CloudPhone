# Functional modules and their contracts

The six functional modules expose their own state through `GET /runtime`.
Capture, detection, calibrated readers, hourly analysis, launch, engraving and
surveillance remain separate technical components. Reading status never captures
pixels, acquires the gameplay lease or grants an action.

| Module | Owns | Requests and dependencies |
| --- | --- | --- |
| Overlay | Browser drawing and visibility report, separate from correctness of game values | Reads mode, recognition and counters; client reports are isolated per page |
| Mode selector | User-selected intent, timer and acknowledgement of the selection | Uses the existing mode and timer endpoints; selection does not prove setup |
| Mode & battle settings | Accepted target/revision, setup receipts and per-step checklist | Stage, preset, Soul Weapon, engraving, locks and final readback through the existing guarded executor |
| Navigation | Current destination, route availability and execution phase | Resolves mode/resource intents; an unknown route remains unknown, and every executed step still requires fresh recognition and the shared lease |
| Progression | Dates and freshness of account/progression checks | Requests calibrated visible readers and inventory refresh from Resources; preserves historical-only data as unsupported |
| Resources | Raw quantities, acquisition dates and bounded collection visits | One existing actor performs navigation under its original mode, input, lease and calibration gates; progression requests only queue metadata |

`state`, `at`, `age_seconds`, `stale`, `reason_t`, `checks`, `depends_on` and
`refreshable` describe module state. Unknown dates remain unknown; the time of a
GET is not presented as an acquisition date. `depends_on` describes information
exchange, not a scheduler DAG or extra action permissions. Control metadata
references existing domain endpoints; it is not a generic actuation interface.

Browser reports use protected `POST /runtime/client`; only overlay/selector
states and finite recent timestamps are accepted. A page-specific opaque client
ID prevents diagnostic or second-browser reports from replacing the first
browser's status. Reports are bounded in memory and do not contain screenshots,
account data, endpoints, tokens or message bodies.

```mermaid
flowchart LR
  Selector[Mode selector] --> Settings[Mode & Battle settings]
  Settings --> Navigation
  Progression --> Resources
  Resources --> Navigation
  Navigation --> Screen[Real-time screen]
  Screen --> Readers[Calibrated readers]
  Readers --> Progression
  Readers --> Resources
  Readers --> Settings
  Settings --> Overlay
  Resources --> Rates[Hourly analysis]
  Rates --> Overlay
```

## Setup checklist

`GET /mode` returns the current accepted `target`, `target_revision`, and
`setup_checklist`. Required checks cover applicable configuration, game
availability, target stage, combat preset, equipped Soul Weapon, engraving using
the highest-level matching pieces, relocking all eight pieces, parking and final
verification. Free play/Agent mode have no farming setup; mine checks use their
own target and combat evidence.

Each row has an expected value, observed value, state and verification time.
Configuration choices alone cannot check game/equipment boxes. Step completion
comes from the guarded farming transaction; equipment/engraving completion also
uses the existing verified receipts. Checks older than five minutes become due for refresh. Revision changes, user input, relaunch or
a replacement verification invalidate old transaction evidence. A newer
contradictory frame wins over an older successful receipt. Final confirmation
requires the complete current setup; a healthy battlefield or parking move alone
cannot supply it. The checklist observes existing automation and never changes
its action permissions or readiness gates.

## Progression freshness

`GET /progression` reports current checks, their source dates, overdue checks,
unsupported historical records and pending destinations. `POST /progression/refresh`
with `{}` requests a read-only refresh. A background auditor checks dates every
five seconds; supported data has a five-minute freshness budget and failed
attempts are spaced by at least a minute.

The auditor forces calibrated reads only when a recent recognized frame already
shows the relevant fields. Outside that screen it waits; it never invents a
return route or touches the game in Free play. L3 inventory requests feed the
existing Resources actor's queue and retain all of that actor's eligibility and
first-supervision gates. No second resource-navigation worker is created.

A newly observed stage can check the historical highest-stage **lower bound**
without inventing a new source date for the old maximum. Uncalibrated EXP readers
and catalogue-only item/progression records remain explicitly unsupported: a
new screenshot or inspection timestamp is not a new reading of those values.

Resources exposes `POST /resource-refresh/request` with `{}` to queue a normal
collection, without changing its calibration/supervision gate. Optional visits
wait while the mode setup checklist is incomplete. The existing supervised
endpoint keeps its separate eligibility and permissions.
