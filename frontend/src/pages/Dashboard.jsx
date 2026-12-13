import React, { useEffect, useState, useMemo, useRef } from "react";
import { Doughnut, Bar, Line } from "react-chartjs-2";
import { Chart as ChartJS, registerables } from "chart.js";
import * as api from "../services/dashboard.service";
import "./Dashboard.css";
import Sidebar from "../components/Sidebar";

ChartJS.register(...registerables);

const fmtDate = (d) =>
  new Date(d).toLocaleDateString("fr-FR", {
    day: "2-digit", month: "2-digit", year: "2-digit",
    hour: "2-digit", minute: "2-digit",
  });

const isSimulation = (mode) =>
  (mode || "").toLowerCase().includes("sim") ||
  (mode || "").toLowerCase().includes("train");

const isExpert = (mode) =>
  (mode || "").toLowerCase().includes("expert") ||
  (mode || "").toLowerCase().includes("presentation") ||
  (mode || "").toLowerCase().includes("présentation");

const scoreClass = (s) => {
  if (!s) return "gray";
  if (s >= 8) return "green";
  if (s >= 6) return "amber";
  return "red";
};

const scoreColor = (s) => {
  if (!s) return "#94a3b8";
  if (s >= 8) return "#059669";
  if (s >= 6) return "#d97706";
  return "#dc2626";
};

const parseList = (v) => {
  if (!v) return [];
  try {
    const p = JSON.parse(v);
    if (!Array.isArray(p)) return [v];
    return p.map((item) => {
      if (typeof item === "string") return item;
      if (typeof item === "object" && item !== null)
        return item.commentaire || item.description || item.axe || item["étape_VITAL"] || JSON.stringify(item);
      return String(item);
    });
  } catch { return [v]; }
};

/* ── Icons ── */
const IcoGrid = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/>
    <rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>
  </svg>
);
const IcoStar = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>
  </svg>
);
const IcoUsers = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <circle cx="9" cy="7" r="4"/><path d="M3 21v-2a4 4 0 014-4h4a4 4 0 014 4v2"/>
    <circle cx="19" cy="11" r="2"/><path d="M21 21v-1a2 2 0 00-2-2h-1"/>
  </svg>
);
const IcoActivity = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>
  </svg>
);
const IcoSearch = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/>
  </svg>
);
const IcoClose = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <path d="M18 6L6 18M6 6l12 12"/>
  </svg>
);
const IcoChevron = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <path d="M9 18l6-6-6-6"/>
  </svg>
);
const IcoChevLeft = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <path d="M15 18l-6-6 6-6"/>
  </svg>
);
const IcoDownload = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/>
    <polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
  </svg>
);

/* ── Score Gauge SVG ── */
function ScoreGauge({ score, size = 110 }) {
  const r = 44;
  const circ = 2 * Math.PI * r;
  const pct = score ? score / 10 : 0;
  const offset = circ * (1 - pct);
  const color = scoreColor(score);
  return (
    <svg width={size} height={size} viewBox="0 0 110 110" style={{ flexShrink: 0 }}>
      <circle cx="55" cy="55" r={r} fill="none" stroke="#f1f5f9" strokeWidth="10" />
      <circle
        cx="55" cy="55" r={r} fill="none"
        stroke={color} strokeWidth="10"
        strokeDasharray={circ}
        strokeDashoffset={offset}
        strokeLinecap="round"
        transform="rotate(-90 55 55)"
        style={{ transition: "stroke-dashoffset .6s ease" }}
      />
      <text x="55" y="50" textAnchor="middle" fontSize="24" fontWeight="800" fill={color} fontFamily="Outfit,sans-serif">
        {score ?? "—"}
      </text>
      <text x="55" y="66" textAnchor="middle" fontSize="10" fill="#8a97b0">/10</text>
    </svg>
  );
}

