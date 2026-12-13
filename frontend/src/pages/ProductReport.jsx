import React, { useEffect, useMemo, useState } from "react";
import axios from "axios";
import jsPDF from "jspdf";
import autoTable from "jspdf-autotable";
import "./Dashboard.css";
import "./ProductReport.css";
import Sidebar from "../components/Sidebar";

const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

const IcoPdf = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z" />
    <polyline points="14 2 14 8 20 8" />
  </svg>
);

const getToken = () => {
  return (
    localStorage.getItem("token") ||
    localStorage.getItem("access_token") ||
    localStorage.getItem("accessToken") ||
    localStorage.getItem("jwt") ||
    ""
  );
};

const normalizeProduct = (p) => {
  return {
    id: p.id || p.product_id || p.product_key || p.name || p.product,
    name: p.name || p.product || "Produit inconnu",
    product_key: p.product_key || "",
    gamme: p.gamme || "—",
    medical_domains: Array.isArray(p.medical_domains)
      ? p.medical_domains
      : p.medical_domains
      ? [p.medical_domains]
      : [],
    image_url: p.image_url || "",
    image_file_name: p.image_file_name || "",
    is_active: p.is_active === undefined || p.is_active === null ? true : Boolean(p.is_active),
    created_at: p.created_at || null,
  };
};

