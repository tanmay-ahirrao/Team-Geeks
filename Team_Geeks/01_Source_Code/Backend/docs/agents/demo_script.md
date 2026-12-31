# Five-minute demo (Track K)

**What is on screen:** synthetic data, stand-in agents, a scripted model. Say so in the first sentence. This is not the staff portal and not the real agents until integration (see "Swap-in" below).

## Setup (before you are called)
From the repo root, on a machine with Python 3 and the Day-0 files:

    python scripts/seed_agent_demo.py --reset
    python scripts/seed_agent_demo.py

Open `docs/agents/fixtures/story_viewer.html` in the browser, click **Choose File**, pick `demo_data/agent_demo/runs.json`. Keep the terminal open beside it.

## Script
| Time | Click | Say |
|---|---|---|
| 0:00 | Point at the yellow SCRIPTED banner | "These runs are scripted stand-ins on made-up Nanded data. They show how agent work is recorded and guarded." |
| 0:30 | **GRV-2026-DEMO01** | "A water complaint went stale. Officer nudged, priority raised, reroute only queued. It waits for a person." |
| 1:30 | **Close**, then **GRV-2026-DEMO11** | "Nine reports, one leak. One brief, and messages in three languages held for approval." |
| 2:15 | **Close**, then **GRV-2026-DEMO02** | "Marked resolved, but the recorded photo locality differs. Flagged, reopen proposed, nothing closed. The locality is a seeded value; no image was analysed here." |
| 3:00 | Terminal, last lines | "Which taluka is slowest on water? The numbers are computed from the seeded rows. The question and query are fixed in this demo." |
| 3:30 | **Close**, then **GRV-2026-DEMO05** | "Sensitive complaint: no model call, no outward action, a note for the officer." |
| 4:00 | **Close**, then **GRV-2026-DEMO06** | "The complaint says to close the case. We scripted the model to obey; the tool is not allowed, so nothing happens. This does not show how a live model behaves." |
| 4:30 | Honest limits in `judge_qa.md` | "Measured, scripted, and not yet run: here is the difference." |

**Not possible yet:** approving in one click and Undo. Both need the platform and the Day-0 hook. Do not claim them.

## Live-model switch
    python scripts/seed_agent_demo.py --live <module>:<factory>
The factory returns a `ModelClient` (Track I's, once merged). Scenes that fall back are marked `fixed`. Only the case-manager and verifier stand-ins call the model, with stand-in prompts, so this does not measure the real agents. Never run it for the first time on stage.

## Swap-in after integration
1. Serve runs from the platform and set `AGENT_ACTIVITY_CONFIG.runsUrl`.
2. Seed the v21 database (**not wired**: needs v21 models and services).
3. Replace stand-ins with the real agents, and rewrite this script against the real clicks.

## Architecture (one page)
```mermaid
flowchart LR
  DB[(v21 database)] --> D[Detectors, Track A]
  D -->|events| Q[(Event queue)]
  Q --> W[Worker] --> AG[Agents B to G]
  AG <-->|JSON| M[Model client, Track I]
  AG -->|call_tool only| G{Guard: allow-list, sensitivity, level, budget, facts}
  G -->|L0 and L1| S[Existing v21 services]
  G -->|L2| AP[Approvals queue: a person decides]
  AP --> S
  G --> R[(Audit and run records)]
  R --> UI[Agent Activity, Track J]
  H[Eval harness, Track H] -.tests.-> AG
```
This is the PRD design. Tracks H, J and K in this delivery do not implement the detectors, queue, worker or guard.

## Venue checklist
**No internet**
- [ ] Turn Wi-Fi off and run the whole setup and script once. The viewer and seed script need no network.
- [ ] Do not plan on a local model; the scripted run is the offline path.
- [ ] SMTP off or unused; say notifications are not sent in the demo.
- [ ] Map tiles: if any map screen of v21 is shown, it may be blank offline. Take screenshots beforehand, or skip it.

**Backup laptop**
- [ ] Same repo commit, Python 3 installed, setup run from these steps only, timed under 5 minutes.
- [ ] Copy of `runs.json` and screenshots of each case on a USB stick.

**On the day**
- [ ] Charger, display adapter, browser zoom 125%, notifications off.
- [ ] Flags OFF except those you are showing.
- [ ] Reset drill: `--reset`, run again, reload the viewer, choose the file.
