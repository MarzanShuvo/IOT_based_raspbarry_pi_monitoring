import React, { useEffect, useMemo, useState } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

const BASE_URL = "http://127.0.0.1:8000";

const shellStyle = {
  minHeight: "100vh",
  background: "linear-gradient(180deg, #f8fafc 0%, #eef2ff 100%)",
  padding: "32px 20px",
  fontFamily: "Inter, Arial, sans-serif",
  color: "#0f172a",
};

const containerStyle = {
  maxWidth: "1200px",
  margin: "0 auto",
};

const cardStyle = {
  background: "rgba(255,255,255,0.88)",
  backdropFilter: "blur(8px)",
  border: "1px solid rgba(148,163,184,0.22)",
  borderRadius: "24px",
  boxShadow: "0 18px 40px rgba(15,23,42,0.08)",
};

const metricCardStyle = {
  ...cardStyle,
  padding: "22px",
  minHeight: "148px",
  display: "flex",
  flexDirection: "column",
  justifyContent: "space-between",
};

const sectionTitleStyle = {
  fontSize: "18px",
  fontWeight: 700,
  margin: 0,
};

const mutedStyle = {
  color: "#64748b",
  fontSize: "14px",
};

const buttonStyle = {
  border: 0,
  borderRadius: "14px",
  padding: "10px 16px",
  fontWeight: 700,
  cursor: "pointer",
  transition: "all 0.2s ease",
};

function formatTs(ts) {
  if (!ts) return "No timestamp";
  try {
    return new Date(ts).toLocaleString();
  } catch {
    return ts;
  }
}

function StatusPill({ label, tone = "neutral" }) {
  const tones = {
    neutral: { bg: "#e2e8f0", color: "#334155" },
    success: { bg: "#dcfce7", color: "#166534" },
    accent: { bg: "#dbeafe", color: "#1d4ed8" },
    warning: { bg: "#fef3c7", color: "#92400e" },
  };
  const style = tones[tone] || tones.neutral;
  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 6,
        background: style.bg,
        color: style.color,
        borderRadius: 999,
        padding: "6px 10px",
        fontSize: 12,
        fontWeight: 700,
      }}
    >
      {label}
    </span>
  );
}

function MetricCard({ title, value, detail, badge, accent }) {
  return (
    <div style={metricCardStyle}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <div>
          <p style={{ margin: 0, fontSize: 14, color: "#475569", fontWeight: 600 }}>{title}</p>
          <h3 style={{ margin: "10px 0 0", fontSize: 34, lineHeight: 1.1 }}>{value}</h3>
        </div>
        <div
          style={{
            width: 52,
            height: 52,
            borderRadius: 18,
            background: accent,
            display: "grid",
            placeItems: "center",
            fontSize: 24,
          }}
        >
          {badge}
        </div>
      </div>
      <div>
        <p style={{ ...mutedStyle, margin: 0 }}>{detail}</p>
      </div>
    </div>
  );
}

