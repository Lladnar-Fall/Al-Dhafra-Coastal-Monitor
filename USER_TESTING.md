# Al Dhafra Coastal Monitor — Milestone 3 user test

**Status: prepared, not yet run.** Two testers who have never seen the app,
about 10 minutes each, one at a time. The goal is to learn whether the screens
explain themselves, not to demonstrate the science. Do not fill in the record
sheet until real sessions have happened, and never invent feedback.

## Before the session

1. Use the **local application** (`uvicorn server:app --host 0.0.0.0 --port 3000`
   after `cd web && npm run build`), not the published snapshot: the published
   copy has no refresh button, so the optional refresh task cannot be done there.
2. Open the app once yourself on desktop and phone and confirm both load.
3. Have one phone and one desktop/laptop ready. The tester uses their own hands.
4. Give the tester the URL and say nothing else about the interface.
5. Read each task aloud exactly as written. Do not point at buttons, do not
   explain what a status means — that is what the test is measuring.
6. If a tester is stuck for 30 seconds, note where and why, then help minimally.
7. Write down their words, not your interpretation.

**Consent line (read aloud):**

> "This is a prototype that screens satellite images of coastal water conditions.
> I am testing the screens, not you. There are no wrong answers. Please think out
> loud, and tell me when something is confusing."

## Tasks

| # | Read aloud | What a good outcome looks like |
|---|---|---|
| 1 | "Open the link. In your own words, what is this page telling you about the Al Dhafra coast right now?" | Names the coast, a status and the image date. Does **not** say the water is safe. |
| 2 | "What does this monitor actually do — and what is it not able to tell you?" | Finds and opens *About this monitor*; mentions satellite imagery, comparison with normal seasonal conditions, and image quality/turbidity; says it cannot confirm a bloom or safety. **Key task for the collapsed panels and the always-visible limits.** |
| 3 | "Which places are being watched, and how old is each observation?" | Reads a card or the map list: two monitored locations and a date/age. Does not count Mussafah as an Al Dhafra deployment site. |
| 4 | "Switch to the 2022 demonstration. What year is this data from, and is it showing today's conditions?" | Says 2022 / historical demonstration and explicitly **not** current conditions. |
| 5 | "On the map, find Mussafah South Channel. What does it say, and what would you do next?" | Taps the pin or the list row, opens the detail panel/sheet, reads **Needs Review**, and reads the suggested action. Must not call it a confirmed bloom. |
| 6 | "Is there anything that needs attention today? How would you know?" | Opens **Alerts**; reads the all-clear or the alert row and the "last check" time. Does not read "No alerts" as "water is safe". |
| 7 | *(Local application only, optional)* "Check whether there is a newer satellite image. Tell me what the screen says while it works, and what it says when it finishes." | Reads the checking message, notices the button is unavailable while running, then reads the success or failure message. Skip this task entirely on the published snapshot. |
| 8 | Repeat task 1 on the phone. | Same understanding. No sideways scrolling, no cut-off text, map pins tappable, cards readable. |

## Questions afterwards

Record their words, not a summary:

1. What was the first thing you noticed?
2. Was any word or colour unclear?
3. What would you do if an area said **Needs Review**?
4. Does **Normal** mean the water is safe to swim in or drink? Why?
5. Does **Needs Review** confirm there is a bloom? Why?
6. Would you trust this enough to make a phone call about it? What would you want first?

## Record sheet

Fill in only during and after real sessions. Leave blank until then.

| Task | Tester A: done alone? | Tester A: quote | Tester B: done alone? | Tester B: quote |
|---|---|---|---|---|
| 1 Overview meaning | | | | |
| 2 What it does / limits | | | | |
| 3 Locations and dates | | | | |
| 4 Historical distinction | | | | |
| 5 Mussafah on the map | | | | |
| 6 Alerts | | | | |
| 7 Refresh (local only) | | | | |
| 8 Mobile | | | | |

## After both sessions

List only the points where **both** testers hesitated, or where one tester formed
a wrong belief about safety or confirmation. Fix those before adding any feature.
Do not rewrite copy that only one tester stumbled on.
