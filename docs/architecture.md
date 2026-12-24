# Architecture
How Vehicle Watch works, for somebody who wants to study it. Everything here is built, unless it says **planned**. The drawings are made with [Mermaid](https://mermaid.js.org/), and their sources are the `.mmd` files in [diagrams](diagrams).

- [The whole system](#the-whole-system)
- [The path of one vehicle](#the-path-of-one-vehicle)
- [From a login to a live picture](#from-a-login-to-a-live-picture)
- [How a question is answered](#how-a-question-is-answered)
- [How a stolen vehicle raises an alert](#how-a-stolen-vehicle-raises-an-alert)
- [What is stored](#what-is-stored)
- [From one camera to a city](#from-one-camera-to-a-city)

## The whole system
![The whole system, as a drawing](diagrams/the-whole-system.png)

| Part | Runs | Without internet |
|---|---|---|
| Finding, counting, type, plate, alerts | On our own computer | Works |
| Dashboard and simple search | On our own computer | Works |
| Make, model, colour, damage, stickers | Gemini | Stays "Pending" and is asked later |
| Answers in free language | A free model on OpenRouter | A search by simple words answers |

Only the service opens the database. The browser never gets a key.

## The path of one vehicle
<img src="diagrams/the-path-of-one-vehicle.png" alt="The path of one vehicle, as a drawing" width="560">

- **A plate is never the identity.** Two vehicles can carry the same plate, so each pass has its own ID.
- **A motorcycle is told apart by its rider.** Bikes hide behind each other, riders less so.
- **The road is learned.** Each side and its direction come from how vehicles move. That also shows who drives the wrong way.
- **No guesses.** In a small or unclear picture make and model stay "Not confirmed". A sticker or damage counts when most looks at its enlarged picture confirm it, and its words when two readings agree.
- **A clip that plays again** keeps its records, so nothing is counted or sent to Gemini twice.

## From a login to a live picture
![From a login to a live picture, as a drawing](diagrams/from-a-login-to-a-live-picture.png)

When a camera already runs, a login changes nothing. With `APP_ENV=production` videos are refused and only RTSP cameras work.

## How a question is answered
![How a question is answered, as a drawing](diagrams/how-a-question-is-answered.png)

## How a stolen vehicle raises an alert
![How a stolen vehicle raises an alert, as a drawing](diagrams/how-a-stolen-vehicle-raises-an-alert.png)

![The alert next to the live camera](screenshots/alert.png)

The panel says how sure the match is. The system never acts by itself: a person decides.

## What is stored
![What is stored, as a drawing](diagrams/what-is-stored.png)

## From one camera to a city
Today one service watches one camera at a time. This prototype is small on purpose. More cameras mean more copies of the same service, so the number depends on the hardware.

**Measured** on one server with 8 processor cores and no graphics card, one copy for each camera, one test run on the Karachi clip:

| Cameras at once | Vehicles counted by each | Delay |
|---|---|---|
| 1 | 42 | |
| 3 | 38 to 41 | 0.12 s, at most 0.40 s |
| 6 | 32 to 35 | at most 1.39 s |

So this server handles 3 cameras well. With 6, counts and plates drop.

![From one camera to a city, as a drawing](diagrams/from-one-camera-to-a-city.png)

| | Built | Planned |
|---|---|---|
| Cameras | Add one in Settings with its RTSP address. It learns the road by itself | A manager that starts a copy of the service for each camera |
| Database | SQLite and files, behind one module (`pipeline/app/store.py`) | Supabase, which is PostgreSQL and can run on our own servers |
| Stolen list | For the cameras of one service | One list for all cameras, and the way a vehicle took between them |
| Make, model, damage | Gemini | An open-weights model, trained further on a few weeks of footage from the real cameras, so that no other company is needed |
| Operators | One login | An account for each operator, a log of searches, and records deleted after a fixed time |
| Real camera | RTSP, tested with a video sent as a live stream | A test on a road, with permission |
