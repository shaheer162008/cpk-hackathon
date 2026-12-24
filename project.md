# Vehicle Watch: project instructions

This file is the single source of truth for the project. Read it fully before any work, whether you are a person or an AI tool. If something here is wrong or a decision changes, change this file in the same commit.

Each point is one of:
- **Decided:** the project owner chose it. Everything not marked otherwise is decided.
- **Proposed:** a suggestion the owner has not confirmed. Marked where it appears.

**Status: working, being improved.** The task list and progress are in `README.md`.

**Who does what:** the project owner builds everything, including pipeline 2.

**Scope now:** counting, vehicle category, number plates, vehicle details, stolen vehicles, and flagging vehicles that drive the wrong way.

## 1. What we are building
A system for a hackathon that digitally records every vehicle a road camera sees and warns the operator about stolen ones. It is a from-scratch rebuild of an [earlier project](https://github.com/shaheer162008/traffic_project_cpk), with the same pages and new content. The app and the repo are called Vehicle Watch; the submission presents it as "our Safe City project for Karachi".

- **Pipeline 1** finds each vehicle in the video, tracks it, and gives its category and number plate. It runs on our own machine.
- **Pipeline 2** takes the best picture of that vehicle and adds make, model, colour, damage and decoration, using a Gemini agent.
- **The dashboard** shows results live, searches them, and shows the stolen vehicle alert.

**Not included:** traffic violations, challans, face recognition. A vehicle on the wrong way is only flagged.

**First goal:** read the category and number plate as accurately as possible, running locally. Presentation polish comes last.

## 2. Rules
- Build in the order of section 11 and check each step before the next.
- Never claim something works unless you ran it. Report measured accuracy as it is.
- Never hard-code plates, categories or counts for a clip.
- Only two outside APIs are used: OpenRouter for the search agent, and Gemini for pipeline 2. Everything else runs locally. Pipeline 1 and the dashboard must keep working without internet.
- The demo runs on another Windows laptop. Nothing may depend on one machine's paths or settings. Use an NVIDIA graphics card when there is one, and the processor otherwise.
- All work goes to the `master` branch.
- Never commit keys, passwords, `.env` files, RTSP addresses, camera footage, the database file or captured images. Never print them in logs. The one exception is the submission video, `docs/video/vehicle-watch.mp4`, and the pictures in `docs/`.
- Some installed skills (Ultralytics, Hugging Face) suggest cloud training. Do not upload footage, plate images or trained weights, or sign in to those platforms, unless the owner asks.
- Check the current official docs before using a library, and commit lockfiles.
- Agent skills go in `.agents/skills/` in this repo, never globally:
  `npx skills add <package> --skill <name> --agent antigravity --project --copy`

### Which instruction file is for what
| File | For |
|---|---|
| `project.md` | The whole project. This file |
| `web/AGENTS.md` | Only the Next.js project in `web/`. Next.js writes part of it. This version of Next.js differs from older ones, so read it before writing code there |
| `CLAUDE.md`, `GEMINI.md`, `web/CLAUDE.md` | One line each, so that Claude Code and Antigravity load the files above. Put no instructions in them |
| `README.md` | How to set up and run what exists |
| `docs/architecture.md` | Diagrams of the system, for outsiders. What is built and what is planned |

## 3. How it fits together
```
default video (loop) or RTSP camera
              |
              v
   pipeline 1 (Python, FastAPI) ----> SQLite + images folder
              |                            ^          |
              | WebSocket, live            |          | HTTP
              v                            |          v
        dashboard (Next.js) <---------- FastAPI <-- pipeline 2 (Gemini agent)
              |
              v
        search agent (OpenRouter) -> reads through FastAPI
```
- FastAPI owns the database and the images. The dashboard, pipeline 2 and the search agent go through FastAPI and never open the database file.
- Results reach the dashboard at most 1 second behind the video.

**Stack:** Next.js, TypeScript and Tailwind in `web/` (npm); Python with uv, FastAPI, Ultralytics YOLO, OpenVINO and ONNX plate models in `pipeline/`; SQLite. Ultralytics YOLO is AGPL-3.0: closed or commercial use needs their licence.

## 4. Pipeline 1
**Start and stop.** The user starts and stops the pipeline from Settings, after choosing a source. It starts by itself in one case only: after a login the login videos play **one time**, one after the other, so that a reviewer sees vehicles arrive live. That page is Live Camera. A refresh does not start it again, and it changes nothing when a camera or video already runs. Settings says which videos, or none. By default they are the Karachi clip and then a clearer British one, because clear footage shows what the system can read. Say openly that the quality of the footage is the limit. The sources:
- the default video, or one added by drag and drop, played in a loop as if it were a live camera; for development and demo only
- an RTSP URL

In production only RTSP is allowed. The server must refuse video files there; hiding the option in the page is not enough.

**One event per vehicle.** Each time a vehicle passes a camera is one capture event with its own event ID. A vehicle is counted once per pass. The plate is never used as identity or to drop duplicates, because two vehicles can carry the same plate.

**Categories.** The dashboard always shows the full name.

| Code | Shown as | Covers | How it is recognised |
|---|---|---|---|
| `car` | Car | cars, SUVs | Default YOLO, checked by CLIP |
| `two_wheeler` | Two Wheeler | motorcycles | Default YOLO |
| `three_wheeler` | Three Wheeler | rickshaw, Qingqi | Learned from free pictures, on top of CLIP |
| `htv` | Heavy Traffic Vehicle | buses, trucks | Default YOLO, checked by CLIP |
| `van` | Van | vans, hiroof | CLIP on the vehicle picture |
| `pickup` | Pickup | pickups | CLIP |
| `emergency` | Emergency Vehicle | ambulance, fire engine, police vehicle | CLIP |

Every category and every plate is shown with its own confidence, as the model gave it.

**Not vehicles.** Pushcarts (thelay), animal carts, people and similar must never be counted.

**Plate.** Read it from several frames, not one. Say when a vehicle has no plate. If a person cannot read the plate in the footage, the answer is "unclear", never a guess.

**Pictures saved for each vehicle:**
1. the clearest full frame, annotated
2. the vehicle crop
3. the vehicle crop with the plate marked
4. the plate alone, enlarged

**How it counts.** Learned the hard way, so keep these:
- Videos are read with PyAV, not OpenCV. OpenCV turns the HDR videos of phones white, which hides plates, and is ten times slower.
- A motorcycle is told apart by its rider. The detector often splits a motorcycle or hides it behind another one, but it finds the rider. One rider means one motorcycle.
- Colours are compared by hue more than by brightness, because haze and shade change the brightness.
- When a video plays again, the same moment shows the same vehicle, so its record goes on instead of a new one. This also holds for a new run, such as after the next login: `pipeline/app/clips.py` remembers the vehicles of each clip. So nothing is recorded twice, nothing is deleted, Gemini is not asked again, and a stolen vehicle still alerts each time. What is remembered has a fixed size (`Vehicle.trim`), otherwise every login makes the live video slower.
- The true list in `pipeline/evaluation/` is only for measuring. The pipeline must never read it.

**The road.** The system finds the road and its directions from how vehicles move. Settings shows the lines, they can be dragged, and "Find the road again" starts over. Vehicles are recorded on every side; no side can be switched off. Where a plate is too far or hidden, the answer is "unclear". A parked vehicle does not pass the camera, so it is not counted.

**Incomplete vehicles** still get a record, with a short true comment in English, such as "Partly out of frame".

**Wrong way.** On every side, a vehicle that drives against that side's direction is flagged. A vehicle that only seems to creep because the camera moves is not. It is tested with the clip played backwards, which is labelled "Test".

## 5. Pipeline 2: vehicle details with Gemini
Pipeline 2 is a Gemini model, with no training. It runs inside the pipeline service (`pipeline/app/details.py`). Until it fills them in, the dashboard shows its fields as "Pending". What it says about its own certainty is shown as "AI estimate", never as a measured score.

- **In:** the event ID and the vehicle crop that pipeline 1 already chose. Pipeline 2 does not process video, and describes each vehicle only once, also when a clip plays again.
- **Out:** the fields below, saved on the same event ID. It never creates events and never changes the category or plate.
- If Gemini is down or the limit is reached, the event stays "Pending" and everything else keeps working.

| Field | Type | Meaning |
|---|---|---|
| `make` | text or null | Suzuki, Toyota, Honda |
| `model` | text or null | Mehran, Corolla |
| `colour` | text or null | main body colour |
| `damage` | list of text | visible dents, scratches, broken parts; empty if none |
| `decoration` | list of text | stickers, truck art, writing, accessories; empty if none |
| `pictures` | text to path | a close-up of each damage and decoration, like the plate |

Use null when the picture does not show it. **Never guess:** the page then says in bold "Not confirmed: the picture is not clear enough".
- From a picture with a side under 150 pixels no make or model is taken. Without this, small white cars were all called Mehran. A model also needs the certainty "high".
- Each damage and decoration gets a second look at its enlarged part, which also reads the words. What most looks do not confirm is left out. Words are shown only when two readings agree, and otherwise as "words not confirmed".
- Cards show damage and decoration when there is some, and the search finds them: "sticker wali van", "tooti hui gari".

**Key and model.** Keys come from [Google AI Studio](https://aistudio.google.com/apikey): `GEMINI_API_1`, and `GEMINI_API_2` as a spare for when the first does not work. The model is `GEMINI_MODEL`. When it is busy or its limit is reached, a second free Gemini model is asked. See the [prices](https://ai.google.dev/gemini-api/docs/pricing) and your own [limits](https://aistudio.google.com/rate-limit).

**Privacy.** On the free tier Google may use what we send to improve its products, and people may review it ([terms](https://ai.google.dev/gemini-api/terms)). So faces and the number plate are blurred in the crop before it is sent.

## 6. AI help
**Search.** One chat agent that finds vehicles from any question: a description, a category, a plate, a place or a time. It shortlists matching records and can look at their pictures. It only reads.

- **Model:** a free NVIDIA Nemotron vision model on OpenRouter, `nvidia/nemotron-3.5-super-vl:free`. The name can be changed in the env file.
- **Limits:** the free models allow about 20 requests a minute and 50 a day. So the agent filters the database first and looks at only a few pictures.
- **Privacy:** the free model logs what it receives. Send only the vehicle crops needed for the question, never full frames.

- **Words:** "gari" means a four-wheeler, so a search for "laal gari" never shows motorcycles or rickshaws. A plate, the wrong way and "all vehicles" search every type. The Roman Urdu words for types and colours are in `web/src/server/search/words.ts`, for the agent and the plain search alike.
- **No made-up answers:** for a question about vehicles the records are read before the model answers. Where simple words say it all, such as "laal gari", our own code reads them first, which also saves a request.
- **Checked answers:** the free model sometimes adds a vehicle that does not exist. So `web/src/server/search/check.ts` compares every plate, number and time in an answer with the records. If one is not there, our own short answer is shown instead. The answer is in the language of the question.
- **Hidden cars:** a car behind a motorcycle can carry the motorcycle's details and picture. A search for cars leaves it out.

If the model is down or its limit is reached, a plain search of the words still answers.

**Filling in a report.** In Find & Flag the operator describes a stolen vehicle in their own words, also in Roman Urdu, and the same model fills in the form. The operator checks it and presses Submit. The AI never submits, and the form works by hand without it.

**Sample data:** for vehicles without details from pipeline 2, some records carry made-up details (make, model, colour and so on) so that search has something to work on. The database marks them as sample data, the dashboard labels them "Sample", and they never raise an alert.

## 7. Database
SQLite for the prototype, by design. The plan for production is Supabase (PostgreSQL, also on our own servers). Images are files in a local folder; the database stores their paths. For the move only FastAPI's storage code should change.

The database file and images are not in git. The service creates an empty database at its first start. `DATA_DIR` can point to another folder, so tests never touch the real one.

## 8. Dashboard
**Login comes first.** Every other page needs it. There is one admin, with the email and password read from `EMAIL` and `PASSWORD`. No login data goes in the database for now. The server checks the login and keeps it in a signed, HTTP-only cookie.

**Components:** shadcn/ui.

**Pages, in the order of the sidebar:** Dashboard, Live Camera, Detections, AI Search, Find & Flag, Analytics, Settings. Login stands apart. At the bottom of the sidebar are the status dots, the user and Log out.

The vision, the story and the team are told in the submission and its video, not in the app.

**Asking the AI** works from every page, in the same place: a chat box at the bottom right. The answer appears in the box, with vehicles to click, and "Open the full chat" carries the same conversation to AI Search. The conversation survives moving between pages. Ctrl+K goes to the box. On the Dashboard the chat takes the main place instead; the live picture is only on Live Camera.

**Look:**
- The interface is black and white. Colour is used only where it is needed, such as red for alerts.
- The rules for colour, type, layout and motion are in `web/DESIGN.md`.
- Sidebar on the left with the logo (`web/public/emblem.png`, a small copy of `pakistan-emblem.png`). It collapses and expands with a smooth animation.
- The agent page is laid out like a modern AI chat, such as Claude's: one simple, central chat box. It uses our own logo and name.
- Few features, each simple and done well.

**Stolen vehicle alert:** it appears on the right side of the screen in red, and the operator must not be able to miss it. It shows on every page, stays until the operator acts on it, and nothing in it blinks. Several vehicles share one panel.

## 9. Settings in env files
| Variable | Used by | Meaning |
|---|---|---|
| `EMAIL`, `PASSWORD` | `web/` | The admin login |
| `OPEN_ROUTER` | `web/` | OpenRouter key for the search agent |
| `GEMINI_API_1`, `GEMINI_API_2` | `pipeline/` | Gemini keys. The second is a spare, not for sharing the load |
| `APP_SECRET` | both | Signs the login and protects the pipeline. Setup creates it |
| `APP_ENV` | `pipeline/` | `production` allows RTSP cameras only |
| `GEMINI_MODEL`, `SEARCH_MODEL`, `PIPELINE_URL` | | Optional, see `.env.example` |

They live in one file, `.env`, in the top folder. `.env.example` lists them. Add each new variable there, without its value.

## 10. Measuring accuracy
The target is 100% on the main test clip, for the count, the category and every plate a person can read. Compare the results with a hand-checked list of the vehicles in the clip.

We measure on one clip, `pakistan-road-01.mp4`, which is also the default video, and give the near and the far side separately. `npm run measure` plays it and prints what is right and wrong. The measured numbers are in `README.md`; change them there after a real improvement.

Clips are kept in `test-footage/`, which git ignores. Get them from the owner.

| File | Length | Content |
|---|---|---|
| `pakistan-road-01.mp4` | 13 s, 1080p, 30 fps | Karachi road: many bikes, cars, vans. [Pexels, Abdul Wali Khan](https://www.pexels.com/video/35549732/) |
| `pexels/islamabad-highway-14296543.mp4` | 27 s, 1080p, 25 fps | Islamabad highway from a bridge, both directions, no readable plates. [Pexels, Zero51](https://www.pexels.com/video/14296543/) |
| `road-cars-01.mp4` | 31 s, 720p, 30 fps | British road, sharp plates: cars, vans, a police car; no bikes or rickshaws. The second login video. It is optional: without the file only the first one plays |

The Pexels clips are free to use under the [Pexels licence](https://www.pexels.com/license/).

The system must handle bikes and rickshaws even where a clip has none.

Good to know when measuring:
- Speed decides accuracy: more pictures of each vehicle give a better count and more plates. A laptop on battery is about half as fast, so say which it was.
- `yolo26s` runs on Intel graphics, `yolo26m` on an NVIDIA card and `yolo26n` on the processor alone. The NVIDIA path has not been tried on a real card.

## 11. Order of work
Done: pipeline 1, database and service, login and all pages, stolen vehicle alerts, search agent, pipeline 2, setup in one command.

Left:
1. Qingqi pictures: the free sets have rickshaws but few Qingqi
2. Find more of the vehicles behind the trees on the far side
3. A rehearsal on the demo laptop

## Open questions
- Is there an RTSP camera for the demo?
- Which laptop runs the demo, and does it have an NVIDIA card?
