# Vehicle Watch

A road camera sees every vehicle, but nobody can write them all down. Vehicle Watch does: it counts each vehicle, says what type, make and model it is, reads its number plate, and warns the operator the moment a stolen one passes. A hackathon project in the safe city category, built for Pakistani roads.

![A stolen vehicle alert next to the live camera](docs/screenshots/alert.png)

**Tested on two videos so far:** a busy road in Karachi and a British road with sharp plates. Both play after login as if they were live cameras. To watch a real camera, add its RTSP address in Settings, and its vehicles appear live. That part is tested with a road video sent as a live RTSP stream, not yet with a real camera on a road.

## What it does
- **Records every vehicle once**, with four pictures, the time, the side of the road, and a confidence for the type and the plate.
- **Knows Pakistani traffic**: motorcycles, rickshaws, vans, pickups, trucks and buses, cars and emergency vehicles.
- **Warns about stolen vehicles.** The operator reports one by plate, or by make, model and colour. When a camera sees it, a red alert fills the side of every page until somebody answers it.
- **Answers questions** in English and Roman Urdu, such as "laal gari dikhao" or "T 3855 akhri bar kahan dekhi gayi?".
- **Flags vehicles that drive the wrong way.**
- **Says when it is not sure.** A plate it cannot read is "unclear". It never shows a guess as certain.

| Live Camera | Detections |
|---|---|
| ![Live Camera](docs/screenshots/live-camera.png) | ![Detections](docs/screenshots/detections.png) |
| **Dashboard** | **Settings** |
| ![Dashboard](docs/screenshots/dashboard.png) | ![Settings](docs/screenshots/settings.png) |
| **Stickers and writing** | **AI Search in Roman Urdu** |
| ![The words on a van, each with its own picture](docs/screenshots/stickers.png) | ![Red cars found with "laal gari dikhao"](docs/screenshots/ai-search.png) |

## How it works
```mermaid
flowchart LR
  camera["RTSP camera<br/>or a video"] --> one
  subgraph service["Pipeline service: Python, FastAPI"]
    one["Pipeline 1, runs locally<br/>find, track, type, plate"] --> store[("SQLite<br/>and pictures")]
    store <--> two["Pipeline 2<br/>make, model, colour"]
  end
  two <-->|"one picture, face and plate blurred"| gemini["Gemini"]
  store -->|"live, by WebSocket"| web["Dashboard: Next.js"]
  web <-->|"questions"| agent["Search agent"]
  agent <--> model["Nemotron on OpenRouter"]
```

1. **Find and follow.** YOLO finds the vehicles in each picture and our own tracker follows each one. A motorcycle is told apart by its rider, because bikes hide behind each other.
2. **Type.** CLIP compares the vehicle's picture with descriptions of each type. Rickshaws were learned from free pictures on top of that.
3. **Plate.** Two readers look at the plate in several frames and vote. Too little agreement gives "unclear".
4. **Road.** The system learns the sides of the road and their directions from how vehicles move. The lines can be dragged in Settings.
5. **Details.** Gemini gets the best picture of the vehicle once, with faces and the plate blurred, and names make, model, colour, damage and decoration. A second look checks each sticker and damage, reads its words and cuts out its own picture.
6. **Alert.** Each record is compared with the reported vehicles as it is saved.

The path of one vehicle, the search and the database are drawn in [docs/architecture.md](docs/architecture.md).

Steps 1 to 4 and the alerts need no internet. Without Gemini the details stay "Pending", and without OpenRouter the search still works with simple words.

## How accurate it is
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

**With clearer footage it reads more.** On a second clip, 31 seconds of a British motorway in 1280x720, 21 plates can be read by eye. In three plays the system read 10 to 15 of them for certain, and none wrong. It recorded 55 to 60 vehicles there. Some are counted twice, and a far-away lorry was called a rickshaw. In the Karachi clip most plates are dirty, turned away or too small, also for a person.

These are two short clips. Another road, camera or light will give other numbers. A plate that is not certain is marked "unclear" and never shown as certain.

## What is done and what is not
| | Part |
|---|---|
| Done | Counting, type and number plate, from a video or an RTSP address |
| Done | RTSP, tested with a road video sent as a live stream from the same machine. On a server with 8 processor cores and no graphics card it looked at 19 pictures a second, with a processing delay of at most 0.09 s. A real camera's network delay comes on top. After a 20 second break in the stream it went on by itself |
| Done | Finding the road by itself, with lines you can drag |
| Done | Make, model, colour, stickers and writing, each sticker with its own picture, and searchable, such as "sticker wali van". Words are shown only when two readings agree. When the picture is not clear enough, the page says **Not confirmed** instead of a name |
| Weak | Damage. It is found and shown with its own picture, but road pictures are rarely sharp enough: of 84 vehicles one had damage that could be seen |
| Done | Find & Flag, alerts with sound, and AI that fills in the report from a description |
| Done | AI search in English and Roman Urdu, on every page. Our own code compares each answer with the records, so a plate, number or time that is in no record is never shown |
| Done | Rickshaws, learned from free pictures |
| Done | Wrong-way flag. Tested with the clip played backwards, which Settings can do: most records are flagged, and none when it plays forwards |
| Done | The login videos play once after login. A clip that plays again keeps its records and is not sent to Gemini again |
| Not yet | A test with a real RTSP camera on a road |
| Not yet | Enough Qingqi pictures to learn them as well as rickshaws |
| Not yet | More of the vehicles behind trees on the far side |

