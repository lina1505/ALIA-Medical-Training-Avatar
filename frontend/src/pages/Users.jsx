import React, { useEffect, useState, useMemo } from "react";
import Sidebar from "../components/Sidebar";
import "./Dashboard.css";

const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

const SPECIALITES = [
  "Cardiologie","Dermatologie","Neurologie","Pédiatrie","Psychiatrie","Psychologie",
  "Gastroentérologie","Endocrinologie","Pneumologie","Rhumatologie","Oncologie",
  "Gynécologie","Urologie","Ophtalmologie","ORL","Médecine générale",
];

const defaultForm = { full_name: "", email: "", password: "", role: "delegate", specialite: "" };

/* ── Icons ── */
const IcoSearch   = () => (<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ width:14,height:14 }}><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>);
const IcoPlus     = () => (<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ width:14,height:14 }}><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>);
const IcoTrash    = () => (<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" style={{ width:14,height:14 }}><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4h6v2"/></svg>);
const IcoUsers    = () => (<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><circle cx="9" cy="7" r="4"/><path d="M3 21v-2a4 4 0 014-4h4a4 4 0 014 4v2"/><circle cx="19" cy="11" r="2"/><path d="M21 21v-1a2 2 0 00-2-2h-1"/></svg>);
const IcoChevR    = () => (<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M9 18l6-6-6-6"/></svg>);
const IcoChevL    = () => (<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M15 18l-6-6 6-6"/></svg>);

/* ── Pagination ── */
function Pagination({ total, page, pageSize, onPage, onPageSize }) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const start = (page - 1) * pageSize + 1;
  const end   = Math.min(page * pageSize, total);
  const pages = useMemo(() => {
    const arr = [];
    if (totalPages <= 7) { for (let i = 1; i <= totalPages; i++) arr.push(i); }
    else {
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
        Affichage <strong>{total === 0 ? 0 : start}–{end}</strong> sur <strong>{total}</strong>
      </div>
      <div className="pagination-controls">
        <button className="page-btn" onClick={() => onPage(page - 1)} disabled={page === 1}><IcoChevL /></button>
        {pages.map((p, i) => p === "…"
          ? <span key={`e${i}`} className="page-ellipsis">…</span>
          : <button key={p} className={`page-btn ${p === page ? "active" : ""}`} onClick={() => onPage(p)}>{p}</button>
        )}
        <button className="page-btn" onClick={() => onPage(page + 1)} disabled={page === totalPages}><IcoChevR /></button>
      </div>
      <div className="pagination-pagesize">
        <span className="select-label">Par page</span>
        <select className="styled-select sm" value={pageSize} onChange={(e) => { onPageSize(Number(e.target.value)); onPage(1); }}>
          <option value={10}>10</option><option value={20}>20</option><option value={50}>50</option>
        </select>
      </div>
    </div>
  );
}

const initials = (name) => (name || "").split(" ").map((n) => n[0]).join("").toUpperCase().slice(0, 2);

export default function Users() {
  const [users, setUsers]           = useState([]);
  const [loading, setLoading]       = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [showModal, setShowModal]   = useState(false);
  const [form, setForm]             = useState(defaultForm);
  const [errors, setErrors]         = useState({});
  const [toast, setToast]           = useState(null);
  const [filterRole, setFilterRole] = useState("all");
  const [search, setSearch]         = useState("");
  const [deleteTarget, setDeleteTarget] = useState(null);

  /* pagination */
  const [page, setPage]         = useState(1);
  const [pageSize, setPageSize] = useState(10);

  useEffect(() => { fetchUsers(); }, []);

  const showToast = (msg, type) => {
    setToast({ msg, type });
    setTimeout(() => setToast(null), 3500);
  };

  const fetchUsers = async () => {
    setLoading(true);
    try {
      const res  = await fetch(`${API}/dashboard/users-list`);
      const data = await res.json();
      setUsers(data);
    } catch { showToast("Erreur de chargement des utilisateurs", "error"); }
    setLoading(false);
  };

  const validate = () => {
    const e = {};
    if (!form.full_name.trim()) e.full_name = "Nom requis";
    if (!form.email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email)) e.email = "Email invalide";
    if (!form.password || form.password.length < 6) e.password = "Mot de passe min. 6 caractères";
    if (form.role === "doctor" && !form.specialite) e.specialite = "Spécialité requise pour un médecin";
    setErrors(e);
    return Object.keys(e).length === 0;
  };

  const handleSubmit = async () => {
    if (!validate()) return;
    setSubmitting(true);
    try {
      const res = await fetch(`${API}/dashboard/users-create`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ full_name: form.full_name, email: form.email, password: form.password, role: form.role, specialite: form.role === "doctor" ? form.specialite : null }),
      });
      if (!res.ok) { const err = await res.json(); throw new Error(err.detail ?? "Erreur lors de la création"); }
      showToast(`${form.role === "delegate" ? "Délégué" : "Médecin"} ajouté avec succès`, "success");
      setShowModal(false); setForm(defaultForm); fetchUsers();
    } catch (err) { showToast(err?.message || "Erreur inconnue", "error"); }
    setSubmitting(false);
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      const res = await fetch(`${API}/dashboard/users-delete/${deleteTarget.auth_user_id}`, { method: "DELETE" });
      if (!res.ok) throw new Error("Erreur lors de la suppression");
      showToast("Utilisateur supprimé", "success"); fetchUsers();
    } catch { showToast("Erreur lors de la suppression", "error"); }
    setDeleteTarget(null);
  };

  const filtered = useMemo(() => {
    return users.filter((u) => {
      const matchRole   = filterRole === "all" || u.role === filterRole;
      const matchSearch = (u.full_name || "").toLowerCase().includes(search.toLowerCase()) || (u.specialite?.toLowerCase().includes(search.toLowerCase()) ?? false);
      return matchRole && matchSearch;
    });
  }, [users, filterRole, search]);

  useEffect(() => { setPage(1); }, [filterRole, search]);

  const paged = useMemo(() => {
    const start = (page - 1) * pageSize;
    return filtered.slice(start, start + pageSize);
  }, [filtered, page, pageSize]);

  const delegates = users.filter((u) => u.role === "delegate").length;
  const doctors   = users.filter((u) => u.role === "doctor").length;

  return (
    <div className="app-shell">
      <Sidebar />
      <main className="main-content">

        {/* ── TOPBAR ── */}
        <div className="topbar">
          <div>
            <h1 className="page-title">Utilisateurs</h1>
            <p className="page-sub">Gestion des délégués et médecins</p>
          </div>
          <div className="topbar-right">
            <button
              type="button"
              className="users-btn-primary"
              onClick={() => { setForm(defaultForm); setErrors({}); setShowModal(true); }}
            >
              <IcoPlus /> Ajouter un utilisateur
            </button>
          </div>
        </div>

        {/* ── Toast ── */}
        {toast && (
          <div className={`users-toast users-toast--${toast.type}`}>
            <span className="users-toast__icon">{toast.type === "success" ? "✓" : "✕"}</span>
            {toast.msg}
          </div>
        )}

        {/* ── KPI ── */}
        <div className="kpi-row" style={{ gridTemplateColumns:"repeat(3,1fr)" }}>
          <div className="kpi-tile kpi-blue" style={{ animationDelay:"0ms" }}>
            <div className="kpi-tile-icon"><IcoUsers /></div>
            <div className="kpi-tile-body"><p className="kpi-tile-label">Total utilisateurs</p><div className="kpi-tile-value">{users.length}</div></div>
          </div>
          <div className="kpi-tile kpi-indigo" style={{ animationDelay:"60ms" }}>
            <div className="kpi-tile-icon"><IcoUsers /></div>
            <div className="kpi-tile-body"><p className="kpi-tile-label">Délégués</p><div className="kpi-tile-value">{delegates}</div></div>
          </div>
          <div className="kpi-tile kpi-emerald" style={{ animationDelay:"120ms" }}>
            <div className="kpi-tile-icon"><IcoUsers /></div>
            <div className="kpi-tile-body"><p className="kpi-tile-label">Médecins</p><div className="kpi-tile-value">{doctors}</div></div>
          </div>
        </div>

        {/* ── USERS SECTION ── */}
        <div className="users-page" style={{ paddingTop:0 }}>

          {/* Filtres */}
          <div className="users-filters">
            <div className="users-search-wrap">
              <span className="users-search-icon"><IcoSearch /></span>
              <input
                className="users-search"
                placeholder="Rechercher par nom ou spécialité…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <div className="users-tabs">
              {["all","delegate","doctor"].map((r) => (
                <button
                  key={r} type="button"
                  className={`users-tab ${filterRole === r ? "users-tab--active" : ""}`}
                  onClick={() => setFilterRole(r)}
                >
                  {r === "all" ? "Tous" : r === "delegate" ? "Délégués" : "Médecins"}
                </button>
              ))}
            </div>
            <span className="result-badge">{filtered.length} résultat{filtered.length !== 1 ? "s" : ""}</span>
          </div>

          {/* Table */}
          <div className="users-table-wrap">
            {loading ? (
              <div className="users-loading"><div className="users-spinner" /><span>Chargement…</span></div>
            ) : filtered.length === 0 ? (
              <div className="users-empty">Aucun utilisateur trouvé</div>
            ) : (
              <>
                <table className="users-table">
                  <thead>
                    <tr>
                      <th>Utilisateur</th><th>Rôle</th><th>Spécialité</th><th>Statut</th><th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paged.map((u) => (
                      <tr key={u.id}>
                        <td>
                          <div className="users-user-cell">
                            <div className={`users-avatar users-avatar--${u.role}`}>{initials(u.full_name)}</div>
                            <div>
                              <div className="users-user-name">{u.full_name}</div>
                              <div style={{ fontSize:11, color:"var(--text-3)" }}>{u.email || ""}</div>
                            </div>
                          </div>
                        </td>
                        <td>
                          <span className={`users-badge users-badge--${u.role}`}>
                            {u.role === "delegate" ? "Délégué" : "Médecin"}
                          </span>
                        </td>
                        <td><span className="users-specialite">{u.specialite || "—"}</span></td>
                        <td>
                          <span className={`users-badge ${u.is_active ? "users-badge--active" : "users-badge--inactive"}`}>
                            {u.is_active ? "Actif" : "Inactif"}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="users-btn-delete"
                            onClick={() => setDeleteTarget(u)}
                            title="Supprimer"
                          >
                            <IcoTrash />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>

                <Pagination
                  total={filtered.length}
                  page={page}
                  pageSize={pageSize}
                  onPage={setPage}
                  onPageSize={setPageSize}
                />
              </>
            )}
          </div>
        </div>

        {/* ── MODAL CRÉATION ── */}
        {showModal && (
          <div className="users-modal-overlay" onClick={() => setShowModal(false)} style={{ position:"fixed", inset:0 }}>
            <div className="users-modal" onClick={(e) => e.stopPropagation()}>
              <div className="users-modal-header">
                <h2>Nouvel utilisateur</h2>
                <button type="button" className="users-modal-close" onClick={() => setShowModal(false)}>✕</button>
              </div>

              <div className="users-role-toggle">
                <button type="button" className={`users-role-btn ${form.role === "delegate" ? "active" : ""}`} onClick={() => setForm({ ...form, role: "delegate", specialite: "" })}>
                  👤 Délégué
                </button>
                <button type="button" className={`users-role-btn ${form.role === "doctor" ? "active" : ""}`} onClick={() => setForm({ ...form, role: "doctor" })}>
                  🩺 Médecin
                </button>
              </div>

              <div className="users-form">
                <div className="users-field">
                  <label>Nom complet *</label>
                  <input type="text" placeholder="Ex: Ahmed Ben Ali" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className={errors.full_name ? "input-error" : ""} />
                  {errors.full_name && <span className="field-error">{errors.full_name}</span>}
                </div>
                <div className="users-field">
                  <label>Email *</label>
                  <input type="email" placeholder="utilisateur@example.com" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className={errors.email ? "input-error" : ""} />
                  {errors.email && <span className="field-error">{errors.email}</span>}
                </div>
                <div className="users-field">
                  <label>Mot de passe *</label>
                  <input type="password" placeholder="Min. 6 caractères" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className={errors.password ? "input-error" : ""} />
                  {errors.password && <span className="field-error">{errors.password}</span>}
                </div>
                {form.role === "doctor" && (
                  <div className="users-field">
                    <label>Spécialité *</label>
                    <select value={form.specialite} onChange={(e) => setForm({ ...form, specialite: e.target.value })} className={errors.specialite ? "input-error" : ""}>
                      <option value="">Sélectionner une spécialité</option>
                      {SPECIALITES.map((s) => <option key={s} value={s}>{s}</option>)}
                    </select>
                    {errors.specialite && <span className="field-error">{errors.specialite}</span>}
                  </div>
                )}
              </div>

              <div className="users-modal-footer">
                <button type="button" className="users-btn-secondary" onClick={() => setShowModal(false)}>Annuler</button>
                <button type="button" className="users-btn-primary" onClick={handleSubmit} disabled={submitting}>
                  {submitting ? "Création…" : "Créer l'utilisateur"}
                </button>
              </div>
            </div>
          </div>
        )}

        {/* ── MODAL SUPPRESSION ── */}
        {deleteTarget && (
          <div className="users-modal-overlay" onClick={() => setDeleteTarget(null)} style={{ position:"fixed", inset:0 }}>
            <div className="users-modal users-modal--sm" onClick={(e) => e.stopPropagation()}>
              <div className="users-modal-header">
                <h2>Confirmer la suppression</h2>
              </div>
              <p className="users-confirm-text">
                Voulez-vous supprimer <strong>{deleteTarget.full_name}</strong> ? Cette action est irréversible.
              </p>
              <div className="users-modal-footer">
                <button type="button" className="users-btn-secondary" onClick={() => setDeleteTarget(null)}>Annuler</button>
                <button type="button" className="users-btn-danger" onClick={handleDelete}>Supprimer</button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}