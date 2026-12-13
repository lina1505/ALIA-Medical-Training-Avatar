import React, { useEffect, useMemo, useState } from "react";
import { Line } from "react-chartjs-2";
import { Chart as ChartJS, registerables } from "chart.js";
import * as api from "../services/dashboard.service";
import "./Dashboard.css";
import Sidebar from "../components/Sidebar";

ChartJS.register(...registerables);

const fmtDate = (d) =>
  new Date(d).toLocaleDateString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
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

const parseList = (v) => {
  if (!v) return [];

  try {
    const p = JSON.parse(v);

    if (!Array.isArray(p)) return [v];

    return p.map((item) => {
      if (typeof item === "string") return item;

      if (typeof item === "object" && item !== null) {
        return (
          item.commentaire ||
          item.description ||
          item.axe ||
          item["étape_VITAL"] ||
          JSON.stringify(item)
        );
      }

      return String(item);
    });
  } catch {
    return [v];
  }
};

const Pill = ({ children, variant = "default" }) => (
  <span className={`pill pill-${variant}`}>{children}</span>
);

const ScoreBadge = ({ score, mode }) => {
  if (mode && isExpert(mode)) {
    return <span className="score-badge score-gray">—</span>;
  }

  return (
    <span className={`score-badge score-${scoreClass(score)}`}>
      {score ?? "—"}
    </span>
  );
};

const IcoSearch = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <circle cx="11" cy="11" r="8" />
    <path d="M21 21l-4.35-4.35" />
  </svg>
);

const IcoClose = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <path d="M18 6L6 18M6 6l12 12" />
  </svg>
);

const IcoChevron = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <path d="M9 18l6-6-6-6" />
  </svg>
);

