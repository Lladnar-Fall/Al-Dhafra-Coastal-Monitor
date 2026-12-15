import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { color, formatDate, label } from "./status";

// Reserved sampled pixel counts are large numbers; keep them out of the
// accessible name so a screen reader says the useful part first.

export default function MapView({ sites, selectedId, onSelect }) {
  const holder = useRef(null);
  const map = useRef(null);
  const layer = useRef(null);
  const bounds = useRef(null);
  const fitted = useRef(false);
  const [tilesFailed, setTilesFailed] = useState(false);

  useEffect(() => {
    if (!holder.current || map.current) return undefined;
    let mounted = true;

    map.current = L.map(holder.current, {
      scrollWheelZoom: false,
      zoomControl: false,
      attributionControl: true,
    }).setView([24.15, 53.4], 9);

    // A pale, low-saturation coastal basemap with no API key: water and land
    // must stay distinguishable while the status layer remains the loudest
    // thing on the screen.
    const tiles = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/tile/{z}/{y}/{x}",
      {
        maxZoom: 13,
        attribution:
          'Tiles &copy; <a href="https://www.esri.com/">Esri</a> — Esri, GEBCO, NOAA, National Geographic, Garmin, HERE, &copy; OpenStreetMap contributors',
      },
    ).addTo(map.current);

    // Place names, so the coast is still recognisable without heavy cartography.
    L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Reference/MapServer/tile/{z}/{y}/{x}",
      { maxZoom: 13, opacity: 0.9 },
    ).addTo(map.current);

    // A blocked or offline tile server must not take the locations with it:
    // the circle markers are an overlay, so they keep drawing, and the list
    // under the map repeats every name and status.
    tiles.on("tileerror", () => {
      if (mounted) setTilesFailed(true);
    });

    L.control.zoom({ position: "bottomright" }).addTo(map.current);
    L.control.scale({ imperial: false, position: "bottomleft", maxWidth: 110 }).addTo(map.current);

    // The map sits in a responsive column; recalculate after layout changes
    // (mobile keyboards, orientation, the detail sheet opening).
    const observer = new ResizeObserver(() => map.current?.invalidateSize());
    observer.observe(holder.current);

    return () => {
      mounted = false;
      observer.disconnect();
      map.current?.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    if (!map.current) return;
    if (layer.current) layer.current.remove();
    layer.current = L.layerGroup().addTo(map.current);

    const points = [];
    sites.forEach((site) => {
      const selected = site.id === selectedId;
      const date = site.observed_at ? formatDate(site.observed_at) : "no observation";
      const statusLabel = label(site.status);
      const description = `${site.name} · ${statusLabel} · ${date}`;

      // A soft halo marks the areas a person should look at first.
      if (site.status === "review" || site.status === "high") {
        L.circleMarker([site.lat, site.lon], {
          radius: 26,
          stroke: false,
          fillColor: color(site.status),
          fillOpacity: 0.16,
          interactive: false,
        }).addTo(layer.current);
      }

      // The visible pin is decorative; a larger transparent target handles
      // taps and keyboard focus, so the touch area is ~44 px across.
      L.circleMarker([site.lat, site.lon], {
        radius: selected ? 13 : 11,
        color: "#ffffff",
        weight: selected ? 3.5 : 2.5,
        fillColor: color(site.status),
        fillOpacity: 1,
        interactive: false,
      }).addTo(layer.current);

      const hit = L.circleMarker([site.lat, site.lon], {
        radius: 24,
        stroke: false,
        fillColor: "#000000",
        fillOpacity: 0.001,
        interactive: true,
      }).addTo(layer.current);

      hit.bindTooltip(description, {
        direction: "top",
        className: "map-label",
        offset: [0, -14],
      });
      hit.on("click", () => onSelect(site.id));

      // Leaflet draws vector layers as SVG paths; make them operable by
      // keyboard as well as by pointer.
      const el = hit.getElement();
      if (el) {
        el.setAttribute("tabindex", "0");
        el.setAttribute("role", "button");
        el.setAttribute("aria-label", `Show ${site.name}, ${statusLabel}, observed ${date}`);
        el.classList.add("leaflet-marker-focusable");
        el.addEventListener("keydown", (event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            onSelect(site.id);
          }
        });
      }

      // Only the selected location keeps a permanent label: three always-on
      // labels collide at every width narrower than a tablet.
      if (selected) {
        hit.bindTooltip(description, {
          permanent: true,
          direction: "top",
          className: "map-label",
          offset: [0, -14],
        });
      }

      points.push([site.lat, site.lon]);
    });

    if (points.length) {
      // A phone has ~350 px of map: pad less so the three locations are not
      // squeezed into a wide regional view.
      const narrow =
        typeof window !== "undefined" && window.matchMedia("(max-width: 640px)").matches;
      const nextBounds = L.latLngBounds(points).pad(narrow ? 0.16 : 0.35);
      bounds.current = nextBounds;
      if (!fitted.current) {
        map.current.fitBounds(nextBounds, {
          padding: narrow ? [22, 22] : [50, 50],
          maxZoom: 10,
        });
        fitted.current = true;
      }
    }
  }, [sites, selectedId, onSelect]);

  const fitCoast = () => {
    if (map.current && bounds.current) {
      map.current.fitBounds(bounds.current, { padding: [50, 50], maxZoom: 10, animate: true });
    }
  };

  return (
    <div className="map-block">
      {tilesFailed && (
        <p className="map-warning" role="status">
          <strong>Map background could not load.</strong> The locations, their colours and
          their dates are still shown on the map and in the list below.
        </p>
      )}
      <div className="map-shell">
        <div
          className={`map ${tilesFailed ? "map-no-tiles" : ""}`}
          ref={holder}
          role="application"
          aria-label="Map of monitored coastal locations, coloured by status. A text list of the same locations follows below."
        />

        <div className="map-floating">
          <h2>Status</h2>
          <ul>
            {["normal", "review", "high", "insufficient"].map((status) => {
              const count = sites.filter((s) => s.status === status).length;
              return (
                <li key={status}>
                  <i className={`dot st-${status}`} aria-hidden="true" />
                  <span>{label(status)}</span>
                  <span className="count">{count}</span>
                </li>
              );
            })}
          </ul>
        </div>

        <div className="map-actions">
          <button type="button" className="map-action" onClick={fitCoast}>
            Fit to coast
          </button>
        </div>
      </div>
    </div>
  );
}
