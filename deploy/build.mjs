// Assemble the static Sites bundle from the built front end and the reports.
//
//   node deploy/build.mjs
//
// Writes deploy/public (front end + card images under /media/<mode>/img) and
// deploy/worker.js (the Worker with both reports embedded as JSON).

import { cp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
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

// The built screens.
await cp(path.join(root, "web", "dist"), out, { recursive: true });

// Card images, at the paths the front end already asks for.
for (const [mode, dir] of [
  ["current", "data/img"],
  ["historical", "data/historical/img"],
]) {
  const source = path.join(root, dir);
  if (!existsSync(source)) throw new Error(`missing images: ${dir}`);
  await cp(source, path.join(out, "media", mode, "img"), { recursive: true });
}

// Worker with the two reports inlined.
const template = await readFile(path.join(here, "worker.template.js"), "utf8");
const worker = template.replace("__REPORTS__", JSON.stringify(reports));
await writeFile(path.join(here, "worker.js"), worker);

const bytes = JSON.stringify(reports).length;
console.log(
  `built deploy/ with reports ${Object.keys(reports).join(", ")} (${bytes} B JSON), ` +
    `current ${reports.current.generated_at}, historical ${reports.historical.generated_at}`,
);
