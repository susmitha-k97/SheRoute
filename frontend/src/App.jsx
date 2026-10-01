import { useEffect, useMemo, useRef, useState } from "react";
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  TileLayer,
  Tooltip,
  useMapEvents,
} from "react-leaflet";
import L from "leaflet";
import "./App.css";

const DEFAULT_CENTER = [15.825, 78.035];
const MODE_COLORS = { fastest: "#c0392b", safest: "#1e8449", balanced: "#2471a3" };

// Risk score → colour (green = safe, red = risky)
function riskColor(risk) {
  const r = Math.round(220 * risk);
  const g = Math.round(180 * (1 - risk));
  return `rgb(${r},${g},40)`;
}

// Facility type → colour
const FAC_COLORS = {
  hospital: "#1565c0",
  pharmacy: "#2e7d32",
  police: "#b71c1c",
  fire_station: "#e65100",
};
function facColor(type) {
  return FAC_COLORS[type] || "#555";
}

const markerIcon = new L.Icon({
  iconUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png",
  iconRetinaUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png",
  shadowUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png",
  iconSize: [25, 41],
  iconAnchor: [12, 41],
});

// ── Map click handler ───────────────────────────────────────────────────────
function ClickCapture({ mode, onPick }) {
  useMapEvents({
    click(e) {
      onPick(mode, e.latlng.lng, e.latlng.lat);
    },
  });
  return null;
}

// ── GeoJSON coordinate helpers ──────────────────────────────────────────────
function lineCoords(geometry) {
  if (!geometry) return [];
  if (geometry.type === "LineString")
    return geometry.coordinates.map(([lon, lat]) => [lat, lon]);
  if (geometry.type === "MultiLineString")
    return geometry.coordinates.flat().map(([lon, lat]) => [lat, lon]);
  return [];
}

