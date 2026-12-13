import React, { useEffect, useState } from "react";
import { Line, Bar } from "react-chartjs-2";
import { Chart as ChartJS, registerables } from "chart.js";
import Sidebar from "../components/Sidebar";
import * as api from "../services/dashboard.service";
import "./Dashboard.css";

ChartJS.register(...registerables);

const scoreClass = (s) => {
  if (!s) return "gray";
  if (s >= 8) return "green";
  if (s >= 6) return "amber";
  return "red";
};

const getInitials = (label) => {
  if (!label) return "?";

  const parts = label.trim().split(" ");

  return parts.length >= 2
    ? (parts[0][0] + parts[1][0]).toUpperCase()
    : label.slice(0, 2).toUpperCase();
};

const formatItem = (item) => {
  if (typeof item === "string") return item;

  return (
    item?.commentaire ||
    item?.axe ||
    item?.["étape_VITAL"] ||
    JSON.stringify(item)
  );
};

export default function Delegates() {
  const [users, setUsers] = useState([]);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.getDelegates().then((r) => setUsers(r.data));
  }, []);

  const openDelegate = (userId) => {
    setSelected(userId);
    setLoading(true);
    setDetail(null);

    api.getDelegateDetail(userId).then((r) => {
      setDetail(r.data);
      setLoading(false);
    });
  };

  const selectedUser = users.find((u) => u.id === selected);

  const progressChartData =
    detail?.progression?.length > 0
      ? {
          labels: detail.progression.map((p) => p.date),
          datasets: [
            {
              label: "Score",
              data: detail.progression.map((p) => p.score),
              borderColor: "#2563eb",
              backgroundColor: "rgba(37,99,235,0.05)",
              fill: true,
              tension: 0.45,
              pointRadius: 4,
              pointBackgroundColor: "#2563eb",
            },
          ],
        }
      : null;

  const productsChartData =
    detail?.products?.length > 0
      ? {
          labels: detail.products.map((p) => p.product),
          datasets: [
            {
              data: detail.products.map((p) => p.count),
              backgroundColor: "#dbeafe",
              borderColor: "#2563eb",
              borderWidth: 1,
              borderRadius: 4,
              barThickness: 14,
            },
          ],
        }
      : null;

  const lineOpts = {
    plugins: { legend: { display: false } },
    scales: {
      y: {
        min: 0,
        max: 10,
        grid: { color: "#f1f5f9" },
        ticks: { font: { size: 11 }, color: "#94a3b8" },
        border: { display: false },
      },
      x: {
        grid: { display: false },
        ticks: { font: { size: 11 }, color: "#94a3b8" },
        border: { display: false },
      },
    },
  };

  const barOpts = {
    indexAxis: "y",
    plugins: { legend: { display: false } },
    scales: {
      x: {
        grid: { color: "#f1f5f9" },
        ticks: { font: { size: 11 }, color: "#94a3b8" },
        border: { display: false },
      },
      y: {
        grid: { display: false },
        ticks: { font: { size: 11 }, color: "#374151" },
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
            <h1 className="page-title">Délégués</h1>
            <p className="page-sub">Suivi individuel des performances</p>
          </div>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "320px 1fr",
            gap: 20,
            alignItems: "start",
          }}
        >
          <div
            style={{
              background: "#fff",
              borderRadius: 12,
              border: "1px solid #e2e8f0",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                padding: "18px 24px",
                borderBottom: "1px solid #f1f5f9",
              }}
            >
              <p
                style={{
                  fontSize: 14,
                  fontWeight: 600,
                  color: "#1e293b",
                }}
              >
                Utilisateurs
              </p>

              <p
                style={{
                  fontSize: 12,
                  color: "#94a3b8",
                  marginTop: 2,
                }}
              >
                {users.length} membres
              </p>
            </div>

            <div style={{ maxHeight: 560, overflowY: "auto" }}>
              {users.length === 0 && (
                <p
                  style={{
                    padding: 20,
                    color: "#94a3b8",
                    fontSize: 13,
                  }}
                >
                  Chargement...
                </p>
              )}

              {users.map((u) => {
                const isActive = selected === u.id;

                return (
                  <div
                    key={u.id}
                    onClick={() => openDelegate(u.id)}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 14,
                      padding: "12px 24px",
                      cursor: "pointer",
                      background: isActive ? "#f0f7ff" : "#fff",
                      borderLeft: isActive
                        ? "3px solid #2563eb"
                        : "3px solid transparent",
                      transition: "all 0.15s",
                      borderBottom: "1px solid #f8fafc",
                    }}
                  >
                    <div
                      style={{
                        width: 40,
                        height: 40,
                        borderRadius: "50%",
                        background: isActive ? "#dbeafe" : "#f1f5f9",
                        color: isActive ? "#2563eb" : "#64748b",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        fontSize: 13,
                        fontWeight: 600,
                        flexShrink: 0,
                        border: isActive
                          ? "1.5px solid #bfdbfe"
                          : "1.5px solid #e2e8f0",
                      }}
                    >
                      {getInitials(u.label)}
                    </div>

                    <div style={{ overflow: "hidden" }}>
                      <p
                        style={{
                          fontSize: 13,
                          fontWeight: isActive ? 600 : 400,
                          color: isActive ? "#1d4ed8" : "#1e293b",
                          whiteSpace: "nowrap",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                        }}
                      >
                        {u.label}
                      </p>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div>
            {!selected && !loading && (
              <div
                style={{
                  background: "#fff",
                  borderRadius: 12,
                  border: "1px solid #e2e8f0",
                  textAlign: "center",
                  padding: "60px 40px",
                  color: "#94a3b8",
                }}
              >
                <div style={{ fontSize: 48, marginBottom: 12 }}>👤</div>

                <p
                  style={{
                    fontSize: 15,
                    fontWeight: 500,
                    color: "#64748b",
                  }}
                >
                  Sélectionnez un délégué
                </p>

                <p style={{ fontSize: 13, marginTop: 4 }}>
                  Cliquez sur un utilisateur pour voir sa fiche
                </p>
              </div>
            )}

            {loading && (
              <div
                style={{
                  background: "#fff",
                  borderRadius: 12,
                  border: "1px solid #e2e8f0",
                  textAlign: "center",
                  padding: 60,
                  color: "#94a3b8",
                }}
              >
                <p>Chargement...</p>
              </div>
            )}

            {detail && !loading && (
              <>
                <div
                  style={{
                    background: "#fff",
                    borderRadius: 12,
                    border: "1px solid #e2e8f0",
                    padding: "24px 28px",
                    marginBottom: 16,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 20,
                    }}
                  >
                    <div
                      style={{
                        width: 64,
                        height: 64,
                        borderRadius: "50%",
                        background: "#f1f5f9",
                        color: "#475569",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        fontSize: 22,
                        fontWeight: 700,
                        flexShrink: 0,
                        border: "2px solid #e2e8f0",
                      }}
                    >
                      {getInitials(selectedUser?.label || "")}
                    </div>

                    <div style={{ flex: 1 }}>
                      <h2
                        style={{
                          fontSize: 20,
                          fontWeight: 700,
                          color: "#0f172a",
                          marginBottom: 6,
                        }}
                      >
                        {selectedUser?.label || detail.user_id}
                      </h2>

                      <div
                        style={{
                          display: "flex",
                          gap: 6,
                          flexWrap: "wrap",
                        }}
                      >
                        {detail.difficulties.map((d) => (
                          <span
                            key={d}
                            style={{
                              fontSize: 11,
                              padding: "2px 10px",
                              borderRadius: 20,
                              background: "#f1f5f9",
                              color: "#475569",
                              border: "1px solid #e2e8f0",
                              fontWeight: 500,
                            }}
                          >
                            {d}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div
                      style={{
                        display: "flex",
                        gap: 0,
                        border: "1px solid #e2e8f0",
                        borderRadius: 10,
                        overflow: "hidden",
                      }}
                    >
                      {[
                        { label: "Sessions", value: detail.total_sessions },
                        {
                          label: "Score moyen",
                          value: detail.average_score
                            ? `${detail.average_score}/10`
                            : "—",
                        },
                        {
                          label: "Produits",
                          value: detail.products.length,
                        },
                      ].map((kpi, i) => (
                        <div
                          key={i}
                          style={{
                            padding: "14px 24px",
                            textAlign: "center",
                            borderRight: i < 2 ? "1px solid #e2e8f0" : "none",
                            minWidth: 100,
                          }}
                        >
                          <p
                            style={{
                              fontSize: 11,
                              color: "#94a3b8",
                              textTransform: "uppercase",
                              letterSpacing: "0.5px",
                              marginBottom: 4,
                            }}
                          >
                            {kpi.label}
                          </p>

                          <p
                            style={{
                              fontSize: 22,
                              fontWeight: 700,
                              color: "#0f172a",
                            }}
                          >
                            {kpi.value}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {progressChartData && (
                  <div
                    style={{
                      background: "#fff",
                      borderRadius: 12,
                      border: "1px solid #e2e8f0",
                      padding: "20px 24px",
                      marginBottom: 16,
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        marginBottom: 16,
                      }}
                    >
                      <p
                        style={{
                          fontSize: 14,
                          fontWeight: 600,
                          color: "#1e293b",
                        }}
                      >
                        📈 Progression longitudinale
                      </p>

                      <span style={{ fontSize: 12, color: "#94a3b8" }}>
                        Évolution du score dans le temps
                      </span>
                    </div>

                    <Line data={progressChartData} options={lineOpts} height={90} />
                  </div>
                )}

                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "1fr 1fr",
                    gap: 16,
                    marginBottom: 16,
                  }}
                >
                  {[
                    {
                      title: "✅ Points forts récurrents",
                      items: detail.top_strengths || [],
                      dot: "#22c55e",
                    },
                    {
                      title: "⚠️ Points faibles récurrents",
                      items: detail.top_weaknesses || [],
                      dot: "#ef4444",
                    },
                  ].map((block, i) => (
                    <div
                      key={i}
                      style={{
                        background: "#fff",
                        borderRadius: 12,
                        border: "1px solid #e2e8f0",
                        padding: 20,
                      }}
                    >
                      <p
                        style={{
                          fontSize: 13,
                          fontWeight: 600,
                          color: "#1e293b",
                          marginBottom: 14,
                        }}
                      >
                        {block.title}
                      </p>

                      {block.items.length === 0 ? (
                        <p style={{ color: "#94a3b8", fontSize: 13 }}>
                          Aucune donnée
                        </p>
                      ) : (
                        block.items.map((s, j) => (
                          <div
                            key={j}
                            style={{
                              display: "flex",
                              gap: 10,
                              marginBottom: 10,
                              alignItems: "flex-start",
                            }}
                          >
                            <span
                              style={{
                                width: 6,
                                height: 6,
                                borderRadius: "50%",
                                background: block.dot,
                                marginTop: 6,
                                flexShrink: 0,
                              }}
                            />

                            <p
                              style={{
                                fontSize: 13,
                                lineHeight: 1.5,
                                color: "#374151",
                              }}
                            >
                              {formatItem(s)}
                            </p>
                          </div>
                        ))
                      )}
                    </div>
                  ))}
                </div>

                {productsChartData && (
                  <div
                    style={{
                      background: "#fff",
                      borderRadius: 12,
                      border: "1px solid #e2e8f0",
                      padding: "20px 24px",
                      marginBottom: 16,
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        marginBottom: 16,
                      }}
                    >
                      <p
                        style={{
                          fontSize: 14,
                          fontWeight: 600,
                          color: "#1e293b",
                        }}
                      >
                        📦 Produits travaillés
                      </p>

                      <span style={{ fontSize: 12, color: "#94a3b8" }}>
                        Nombre de sessions par produit
                      </span>
                    </div>

                    <Bar data={productsChartData} options={barOpts} height={100} />
                  </div>
                )}

                <div
                  style={{
                    background: "#fff",
                    borderRadius: 12,
                    border: "1px solid #e2e8f0",
                    padding: "20px 24px",
                  }}
                >
                  <p
                    style={{
                      fontSize: 14,
                      fontWeight: 600,
                      color: "#1e293b",
                      marginBottom: 16,
                    }}
                  >
                    🕐 Timeline des sessions
                  </p>

                  {detail.progression.length === 0 ? (
                    <p style={{ color: "#94a3b8", fontSize: 13 }}>
                      Aucune session scorée
                    </p>
                  ) : (
                    detail.progression.map((p, i) => (
                      <div
                        key={i}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: 14,
                          padding: "10px 0",
                          borderBottom: "1px solid #f8fafc",
                        }}
                      >
                        <span
                          style={{
                            fontSize: 12,
                            color: "#94a3b8",
                            width: 80,
                            flexShrink: 0,
                          }}
                        >
                          {p.date}
                        </span>

                        <span
                          style={{
                            fontSize: 13,
                            flex: 1,
                            color: "#1e293b",
                            fontWeight: 500,
                          }}
                        >
                          {p.product}
                        </span>

                        <span
                          style={{
                            fontSize: 11,
                            padding: "2px 10px",
                            borderRadius: 20,
                            background: "#f1f5f9",
                            color: "#475569",
                            border: "1px solid #e2e8f0",
                          }}
                        >
                          {p.difficulty}
                        </span>

                        <span className={`score-badge score-${scoreClass(p.score)}`}>
                          {p.score}/10
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}