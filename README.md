# Al Dhafra Coastal Monitor

A tool that uses free satellite images to show where the sea near the Mirfa and Shuweihat desalination plants looks unusual for the time of year, so plant teams know where a closer look is worth it.

It is a screening aid. It does not confirm algal blooms, and it does not replace existing water-quality monitoring.

## The problem

Desalination plants turn seawater into drinking water. Algal blooms (sudden growth of tiny algae that discolours the water) can clog their intakes. Abu Dhabi's Environment Agency (EAD) has recorded 268 bloom incidents in the emirate since 2002. Today, early warning mostly depends on someone noticing discoloured water and reporting it.

## Who it is for

Plant operations teams and environmental monitoring staff who decide where to look closer, for example whether to take a water sample near an intake.

## What it does

1. **Gets satellite images.** It downloads free images from Sentinel-2, a European Earth-observation satellite that photographs the same coast about once a week.
2. **Cleans them.** It hides land, clouds and shadows so only open water is measured.
3. **Scores the water.** It turns each image into a colour-based score of how green the water looks. This score is a rough stand-in for chlorophyll, the pigment in algae. It is not a laboratory measurement.
4. **Compares with what is normal.** Each place is compared with its own usual level for that season, not with a global scale.
5. **Double-checks itself.** Shallow water, haze and muddy water can look like algae from space. Three checks stop those from being reported as a serious signal.
6. **Gives one plain status per place:**

| Status | Meaning |
|---|---|
| Normal | Usual for this place and season |
| Needs Review | Unusual, so someone should take a look |
| High Concern | Strongly unusual, and it passed the quality checks |
| Insufficient Data | Too few clear images to say anything |

The site also has a 3D view of the water surface, a timeline of satellite passes, and an example alert to an operator. The alert is a mock and nothing is sent.

## What we found

- **Mirfa and Shuweihat:** no convincing bloom in the summers of 2022 and 2024. The strongest-looking result turned out to be shallow water and a muddy plume, and the quality checks caught it.
- **Mussafah channel** (in Abu Dhabi city, used only to test the method): a steady unusual signal, which the tool marks as Needs Review.
- The satellite gives about one clear image a week, so this cannot watch the coast every day.

## What it cannot do

- Satellite images cannot show chemical contamination or tell whether intake water is safe. They only show where the water's colour is unusual.
- It has not been checked against EAD's individual incident records, because dated records were not available to us.
- Positions of the plant intakes on the maps are approximate.

## Testing, and changes made after Milestone 3

Three people tried the site and gave written feedback: a software engineering student, a molecular and computational biologist, and a quality-assurance senior specialist. None of them works at a desalination plant. Full feedback is in [USER_TESTING.md](USER_TESTING.md).

What we changed because of it:

<!-- Delete any line below that you did not actually do. -->
- Cut the page text and replaced technical terms with plain words, and put the product first.
- Showed the "screening signal, not a confirmed bloom" warning once at the top and once under limits, instead of in many places.
- Made unusual water easier to see: stronger colours, a colour key, and a button that jumps to the most unusual pass.
- Added a note that satellite images cannot show chemical contamination or water safety.
- Fixed the phone layout and the cut-off header, and removed empty "—" placeholders.
- Used one consistent wording for how often the satellite passes, and added a source for the plants' water capacity.

## Next steps (planned, not built yet)

- **Automatic weekly updates.** Today the public site is a snapshot, and new satellite images only appear when someone runs the processing step and republishes. A scheduled weekly job would fetch new images, update the statuses and republish the site on its own.
- **Real alerts.** The operator alert is currently an example. In future, when a place moves to Needs Review or High Concern, a named contact at the plant would get an email or message. Passes that fail the quality checks would never trigger one, to avoid false alarms.

## Try it yourself

The app is the page `index.html` in the repo root. It already has the data inside it, and this repo has no web build folder.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m http.server 8000
```

Then open http://localhost:8000. On Windows, use `.venv\Scripts\pip` and `.venv\Scripts\python`.

To check the report API instead, run `.venv/bin/python -m uvicorn server:app --host 0.0.0.0 --port 8000` and open http://localhost:8000/api/health. The API answers on `/api/health`, `/api/sites` and `/api/sites/{id}`. It does not serve a page, because there is no web build folder.

## More detail

- [JUDGES.md](JUDGES.md): how it works, what is real and what is sample or mock.
- [docs/methods.md](docs/methods.md): the method, thresholds and results in full.

**Live site:** https://al-dhafra-coastal-monitor-bdrigf.freebuff.site
