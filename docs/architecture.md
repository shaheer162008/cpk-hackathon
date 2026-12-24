# Architecture
How Vehicle Watch works, for somebody who wants to study it. Everything here is built, unless it says **planned**.

- [The whole system](#the-whole-system)
- [The path of one vehicle](#the-path-of-one-vehicle)
- [From a login to a live picture](#from-a-login-to-a-live-picture)
- [How a question is answered](#how-a-question-is-answered)
- [How a stolen vehicle raises an alert](#how-a-stolen-vehicle-raises-an-alert)
- [What is stored](#what-is-stored)
- [From one camera to a city](#from-one-camera-to-a-city)

## The whole system
```mermaid
flowchart LR
  subgraph sources["Source"]
    rtsp["RTSP camera"]
    clip["Video, for demos"]
  end
  subgraph service["Pipeline service: Python, FastAPI"]
    engine["Pipeline 1<br/>find, follow, type, plate"]
    store[("SQLite and<br/>picture files")]
    worker["Pipeline 2<br/>make, model, colour,<br/>damage, stickers"]
    engine --> store
    store <--> worker
  end
  subgraph site["Website: Next.js"]
    server["Server: login,<br/>search agent"]
    pages["Pages in the browser"]
    server <--> pages
  end
  sources --> engine
  service <-->|"HTTP with a secret"| server
  service -->|"WebSocket, live"| pages
  worker <-->|"blurred pictures,<br/>once for each vehicle"| gemini["Gemini"]
  server <-->|"question, short records,<br/>a few vehicle crops"| router["Nemotron on OpenRouter"]
```

| Part | Runs | Without internet |
|---|---|---|
| Finding, counting, type, plate, alerts | On our own computer | Works |
| Dashboard and simple search | On our own computer | Works |
| Make, model, colour, damage, stickers | Gemini | Stays "Pending" and is asked later |
| Answers in free language | A free model on OpenRouter | A search by simple words answers |

Only the service opens the database. The browser never gets a key.

## The path of one vehicle
```mermaid
flowchart TB
  frame["A picture from the camera"] --> yolo["YOLO finds vehicles and riders"]
  yolo --> track["Tracker follows each one<br/>by place, speed and colour"]
  track --> near{"Driving, and<br/>near enough?"}
  near -->|"no"| wait["Watch on.<br/>Parked ones never count"]
  near -->|"yes"| event["One event with its own ID"]
  event --> type["CLIP decides the type<br/>from the clearest pictures"]
  event --> plate["Two readers read the plate<br/>in several pictures"]
  plate --> agree{"Do they agree?"}
  agree -->|"yes"| read["Plate with its confidence"]
  agree -->|"no"| unclear["Unclear, never a guess"]
  type --> save["Saved with four pictures<br/>and shown live"]
  read --> save
  unclear --> save
  save --> match["Compared with the stolen list"]
  save --> blur["Faces and plate blurred"] --> ask["Gemini names make, model,<br/>colour, damage, stickers"] --> second["Second look at each sticker<br/>and damage, enlarged"] --> again["Added to the same event,<br/>compared again"]
```

- **A plate is never the identity.** Two vehicles can carry the same plate, so each pass has its own ID.
- **A motorcycle is told apart by its rider.** Bikes hide behind each other, riders less so.
- **The road is learned.** Each side and its direction come from how vehicles move. That also shows who drives the wrong way.
- **No guesses.** In a small or unclear picture make and model stay "Not confirmed". A sticker or damage counts when most looks at its enlarged picture confirm it, and its words when two readings agree.
- **A clip that plays again** keeps its records, so nothing is counted or sent to Gemini twice.

## From a login to a live picture
```mermaid
sequenceDiagram
  actor Visitor
  participant Website
  participant Service
  Visitor->>Website: Email and password
  Website->>Service: Play the login videos once
  Website-->>Visitor: Live Camera page
  loop Each picture
    Service-->>Visitor: Picture with boxes
    Service-->>Visitor: New vehicles, alerts, delay
  end
  Service-->>Visitor: The video has finished
```

When a camera already runs, a login changes nothing. With `APP_ENV=production` videos are refused and only RTSP cameras work.

## How a question is answered
```mermaid
flowchart LR
  q["laal gari dikhao"] --> words{"Do simple words<br/>say it all?"}
  words -->|"yes"| first["Our code reads<br/>the records first"]
  words -->|"no"| model
  first --> model["Model"]
  model <-->|"tools that only read:<br/>find, count, look, reports"| records[("Records")]
  model --> check{"Is every plate, number<br/>and time in the records?"}
  check -->|"yes"| answer["Answer with<br/>vehicles to click"]
  check -->|"no"| own["Our own short answer<br/>from the records"] --> answer
  model -.->|"model down or limit reached"| plain["Search by simple words"] --> answer
```

## How a stolen vehicle raises an alert
```mermaid
flowchart LR
  report["Operator reports a plate,<br/>or make, model and colour"] --> list["Stolen list"]
  seen["Each saved vehicle"] --> compare{"Match?"}
  list --> compare
  compare -->|"exact plate, nearly the same<br/>plate, or same description"| alert["Red panel on every page,<br/>until somebody answers"]
  alert --> right["Confirmed: mark as caught"]
  alert --> wrong["Not this one"]
```
The panel says how sure the match is. The system never acts by itself: a person decides.

## What is stored
```mermaid
erDiagram
  CAMERAS ||--o{ EVENTS : records
  EVENTS ||--o{ ALERTS : raises
  REPORTS ||--o{ ALERTS : matches
  CAMERAS {
    text name
    text source
    json sides "road sides and directions"
  }
  EVENTS {
    text event_id "one pass of one vehicle"
    text vehicle_type
    text plate_text
    text make
    text model
    text colour
    json details "damage, decoration, close-ups"
    json images "four files"
  }
  REPORTS {
    text plate
    text make
    text status "searching or caught"
  }
  ALERTS {
    text level "how sure the match is"
    text status
  }
```

## From one camera to a city
Today one service watches one camera at a time. This prototype is small on purpose. More cameras mean more copies of the same service, so the number depends on the hardware.

**Measured** on one server with 8 processor cores and no graphics card, one copy for each camera, one test run on the Karachi clip:

| Cameras at once | Vehicles counted by each | Delay |
|---|---|---|
| 1 | 42 | |
| 3 | 38 to 41 | 0.12 s, at most 0.40 s |
| 6 | 32 to 35 | at most 1.39 s |

So this server handles 3 cameras well. With 6, counts and plates drop.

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

| | Built | Planned |
|---|---|---|
| Cameras | Add one in Settings with its RTSP address. It learns the road by itself | A manager that starts a copy of the service for each camera |
| Database | SQLite and files, behind one module (`pipeline/app/store.py`) | Supabase, which is PostgreSQL and can run on our own servers |
| Stolen list | For the cameras of one service | One list for all cameras, and the way a vehicle took between them |
| Make, model, damage | Gemini | An open-weights model, trained further on a few weeks of footage from the real cameras, so that no other company is needed |
| Operators | One login | An account for each operator, a log of searches, and records deleted after a fixed time |
| Real camera | RTSP, tested with a video sent as a live stream | A test on a road, with permission |
