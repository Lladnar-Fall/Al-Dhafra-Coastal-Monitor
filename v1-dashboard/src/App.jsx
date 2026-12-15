import { useCallback, useEffect, useRef, useState } from "react";
import MapView from "./MapView";
import {
  NEEDS_ATTENTION,
  STATUS,
  STATUS_ORDER,
  dateWithAge,
  daysAgo,
  formatDate,
  formatTime,
} from "./status";

const VIEWS = [
  { id: "home", label: "Overview" },
  { id: "map", label: "Map" },
  { id: "alerts", label: "Alerts" },
];

/* ---------- icons: inline, no icon dependency ---------- */

function IconSatellite({ size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3 14l7 7" />
      <path d="M6.5 10.5l7 7" />
      <rect x="9.2" y="3.2" width="7" height="7" rx="1.4" transform="rotate(45 12.7 6.7)" />
      <path d="M14.5 14.5L21 21" />
      <path d="M17 13l4 4" />
    </svg>
  );
}

function IconChevron({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M6 9l6 6 6-6" />
    </svg>
  );
}

function IconExternal({ size = 14 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M14 4h6v6" />
      <path d="M20 4l-8 8" />
      <path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5" />
    </svg>
  );
}

function IconCheck({ size = 26 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M20 6L9 17l-5-5" />
    </svg>
  );
}

function IconAlert({ size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3.5l9 16.5H3L12 3.5z" />
      <path d="M12 9.5v4.5" />
      <path d="M12 17.2h.01" />
    </svg>
  );
}

function IconClose({ size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  );
}

function IconPin({ size = 15 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 21s7-5.6 7-11a7 7 0 1 0-14 0c0 5.4 7 11 7 11z" />
      <circle cx="12" cy="10" r="2.5" />
    </svg>
  );
}

/* ---------- small shared pieces ---------- */

function StatusPill({ status }) {
  const s = STATUS[status] || STATUS.insufficient;
  return <span className={`badge ${s.cls}`}>{s.label}</span>;
}

/** Says plainly which kind of observation is on screen, and when it was taken. */
function ModeTag({ mode }) {
  if (mode === "historical") {
    return (
      <span className="tag tag-historical">
        Historical demo · not current conditions
      </span>
    );
  }
  if (mode === "unavailable") {
    return <span className="tag tag-none">No current observation</span>;
  }
  return <span className="tag tag-current">Current observation</span>;
}

function ageText(iso) {
  const age = daysAgo(iso);
  if (age === null) return null;
  if (age < 0) return "dated in the future";
  if (age === 0) return "today";
  if (age === 1) return "yesterday";
  return `${age} days ago`;
}

/** The whole report figure, uncropped, with a direct link to the original file. */
function Shot({ site, mode }) {
  if (!site.image) {
    return <div className="media-frame media-empty">No usable image for this period</div>;
  }
  const src = `/media/${mode}/${site.image}`;
  const when = site.observed_at ? formatDate(site.observed_at) : "date not available";
  return (
    <figure className="media">
      <a
        className="media-frame"
        href={src}
        target="_blank"
        rel="noopener"
        aria-label={`Open the full report image for ${site.name}, ${when} (opens in a new tab)`}
      >
        <img
          loading="lazy"
          src={src}
          alt={`Satellite view of ${site.name}, observed ${formatDate(site.observed_at)}: true-colour image beside the same image with water colour emphasised`}
        />
      </a>
      <figcaption>
        <span>Report image · {when} · true colour and water colour</span>
        <a href={src} target="_blank" rel="noopener">
          Open full image <IconExternal />
        </a>
      </figcaption>
    </figure>
  );
}