// ── Main App ────────────────────────────────────────────────────────────────
export default function App() {
  const [origin, setOrigin] = useState({ lon: "78.0300", lat: "15.8300" });
  const [dest, setDest] = useState({ lon: "78.0400", lat: "15.8200" });

  // "route-origin" | "route-dest" | "report"
  const [pickMode, setPickMode] = useState("route-origin");

  const [tab, setTab] = useState("routes");
  const [routes, setRoutes] = useState({});
  const [active, setActive] = useState("balanced");
  const [error, setError] = useState("");
  const [health, setHealth] = useState(null);
  const [safety, setSafety] = useState(null);        // road scores
  const [facilities, setFacilities] = useState([]);   // flat list
  const [showFacilities, setShowFacilities] = useState(true);
  const [emergency, setEmergency] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [reports, setReports] = useState([]);
  const [reportForm, setReportForm] = useState({
    report_type: "poor_lighting",
    description: "",
    latitude: "15.8301",
    longitude: "78.0360",
  });

  // Load health on mount
  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const originLatLng = useMemo(
    () => [Number(origin.lat), Number(origin.lon)],
    [origin]
  );
  const destLatLng = useMemo(
    () => [Number(dest.lat), Number(dest.lon)],
    [dest]
  );

  // ── Map click dispatch ──────────────────────────────────────────────────
  function handlePick(mode, lon, lat) {
    const val = { lon: lon.toFixed(5), lat: lat.toFixed(5) };
    if (mode === "route-origin") setOrigin(val);
    else if (mode === "route-dest") setDest(val);
    else if (mode === "report") {
      setReportForm((f) => ({
        ...f,
        longitude: lon.toFixed(5),
        latitude: lat.toFixed(5),
      }));
    }
  }

  // ── Route request ───────────────────────────────────────────────────────
  async function requestRoutes() {
    setError("");
    const body = {
      origin_lon: Number(origin.lon),
      origin_lat: Number(origin.lat),
      dest_lon: Number(dest.lon),
      dest_lat: Number(dest.lat),
    };
    const res = await fetch("/api/routes/all", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const payload = await res.json();
    if (!res.ok) {
      setRoutes({});
      setError(payload.detail ? JSON.stringify(payload.detail) : "Route request failed");
      return;
    }
    setRoutes(payload.routes || {});
    if (payload.routes?.balanced) setActive("balanced");
    else if (payload.routes?.fastest) setActive("fastest");
    // Load safety scores alongside so risk overlay is ready
    loadSafety();
  }

  // ── Data loaders ────────────────────────────────────────────────────────
  async function loadSafety() {
    const payload = await (await fetch("/api/safety/roads")).json();
    setSafety(payload);
  }

  async function loadFacilities() {
    const payload = await (await fetch("/api/facilities")).json();
    setFacilities(payload.facilities || []);
  }

  async function loadEmergency() {
    setEmergency(await (await fetch("/api/emergency")).json());
  }

  async function loadAnalytics() {
    setAnalytics(await (await fetch("/api/analytics/summary")).json());
  }

  async function loadReports() {
    const payload = await (await fetch("/api/reports")).json();
    setReports(payload.reports || []);
  }

  // Load facilities once on mount so markers appear from the start
  useEffect(() => {
    loadFacilities();
  }, []);

  // ── Report submit ───────────────────────────────────────────────────────
  async function submitReport(e) {
    e.preventDefault();
    setError("");
    const res = await fetch("/api/reports", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        report_type: reportForm.report_type,
        description: reportForm.description,
        latitude: Number(reportForm.latitude),
        longitude: Number(reportForm.longitude),
      }),
    });
    if (!res.ok) { setError("Could not submit the report."); return; }
    setReportForm((f) => ({ ...f, description: "" }));
    await loadReports();
  }

  // ── Risk-coloured route segments ────────────────────────────────────────
  // Build a road_id → risk lookup from safety scores
  const riskByRoad = useMemo(() => {
    if (!safety?.scores) return {};
    return Object.fromEntries(safety.scores.map((s) => [s.road_id, s.risk_score]));
  }, [safety]);

  // For the active route, emit one Polyline per segment coloured by risk
  const activeRoute = routes[active];
  const riskSegments = useMemo(() => {
    if (!activeRoute || !safety?.scores) return [];
    const roadIds = activeRoute.road_ids || [];
    const coords = lineCoords(activeRoute.geometry);
    // Approximate: split coords evenly across road_ids
    if (!roadIds.length || coords.length < 2) return [];
    const segsPerRoad = Math.max(1, Math.floor((coords.length - 1) / roadIds.length));
    return roadIds.map((rid, i) => {
      const start = i * segsPerRoad;
      const end = Math.min(start + segsPerRoad + 1, coords.length);
      const segCoords = coords.slice(start, end);
      const risk = riskByRoad[rid] ?? 0.5;
      return { rid, segCoords, risk };
    }).filter((s) => s.segCoords.length >= 2);
  }, [activeRoute, safety, riskByRoad]);

  // ── Tab switch handler ──────────────────────────────────────────────────
  function switchTab(t) {
    setTab(t);
    if (t === "reports") { loadReports(); setPickMode("report"); }
    else { setPickMode("route-origin"); }
    if (t === "emergency") loadEmergency();
    if (t === "analytics") loadAnalytics();
    if (t === "routes") loadSafety();
  }

  // ── Render ──────────────────────────────────────────────────────────────
  return (
    <div className="layout">
      {/* ── Side panel ── */}
      <aside className="panel">
        <h1>SheRoute</h1>
        <p className="lede">
          Urban corridor intelligence — Kurnool pilot. Compare fastest,
          lowest-estimated-risk, and balanced routes.
        </p>
        <p className="disclaimer">
          Scores are <strong>relative estimates</strong> from available data.
          They do not mean a route is guaranteed safe. This app does not
          replace emergency services.
        </p>
        {health && (
          <p className="muted">
            Data mode: <strong>{health.data_mode}</strong> · roads:{" "}
            {health.road_count}
          </p>
        )}

        {/* ── Tabs ── */}
        <div className="tabs">
          {["routes", "reports", "emergency", "analytics"].map((t) => (
            <button
              key={t}
              className={tab === t ? "active" : ""}
              onClick={() => switchTab(t)}
            >
              {t}
            </button>
          ))}
        </div>

        {/* ══ ROUTES tab ══ */}
        {tab === "routes" && (
          <>
            <p className="muted">
              Click mode:{" "}
              <strong>
                {pickMode === "route-origin" ? "setting origin" : "setting destination"}
              </strong>
            </p>
            <div className="actions">
              <button
                type="button"
                className={pickMode === "route-origin" ? "" : "secondary"}
                onClick={() => setPickMode("route-origin")}
              >
                Set origin
              </button>
              <button
                type="button"
                className={pickMode === "route-dest" ? "" : "secondary"}
                onClick={() => setPickMode("route-dest")}
              >
                Set destination
              </button>
            </div>

            <div className="row">
              <label className="field">
                Origin lon
                <input value={origin.lon}
                  onChange={(e) => setOrigin({ ...origin, lon: e.target.value })} />
              </label>
              <label className="field">
                Origin lat
                <input value={origin.lat}
                  onChange={(e) => setOrigin({ ...origin, lat: e.target.value })} />
              </label>
            </div>
            <div className="row">
              <label className="field">
                Dest lon
                <input value={dest.lon}
                  onChange={(e) => setDest({ ...dest, lon: e.target.value })} />
              </label>
              <label className="field">
                Dest lat
                <input value={dest.lat}
                  onChange={(e) => setDest({ ...dest, lat: e.target.value })} />
              </label>
            </div>

            <div className="actions">
              <button type="button" onClick={requestRoutes}>
                Compare routes
              </button>
            </div>

            {error && <p className="error">{error}</p>}

            {/* Route cards */}
            {Object.keys(routes).map((mode) => (
              <div
                key={mode}
                className={`route-card ${active === mode ? "active" : ""}`}
                onClick={() => setActive(mode)}
              >
                <h3 style={{ margin: "0 0 0.2rem", color: MODE_COLORS[mode] }}>
                  {mode}
                </h3>
                <p className="muted">
                  Time {Math.round(routes[mode].travel_time_s)} s · est. risk{" "}
                  {routes[mode].risk_score.toFixed(2)} · est. safety{" "}
                  {routes[mode].safety_score.toFixed(2)}
                </p>
                {active === mode && (
                  <p style={{ fontSize: "0.82rem", color: "#444", margin: "0.3rem 0 0" }}>
                    {routes[mode].explanation}
                  </p>
                )}
              </div>
            ))}

            {/* Risk overlay legend */}
            {riskSegments.length > 0 && (
              <div style={{ marginTop: "0.6rem" }}>
                <p className="muted" style={{ marginBottom: "0.3rem" }}>
                  Active route risk overlay:
                </p>
                <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                  <span style={{ color: riskColor(0), fontWeight: 600 }}>■</span> low
                  <span style={{ color: riskColor(0.5), fontWeight: 600 }}>■</span> mid
                  <span style={{ color: riskColor(1), fontWeight: 600 }}>■</span> high
                </div>
              </div>
            )}

            {safety && (
              <p className="muted" style={{ marginTop: "0.5rem" }}>
                {safety.disclaimer}
              </p>
            )}

            {/* Facility toggle */}
            <div style={{ marginTop: "0.8rem" }}>
              <label style={{ fontSize: "0.87rem", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={showFacilities}
                  onChange={(e) => setShowFacilities(e.target.checked)}
                  style={{ marginRight: "0.4rem" }}
                />
                Show facilities on map
              </label>
              {showFacilities && facilities.length > 0 && (
                <p className="muted">
                  {facilities.length} facilities —{" "}
                  <span style={{ color: FAC_COLORS.hospital }}>● hospital/clinic</span>{" "}
                  <span style={{ color: FAC_COLORS.police }}>● police</span>{" "}
                  <span style={{ color: FAC_COLORS.pharmacy }}>● pharmacy</span>
                </p>
              )}
            </div>
          </>
        )}

        {/* ══ REPORTS tab ══ */}
        {tab === "reports" && (
          <form onSubmit={submitReport}>
            <p className="muted">
              Click the map to set the report location, or type coordinates below.
            </p>
            <p className="muted" style={{ background: "#eef", padding: "0.3rem 0.5rem", borderRadius: 4 }}>
              📍 Map click mode: <strong>placing report</strong>
            </p>
            <label className="field">
              Type
              <select
                value={reportForm.report_type}
                onChange={(e) => setReportForm({ ...reportForm, report_type: e.target.value })}
              >
                <option value="poor_lighting">Poor lighting</option>
                <option value="harassment_concern">Harassment concern</option>
                <option value="road_hazard">Road hazard</option>
                <option value="other">Other</option>
              </select>
            </label>
            <label className="field">
              Description
              <textarea
                rows="3"
                value={reportForm.description}
                onChange={(e) => setReportForm({ ...reportForm, description: e.target.value })}
              />
            </label>
            <div className="row">
              <label className="field">
                Latitude
                <input
                  value={reportForm.latitude}
                  onChange={(e) => setReportForm({ ...reportForm, latitude: e.target.value })}
                />
              </label>
              <label className="field">
                Longitude
                <input
                  value={reportForm.longitude}
                  onChange={(e) => setReportForm({ ...reportForm, longitude: e.target.value })}
                />
              </label>
            </div>
            <div className="actions">
              <button type="submit">Submit report</button>
            </div>
            {error && <p className="error">{error}</p>}
            {reports.map((r) => (
              <p key={r.report_id} className="muted">
                {r.report_type} ({r.source}) — {r.description || "no description"}
              </p>
            ))}
          </form>
        )}

        {/* ══ EMERGENCY tab ══ */}
        {tab === "emergency" && emergency && (
          <>
            <p className="disclaimer">{emergency.disclaimer}</p>
            {emergency.numbers.map((item) => (
              <p key={item.number}>
                {item.label}: <strong>{item.number}</strong>
              </p>
            ))}
            <h3>Loaded facilities</h3>
            {emergency.facilities.map((fac) => (
              <p key={fac.facility_id} className="muted">
                {fac.name} ({fac.facility_type}) · {fac.source}
              </p>
            ))}
          </>
        )}

        {/* ══ ANALYTICS tab ══ */}
        {tab === "analytics" && analytics && (
          <>
            <p className="disclaimer">{analytics.disclaimer}</p>
            <p>
              Roads {analytics.road_count} · accidents {analytics.accident_count} ·
              reports {analytics.report_count} · facilities {analytics.facility_count}
            </p>
            <h3>Higher relative-risk segments</h3>
            {analytics.hotspots.map((spot) => (
              <p key={spot.road_id} className="muted">
                {spot.road_id}: risk {spot.risk_score.toFixed(2)} — {spot.factors
                  ? Object.entries(spot.factors)
                      .sort((a, b) => b[1] - a[1])
                      .slice(0, 2)
                      .map(([k, v]) => `${k} ${v.toFixed(2)}`)
                      .join(", ")
                  : ""}
              </p>
            ))}
            <h3>Risk distribution</h3>
            {analytics.risk_histogram.map((bucket) => (
              <div key={bucket.bucket} style={{ display: "flex", alignItems: "center", gap: "0.4rem", marginBottom: "0.2rem" }}>
                <span className="muted" style={{ width: "5rem" }}>{bucket.bucket}</span>
                <div
                  style={{
                    height: "0.7rem",
                    width: `${Math.min(bucket.count * 4, 120)}px`,
                    background: "#5b2a86",
                    borderRadius: 2,
                  }}
                />
                <span className="muted">{bucket.count}</span>
              </div>
            ))}
          </>
        )}
      </aside>

      {/* ── Map ── */}
      <div className="map-wrap">
        <MapContainer center={DEFAULT_CENTER} zoom={14} scrollWheelZoom>
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {/* Click handler — mode determines what the click does */}
          <ClickCapture mode={pickMode} onPick={handlePick} />

          {/* Origin / destination markers */}
          <Marker position={originLatLng} icon={markerIcon}>
            <Tooltip permanent direction="top" offset={[0, -38]}>Origin</Tooltip>
          </Marker>
          <Marker position={destLatLng} icon={markerIcon}>
            <Tooltip permanent direction="top" offset={[0, -38]}>Destination</Tooltip>
          </Marker>

          {/* Report location marker (when in report tab) */}
          {tab === "reports" && (
            <CircleMarker
              center={[Number(reportForm.latitude), Number(reportForm.longitude)]}
              radius={8}
              pathOptions={{ color: "#e65100", fillColor: "#ff9800", fillOpacity: 0.9 }}
            >
              <Tooltip>Report location</Tooltip>
            </CircleMarker>
          )}

          {/* All route lines (dim non-active) */}
          {Object.entries(routes).map(([mode, route]) => (
            <Polyline
              key={`route-${mode}`}
              positions={lineCoords(route.geometry)}
              pathOptions={{
                color: MODE_COLORS[mode] || "#333",
                weight: active === mode ? 6 : 3,
                opacity: active === mode ? 0.85 : 0.35,
              }}
            />
          ))}

          {/* Risk colour overlay — active route segments */}
          {riskSegments.map(({ rid, segCoords, risk }) => (
            <Polyline
              key={`risk-${rid}`}
              positions={segCoords}
              pathOptions={{
                color: riskColor(risk),
                weight: 4,
                opacity: 0.75,
              }}
            >
              <Tooltip sticky>
                {rid} · est. risk {risk.toFixed(2)}
              </Tooltip>
            </Polyline>
          ))}

          {/* Facility markers */}
          {showFacilities &&
            facilities.map((fac) => (
              <CircleMarker
                key={fac.facility_id}
                center={[fac.latitude, fac.longitude]}
                radius={5}
                pathOptions={{
                  color: facColor(fac.facility_type),
                  fillColor: facColor(fac.facility_type),
                  fillOpacity: 0.75,
                  weight: 1,
                }}
              >
                <Tooltip>
                  {fac.name} <br />
                  <em>{fac.facility_type}</em>
                </Tooltip>
              </CircleMarker>
            ))}
        </MapContainer>
      </div>
    </div>
  );
}