## Set it up
For Windows. You need these three once:

| Program | Install |
|---|---|
| [Git](https://git-scm.com/downloads) | `winget install --id=Git.Git -e` |
| [Node.js](https://nodejs.org/) 24.15 or later | `winget install --id=OpenJS.NodeJS.LTS -e` |
| [uv](https://docs.astral.sh/uv/), which brings Python | `winget install --id=astral-sh.uv -e` |

Open a **new** terminal afterwards.
```
git clone https://github.com/shaheer162008/cpk-hackathon.git
cd cpk-hackathon
npm run setup
```
Setup downloads the packages and models, creates a `.env` file and builds the website. It needs internet and took 17 minutes in a fresh copy. The empty database appears at the first start. Then do the two things it lists at the end:

1. Fill in `.env`. Nobody can sign in without `EMAIL` and `PASSWORD`.
2. Put `pakistan-road-01.mp4` in the `test-footage` folder. Videos are not in the repo. It is [this free Pexels clip](https://www.pexels.com/video/35549732/), 1080p.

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
Open http://localhost:3000 and sign in. The road videos play one time, as if they were live cameras, and the vehicles arrive next to them. After that:

- **Settings** starts a camera or a video that keeps running, adds an RTSP camera, and says which videos play after login.
- **Find & Flag** reports a stolen vehicle. Report `T 3855` and sign in again to see an alert.
- Press Ctrl+C in the terminal to stop everything. After `git pull`, run `npm run setup` again.

**Before a demo, plug in the charger and close other programs.** A busy laptop, or one on battery, looks at fewer pictures and reads fewer plates.

An NVIDIA card is used when there is one, then Intel graphics, then the processor. The NVIDIA path has not been tried on a real card yet.

## Good to know
- One camera or video runs at a time. The computer must be able to reach the camera's address, so a camera on a local network (such as 192.168.x.x) needs Vehicle Watch on a computer in that network.
- Both sides of the road are recorded. In the test video trees hide much of the far side, so some vehicles there are missed.
- The test video is [a free Pexels clip of a Karachi road](https://www.pexels.com/video/35549732/) by Abdul Wali Khan.
- The road lines of the test video were found earlier by the system itself, from vehicles in that clip. A new camera finds its own after a few minutes of traffic.
- Wrong-way vehicles are only flagged. There are no challans.
- Details marked "Sample" are made up for search and never raise an alert.

## From one road to a city
This prototype watches one camera at a time, and it is small on purpose. More cameras mean more copies of the same service, so the number depends on the hardware. On one server with 8 processor cores and no graphics card, 3 cameras at once ran well: 0.12 s delay on average, and 38 to 41 vehicles counted where one camera alone counts 42. With 6 cameras counts and plates drop.

The picture shows the plan, not something that is built:

```mermaid
flowchart TB
  subgraph city["Many cameras: planned"]
    subgraph junction["Computer at a junction"]
      c1["Camera 1"] --> s1["Pipeline copy 1"]
      c2["Camera 2"] --> s2["Pipeline copy 2"]
      c3["Camera 3"] --> s3["Pipeline copy 3"]
    end
    more["More junctions"]
    manager["Manager: starts one copy<br/>for each camera"] -.-> junction
    junction -->|"records and pictures, no video"| db[("Supabase: PostgreSQL<br/>and picture storage")]
    more --> db
    db --> center["Control room dashboard<br/>one stolen list for all cameras"]
  end
```

- **The video stays at the junction.** Only records and pictures travel, so a weak connection is enough.
- **Supabase takes the place of SQLite.** It is PostgreSQL and can run on our own servers. Only the storage code changes.
- **No other company needed.** With a few weeks of footage from the real cameras, an open-weights model can be trained to take the place of Gemini.

More diagrams, and what is built and what is planned: [docs/architecture.md](docs/architecture.md).

## For developers
The plan, decisions and rules are in [project.md](project.md). Read it before changing anything. Open the top folder of the repo in your AI tool, not `web/`, so that it loads the instructions.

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
| `docs/` | Architecture and screenshots |
| `pipeline/evaluation/` | The list of vehicles made by eye, used only for measuring |
| `web/` | Next.js website. Its own rules are in `web/AGENTS.md` and `web/DESIGN.md` |
| `.agents/skills/` | Skills for AI tools |

Ultralytics YOLO is licensed under AGPL-3.0. Closed or commercial use needs their licence.