function SiteCard({
  site,
  mode,
  onShowMap,
  explainStatus = true,
  headingLevel = 3,
  hideHeader = false,
}) {
  const Heading = headingLevel === 2 ? "h2" : "h3";
  const age = ageText(site.observed_at);
  return (
    <article className={`card ${site.status === "high" ? "card-high" : ""} ${STATUS[site.status]?.cls || "st-insufficient"}`}>
      {!hideHeader && (
        <div className="card-top">
          <div>
            <Heading>{site.name}</Heading>
            <p className="sub">
              {site.role === "validation"
                ? "Validation site · not an Al Dhafra deployment location"
                : "Al Dhafra coast"}
            </p>
          </div>
          <StatusPill status={site.status} />
        </div>
      )}

      <div className="meta card-meta" style={hideHeader ? { marginTop: 0 } : undefined}>
        <span className="observed meta-date">
          Image date{" "}
          <strong>{site.observed_at ? formatDate(site.observed_at) : "not available"}</strong>
          {age ? ` · ${age}` : ""}
        </span>
        <ModeTag mode={site.data_mode} />
      </div>

      <Shot site={site} mode={mode} />

      <p className="text">{site.explanation}</p>
      <p className="text">
        <strong>What to do:</strong> {site.action}
      </p>
      {site.data_mode === "historical" && <p className="note">{site.data_mode_note}</p>}
      {explainStatus && site.status === "normal" && (
        <p className="note note-normal">
          Screening result only. Normal means no unusual signal was detected in this
          observation; it is not a confirmation that the water is safe.
        </p>
      )}
      {explainStatus && site.status === "insufficient" && (
        <p className="note note-grey">
          Insufficient Data is not a Normal result: there is not enough suitable data to
          assess this area.
        </p>
      )}
      {onShowMap && (
        <div className="card-actions">
          <button type="button" className="btn" onClick={onShowMap}>
            <IconPin /> Show on map
          </button>
        </div>
      )}
    </article>
  );
}

/* ---------- status bar ---------- */

/** A persistent strip under the header: current date, historical replay, or none. */
function DataStrip({ report, mode }) {
  if (!report) return null;
  const latest = report.summary?.latest_observation;

  if (mode === "historical") {
    const from = report.window?.start ? formatDate(report.window.start) : null;
    const to = report.window?.end ? formatDate(report.window.end) : null;
    return (
      <div className="datastrip datastrip-historical" role="status">
        <span className="flag">Historical demonstration</span>
        <span className="strip-text">
          Real satellite observations from {from ?? "2022"} to {to ?? "2022"}
          {latest ? ` · latest image ${formatDate(latest)}` : ""} · not current conditions
        </span>
      </div>
    );
  }

  const age = daysAgo(latest);
  return (
    <div className="datastrip datastrip-current" role="status">
      <span className="flag">Current observations</span>
      <span className="strip-text">
        {latest
          ? `Latest clear satellite image ${dateWithAge(latest)}`
          : "No clear satellite image in the reporting window"}
        {age !== null && age > 21
          ? " · older than the 21-day limit, so areas are shown as Insufficient Data"
          : ""}
      </span>
    </div>
  );
}

/** The data mode is a different kind of control from navigation, and says so. */
function ModeSwitch({ mode, onChange }) {
  return (
    <div className="mode-switch">
      <span className="mode-switch-label" id="mode-label">
        Data
      </span>
      <div className="mode-seg" role="group" aria-labelledby="mode-label">
        <button
          type="button"
          className={mode === "current" ? "on" : ""}
          aria-pressed={mode === "current"}
          onClick={() => onChange("current")}
        >
          Current conditions
        </button>
        <button
          type="button"
          className={mode === "historical" ? "on" : ""}
          aria-pressed={mode === "historical"}
          onClick={() => onChange("historical")}
        >
          Historical demo
        </button>
      </div>
    </div>
  );
}

