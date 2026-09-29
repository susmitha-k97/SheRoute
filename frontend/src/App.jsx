import { useEffect, useMemo, useState } from "react";
import { MapContainer, Marker, Polyline, TileLayer, useMapEvents } from "react-leaflet";
import L from "leaflet";
import "./App.css";

const DEFAULT_CENTER = [15.825, 78.035];
const MODE_COLORS = { fastest: "#c0392b", safest: "#1e8449", balanced: "#2471a3" };

const markerIcon = new L.Icon({
  iconUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png",
  iconRetinaUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png",
  shadowUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png",
  iconSize: [25, 41],
  iconAnchor: [12, 41],
});

function ClickCapture({ pick, onPick }) {
  useMapEvents({
    click(event) {
      onPick(pick, event.latlng.lng, event.latlng.lat);
    },
  });
  return null;
}

function lineCoords(geometry) {
  if (!geometry) return [];
  if (geometry.type === "LineString") {
    return geometry.coordinates.map(([lon, lat]) => [lat, lon]);
  }
  if (geometry.type === "MultiLineString") {
    return geometry.coordinates.flat().map(([lon, lat]) => [lat, lon]);
  }
  return [];
}

export default function App() {
  const [origin, setOrigin] = useState({ lon: "78.0300", lat: "15.8300" });
  const [dest, setDest] = useState({ lon: "78.0400", lat: "15.8200" });
  const [pick, setPick] = useState("origin");
  const [tab, setTab] = useState("routes");
  const [routes, setRoutes] = useState({});
  const [active, setActive] = useState("balanced");
  const [error, setError] = useState("");
  const [health, setHealth] = useState(null);
  const [safety, setSafety] = useState(null);
  const [emergency, setEmergency] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [reports, setReports] = useState([]);
  const [reportForm, setReportForm] = useState({
    report_type: "poor_lighting",
    description: "",
    latitude: "15.8301",
    longitude: "78.0360",
  });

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
  const destLatLng = useMemo(() => [Number(dest.lat), Number(dest.lon)], [dest]);

  function handlePick(which, lon, lat) {
    const next = { lon: lon.toFixed(5), lat: lat.toFixed(5) };
    if (which === "origin") setOrigin(next);
    else setDest(next);
  }

  async function requestRoutes() {
    setError("");
    const body = {
      origin_lon: Number(origin.lon),
      origin_lat: Number(origin.lat),
      dest_lon: Number(dest.lon),
      dest_lat: Number(dest.lat),
    };
    const response = await fetch("/api/routes/all", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const payload = await response.json();
    if (!response.ok) {
      setRoutes({});
      setError(payload.detail ? JSON.stringify(payload.detail) : "Route request failed");
      return;
    }
    setRoutes(payload.routes || {});
    if (payload.routes?.balanced) setActive("balanced");
    else if (payload.routes?.fastest) setActive("fastest");
  }

  async function loadSafety() {
    const payload = await (await fetch("/api/safety/roads")).json();
    setSafety(payload);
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

  async function submitReport(event) {
    event.preventDefault();
    setError("");
    const response = await fetch("/api/reports", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        report_type: reportForm.report_type,
        description: reportForm.description,
        latitude: Number(reportForm.latitude),
        longitude: Number(reportForm.longitude),
      }),
    });
    if (!response.ok) {
      setError("Could not submit the report.");
      return;
    }
    setReportForm({ ...reportForm, description: "" });
    await loadReports();
  }

  const activeRoute = routes[active];

  return (
    <div className="layout">
      <aside className="panel">
        <h1>SheRoute</h1>
        <p className="lede">
          Urban corridor intelligence for the Kurnool pilot. Compare fastest,
          lowest-estimated-risk, and balanced routes.
        </p>
        <p className="disclaimer">
          Scores are <strong>relative estimates</strong> from available data.
          They do not mean a route is guaranteed safe, crime-free, or
          danger-free. This app does not replace emergency services.
        </p>
        {health && (
          <p className="muted">
            Data mode: {health.data_mode} · roads: {health.road_count}
          </p>
        )}

        <div className="tabs">
          {["routes", "reports", "emergency", "analytics"].map((item) => (
            <button
              key={item}
              className={tab === item ? "active" : ""}
              onClick={() => {
                setTab(item);
                if (item === "reports") loadReports();
                if (item === "emergency") loadEmergency();
                if (item === "analytics") loadAnalytics();
                if (item === "routes") loadSafety();
              }}
            >
              {item}
            </button>
          ))}
        </div>

        {tab === "routes" && (
          <>
            <p className="muted">
              Click the map to set {pick === "origin" ? "origin" : "destination"}.
            </p>
            <div className="actions">
              <button
                type="button"
                className={pick === "origin" ? "" : "secondary"}
                onClick={() => setPick("origin")}
              >
                Set origin
              </button>
              <button
                type="button"
                className={pick === "dest" ? "" : "secondary"}
                onClick={() => setPick("dest")}
              >
                Set destination
              </button>
            </div>
            <div className="row">
              <label className="field">
                Origin lon
                <input
                  value={origin.lon}
                  onChange={(e) => setOrigin({ ...origin, lon: e.target.value })}
                />
              </label>
              <label className="field">
                Origin lat
                <input
                  value={origin.lat}
                  onChange={(e) => setOrigin({ ...origin, lat: e.target.value })}
                />
              </label>
            </div>
            <div className="row">
              <label className="field">
                Dest lon
                <input
                  value={dest.lon}
                  onChange={(e) => setDest({ ...dest, lon: e.target.value })}
                />
              </label>
              <label className="field">
                Dest lat
                <input
                  value={dest.lat}
                  onChange={(e) => setDest({ ...dest, lat: e.target.value })}
                />
              </label>
            </div>
            <div className="actions">
              <button type="button" onClick={requestRoutes}>
                Compare routes
              </button>
            </div>
            {error && <p className="error">{error}</p>}
            {Object.keys(routes).map((mode) => (
              <div
                key={mode}
                className={`route-card ${active === mode ? "active" : ""}`}
                onClick={() => setActive(mode)}
              >
                <h3>{mode}</h3>
                <p className="muted">
                  Time {Math.round(routes[mode].travel_time_s)} s · relative risk{" "}
                  {routes[mode].risk_score.toFixed(2)} · relative safety{" "}
                  {routes[mode].safety_score.toFixed(2)}
                </p>
                {active === mode && <p>{routes[mode].explanation}</p>}
              </div>
            ))}
            {safety && <p className="muted">{safety.disclaimer}</p>}
          </>
        )}

        {tab === "reports" && (
          <form onSubmit={submitReport}>
            <p className="muted">Submit a location-based safety observation.</p>
            <label className="field">
              Type
              <select
                value={reportForm.report_type}
                onChange={(e) =>
                  setReportForm({ ...reportForm, report_type: e.target.value })
                }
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
                onChange={(e) =>
                  setReportForm({ ...reportForm, description: e.target.value })
                }
              />
            </label>
            <div className="row">
              <label className="field">
                Latitude
                <input
                  value={reportForm.latitude}
                  onChange={(e) =>
                    setReportForm({ ...reportForm, latitude: e.target.value })
                  }
                />
              </label>
              <label className="field">
                Longitude
                <input
                  value={reportForm.longitude}
                  onChange={(e) =>
                    setReportForm({ ...reportForm, longitude: e.target.value })
                  }
                />
              </label>
            </div>
            <div className="actions">
              <button type="submit">Submit report</button>
            </div>
            {reports.map((report) => (
              <p key={report.report_id} className="muted">
                {report.report_type} ({report.source}) — {report.description || "no description"}
              </p>
            ))}
          </form>
        )}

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
                {fac.name} ({fac.facility_type}) · source {fac.source}
              </p>
            ))}
          </>
        )}

        {tab === "analytics" && analytics && (
          <>
            <p className="disclaimer">{analytics.disclaimer}</p>
            <p>
              Roads {analytics.road_count} · accidents {analytics.accident_count} ·
              reports {analytics.report_count}
            </p>
            <h3>Higher relative-risk segments</h3>
            {analytics.hotspots.map((spot) => (
              <p key={spot.road_id} className="muted">
                {spot.road_id}: risk {spot.risk_score.toFixed(2)}
              </p>
            ))}
            <h3>Risk distribution</h3>
            {analytics.risk_histogram.map((bucket) => (
              <p key={bucket.bucket} className="muted">
                {bucket.bucket}: {bucket.count} roads
              </p>
            ))}
          </>
        )}
      </aside>

      <div className="map-wrap">
        <MapContainer center={DEFAULT_CENTER} zoom={15} scrollWheelZoom>
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <ClickCapture pick={pick} onPick={handlePick} />
          <Marker position={originLatLng} icon={markerIcon} />
          <Marker position={destLatLng} icon={markerIcon} />
          {Object.entries(routes).map(([mode, route]) => (
            <Polyline
              key={mode}
              positions={lineCoords(route.geometry)}
              pathOptions={{
                color: MODE_COLORS[mode] || "#333",
                weight: active === mode ? 7 : 4,
                opacity: active === mode ? 0.9 : 0.45,
              }}
            />
          ))}
        </MapContainer>
      </div>
    </div>
  );
}