export default function ProductReport() {
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  const [search, setSearch] = useState("");
  const [filterGamme, setFilterGamme] = useState("");
  const [filterDomain, setFilterDomain] = useState("");
  const [filterActive, setFilterActive] = useState("");

  useEffect(() => {
    let mounted = true;

    const fetchProducts = async () => {
      try {
        setLoading(true);
        setLoadError("");

        const token = getToken();

        const response = await axios.get(`${API}/products/`, {
          headers: token
            ? {
                Authorization: `Bearer ${token}`,
              }
            : {},
        });

        const data = Array.isArray(response.data) ? response.data : [];

        if (mounted) {
          setProducts(data.map(normalizeProduct));
        }
      } catch (error) {
        console.error("Erreur chargement produits:", error);

        if (mounted) {
          setProducts([]);
          setLoadError(
            error?.response?.status === 401 || error?.response?.status === 403
              ? "Accès refusé : token manquant ou expiré."
              : "Impossible de charger les produits."
          );
        }
      } finally {
        if (mounted) {
          setLoading(false);
        }
      }
    };

    fetchProducts();

    return () => {
      mounted = false;
    };
  }, []);

  const gammes = useMemo(() => {
    return [...new Set(products.map((p) => p.gamme).filter((g) => g && g !== "—"))].sort();
  }, [products]);

  const allDomains = useMemo(() => {
    const set = new Set();

    products.forEach((p) => {
      (p.medical_domains || []).forEach((d) => {
        if (d) set.add(d);
      });
    });

    return [...set].sort();
  }, [products]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();

    return products.filter((p) => {
      const name = p.name || "";
      const key = p.product_key || "";

      const matchSearch =
        !q ||
        name.toLowerCase().includes(q) ||
        key.toLowerCase().includes(q);

      const matchGamme = !filterGamme || p.gamme === filterGamme;

      const matchDomain =
        !filterDomain || (p.medical_domains || []).includes(filterDomain);

      const matchActive =
        filterActive === ""
          ? true
          : filterActive === "active"
          ? p.is_active
          : !p.is_active;

      return matchSearch && matchGamme && matchDomain && matchActive;
    });
  }, [products, search, filterGamme, filterDomain, filterActive]);

  const totalProducts = filtered.length;
  const activeCount = filtered.filter((p) => p.is_active).length;

  const uniqueGammes = useMemo(() => {
    return [...new Set(filtered.map((p) => p.gamme).filter((g) => g && g !== "—"))].length;
  }, [filtered]);

  const uniqueDomains = useMemo(() => {
    const s = new Set();

    filtered.forEach((p) => {
      (p.medical_domains || []).forEach((d) => {
        if (d) s.add(d);
      });
    });

    return s.size;
  }, [filtered]);

  const exportPDF = () => {
    const doc = new jsPDF();

    doc.setFillColor(10, 22, 40);
    doc.rect(0, 0, 210, 28, "F");

    doc.setTextColor(255, 255, 255);
    doc.setFontSize(16);
    doc.setFont("helvetica", "bold");
    doc.text("VITAL SA — ALIA Platform", 14, 12);

    doc.setFontSize(10);
    doc.setFont("helvetica", "normal");
    doc.text("Rapport catalogue produits", 14, 20);
    doc.text(`Généré le ${new Date().toLocaleDateString("fr-FR")}`, 148, 20);

    autoTable(doc, {
      startY: 36,
      head: [["Produit", "Gamme", "Domaines médicaux", "Statut"]],
      body: filtered.map((p) => [
        p.name || "—",
        p.gamme || "—",
        (p.medical_domains || []).join(", ") || "—",
        p.is_active ? "Actif" : "Inactif",
      ]),
      headStyles: {
        fillColor: [10, 22, 40],
        fontSize: 8,
        fontStyle: "bold",
      },
      bodyStyles: {
        fontSize: 8,
      },
      alternateRowStyles: {
        fillColor: [248, 250, 252],
      },
      columnStyles: {
        0: { cellWidth: 60 },
      },
    });

    doc.save(`catalogue_produits_${new Date().toISOString().slice(0, 10)}.pdf`);
  };

  const exportCSV = () => {
    const headers = ["Produit", "Product key", "Gamme", "Domaines médicaux", "Statut", "Créé le"];

    const rows = filtered.map((p) => [
      p.name || "—",
      p.product_key || "—",
      p.gamme || "—",
      (p.medical_domains || []).join(" | ") || "—",
      p.is_active ? "Actif" : "Inactif",
      p.created_at ? new Date(p.created_at).toLocaleDateString("fr-FR") : "—",
    ]);

    const escapeCSV = (value) => {
      const str = String(value ?? "");
      if (str.includes(",") || str.includes('"') || str.includes("\n")) {
        return `"${str.replace(/"/g, '""')}"`;
      }
      return str;
    };

    const csv = [headers, ...rows]
      .map((row) => row.map(escapeCSV).join(","))
      .join("\n");

    const blob = new Blob(["\ufeff" + csv], {
      type: "text/csv;charset=utf-8;",
    });

    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");

    a.href = url;
    a.download = `catalogue_produits_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();

    URL.revokeObjectURL(url);
  };

  return (
    <div className="app-shell">
      <Sidebar />

      <main className="main-content">
        <div className="topbar">
          <div>
            <h1 className="page-title">Catalogue produits</h1>
            <p className="page-sub">
              Vue d'ensemble · {filtered.length} produit
              {filtered.length !== 1 ? "s" : ""}
            </p>
          </div>

          <div className="topbar-right" style={{ gap: 10 }}>
            <button
              className="btn-export-pdf"
              onClick={exportPDF}
              disabled={loading || filtered.length === 0}
            >
              <IcoPdf /> PDF
            </button>

            <button
              className="btn-export"
              onClick={exportCSV}
              disabled={loading || filtered.length === 0}
            >
              ⬇ CSV
            </button>
          </div>
        </div>

        <div className="kpi-row" style={{ gridTemplateColumns: "repeat(4,1fr)" }}>
          {[
            { label: "Produits", value: totalProducts },
            { label: "Actifs", value: activeCount },
            { label: "Gammes", value: uniqueGammes },
            { label: "Domaines médicaux", value: uniqueDomains },
          ].map((k, i) => (
            <div className="kpi-tile kpi-blue" key={i}>
              <div className="kpi-tile-body">
                <p className="kpi-tile-label">{k.label}</p>
                <div className="kpi-tile-value">
                  {loading ? <span className="skel" /> : k.value}
                </div>
              </div>
            </div>
          ))}
        </div>

        <div className="table-tile" style={{ margin: "0 32px" }}>
          <div className="table-toolbar">
            <p className="tile-title">Détail par produit</p>

            <div className="toolbar-controls">
              <div className="search-field">
                <input
                  id="product-search"
                  name="product-search"
                  className="search-inp"
                  placeholder="Rechercher un produit…"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>

              <select
                id="filter-gamme"
                name="filter-gamme"
                className="styled-select sm"
                value={filterGamme}
                onChange={(e) => setFilterGamme(e.target.value)}
              >
                <option value="">Toutes les gammes</option>
                {gammes.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>

              <select
                id="filter-domain"
                name="filter-domain"
                className="styled-select sm"
                value={filterDomain}
                onChange={(e) => setFilterDomain(e.target.value)}
              >
                <option value="">Tous les domaines</option>
                {allDomains.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>

              <select
                id="filter-active"
                name="filter-active"
                className="styled-select sm"
                value={filterActive}
                onChange={(e) => setFilterActive(e.target.value)}
              >
                <option value="">Tous les statuts</option>
                <option value="active">Actifs</option>
                <option value="inactive">Inactifs</option>
              </select>
            </div>
          </div>

          {loadError && (
            <div
              style={{
                margin: "0 18px 14px",
                padding: "12px 14px",
                borderRadius: 12,
                background: "#fef2f2",
                border: "1px solid #fecaca",
                color: "#991b1b",
                fontSize: 13,
                fontWeight: 600,
              }}
            >
              {loadError}
            </div>
          )}

          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Produit</th>
                  <th>Gamme</th>
                  <th>Domaines médicaux</th>
                  <th>Statut</th>
                  <th>Créé le</th>
                </tr>
              </thead>

              <tbody>
                {loading ? (
                  <tr>
                    <td colSpan={6} className="td-empty">
                      Chargement…
                    </td>
                  </tr>
                ) : filtered.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="td-empty">
                      Aucun produit
                    </td>
                  </tr>
                ) : (
                  filtered.map((p, i) => (
                    <tr key={p.id || `${p.name}-${i}`} className="data-row">
                      <td className="td-rank">#{i + 1}</td>

                      <td className="td-product-name">
                        <div
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: 10,
                          }}
                        >
                          {p.image_url ? (
                            <img
                              src={p.image_url}
                              alt={p.name}
                              loading="lazy"
                              onError={(e) => {
                                e.currentTarget.style.display = "none";
                              }}
                              style={{
                                width: 34,
                                height: 34,
                                objectFit: "contain",
                                borderRadius: 6,
                                background: "#f8fafc",
                                border: "1px solid #e2e8f0",
                              }}
                            />
                          ) : (
                            <div
                              style={{
                                width: 34,
                                height: 34,
                                borderRadius: 6,
                                background: "#f1f5f9",
                                border: "1px solid #e2e8f0",
                                display: "flex",
                                alignItems: "center",
                                justifyContent: "center",
                                color: "#94a3b8",
                                fontSize: 13,
                                fontWeight: 700,
                              }}
                            >
                              —
                            </div>
                          )}

                          <div>
                            <div>{p.name}</div>
                            {p.product_key && (
                              <div
                                style={{
                                  fontSize: 11,
                                  color: "#94a3b8",
                                  marginTop: 2,
                                  fontWeight: 500,
                                }}
                              >
                                {p.product_key}
                              </div>
                            )}
                          </div>
                        </div>
                      </td>

                      <td>
                        <span className="gamme-badge">{p.gamme || "—"}</span>
                      </td>

                      <td>
                        <div
                          style={{
                            display: "flex",
                            flexWrap: "wrap",
                            gap: 4,
                          }}
                        >
                          {(p.medical_domains || []).length > 0 ? (
                            p.medical_domains.map((d) => (
                              <span
                                key={d}
                                style={{
                                  fontSize: 11,
                                  padding: "2px 7px",
                                  borderRadius: 10,
                                  background: "#eff6ff",
                                  color: "#1d4ed8",
                                  border: "1px solid #bfdbfe",
                                  whiteSpace: "nowrap",
                                }}
                              >
                                {d}
                              </span>
                            ))
                          ) : (
                            <span style={{ color: "#94a3b8", fontSize: 12 }}>
                              —
                            </span>
                          )}
                        </div>
                      </td>

                      <td>
                        <span
                          className={`score-badge ${
                            p.is_active ? "score-green" : "score-gray"
                          }`}
                        >
                          {p.is_active ? "Actif" : "Inactif"}
                        </span>
                      </td>

                      <td style={{ color: "#64748b", fontSize: 12 }}>
                        {p.created_at
                          ? new Date(p.created_at).toLocaleDateString("fr-FR")
                          : "—"}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div style={{ height: 32 }} />
      </main>
    </div>
  );
}