function RefreshNotice({ state, elapsed, onRetry }) {
  if (!state || state.status === "idle") return null;

  if (state.status === "running") {
    return (
      <div className="notice notice-running" role="status" aria-live="polite">
        <span className="spinner" aria-hidden="true" />
        <div>
          <strong>Checking for new satellite observations…</strong>
          <span>
            This usually takes 20–60 seconds. You can keep using the screens below.
            {elapsed > 0 ? ` ${elapsed}s elapsed.` : ""}
          </span>
        </div>
      </div>
    );
  }

  if (state.status === "success") {
    return (
      <div className="notice notice-success" role="status" aria-live="polite">
        <span className="notice-icon" aria-hidden="true">✓</span>
        <div>
          <strong>
            Check complete{state.generatedAt ? ` at ${formatTime(state.generatedAt)}` : ""}.
          </strong>
          <span>
            Latest clear observation:{" "}
            {state.latest ? formatDate(state.latest) : "none in this window"}. If that date is
            unchanged, no new clear satellite pass was available yet.
          </span>
        </div>
      </div>
    );
  }

  return (
    <div className="notice notice-error" role="alert" aria-live="assertive">
      <span className="notice-icon" aria-hidden="true">!</span>
      <div>
        <strong>Check failed.</strong>
        <span>{state.message} The previous report is still shown.</span>
        <button type="button" className="retry" onClick={onRetry}>
          Try again
        </button>
      </div>
    </div>
  );
}

/* ---------- reference content ---------- */

/** What the screening does, in the order it does it. */
function HowItWorks() {
  return (
    <>
      <ol className="steps">
        <li>Retrieves Sentinel-2 satellite imagery of the Al Dhafra coast.</li>
        <li>Analyses how the water reflects light — the water colour signal.</li>
        <li>Compares each observation with local seasonal baselines built from earlier clear images.</li>
        <li>Screens for unusual changes in coastal water conditions.</li>
        <li>
          Checks image quality and turbidity indicators, because haze, sediment and shallow
          water can look like a real signal, and lowers confidence where the pattern does.
        </li>
        <li>Presents the results so areas that may need further investigation can be prioritised.</li>
      </ol>
    </>
  );
}

/** The four statuses, with the same wording the rest of the app uses. */
function StatusKey() {
  return (
    <>
      <ul className="status-key">
        {["normal", "review", "high", "insufficient"].map((st) => (
          <li key={st}>
            <StatusPill status={st} />
            <span>{STATUS[st].desc}</span>
          </li>
        ))}
      </ul>
      <p>
        These are screening results from satellite imagery, not confirmed environmental
        diagnoses.
      </p>
    </>
  );
}

/** What the screening cannot tell you. Always visible — never behind a toggle. */
function Limits() {
  return (
    <section className="panel limits-panel" aria-labelledby="limits-heading">
      <h2 id="limits-heading">
        <IconAlert /> Limits you should know
      </h2>
      <ul className="limits-list">
        <li>Satellite imagery cannot confirm harmful or toxic algal blooms.</li>
        <li>
          Turbidity, suspended sediment, shallow water and other coastal conditions can affect
          the satellite signal.
        </li>
        <li>A Normal result does not mean the water is safe.</li>
        <li>
          Results that need attention should be followed by water sampling or an appropriate
          environmental investigation.
        </li>
      </ul>
      <p className="limits-foot">
        <strong>Screening results only</strong> — not a confirmed environmental diagnosis.
      </p>
    </section>
  );
}

function Disclosure({ id, title, note, children, open = false }) {
  return (
    <details className="disclosure" open={open}>
      <summary>
        <h2>{title}</h2>
        {note && <span className="summary-note">{note}</span>}
        <span className="chev" aria-hidden="true">
          <IconChevron />
        </span>
      </summary>
      <div className="disclosure-body">{children}</div>
    </details>
  );
}

