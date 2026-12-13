import React, { useEffect, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { getStoredUser, logoutAliaUser } from "../api/aliaApi";

const IcoGrid = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <rect x="3" y="3" width="7" height="7" rx="1" />
    <rect x="14" y="3" width="7" height="7" rx="1" />
    <rect x="3" y="14" width="7" height="7" rx="1" />
    <rect x="14" y="14" width="7" height="7" rx="1" />
  </svg>
);

const IcoActivity = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
  </svg>
);

const IcoUsers = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <circle cx="9" cy="7" r="4" />
    <path d="M3 21v-2a4 4 0 014-4h4a4 4 0 014 4v2" />
    <circle cx="19" cy="11" r="2" />
    <path d="M21 21v-1a2 2 0 00-2-2h-1" />
  </svg>
);

const IcoReport = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z" />
    <polyline points="14 2 14 8 20 8" />
    <line x1="16" y1="13" x2="8" y2="13" />
    <line x1="16" y1="17" x2="8" y2="17" />
  </svg>
);

const IcoUserPlus = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
    <circle cx="9" cy="7" r="4" />
    <line x1="19" y1="8" x2="19" y2="14" />
    <line x1="22" y1="11" x2="16" y2="11" />
  </svg>
);

const navItems = [
  { path: "/dashboard", label: "Dashboard", icon: <IcoGrid /> },
  { path: "/sessions", label: "Sessions", icon: <IcoActivity /> },
  { path: "/delegates", label: "Délégués", icon: <IcoUsers /> },
  { path: "/users", label: "Utilisateurs", icon: <IcoUserPlus /> },
  { path: "/reports/products", label: "Par produit", icon: <IcoReport /> },
];

function getRoleLabel(role) {
  if (role === "delegate") return "Délégué";
  if (role === "doctor") return "Médecin";
  if (role === "admin") return "Admin";
  return "Utilisateur";
}

function getUserDisplayName(user) {
  return (
    user?.full_name ||
    user?.name ||
    user?.username ||
    user?.user_metadata?.full_name ||
    [user?.first_name, user?.last_name].filter(Boolean).join(" ") ||
    user?.email ||
    "Utilisateur"
  );
}

export default function Sidebar() {
  const navigate = useNavigate();
  const location = useLocation();
  const [user, setUser] = useState(() => getStoredUser());

  const refreshSidebarUser = () => {
    setUser(getStoredUser());
  };

  useEffect(() => {
    refreshSidebarUser();
  }, [location.pathname]);

  useEffect(() => {
    const onStorage = (event) => {
      if (!event.key || event.key === "alia_user" || event.key === "access_token") {
        refreshSidebarUser();
      }
    };

    const onFocus = () => {
      refreshSidebarUser();
    };

    window.addEventListener("storage", onStorage);
    window.addEventListener("focus", onFocus);

    return () => {
      window.removeEventListener("storage", onStorage);
      window.removeEventListener("focus", onFocus);
    };
  }, []);

  const isActive = (path) => location.pathname === path;

  const handleLogout = () => {
    logoutAliaUser();
    setUser(null);
    navigate("/");
  };

  return (
    <aside className="sidebar">
      <button
        type="button"
        className="sidebar-logo"
        onClick={() => navigate("/dashboard")}
        style={{
          background: "transparent",
          border: "none",
          width: "100%",
          textAlign: "left",
          cursor: "pointer",
          padding: "12px 16px",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <img
            src="/logoDelexa.png"
            alt="Delexa"
            style={{ height: 36, objectFit: "contain", flexShrink: 0 }}
          />
          <div>
            <div style={{ fontSize: 14, fontWeight: 700, color: "#e2e8f0", lineHeight: 1.2 }}>ALIA</div>
            <div style={{ fontSize: 11, color: "#94a3b8", letterSpacing: "0.04em" }}>Dashboard</div>
          </div>
        </div>
      </button>

      <nav className="sidebar-nav">
        <div className="nav-section-label">Analytics</div>

        {navItems.slice(0, 4).map((item) => (
          <button
            key={item.path}
            type="button"
            className={`nav-item ${isActive(item.path) ? "active" : ""}`}
            onClick={() => navigate(item.path)}
            style={{
              background: "transparent",
              border: "none",
              width: "100%",
              textAlign: "left",
            }}
          >
            <span className="nav-icon">{item.icon}</span>
            <span>{item.label}</span>
          </button>
        ))}

        <div className="nav-section-label">Rapports</div>

        {navItems.slice(4).map((item) => (
          <button
            key={item.path}
            type="button"
            className={`nav-item ${isActive(item.path) ? "active" : ""}`}
            onClick={() => navigate(item.path)}
            style={{
              background: "transparent",
              border: "none",
              width: "100%",
              textAlign: "left",
            }}
          >
            <span className="nav-icon">{item.icon}</span>
            <span>{item.label}</span>
          </button>
        ))}
      </nav>

      <div className="sidebar-footer">
        {user && (
          <div style={{ padding: "12px 16px", borderTop: "1px solid rgba(255,255,255,0.1)" }}>
            <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 2 }}>
              {getRoleLabel(user.role)}
            </div>
            <div style={{ fontSize: 13, color: "#e2e8f0", fontWeight: 500 }}>
              {getUserDisplayName(user)}
            </div>
            <button
              type="button"
              onClick={handleLogout}
              style={{ fontSize: 11, color: "#ef4444", background: "none", border: "none", cursor: "pointer", marginTop: 6, padding: 0 }}
            >
              Se déconnecter
            </button>
          </div>
        )}
        <div className="sidebar-version">v2.4.1</div>
      </div>
    </aside>
  );
}
