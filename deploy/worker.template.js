// Al Dhafra Coastal Monitor — static Sites deployment.
//
// The Python backend computes nothing: `bloom_watch.py report` writes the two
// report JSONs and the card images, and the server only hands them to the
// browser. This Worker does the same job from a published snapshot, with the
// same /api shape the front end already calls.
//
// Refresh needs the satellite pipeline, which cannot run here, so POST
// /api/refresh answers with a clear explanation instead of pretending to work.

const REPORTS = __REPORTS__;

const JSON_HEADERS = {
  "content-type": "application/json; charset=utf-8",
  "cache-control": "no-store",
};

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: JSON_HEADERS });
}

// The file keeps `sites` keyed by id; the API hands over a list ordered as
// SITES declares them, exactly as server.py does.
function payload(mode) {
  const report = REPORTS[mode];
  if (!report) {
    return json({ detail: "mode must be 'current' or 'historical'" }, 400);
  }
  const sites = report.sites;
  const ordered = Array.isArray(sites) ? sites : Object.values(sites || {});
  return json({ ...report, sites: ordered, mode });
}

function health() {
  const reports = {};
  for (const [mode, report] of Object.entries(REPORTS)) {
    reports[mode] = {
      available: Boolean(report),
      generated_at: report ? report.generated_at : null,
    };
  }
  // `snapshot` tells the front end this copy cannot run the satellite check,
  // so it shows the generation time instead of a refresh button.
  return json({ status: "ok", refreshing: false, snapshot: true, reports });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";

    if (path.startsWith("/api/")) {
      if (request.method === "POST" && path === "/api/refresh") {
        const generatedAt = REPORTS.current ? REPORTS.current.generated_at : null;
        return json(
          {
            detail:
              "This published copy is a snapshot: the satellite check runs on the " +
              "analysis machine, not in the browser." +
              (generatedAt ? ` Report generated ${generatedAt}.` : ""),
          },
          501,
        );
      }
      if (request.method !== "GET" && request.method !== "HEAD") {
        return json({ detail: "Method not allowed" }, 405);
      }
      if (path === "/api/health") return health();
      if (path === "/api/sites") {
        const mode = url.searchParams.get("mode") || "current";
        return payload(mode);
      }
      const match = path.match(/^\/api\/sites\/([^/]+)$/);
      if (match) {
        const mode = url.searchParams.get("mode") || "current";
        const report = REPORTS[mode];
        if (!report) {
          return json({ detail: "mode must be 'current' or 'historical'" }, 400);
        }
        const sites = Array.isArray(report.sites)
          ? report.sites
          : Object.values(report.sites || {});
        const entry = sites.find((s) => s.id === decodeURIComponent(match[1]));
        if (!entry) return json({ detail: `unknown site ${match[1]}` }, 404);
        return json({ mode, site: entry });
      }
      return json({ detail: "Not found" }, 404);
    }

    return env.ASSETS.fetch(request);
  },
};