function overallText(summary = {}) {
  const m = summary.monitored_status || {};
  if (m.high) {
    return `${m.high} monitored area${m.high === 1 ? "" : "s"} at high concern`;
  }
  if (m.review) {
    return `${m.review} monitored area${m.review === 1 ? "" : "s"} needs review`;
  }
  if (m.insufficient && m.normal) {
    return `${m.normal} area${m.normal === 1 ? "" : "s"} normal · not enough imagery for ${m.insufficient}`;
  }
  if (m.insufficient) return "No reliable assessment available for this period";
  return "All monitored areas normal";
}

function windowLabel(win) {
  if (!win?.start || !win?.end) return null;
  const start = new Date(`${win.start}T00:00:00Z`);
  const end = new Date(`${win.end}T00:00:00Z`);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return null;
  const fmt = (d) =>
    d.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
  return `${fmt(start)} – ${fmt(end)} ${end.getUTCFullYear()}`;
}

function KpiStrip({ report, sites, counts }) {
  const summary = report.summary || {};
  const monitored = summary.monitored_total ?? sites.filter((s) => s.role === "monitored").length;
  const validation = sites.filter((s) => s.role === "validation").length;
  const attention = (counts.review || 0) + (counts.high || 0);
  const latest = summary.latest_observation;
  const win = windowLabel(report.window);
  const days = report.window?.start && report.window?.end
    ? Math.round(
        (Date.parse(`${report.window.end}T00:00:00Z`) -
          Date.parse(`${report.window.start}T00:00:00Z`)) /
          86400000,
      ) + 1
    : null;

  return (
    <div className="kpis">
      <div className="kpi">
        <span className="kpi-label">Areas monitored</span>
        <span className="kpi-value">{monitored}</span>
        <span className="kpi-note">
          {validation ? `+ ${validation} validation site` : "Al Dhafra deployment"}
        </span>
      </div>
      <div className="kpi kpi-alert" data-attention={attention > 0 ? "yes" : "no"}>
        <span className="kpi-label">Need attention</span>
        <span className="kpi-value">{attention}</span>
        <span className="kpi-note">
          {attention ? "Needs Review or High Concern" : "No area flagged"}
        </span>
      </div>
      <div className="kpi">
        <span className="kpi-label">Last clear pass</span>
        <span className="kpi-value small">{latest ? formatDate(latest) : "—"}</span>
        <span className="kpi-note">{ageText(latest) || "no observation"}</span>
      </div>
      <div className="kpi">
        <span className="kpi-label">Imagery window</span>
        <span className="kpi-value small">{win || "—"}</span>
        <span className="kpi-note">{days ? `${days} days` : "reporting window"}</span>
      </div>
    </div>
  );
}

function StatusCounts({ counts }) {
  return (
    <div className="status-counts" aria-label="Monitored areas by status">
      {["normal", "review", "high", "insufficient"].map((st) => (
        <span key={st} className="count-chip">
          <i className={`dot ${STATUS[st].cls}`} aria-hidden="true" />
          <b>{counts[st] || 0}</b> {STATUS[st].label.toLowerCase()}
        </span>
      ))}
    </div>
  );
}

/* ---------- overview ---------- */

