# Design rules

Every page follows these. If a page needs something they do not allow, change the rule here first.

## Idea

The operator reads number plates all day, so the plate is the one bold element. It is drawn as a real plate: white, black border, condensed bold letters. Everything around it stays quiet.

The make and model are the second thing the operator reads. They are the name of a vehicle everywhere: "Suzuki Mehran" in `text-base font-semibold`, and under it "Car 92%, white". While they are not known, the type is the name and "Make pending" or "Make not visible" stands under it. Use `VehicleName`.

## Colour

- Black and white only, with greys for secondary text and lines. The sidebar is nearly white with a thin line at its edge.
- Red (`destructive`) means a stolen vehicle, a wrong-way vehicle or a failure. Nothing else is red.
- Green and amber appear only in status dots (`ok`, `busy`).
- No gradients, no coloured cards, no shadows on cards. Only what floats above a page, such as the chat box, has a soft shadow. Charts use black and greys.

## Type

- Geist for everything, Barlow Condensed for plates only. Both are bundled, so the app works offline.
- Weights are light: `font-medium` is 450 and `font-semibold` is 550. Nothing is bolder.
- Page title `text-2xl font-semibold`. Section title `text-base font-semibold`. Text `text-sm`. Secondary text `text-sm text-muted-foreground`. Nothing is smaller than `text-xs`.
- Sentence case everywhere. No all-caps labels, no small label above a heading.
- Figures that change use `tabular-nums`.

## Layout

- Desktop only, from 1280 px wide.
- Page padding is 32 px (`px-8 py-7`). Between sections 24 px (`gap-6`). Inside a panel 16 px (`p-4`).
- A page scrolls in one place only. There are never two scrollbars side by side.
- An open alert makes the page narrower, so pages react to their own width (`@max-[64rem]:`), not to the window.
- A page is built from `Page`, `PageHeader` and `Panel`. A panel is a thin border on white, corners `rounded-lg`. Panels are not put inside panels.
- The chat box sits at the bottom right of every page except Dashboard and AI Search, which have the chat in the page. It is one line high until it is used and lies beside the alert, never over it. A page ends 112 px above the bottom, so the closed box covers nothing.
- Pictures of vehicles sit on a light grey background and are never stretched.

## Words

- The interface is in English and in plain words. AI Search also answers in Roman Urdu.
- A button says what happens: "Start pipeline", "Report vehicle", "Mark as caught".
- An empty page says what to do next. An error says what went wrong and how to fix it.
- Times are the viewer's own time zone.

## Results

- A result from a model always shows its confidence as a percentage: the type and the plate separately. It is the model's own score, never a made-up number.
- What Gemini says about itself is not a measured score. It is shown as "AI estimate: high, medium or low".
- Made-up data is labelled "Sample". Missing details show "Pending".
- A result that is not complete says why: "Partly out of frame", "Plate too small to read".

## Motion

- 200 ms, ease-out, for something that opens, closes or arrives. No decoration that moves by itself.
- A new live entry slides in once. A stolen vehicle alert slides in from the right. Nothing blinks or pulses.
- `prefers-reduced-motion` turns movement off.

## Alert

- On the right side of every page, solid red, full height. It pushes the page aside, so the live view stays visible, and stays until the operator answers it, also after a reload.
- Several stolen vehicles share the panel: one is open in full, the others wait as rows. Answering one opens the next.
- The same vehicle seen again updates its row and does not add one. A vehicle that is already caught gives no alert.
- One soft sound for each new vehicle. Settings can turn it off.
