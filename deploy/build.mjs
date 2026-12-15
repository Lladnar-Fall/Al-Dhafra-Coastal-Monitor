// Assemble the static Sites bundle from the standalone 3D page.
//
//   node deploy/build.mjs
//
// Writes deploy/public/index.html (the self-contained page at the repository
// root, with its satellite data embedded) and deploy/worker.js (the Worker
// with both reports embedded as JSON for the /api snapshot endpoints).
//
// Regenerate the page first, so the data is current:
//
//   .venv/bin/python export_site.py --start 2024-07-01 --end 2024-10-01
//
// No npm build is needed: the old React front end is archived in
// v1-dashboard/ and is not used by the deployed page.

import { cp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..");
const out = path.join(here, "public");

async function readReport(rel) {
  const text = await readFile(path.join(root, rel), "utf8");
  return JSON.parse(text);
}

const reports = {
  current: await readReport("data/sites.json"),
  historical: await readReport("data/historical/sites.json"),
};

await rm(out, { recursive: true, force: true });
await mkdir(out, { recursive: true });

// The standalone page: one self-contained index.html at the repository root,
// with the Bloom Watch data embedded by export_site.py. Nothing else is needed.
const page = await readFile(path.join(root, "index.html"), "utf8");
if (page.includes("null /*__BLOOM_DATA__*/")) {
  throw new Error(
    "index.html still has the empty data placeholder. " +
      "Run export_site.py first to embed the data.",
  );
}
await cp(path.join(root, "index.html"), path.join(out, "index.html"));

// Worker with the two reports inlined (kept for the /api snapshot endpoints;
// the standalone page itself makes no API calls and falls through to ASSETS).
const template = await readFile(path.join(here, "worker.template.js"), "utf8");
const worker = template.replace("__REPORTS__", JSON.stringify(reports));
await writeFile(path.join(here, "worker.js"), worker);

const bytes = JSON.stringify(reports).length;
console.log(
  `built deploy/public/index.html (${page.length} B) with reports ` +
    `${Object.keys(reports).join(", ")} (${bytes} B JSON), ` +
    `current ${reports.current.generated_at}, historical ${reports.historical.generated_at}`,
);