export default function App() {
  const [latest, setLatest] = useState(null);
  const [tempHistory, setTempHistory] = useState([]);
  const [rndHistory, setRndHistory] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const fetchData = async () => {
    try {
      setLoading(true);
      setError("");

      const [latestResp, tempResp, rndResp] = await Promise.all([
        fetch(`${BASE_URL}/latest`),
        fetch(`${BASE_URL}/history/temp?limit=20`),
        fetch(`${BASE_URL}/history/rnd?limit=20`),
      ]);

      if (!latestResp.ok) throw new Error("Latest fetch failed");
      if (!tempResp.ok) throw new Error("Temp history failed");
      if (!rndResp.ok) throw new Error("Random history failed");

      const latestJson = await latestResp.json();
      const tempJson = await tempResp.json();
      const rndJson = await rndResp.json();

      setLatest(latestJson.latest);
      setTempHistory(tempJson.items || []);
      setRndHistory(rndJson.items || []);
    } catch (err) {
      setError(err.message || "Dashboard failed to load");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
    const id = setInterval(fetchData, 3000);
    return () => clearInterval(id);
  }, []);

  const sendToggle = async (value) => {
    try {
      setError("");
      const resp = await fetch(`${BASE_URL}/publish/toggle`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ value }),
      });
      if (!resp.ok) throw new Error("Toggle failed");
      fetchData();
    } catch (err) {
      setError(err.message || "Toggle failed");
    }
  };

  const tempChart = useMemo(
    () =>
      tempHistory
        .slice()
        .reverse()
        .map((d) => ({ time: new Date(d.ts).toLocaleTimeString(), value: d.value })),
    [tempHistory]
  );

  const rndChart = useMemo(
    () =>
      rndHistory
        .slice()
        .reverse()
        .map((d) => ({ time: new Date(d.ts).toLocaleTimeString(), value: d.value })),
    [rndHistory]
  );

  const toggleOn = Number(latest?.toggle?.value) === 1;

  return (
    <div style={shellStyle}>
      <div style={containerStyle}>
        <div
          style={{
            ...cardStyle,
            padding: "28px",
            marginBottom: 24,
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 16,
          }}
        >
          <div>
            <p style={{ margin: 0, color: "#4f46e5", fontWeight: 800, fontSize: 13, letterSpacing: 0.6 }}>
              RASPBERRY PI IOT
            </p>
            <h1 style={{ margin: "8px 0 6px", fontSize: 34, lineHeight: 1.05 }}>Device Monitoring Dashboard</h1>
            <p style={{ ...mutedStyle, margin: 0 }}>
              Live telemetry, device control, and recent history for temperature, random value, and toggle state.
            </p>
          </div>
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
            <StatusPill label={loading ? "Refreshing" : "Live"} tone={loading ? "warning" : "success"} />
            <button
              onClick={fetchData}
              style={{ ...buttonStyle, background: "#111827", color: "white" }}
            >
              Refresh
            </button>
          </div>
        </div>

        {error ? (
          <div style={{ ...cardStyle, padding: 18, marginBottom: 24, borderColor: "rgba(239,68,68,0.3)" }}>
            <p style={{ margin: 0, color: "#b91c1c", fontWeight: 700 }}>Error: {error}</p>
          </div>
        ) : null}

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
            gap: 18,
            marginBottom: 24,
          }}
        >
          <MetricCard
            title="Temperature"
            value={`${latest?.temp?.value ?? "--"} °C`}
            detail={formatTs(latest?.temp?.ts)}
            badge="🌡️"
            accent="linear-gradient(135deg, #fee2e2, #fecaca)"
          />
          <MetricCard
            title="Random"
            value={`${latest?.rnd?.value ?? "--"}`}
            detail={formatTs(latest?.rnd?.ts)}
            badge="🎲"
            accent="linear-gradient(135deg, #dbeafe, #bfdbfe)"
          />
          <MetricCard
            title="Toggle State"
            value={toggleOn ? "ON" : "OFF"}
            detail={formatTs(latest?.toggle?.ts)}
            badge="💡"
            accent="linear-gradient(135deg, #dcfce7, #bbf7d0)"
          />
        </div>

        <div
          style={{
            ...cardStyle,
            padding: 24,
            marginBottom: 24,
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 18,
          }}
        >
          <div>
            <h2 style={{ ...sectionTitleStyle, marginBottom: 8 }}>Device Control</h2>
            <p style={{ ...mutedStyle, margin: 0 }}>Send a command to the Pico to turn the onboard LED on or off.</p>
          </div>
          <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
            <StatusPill label={toggleOn ? "Currently ON" : "Currently OFF"} tone={toggleOn ? "success" : "neutral"} />
            <button
              onClick={() => sendToggle(1)}
              style={{ ...buttonStyle, background: "#16a34a", color: "white", minWidth: 84 }}
            >
              Turn ON
            </button>
            <button
              onClick={() => sendToggle(0)}
              style={{ ...buttonStyle, background: "#e2e8f0", color: "#0f172a", minWidth: 84 }}
            >
              Turn OFF
            </button>
          </div>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
            gap: 20,
          }}
        >
          <div style={{ ...cardStyle, padding: 24 }}>
            <div style={{ marginBottom: 14 }}>
              <h2 style={sectionTitleStyle}>Temperature History</h2>
              <p style={{ ...mutedStyle, margin: "6px 0 0" }}>Last 20 temperature samples from TimescaleDB.</p>
            </div>
            <div style={{ width: "100%", height: 320 }}>
              <ResponsiveContainer>
                <LineChart data={tempChart}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="time" />
                  <YAxis />
                  <Tooltip />
                  <Line type="monotone" dataKey="value" stroke="#ef4444" strokeWidth={3} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div style={{ ...cardStyle, padding: 24 }}>
            <div style={{ marginBottom: 14 }}>
              <h2 style={sectionTitleStyle}>Random History</h2>
              <p style={{ ...mutedStyle, margin: "6px 0 0" }}>Recent random values stored in TimescaleDB.</p>
            </div>
            <div style={{ width: "100%", height: 320 }}>
              <ResponsiveContainer>
                <LineChart data={rndChart}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="time" />
                  <YAxis />
                  <Tooltip />
                  <Line type="monotone" dataKey="value" stroke="#2563eb" strokeWidth={3} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