function Home({ report, sites, mode, refreshState, onRefresh, onShowMap, snapshot }) {
  const monitored = sites.filter((s) => s.role === "monitored");
  const summary = report.summary || {};
  const counts = summary.monitored_status || {};
  const running = refreshState.status === "running";

  return (
    <>
      <section className="pagehead">
        <h1>{overallText(summary)}</h1>
        <p className="sub">
          {summary.latest_observation
            ? `Most recent clear observation: ${dateWithAge(summary.latest_observation)}`
            : "No clear observation available"}
          {typeof summary.monitored_total === "number"
            ? ` · ${summary.monitored_total} monitored locations`
            : ""}
          {" · "}Screening results, not confirmed environmental diagnoses.
        </p>

        <KpiStrip report={report} sites={sites} counts={counts} />
        <StatusCounts counts={counts} />

        {mode === "current" && snapshot && (
          // The published copy is a snapshot: the satellite pipeline is not
          // there, so do not offer a button that can only fail.
          <div className="snapshot-bar">
            <span className="tag">Snapshot</span>
            <span>
              {snapshot.generatedAt
                ? `Published analysis of ${formatDate(snapshot.generatedAt.slice(0, 10))}, ${formatTime(snapshot.generatedAt)}. `
                : "Published analysis. "}
              New satellite checks run on the analysis machine and are published here; they
              cannot be started from this page.
            </span>
          </div>
        )}

        {mode === "current" && !snapshot && (
          <div className="refresh">
            <button
              type="button"
              className="primary"
              onClick={onRefresh}
              disabled={running}
              aria-busy={running}
            >
              <IconSatellite />
              {running ? "Checking for new observations…" : "Check for new satellite observations"}
            </button>
            <span className="sub">
              Runs the analysis again and updates every screen. Takes about 20–60 seconds.
            </span>
          </div>
        )}
      </section>

      <div className="section-head">
        <h2>Monitored areas</h2>
        <p className="sub">
          Al Dhafra coast · {monitored.length} location{monitored.length === 1 ? "" : "s"} in this
          deployment
        </p>
      </div>

      <div className="board">
        {monitored.map((site) => (
          <SiteCard
            key={site.id}
            site={site}
            mode={mode}
            // The status key below spells this out once.
            explainStatus={false}
            onShowMap={() => onShowMap(site.id)}
          />
        ))}
      </div>

      <p className="fineprint">
        Mussafah South Channel is a validation site used to demonstrate the alert path. It is
        not part of the Al Dhafra deployment and appears on the map and in alerts, never on
        this overview.
      </p>

      <div className="reference">
        <Limits />
        <div>
          <div className="section-head" style={{ marginTop: 0 }}>
            <h2>About this monitor</h2>
          </div>
          <div className="disclosures">
            <Disclosure id="how" title="What this monitor does" note="6 steps">
              <HowItWorks />
            </Disclosure>
            <Disclosure id="statuses" title="What the statuses mean" note="4 statuses">
              <StatusKey />
            </Disclosure>
          </div>
        </div>
      </div>
    </>
  );
}

/* ---------- map ---------- */