/* ── Criteria Bar (VITAL steps) ── */
function CriteriaBar({ label, value, max = 10 }) {
  const pct = value ? Math.min((value / max) * 100, 100) : 0;
  const color = scoreColor(value);
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
      <div style={{ fontSize: 11, color: "#4a5978", width: 130, flexShrink: 0 }}>{label}</div>
      <div style={{ flex: 1, height: 7, background: "#f1f5f9", borderRadius: 4, overflow: "hidden" }}>
        <div style={{ width: `${pct}%`, height: "100%", background: color, borderRadius: 4, transition: "width .5s ease" }} />
      </div>
      <div style={{ fontSize: 11, fontWeight: 700, color, width: 28, textAlign: "right", flexShrink: 0 }}>
        {value ?? "—"}
      </div>
    </div>
  );
}

/* ── Pagination component ── */
function Pagination({ total, page, pageSize, onPage, onPageSize }) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const start = (page - 1) * pageSize + 1;
  const end = Math.min(page * pageSize, total);

  const pages = useMemo(() => {
    const arr = [];
    if (totalPages <= 7) {
      for (let i = 1; i <= totalPages; i++) arr.push(i);
    } else {
      arr.push(1);
      if (page > 3) arr.push("…");
      for (let i = Math.max(2, page - 1); i <= Math.min(totalPages - 1, page + 1); i++) arr.push(i);
      if (page < totalPages - 2) arr.push("…");
      arr.push(totalPages);
    }
    return arr;
  }, [page, totalPages]);

  return (
    <div className="pagination-bar">
      <div className="pagination-info">
        Affichage <strong>{start}–{end}</strong> sur <strong>{total}</strong>
      </div>
      <div className="pagination-controls">
        <button className="page-btn" onClick={() => onPage(page - 1)} disabled={page === 1}>
          <IcoChevLeft />
        </button>
        {pages.map((p, i) =>
          p === "…" ? (
            <span key={`e${i}`} className="page-ellipsis">…</span>
          ) : (
            <button key={p} className={`page-btn ${p === page ? "active" : ""}`} onClick={() => onPage(p)}>
              {p}
            </button>
          )
        )}
        <button className="page-btn" onClick={() => onPage(page + 1)} disabled={page === totalPages}>
          <IcoChevron />
        </button>
      </div>
      <div className="pagination-pagesize">
        <span className="select-label">Par page</span>
        <select className="styled-select sm" value={pageSize} onChange={(e) => { onPageSize(Number(e.target.value)); onPage(1); }}>
          <option value={10}>10</option>
          <option value={20}>20</option>
          <option value={50}>50</option>
        </select>
      </div>
    </div>
  );
}

/* ── KPI Tile (sans sparkline ni badge de tendance) ── */
const KpiTile = ({ icon, label, value, unit, sub, color, delay }) => (
  <div className={`kpi-tile kpi-${color}`} style={{ animationDelay: `${delay}ms` }}>
    <div className="kpi-tile-icon">{icon}</div>
    <div className="kpi-tile-body">
      <p className="kpi-tile-label">{label}</p>
      <div className="kpi-tile-value">
        {value ?? <span className="skel" />}
        {value !== undefined && unit && <span className="kpi-tile-unit"> {unit}</span>}
      </div>
      {sub && <p className="kpi-tile-sub">{sub}</p>}
    </div>
  </div>
);

