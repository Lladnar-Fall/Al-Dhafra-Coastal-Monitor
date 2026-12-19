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

## Test results (Milestone 3)

Three people tried the site during the Milestone 3 testing period (before 15 December 2026) and gave written feedback. The recording and written feedback were submitted with Milestone 3.

| Tester | Relation to the problem |
|---|---|
| Software engineering student | General user with a technical background. Does not work in water or desalination. |
| Molecular and computational biologist | Scientific background in biology and data. Does not work at a desalination plant. |
| Quality assurance senior specialist | Reviews software for defects and clarity. Does not work in water or desalination. |

None of the three works at a desalination plant, so these results say whether the site is clear and works. They do not show that plant operators would use it. Testing with plant staff is still to do.

### What they said, and what I did

| Tester | Feedback | What I did | Commit |
|---|---|---|---|
| Student | The page works and the 3D view works, but there is too much text | Cut the page text by about half | f16e5cb |
| Student | Too much jargon for people without context | Replaced technical terms with plain words, kept them in a Details section | f16e5cb |
| Student | Show the product instead of explaining it, put more emphasis on the 3D view | Put the 3D view first with one line of context. I kept a short explanation below, because judges and new users still need to know what they are looking at | f16e5cb |
| Student | Wanted more colour from algal blooms | Stronger colours for water that is unusual for the season, with a colour key. I did not label it as a bloom, because the tool cannot confirm one | 389f133 |
| Biologist | Add that satellite images cannot prove chemical contamination or show whether intake water is safe | Added this to the Limits section | 07fb9d7 |
| Biologist | Make the historical comparison, the anomaly checks and the colours easy to spot | Moved the season comparison and quality-check result next to the 3D view, added a "most unusual pass" button and timeline markers for passes that failed checks | 389f133 |
| Biologist | Tidy the card layout and remove the extra "in plain words" labels | Removed the labels and aligned the cards | f16e5cb |
| QA specialist | Sections showed "—" instead of values, and the phrase "what the evidence says" was unclear | Put the real values in the page, added a loading and error state, and changed the heading | d7091f8, f16e5cb |
| QA specialist | The top navigation looked clipped | Fixed the header so it fits at every width | d7091f8 |
| QA specialist | The "screening signal, not a confirmed bloom" warning was repeated in at least five places | Now shown once near the top and once in Limits | f16e5cb |
| QA specialist | The capacity figure and the satellite revisit wording needed a source or consistent wording | One wording for the revisit time, and a source note for the capacity figure | 07fb9d7 |
| QA specialist | The site did not work on a phone | Fixed the layout so the 3D view and controls fit phone screens | d7091f8 |

### What I learned

- The first version explained too much and showed too little. Testers wanted to see the product first.
- Plain wording matters more than I expected. People outside the field did not understand terms I took for granted.
- Repeating a warning many times made it less clear, not safer.
- Testing on a phone found a problem I had not seen on my own screen.