function MapLegend({ sites, selectedId, onSelect }) {
  const ordered = [...sites].sort(
    (a, b) =>
      STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status) ||
      a.name.localeCompare(b.name),
  );

  return (
    <section className="map-list" aria-label="Locations and status">
      <h2>Locations and status</h2>
      <ul>
        {ordered.map((site) => (
          <li key={site.id}>
            <button
              type="button"
              className={`legend-row ${site.id === selectedId ? "on" : ""}`}
              aria-pressed={site.id === selectedId}
              onClick={() => onSelect(site.id)}
            >
              <i className={`dot ${STATUS[site.status]?.cls || "st-insufficient"}`} aria-hidden="true" />
              <span className="legend-name">{site.name}</span>
              <span className="legend-date">
                {site.observed_at ? formatDate(site.observed_at) : "No observation"}
              </span>
              <StatusPill status={site.status} />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function DetailSheet({ site, mode, onClose }) {
  const closeRef = useRef(null);
  const restoreTo = useRef(null);

  useEffect(() => {
    restoreTo.current = document.activeElement;
    closeRef.current?.focus();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previousOverflow;
      if (restoreTo.current instanceof HTMLElement) restoreTo.current.focus();
    };
  }, [onClose]);

  if (!site) return null;

  return (
    <>
      <div className="sheet-backdrop" onClick={onClose} aria-hidden="true" />
      <div className="sheet" role="dialog" aria-modal="true" aria-labelledby="sheet-title">
        <div className="sheet-handle" aria-hidden="true" />
        <div className="sheet-head">
          <h2 id="sheet-title">{site.name}</h2>
          <StatusPill status={site.status} />
          <button type="button" className="sheet-close" onClick={onClose} ref={closeRef}
            aria-label="Close location details">
            <IconClose />
          </button>
        </div>
        <SiteCard site={site} mode={mode} hideHeader />
      </div>
    </>
  );
}

function MapScreen({ sites, mode, selectedId, onSelect }) {
  const site = sites.find((s) => s.id === selectedId) || sites[0];
  const [sheetOpen, setSheetOpen] = useState(false);
  const counts = sites.reduce(
    (acc, s) => ({ ...acc, [s.status]: (acc[s.status] || 0) + 1 }),
    {},
  );

  const pick = useCallback(
    (id) => {
      onSelect(id);
      if (typeof window !== "undefined" && window.matchMedia("(max-width: 1100px)").matches) {
        setSheetOpen(true);
      }
    },
    [onSelect],
  );

  return (
    <>
      <div className="pagehead">
        <h1>Monitored locations</h1>
        <p className="sub">
          Colour shows the latest screening result; the image date is shown for the selected
          location. Select a location for its image and suggested next step.
        </p>
      </div>

      <div className="map-layout">
        <div className="map-col">
          <MapView sites={sites} selectedId={site?.id} onSelect={pick} />
          {site && (
            <button
              type="button"
              className="btn map-detail-open"
              onClick={() => setSheetOpen(true)}
            >
              <IconPin /> Details for {site.name}
            </button>
          )}
          <MapLegend sites={sites} selectedId={site?.id} onSelect={pick} />
        </div>

        <aside className="map-detail" aria-label="Selected location details">
          {site ? (
            <SiteCard key={site.id} site={site} mode={mode} headingLevel={2} />
          ) : (
            <p className="map-detail-empty">No location selected.</p>
          )}
        </aside>
      </div>

      {sheetOpen && site && (
        <DetailSheet site={site} mode={mode} onClose={() => setSheetOpen(false)} />
      )}
    </>
  );
}

/* ---------- alerts ---------- */

function Alerts({ sites, mode, report }) {
  const alerts = sites.filter((s) => NEEDS_ATTENTION.has(s.status));
  const counts = sites.reduce(
    (acc, s) => ({ ...acc, [s.status]: (acc[s.status] || 0) + 1 }),
    {},
  );
  const generated = report?.generated_at;

  if (!alerts.length) {
    return (
      <>
        <div className="pagehead">
          <h1>Alerts</h1>
          <p className="sub">
            Areas whose latest reliable observation shows an unusual signal.
          </p>
        </div>

        <section className="empty-state">
          <span className="empty-icon" aria-hidden="true">
            <IconCheck />
          </span>
          <h1>No alerts</h1>
          <p className="sub">
            No monitored area has an unusual signal in its latest reliable observation. Areas
            without enough clear recent imagery are shown as Insufficient Data on the overview,
            not as alerts.
          </p>
          <p className="sub">
            No alert does not mean the water is confirmed safe. These are screening results from
            satellite imagery, not confirmed environmental diagnoses.
          </p>

          <div className="empty-meta">
            <div>
              <b>Last check</b>
              <span>
                {generated
                  ? `${formatDate(generated.slice(0, 10))} · ${formatTime(generated)}`
                  : "not available"}
              </span>
            </div>
            <div>
              <b>Areas screened</b>
              <span>
                {counts.normal || 0} normal · {counts.insufficient || 0} insufficient data
              </span>
            </div>
            <div>
              <b>What raises an alert</b>
              <span className="status-key" style={{ display: "grid", gap: 6 }}>
                <span style={{ display: "inline-flex", gap: 8, alignItems: "flex-start" }}>
                  <StatusPill status="review" /> <span>{STATUS.review.desc}</span>
                </span>
                <span style={{ display: "inline-flex", gap: 8, alignItems: "flex-start" }}>
                  <StatusPill status="high" /> <span>{STATUS.high.desc}</span>
                </span>
              </span>
            </div>
          </div>

          <p className="empty-note">
            A check runs whenever a new clear Sentinel-2 image is available for this coast.
          </p>
        </section>
      </>
    );
  }

  return (
    <>
      <div className="pagehead">
        <h1>
          {alerts.length} area{alerts.length === 1 ? " needs" : "s need"} attention
        </h1>
        <p className="sub">
          Ordered by screening status. Open an area for its image, what the signal looks like and
          the suggested next step.
        </p>
        <div className="alert-summary">
          <StatusCounts counts={counts} />
          {generated && (
            <span className="checked-chip">
              <span className="dot-live" aria-hidden="true" />
              Checked {formatDate(generated.slice(0, 10))} · {formatTime(generated)}
            </span>
          )}
        </div>
      </div>

      <div className="board single">
        {alerts.map((site) => (
          <details
            key={site.id}
            className={`alert-row ${STATUS[site.status]?.cls || "st-insufficient"}`}
          >
            <summary>
              <span className="alert-name">{site.name}</span>
              <span className="alert-date">
                {site.observed_at ? formatDate(site.observed_at) : "No observation"}
              </span>
              <StatusPill status={site.status} />
              <span className="alert-reason">{site.headline}</span>
            </summary>
            <div className="alert-body">
              <SiteCard site={site} mode={mode} hideHeader />
            </div>
          </details>
        ))}
      </div>

      <p className="fineprint">
        Screening results only. Areas that need attention should be followed by water sampling
        or an appropriate environmental investigation — satellite imagery cannot confirm
        harmful or toxic algal blooms.
      </p>
    </>
  );
}

/* ---------- app ---------- */

export default function App() {
  const [mode, setMode] = useState("current");
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const [view, setView] = useState("home");
  const [refreshState, setRefreshState] = useState({ status: "idle" });
  const [elapsed, setElapsed] = useState(0);
  const [selected, setSelected] = useState(null);
  // A published copy answers /api/health with snapshot: true because the
  // satellite pipeline runs outside the browser. The local server does not, so
  // the refresh button stays there.
  const [snapshot, setSnapshot] = useState(null);

  const refreshRunning = useRef(false);
  const modeRef = useRef(mode);
  useEffect(() => {
    modeRef.current = mode;
  }, [mode]);

  const load = useCallback(async (nextMode, { quiet = false } = {}) => {
    if (!quiet) {
      setLoading(true);
      setError(null);
    }
    try {
      const res = await fetch(`/api/sites?mode=${nextMode}`);
      const body = await res.json();
      if (!res.ok) throw new Error(body.detail || `Request failed (${res.status})`);
      setReport(body);
      setSelected((prev) => prev || body.sites?.[0]?.id || null);
      return body;
    } catch (e) {
      if (quiet) throw e;
      setReport(null);
      setError(e.message);
      return null;
    } finally {
      if (!quiet) setLoading(false);
    }
  }, []);

  useEffect(() => {
    setSelected(null);
    load(mode);
  }, [mode, load]);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/health")
      .then((res) => (res.ok ? res.json() : null))
      .then((body) => {
        if (cancelled) return;
        if (body?.snapshot) {
          setSnapshot({ generatedAt: body.reports?.current?.generated_at || null });
        }
      })
      .catch(() => {
        /* No health answer: keep the local refresh affordance. */
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // While a check runs, tick the elapsed seconds so the wait is visibly moving.
  useEffect(() => {
    if (refreshState.status !== "running") return undefined;
    const startedAt = refreshState.startedAt;
    const id = setInterval(() => {
      setElapsed(Math.max(0, Math.round((Date.now() - startedAt) / 1000)));
    }, 1000);
    return () => clearInterval(id);
  }, [refreshState]);

  async function refresh() {
    // A second click, a double tap or a retry must never start another analysis.
    if (refreshRunning.current) return;
    refreshRunning.current = true;
    setElapsed(0);
    setRefreshState({ status: "running", startedAt: Date.now() });

    try {
      const res = await fetch("/api/refresh", { method: "POST" });
      let body = {};
      try {
        body = await res.json();
      } catch {
        body = {};
      }
      if (!res.ok) {
        throw new Error(body.detail || "The satellite check could not be completed.");
      }

      // Refresh the current report quietly: the screens stay usable and no
      // full-page "Loading…" replaces the data the user is reading.
      if (modeRef.current === "current") {
        try {
          await load("current", { quiet: true });
        } catch {
          /* The check itself succeeded; the next page load re-reads the file. */
        }
      }

      setRefreshState({
        status: "success",
        generatedAt: body.generated_at,
        latest: body.summary?.latest_observation || null,
      });
    } catch (e) {
      setRefreshState({
        status: "error",
        message:
          e instanceof TypeError
            ? "Could not reach the server. Check that it is still running, then try again."
            : e.message,
      });
    } finally {
      refreshRunning.current = false;
    }
  }

  const sites = report?.sites || [];
  // The image paths belong to the report that is on screen, not to the toggle,
  // so a mode switch cannot ask for a current image under /media/historical.
  const shownMode = report?.mode || mode;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="mark" aria-hidden="true">
            <IconSatellite size={19} />
          </span>
          <div className="brand-copy">
            <strong>Al Dhafra Coastal Monitor</strong>
            <span className="brand-sub">
              Satellite screening of coastal water conditions · Al Dhafra, Abu Dhabi
            </span>
          </div>
        </div>

        {report?.generated_at && (
          <span className="checked-chip">
            <span className="dot-live" aria-hidden="true" />
            Checked {formatTime(report.generated_at)}
          </span>
        )}

        <nav className="nav" aria-label="Sections">
          {VIEWS.map((v) => (
            <button
              key={v.id}
              type="button"
              className={view === v.id ? "on" : ""}
              aria-current={view === v.id ? "page" : undefined}
              onClick={() => setView(v.id)}
            >
              {v.label}
            </button>
          ))}
        </nav>
      </header>

      <div className="statusbar">
        <DataStrip report={report} mode={shownMode} />
        <div className="statusbar-side">
          <ModeSwitch mode={mode} onChange={setMode} />
        </div>
      </div>

      {/* A check only ever updates the current report, so its result must not
          sit above the 2022 replay and read as if it described that data. */}
      {shownMode === "current" && (
        <div className="notice-holder">
          <RefreshNotice state={refreshState} elapsed={elapsed} onRetry={refresh} />
        </div>
      )}

      <main className="wrap">
        {loading && <p className="sub">Loading the latest report…</p>}

        {!loading && error && (
          <section className="error">
            <h1>Report unavailable</h1>
            <p className="text">{error}</p>
            <p className="sub">
              Generate one with <code>bloom_watch.py report</code>, then reload.
            </p>
          </section>
        )}

        {!loading && !error && report && view === "home" && (
          <Home
            report={report}
            sites={sites}
            mode={shownMode}
            refreshState={refreshState}
            snapshot={snapshot}
            onRefresh={refresh}
            onShowMap={(id) => {
              setSelected(id);
              setView("map");
            }}
          />
        )}

        {!loading && !error && report && view === "map" && (
          <MapScreen
            sites={sites}
            mode={shownMode}
            selectedId={selected}
            onSelect={setSelected}
          />
        )}

        {!loading && !error && report && view === "alerts" && (
          <Alerts sites={sites} mode={shownMode} report={report} />
        )}
      </main>

      <footer className="footer">
        <span>
          Al Dhafra Coastal Monitor · Sentinel-2 L2A · screening only, not laboratory
          confirmation
        </span>
        {report?.generated_at && (
          <span>
            Analysis generated {formatTime(report.generated_at)} ·{" "}
            {formatDate(report.generated_at.slice(0, 10))}
          </span>
        )}
      </footer>
    </div>
  );
}
