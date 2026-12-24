# Vehicle Watch

A road camera sees every vehicle. Vehicle Watch counts each one, says what type it is, reads its number plate, and warns the operator the moment a stolen one passes. It runs on one ordinary laptop. A hackathon project.

![A stolen vehicle alert next to the live camera](docs/screenshots/alert.png)

## Set it up
For Windows. You need these three once:

| Program | Install |
|---|---|
| [Git](https://git-scm.com/downloads) | `winget install --id=Git.Git -e` |
| [Node.js](https://nodejs.org/) 24.15 or later | `winget install --id=OpenJS.NodeJS.LTS -e` |
| [uv](https://docs.astral.sh/uv/), which brings Python | `winget install --id=astral-sh.uv -e` |

Open a **new** terminal afterwards. The repo is private, so the owner must first add you as a collaborator on GitHub.

```
git clone https://github.com/shaheer162008/cpk-hackathon.git
cd cpk-hackathon
npm run setup
```
Setup downloads the packages and models, creates a `.env` file and builds the website. It needs internet and took 17 minutes in a fresh copy. The empty database appears at the first start. Then do the two things it lists at the end:

1. Fill in `.env`. Nobody can sign in without `EMAIL` and `PASSWORD`.
2. Put `pakistan-road-01.mp4` in the `test-footage` folder. Videos are not in the repo; get it from the owner.

| In `.env` | What to put |
|---|---|
| `EMAIL`, `PASSWORD` | The login you want |
| `OPEN_ROUTER` | Key for AI Search, from [OpenRouter](https://openrouter.ai/keys). Without it, search still works with simple words |
| `GEMINI_API_1`, `GEMINI_API_2` | Keys for make, model, colour and damage, from [Google AI Studio](https://aistudio.google.com/apikey). The second is a spare. Without them these fields stay "Pending" |
| `APP_SECRET` | Setup fills it in |

`.env` stays on your machine. Never commit it or share keys in chat.

## Run it
```
npm start
```
Open http://localhost:3000 and sign in. The camera does not start by itself: go to **Settings** and press **Start pipeline**. Press Ctrl+C in the terminal to stop everything.

After `git pull`, run `npm run setup` again.

**Before a demo, plug in the charger.** On battery a laptop runs at about half its speed, looks at fewer pictures and reads fewer plates.

An NVIDIA card is used when there is one, then Intel graphics, then the processor. The NVIDIA path has not been tried on a real card yet.

## What works
| | Part | Owner |
|---|---|---|
| Done | Counting, vehicle type and number plate from a video or an RTSP camera | Project owner |
| Done | Finding the road by itself, with lines you can drag in Settings | Project owner |
| Done | Make, model, colour, damage and decoration with Gemini | Project owner |
| Done | Login, Dashboard, Live Camera, Detections, Analytics, Settings | Project owner |
| Done | Find & Flag, stolen vehicle alerts with sound, and AI that fills in the report | Project owner |
| Done | AI Search in English and Roman Urdu, in a chat box on every page | Project owner |
| Done | One command to set up and one to start | Project owner |
| Done | Recognising rickshaws, learned from free pictures | Project owner |
| Done | Wrong-way flag. Tested with the clip played backwards: most records flagged, and none when it plays forwards. Settings has the switch, and such a run is marked "Test" | Project owner |
| Done | Demo video of two minutes. It is kept on the owner's laptop in `recordings/`, outside git | Project owner |

| Dashboard | Live Camera | Settings |
|---|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Live Camera](docs/screenshots/live-camera.png) | ![Settings](docs/screenshots/settings.png) |

### How accurate it is
Measured on `pakistan-road-01.mp4` against a list made by eye, on an Intel i5-6200U laptop without a graphics card, plugged in. One play was measured three times and three plays four times. Run `npm run measure` to repeat it.

| | One play of the clip | Three plays |
|---|---|---|
| Near side: vehicles found, of 30 | 28 to 29 | 28 to 30 |
| Near side: right type, of those found | all | all |
| Near side: plates read for certain, of the 7 a person can read | 3 to 4 | 5 |
| Far side, behind trees: vehicles found, of 14 | 6 to 7 | 7 to 8 |
| Far side: plates read for certain, of the 2 a person can read | 0 | 0 |
| Counted twice or made up, both sides | 1 | 2 to 3 |
| Plates called certain that were wrong | 0 | 0 |
| Delay from the video to a result | 0.09 s, at most 0.2 s | 0.09 s, at most 0.7 s |

On the far side the police pickup is found as a car. Rickshaws were also checked on 7,350 pictures the model had not learned from: 93% are found, and 5% of trucks and buses and 3% of cars are wrongly called rickshaws.

This is one short clip. Another road, camera or light will give other numbers. A plate that is not certain is marked "unclear" and never shown as certain.

### Good to know
- Both sides of the road are recorded. In the test video trees hide much of the far side, so some vehicles there are missed.
- The test video is [a free Pexels clip of a Karachi road](https://www.pexels.com/video/35549732/) by Abdul Wali Khan.
- The road lines of the test video were found earlier by the system itself, from vehicles in that clip. A new camera finds its own after a few minutes of traffic.
- Wrong-way vehicles are only flagged. There are no challans.
- Details marked "Sample" are made up for search and never raise an alert.

## For developers
Everything about the plan, decisions and rules is in [project.md](project.md). Read it before changing anything. Open the top folder of the repo in your AI tool, not `web/`, so that it loads the instructions.

Run these before pushing. GitHub runs the same checks.
```
cd web
npm run lint
npm run format:check
npm run typecheck
npm test
npm run build
```
```
cd pipeline
uv run --no-sync ruff check .
uv run --no-sync pyright
uv run --no-sync pytest
```

| Path | Content |
|---|---|
| `project.md` | Plan, decisions and rules |
| `scripts/` | Setup, start and measure |
| `pipeline/` | Python service: video, tracking, plates, database, Gemini |
| `pipeline/evaluation/` | The list of vehicles made by eye, used only for measuring |
| `web/` | Next.js website. Its own rules are in `web/AGENTS.md` and `web/DESIGN.md` |
| `.agents/skills/` | Skills for AI tools |

Ultralytics YOLO is licensed under AGPL-3.0. Closed or commercial use needs their licence.