export default function Sessions() {
  const [allSessions, setAllSessions] = useState([]);
  const [searchUser, setSearchUser] = useState("");
  const [searchProduct, setSearchProduct] = useState("");
  const [filterMode, setFilterMode] = useState("");
  const [filterDiff, setFilterDiff] = useState("");
  const [pageSize, setPageSize] = useState(10);

  const [showPanel, setShowPanel] = useState(false);
  const [selSession, setSelSession] = useState(null);
  const [dialogues, setDialogues] = useState([]);
  const [score, setScore] = useState(null);
  const [progressData, setProgressData] = useState(null);

  useEffect(() => {
    api.getSessions().then((r) => setAllSessions(r.data));
  }, []);

  const filteredSessions = useMemo(() => {
    let s = allSessions;

    if (searchUser.trim()) {
      s = s.filter(
        (x) =>
          (x.user_id || "").toLowerCase().includes(searchUser.toLowerCase()) ||
          (x.full_name || "").toLowerCase().includes(searchUser.toLowerCase())
      );
    }

    if (searchProduct.trim()) {
      s = s.filter((x) =>
        (x.product_name || "")
          .toLowerCase()
          .includes(searchProduct.toLowerCase())
      );
    }

    if (filterMode) {
      s = s.filter((x) => x.mode === filterMode);
    }

    if (filterDiff) {
      s = s.filter((x) => x.difficulty === filterDiff);
    }

    return s;
  }, [allSessions, searchUser, searchProduct, filterMode, filterDiff]);

  const sessions = useMemo(
    () =>
      pageSize === "all"
        ? filteredSessions
        : filteredSessions.slice(0, pageSize),
    [filteredSessions, pageSize]
  );

  const availableModes = useMemo(
    () => [...new Set(allSessions.map((s) => s.mode).filter(Boolean))],
    [allSessions]
  );

  const availableDiffs = useMemo(
    () => [...new Set(allSessions.map((s) => s.difficulty).filter(Boolean))],
    [allSessions]
  );

  const hasFilters = searchUser || searchProduct || filterMode || filterDiff;

  const openSession = (session) => {
    setSelSession(session);
    setShowPanel(true);
    setDialogues([]);
    setScore(null);
    setProgressData(null);

    api.getDialogues(session.id).then((r) => setDialogues(r.data));

    api.getScore(session.id).then((r) => {
      setScore(r.data);

      if (session.user_id) {
        api.getProgress(session.user_id).then((pr) => {
          const d = pr.data;

          if (d.length > 0) {
            setProgressData({
              labels: d.map((x) => x.date),
              datasets: [
                {
                  label: "Score",
                  data: d.map((x) => x.score),
                  borderColor: "#2563eb",
                  backgroundColor: "rgba(37,99,235,0.06)",
                  fill: true,
                  tension: 0.45,
                  pointRadius: 3,
                  pointBackgroundColor: "#2563eb",
                },
              ],
            });
          }
        });
      }
    });
  };

  const exportCSV = () => {
    const headers = ["Date", "Utilisateur", "Produit", "Mode", "Difficulté", "Score"];

    const rows = filteredSessions.map((s) => [
      s.started_at ? fmtDate(s.started_at) : "",
      s.user_id || "",
      s.product_name || "",
      s.mode || "",
      s.difficulty || "",
      s.global_score ?? "",
    ]);

    const csv = [headers, ...rows].map((r) => r.join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");

    a.href = url;
    a.download = `sessions_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
  };

  const lineOpts = {
    plugins: { legend: { display: false } },
    scales: {
      y: {
        min: 0,
        max: 10,
        grid: { color: "#f8fafc" },
        ticks: { font: { size: 10 } },
        border: { display: false },
      },
      x: {
        grid: { display: false },
        ticks: { font: { size: 10 } },
        border: { display: false },
      },
    },
  };

  return (
    <div className="app-shell">
      <Sidebar />

      <main className="main-content">
        <div className="topbar">
          <div>
            <h1 className="page-title">Sessions</h1>
            <p className="page-sub">Historique complet des sessions</p>
          </div>
        </div>

        <div className="table-tile">
          <div className="table-toolbar">
            <div className="toolbar-left">
              <p className="tile-title">Toutes les sessions</p>

              <div className="pagesize-wrap">
                <span className="select-label">Afficher</span>

                <select
                  className="styled-select sm"
                  value={pageSize}
                  onChange={(e) =>
                    setPageSize(
                      e.target.value === "all" ? "all" : Number(e.target.value)
                    )
                  }
                >
                  <option value={10}>10</option>
                  <option value={20}>20</option>
                  <option value={50}>50</option>
                  <option value="all">Tous</option>
                </select>
              </div>
            </div>

            <div className="toolbar-controls">
              <div className="search-field">
                <span className="search-ico">
                  <IcoSearch />
                </span>

                <input
                  className="search-inp"
                  placeholder="Utilisateur…"
                  value={searchUser}
                  onChange={(e) => setSearchUser(e.target.value)}
                />

                {searchUser && (
                  <button
                    type="button"
                    className="search-clr"
                    onClick={() => setSearchUser("")}
                  >
                    <IcoClose />
                  </button>
                )}
              </div>

              <div className="search-field">
                <span className="search-ico">
                  <IcoSearch />
                </span>

                <input
                  className="search-inp"
                  placeholder="Produit…"
                  value={searchProduct}
                  onChange={(e) => setSearchProduct(e.target.value)}
                />

                {searchProduct && (
                  <button
                    type="button"
                    className="search-clr"
                    onClick={() => setSearchProduct("")}
                  >
                    <IcoClose />
                  </button>
                )}
              </div>

              <select
                className="styled-select sm"
                value={filterMode}
                onChange={(e) => setFilterMode(e.target.value)}
              >
                <option value="">Tous les modes</option>
                {availableModes.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>

              <select
                className="styled-select sm"
                value={filterDiff}
                onChange={(e) => setFilterDiff(e.target.value)}
              >
                <option value="">Toutes difficultés</option>
                {availableDiffs.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>

              {hasFilters && (
                <button
                  type="button"
                  className="btn-reset-filters"
                  onClick={() => {
                    setSearchUser("");
                    setSearchProduct("");
                    setFilterMode("");
                    setFilterDiff("");
                  }}
                >
                  ✕ Reset
                </button>
              )}

              <span className="result-badge">
                {sessions.length} / {filteredSessions.length}
              </span>

              <button type="button" className="btn-export" onClick={exportCSV}>
                ⬇ CSV
              </button>
            </div>
          </div>

          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Utilisateur</th>
                  <th>Produit</th>
                  <th>Mode</th>
                  <th>Difficulté</th>
                  <th>Score</th>
                  <th></th>
                </tr>
              </thead>

              <tbody>
                {sessions.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="td-empty">
                      Aucun résultat
                    </td>
                  </tr>
                ) : (
                  sessions.map((s) => (
                    <tr
                      key={s.id}
                      className="data-row"
                      onClick={() => openSession(s)}
                    >
                      <td className="td-date">
                        {s.started_at ? fmtDate(s.started_at) : "—"}
                      </td>

                      <td className="td-user">
                        {s.full_name || s.user_id || "—"}
                      </td>

                      <td className="td-product">{s.product_name || "—"}</td>

                      <td>
                        <Pill
                          variant={
                            isSimulation(s.mode)
                              ? "sim"
                              : isExpert(s.mode)
                              ? "expert"
                              : "neutral"
                          }
                        >
                          {isSimulation(s.mode)
                            ? "Simulation"
                            : isExpert(s.mode)
                            ? "Expert"
                            : s.mode || "—"}
                        </Pill>
                      </td>

                      <td>
                        <Pill variant="neutral">{s.difficulty || "—"}</Pill>
                      </td>

                      <td>
                        <ScoreBadge score={s.global_score} mode={s.mode} />
                      </td>

                      <td className="td-arrow">
                        <IcoChevron />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </main>

      {showPanel && (
        <>
          <div className="panel-overlay" onClick={() => setShowPanel(false)} />

          <aside className="detail-panel">
            <div className="dp-header">
              <div className="dp-header-meta">
                <span className="dp-eyebrow">Détail session</span>
                <h2 className="dp-product">{selSession?.product_name}</h2>

                <p className="dp-info">
                  {selSession?.started_at ? fmtDate(selSession.started_at) : ""} ·{" "}
                  {selSession?.user_id}

                  {selSession?.mode && (
                    <span
                      className={`dp-mode-badge ${
                        isSimulation(selSession.mode) ? "sim" : "expert"
                      }`}
                    >
                      {isSimulation(selSession.mode)
                        ? "Simulation"
                        : "Présentation"}
                    </span>
                  )}
                </p>
              </div>

              <button
                type="button"
                className="dp-close"
                onClick={() => setShowPanel(false)}
              >
                <IcoClose />
              </button>
            </div>

            <div className="dp-body">
              {score?.global_score && selSession && isSimulation(selSession.mode) && (
                <>
                  <div className="dp-score-row">
                    <div className={`dp-big-score score-${scoreClass(score.global_score)}`}>
                      {score.global_score}
                      <span>/10</span>
                    </div>

                    <div className="dp-score-minis">
                      <div className="dp-mini">
                        <span>Points forts</span>
                        <strong className="green">
                          {parseList(score.strengths).length}
                        </strong>
                      </div>

                      <div className="dp-mini">
                        <span>Points faibles</span>
                        <strong className="red">
                          {parseList(score.weaknesses).length}
                        </strong>
                      </div>
                    </div>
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
                      <p className="dp-block-label">Historique longitudinal</p>
                      <Line data={progressData} options={lineOpts} height={110} />
                    </div>
                  )}
                </>
              )}

              {selSession && isExpert(selSession.mode) && (
                <div className="dp-no-score">
                  <span>📋</span>
                  <p>Les sessions de présentation médicale ne génèrent pas de score.</p>
                </div>
              )}

              <div className="dp-sep">
                <span>Dialogue complet</span>
              </div>

              <div className="dp-messages">
                {dialogues.map((d) => (
                  <div
                    key={d.id}
                    className={`dp-msg ${
                      d.speaker === "ALIA" ? "dp-msg-alia" : "dp-msg-user"
                    }`}
                  >
                    <span className="dp-speaker">
                      {d.speaker === "ALIA" ? "🤖 ALIA" : `👤 ${d.speaker}`}
                    </span>
                    <p>{d.content}</p>
                  </div>
                ))}
              </div>
            </div>
          </aside>
        </>
      )}
    </div>
  );
}