export default function Dashboard() {
  const [overview, setOverview]       = useState(null);
  const [modeStats, setModeStats]     = useState(null);
  const [allSessions, setAllSessions] = useState([]);
  const [diffData, setDiffData]       = useState(null);
  const [diffCounts, setDiffCounts]   = useState({});
  const [prodData, setProdData]       = useState(null);
  const [prodRaw, setProdRaw]         = useState([]);

  /* filters */
  const [searchUser, setSearchUser]       = useState("");
  const [searchProduct, setSearchProduct] = useState("");
  const [filterMode, setFilterMode]       = useState("");
  const [filterDiff, setFilterDiff]       = useState("");

  /* pagination */
  const [page, setPage]         = useState(1);
  const [pageSize, setPageSize] = useState(10);

  /* detail panel */
  const [showPanel, setShowPanel]       = useState(false);
  const [selSession, setSelSession]     = useState(null);
  const [dialogues, setDialogues]       = useState([]);
  const [score, setScore]               = useState(null);
  const [progressData, setProgressData] = useState(null);
  const [criteria, setCriteria]         = useState([]);

  useEffect(() => {
    api.getOverview().then((r) => setOverview(r.data));
    api.getModes().then((r) => setModeStats(r.data));
    api.getSessions().then((r) => setAllSessions(r.data));
    api.getDifficulty().then((r) => {
      const counts = r.data;
      setDiffCounts(counts);
      setDiffData({
        labels: Object.keys(counts),
        datasets: [{
          data: Object.values(counts),
          backgroundColor: ["#13c8d8", "#2dd4bf", "#67e8f9", "#94a3b8", "#0d6d73"],
          borderWidth: 0,
          hoverOffset: 6,
        }],
      });
    });
    api.getProducts().then((r) => {
      setProdRaw(r.data);
      setProdData({
        labels: r.data.map((d) => d.product),
        datasets: [{
          data: r.data.map((d) => d.count),
          backgroundColor: r.data.map((_, i) => {
            const alpha = 1 - i * 0.12;
            return `rgba(13,109,115,${alpha})`;
          }),
          borderRadius: 5,
          barThickness: 14,
        }],
      });
    });
  }, []);

  /* filtered list */
  const filteredSessions = useMemo(() => {
    let s = allSessions;
    if (searchUser.trim())
      s = s.filter((x) => (x.user_id||"").toLowerCase().includes(searchUser.toLowerCase()) || (x.full_name||"").toLowerCase().includes(searchUser.toLowerCase()));
    if (searchProduct.trim())
      s = s.filter((x) => (x.product_name||"").toLowerCase().includes(searchProduct.toLowerCase()));
    if (filterMode) s = s.filter((x) => x.mode === filterMode);
    if (filterDiff) s = s.filter((x) => x.difficulty === filterDiff);
    return s;
  }, [allSessions, searchUser, searchProduct, filterMode, filterDiff]);

  useEffect(() => { setPage(1); }, [searchUser, searchProduct, filterMode, filterDiff]);

  const pagedSessions = useMemo(() => {
    const start = (page - 1) * pageSize;
    return filteredSessions.slice(start, start + pageSize);
  }, [filteredSessions, page, pageSize]);

  const availableModes = useMemo(() => [...new Set(allSessions.map((s) => s.mode).filter(Boolean))], [allSessions]);
  const availableDiffs = useMemo(() => [...new Set(allSessions.map((s) => s.difficulty).filter(Boolean))], [allSessions]);
  const hasFilters = searchUser || searchProduct || filterMode || filterDiff;

  const openSession = (session) => {
    setSelSession(session); setShowPanel(true);
    setDialogues([]); setScore(null); setProgressData(null); setCriteria([]);
    api.getDialogues(session.id).then((r) => setDialogues(r.data));
    api.getScore(session.id).then((r) => {
      const s = r.data;
      setScore(s);
      const crit = [];
      if (s.score_preparation   != null) crit.push({ label: "Préparation (étape 1)",  value: s.score_preparation });
      if (s.score_ouverture     != null) crit.push({ label: "Ouverture (étape 2)",     value: s.score_ouverture });
      if (s.score_sondage       != null) crit.push({ label: "Sondage (étape 3)",       value: s.score_sondage });
      if (s.score_synthese      != null) crit.push({ label: "Synthèse QARE",           value: s.score_synthese });
      if (s.score_argumentation != null) crit.push({ label: "Argumentation",           value: s.score_argumentation });
      if (s.score_posture       != null) crit.push({ label: "Posture",                 value: s.score_posture });
      if (s.score_conclusion    != null) crit.push({ label: "Conclusion",              value: s.score_conclusion });
      setCriteria(crit);

      if (session.user_id) {
        api.getProgress(session.user_id).then((pr) => {
          const d = pr.data;
          if (d.length > 0) setProgressData({
            labels: d.map((x) => x.date),
            datasets: [{
              label: "Score",
              data: d.map((x) => x.score),
              borderColor: "#13c8d8",
              backgroundColor: "rgba(19,200,216,0.06)",
              fill: true,
              tension: 0.45,
              pointRadius: 3,
              pointBackgroundColor: "#13c8d8",
            }],
          });
        });
      }
    });
  };

  const exportCSV = () => {
    const headers = ["Date","Utilisateur","Produit","Mode","Difficulté","Score"];
    const rows = filteredSessions.map((s) => [
      s.started_at ? fmtDate(s.started_at) : "",
      s.full_name||s.user_id||"",
      s.product_name||"",
      s.mode||"",
      s.difficulty||"",
      s.global_score??""
    ]);
    const csv = [headers,...rows].map((r) => r.join(",")).join("\n");
    const blob = new Blob(["\ufeff"+csv], { type: "text/csv;charset=utf-8;" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
    a.download = `sessions_${new Date().toISOString().slice(0,10)}.csv`; a.click();
  };

  /* ── Chart options ── */

  const totalDiff = Object.values(diffCounts).reduce((a, b) => a + b, 0);

  const donutOpts = {
    cutout: "72%",
    plugins: {
      legend: { display: false },
      tooltip: {
        callbacks: {
          label: (c) => {
            const pct = totalDiff ? Math.round((c.raw / totalDiff) * 100) : 0;
            return ` ${c.label}: ${c.raw} sessions (${pct}%)`;
          },
        },
      },
    },
  };

  const barOpts = {
    indexAxis: "y",
    plugins: { legend: { display: false } },
    scales: {
      x: {
        grid: { color: "#f1f5f9" },
        ticks: { font: { size: 11 }, color: "#8a97b0" },
        border: { display: false },
      },
      y: {
        grid: { display: false },
        ticks: { font: { size: 11 }, color: "#4a5978" },
        border: { display: false },
      },
    },
  };

  const lineOpts = {
    plugins: { legend: { display: false } },
    scales: {
      y: {
        min: 0, max: 10,
        grid: { color: "#f8fafc" },
        ticks: { font: { size: 10 }, color: "#8a97b0" },
        border: { display: false },
      },
      x: {
        grid: { display: false },
        ticks: { font: { size: 10 }, color: "#8a97b0" },
        border: { display: false },
      },
    },
  };

  return (
    <div className="app-shell">
      <Sidebar />
      <main className="main-content">

        {/* ── TOPBAR ── */}
        <div className="topbar">
          <div>
            <h1 className="page-title">Tableau de bord</h1>
            <p className="page-sub">Suivi des performances — vue d'ensemble</p>
          </div>
          <div className="topbar-right">
            <button type="button" className="btn-export" onClick={exportCSV} style={{ display:"flex", alignItems:"center", gap:6 }}>
              <IcoDownload style={{ width:13, height:13 }} /> Exporter CSV
            </button>
          </div>
        </div>

        {/* ── KPI ROW ── */}
        <div className="kpi-row">
          <KpiTile icon={<IcoActivity />} label="Sessions totales"  value={overview?.total_sessions} color="blue"    delay={0}   />
          <KpiTile icon={<IcoStar />}     label="Score moyen"       value={overview?.average_score}  color="indigo"  delay={60}  unit="/ 10" />
          <KpiTile icon={<IcoUsers />}    label="Délégués actifs"   value={overview?.delegate_count} color="emerald" delay={120} />
          <KpiTile icon={<IcoUsers />}    label="Médecins actifs"   value={overview?.doctor_count}   color="amber"   delay={180} />
        </div>

        {/* ── MODE ROW ── */}
        <div className="mode-row">
          <div className="mode-tile">
            <div className="mode-tile-header"><span className="mode-chip sim">Simulation · Training délégué</span></div>
            <div className="mode-tile-stats">
              <div className="stat-box"><p className="stat-label">Sessions</p><div className="stat-value">{modeStats?.simulation?.count ?? "—"}</div></div>
              <div className="mode-divider" />
              <div className="stat-box"><p className="stat-label">Score moyen</p><div className="stat-value">{modeStats?.simulation?.avg_score ?? "—"}<span className="stat-unit"> / 10</span></div></div>
            </div>
          </div>
          <div className="mode-tile">
            <div className="mode-tile-header"><span className="mode-chip pres">Expert · Présentation</span></div>
            <div className="mode-tile-stats">
              <div className="stat-box"><p className="stat-label">Sessions</p><div className="stat-value">{modeStats?.expert?.count ?? "—"}</div></div>
            </div>
          </div>
        </div>

        {/* ── CHARTS ROW ── */}
        <div className="charts-row">

          {/* Donut sans centre numérique — légende custom avec pourcentages */}
          <div className="chart-tile">
            <div className="tile-header"><p className="tile-title">Répartition par difficulté</p></div>
            {diffData ? (
              <>
                <div style={{ maxWidth: 200, margin: "0 auto" }}>
                  <Doughnut data={diffData} options={donutOpts} />
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 14px", marginTop: 14, justifyContent: "center" }}>
                  {diffData.labels.map((label, i) => {
                    const count = diffData.datasets[0].data[i];
                    const pct = totalDiff ? Math.round((count / totalDiff) * 100) : 0;
                    return (
                      <div key={label} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 11, color: "#4a5978" }}>
                        <div style={{ width: 8, height: 8, borderRadius: 2, background: diffData.datasets[0].backgroundColor[i], flexShrink: 0 }} />
                        <span>{label}</span>
                        <span style={{ fontWeight: 700, color: "#0f1c36" }}>{pct}%</span>
                      </div>
                    );
                  })}
                </div>
              </>
            ) : (
              <div className="skel-chart" />
            )}
          </div>

          {/* Barres horizontales custom — style gradient teal + count */}
          <div className="chart-tile">
            <div className="tile-header">
              <p className="tile-title">Produits les plus utilisés</p>
              <span className="tile-sub">Top 5</span>
            </div>
            {prodRaw.length > 0 ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 6 }}>
                {(() => {
                  const maxVal = Math.max(...prodRaw.map((d) => d.count), 1);
                  return prodRaw.map((d, i) => {
                    const pct = (d.count / maxVal) * 100;
                    const label = d.product.length > 16 ? d.product.slice(0, 14) + "…" : d.product;
                    return (
                      <div key={i} style={{ display: "flex", alignItems: "center", gap: 10 }}>
                        <div style={{ width: 130, fontSize: 11, color: "#4a5978", textAlign: "right", flexShrink: 0, fontWeight: 500 }}>
                          {label}
                        </div>
                        <div style={{ flex: 1, height: 10, background: "#edf2f7", borderRadius: 6, overflow: "hidden" }}>
                          <div style={{
                            width: `${pct}%`,
                            height: "100%",
                            borderRadius: 6,
                            background: "linear-gradient(90deg, #0d6d73 0%, #13c8d8 100%)",
                            transition: "width .6s ease",
                          }} />
                        </div>
                        <div style={{ width: 32, fontSize: 12, fontWeight: 700, color: "#0d6d73", flexShrink: 0, textAlign: "right" }}>
                          {d.count}
                        </div>
                      </div>
                    );
                  });
                })()}
              </div>
            ) : (
              <div className="skel-chart" />
            )}
          </div>
        </div>

        {/* ── TABLE TILE ── */}
        <div className="table-tile">
          <div className="table-toolbar">
            <div className="toolbar-left">
              <p className="tile-title">Dernières sessions</p>
              <span className="result-badge">{filteredSessions.length} résultat{filteredSessions.length !== 1 ? "s" : ""}</span>
            </div>
            <div className="toolbar-controls">
              <div className="search-field">
                <span className="search-ico"><IcoSearch /></span>
                <input className="search-inp" placeholder="Rechercher un utilisateur…" value={searchUser} onChange={(e) => setSearchUser(e.target.value)} />
                {searchUser && <button type="button" className="search-clr" onClick={() => setSearchUser("")}><IcoClose /></button>}
              </div>
              <div className="search-field">
                <span className="search-ico"><IcoSearch /></span>
                <input className="search-inp" placeholder="Rechercher un produit…" value={searchProduct} onChange={(e) => setSearchProduct(e.target.value)} />
                {searchProduct && <button type="button" className="search-clr" onClick={() => setSearchProduct("")}><IcoClose /></button>}
              </div>
              <select className="styled-select sm" value={filterMode} onChange={(e) => setFilterMode(e.target.value)}>
                <option value="">Tous les modes</option>
                {availableModes.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
              <select className="styled-select sm" value={filterDiff} onChange={(e) => setFilterDiff(e.target.value)}>
                <option value="">Toutes difficultés</option>
                {availableDiffs.map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
              {hasFilters && (
                <button type="button" className="btn-reset-filters" onClick={() => { setSearchUser(""); setSearchProduct(""); setFilterMode(""); setFilterDiff(""); }}>
                  ✕ Réinitialiser
                </button>
              )}
            </div>
          </div>

          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Date</th><th>Utilisateur</th><th>Produit</th>
                  <th>Mode</th><th>Difficulté</th><th>Score</th><th></th>
                </tr>
              </thead>
              <tbody>
                {pagedSessions.length === 0 ? (
                  <tr><td colSpan={7} className="td-empty">Aucune session trouvée</td></tr>
                ) : (
                  pagedSessions.map((s) => (
                    <tr key={s.id} className="data-row" onClick={() => openSession(s)}>
                      <td className="td-date">{s.started_at ? fmtDate(s.started_at) : "—"}</td>
                      <td className="td-user">{s.full_name || s.user_id || "—"}</td>
                      <td className="td-product">{s.product_name || "—"}</td>
                      <td>
                        <span className={`pill pill-${isSimulation(s.mode) ? "sim" : isExpert(s.mode) ? "expert" : "neutral"}`}>
                          {isSimulation(s.mode) ? "Simulation" : isExpert(s.mode) ? "Expert" : s.mode || "—"}
                        </span>
                      </td>
                      <td><span className="pill pill-neutral">{s.difficulty || "—"}</span></td>
                      <td>
                        {isExpert(s.mode) ? (
                          <span className="score-badge score-gray">—</span>
                        ) : (
                          <span className={`score-badge score-${scoreClass(s.global_score)}`}>
                            {s.global_score ?? "—"}
                          </span>
                        )}
                      </td>
                      <td className="td-arrow"><IcoChevron /></td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <Pagination
            total={filteredSessions.length}
            page={page}
            pageSize={pageSize}
            onPage={setPage}
            onPageSize={setPageSize}
          />
        </div>
      </main>

      {/* ── DETAIL PANEL ── */}
      {showPanel && (
        <>
          <div className="panel-overlay" onClick={() => setShowPanel(false)} />
          <aside className="detail-panel">
            <div className="dp-header">
              <div>
                <span className="dp-eyebrow">Détail session</span>
                <h2 className="dp-product">{selSession?.product_name || "Session"}</h2>
                <p className="dp-info">
                  {selSession?.started_at ? fmtDate(selSession.started_at) : ""} · {selSession?.full_name || selSession?.user_id || "—"}
                  {selSession?.mode && (
                    <span className={`dp-mode-badge ${isSimulation(selSession.mode) ? "sim" : "expert"}`}>
                      {isSimulation(selSession.mode) ? "Simulation" : "Présentation"}
                    </span>
                  )}
                </p>
              </div>
              <button type="button" className="dp-close" onClick={() => setShowPanel(false)}><IcoClose /></button>
            </div>

            <div className="dp-body">
              {score?.global_score && selSession && isSimulation(selSession.mode) && (
                <>
                  <div className="dp-score-row" style={{ flexDirection: "column", gap: 14 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
                      <ScoreGauge score={score.global_score} />
                      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                        <div>
                          <div style={{ fontSize: 9, fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase", color: "#8a97b0", marginBottom: 3 }}>Score global</div>
                          <div style={{ fontFamily: "'Outfit',sans-serif", fontSize: 36, fontWeight: 800, lineHeight: 1, color: scoreColor(score.global_score) }}>
                            {score.global_score}<span style={{ fontSize: 14, fontWeight: 400, color: "#8a97b0" }}>/10</span>
                          </div>
                        </div>
                        <div style={{ display: "flex", gap: 14 }}>
                          <div className="dp-mini">
                            <span>Points forts</span>
                            <strong className="green" style={{ marginLeft: 6 }}>{parseList(score.strengths).length}</strong>
                          </div>
                          <div className="dp-mini">
                            <span>Points faibles</span>
                            <strong className="red" style={{ marginLeft: 6 }}>{parseList(score.weaknesses).length}</strong>
                          </div>
                        </div>
                      </div>
                    </div>

                    {criteria.length > 0 && (
                      <div style={{ borderTop: "1px solid #e8edf5", paddingTop: 12 }}>
                        <div style={{ fontSize: 9, fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase", color: "#8a97b0", marginBottom: 10 }}>
                          Analyse par critère
                        </div>
                        {criteria.map((c) => (
                          <CriteriaBar key={c.label} label={c.label} value={c.value} />
                        ))}
                      </div>
                    )}
                  </div>

                  {parseList(score.strengths).length > 0 && (
                    <div className="dp-block dp-strengths">
                      <p className="dp-block-label">Points forts</p>
                      {parseList(score.strengths).map((s, i) => (
                        <div key={i} className="dp-item">
                          <span className="dp-dot green" />
                          <p>{s}</p>
                        </div>
                      ))}
                    </div>
                  )}

                  {parseList(score.weaknesses).length > 0 && (
                    <div className="dp-block dp-weaknesses">
                      <p className="dp-block-label">Points faibles</p>
                      {parseList(score.weaknesses).map((w, i) => (
                        <div key={i} className="dp-item">
                          <span className="dp-dot red" />
                          <p>{w}</p>
                        </div>
                      ))}
                    </div>
                  )}

                  {score.feedback && (
                    <div className="dp-block dp-feedback">
                      <p className="dp-block-label">Feedback</p>
                      <p className="dp-feedback-text">{score.feedback}</p>
                    </div>
                  )}

                  {progressData && (
                    <div className="dp-block">
                      <p className="dp-block-label">Progression longitudinale</p>
                      <Line data={progressData} options={lineOpts} height={100} />
                    </div>
                  )}
                </>
              )}

              {selSession && isExpert(selSession.mode) && (
                <div className="dp-no-score">
                  <span>📋</span>
                  <p>Les sessions de présentation médicale ne génèrent pas de score d'évaluation.</p>
                </div>
              )}

              <div className="dp-sep"><span>Dialogue complet</span></div>
              <div className="dp-messages">
                {dialogues.length === 0 ? (
                  <div className="dp-msg dp-msg-alia">
                    <span className="dp-speaker">ALIA</span>
                    <p>Aucun dialogue trouvé pour cette session.</p>
                  </div>
                ) : (
                  dialogues.map((d) => (
                    <div key={d.id} className={`dp-msg ${d.speaker === "ALIA" ? "dp-msg-alia" : "dp-msg-user"}`}>
                      <span className="dp-speaker">{d.speaker === "ALIA" ? "🤖 ALIA" : `👤 ${d.speaker}`}</span>
                      <p>{d.content}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </aside>
        </>
      )}
    </div>
  );
}