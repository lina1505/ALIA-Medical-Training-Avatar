import React, { useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";

import {
  faEnvelope,
  faLock,
  faArrowRight,
  faArrowLeft,
  faUserDoctor,
  faBriefcase,
  faEye,
  faEyeSlash,
  faCheckCircle,
  faBuildingShield,
  faUserShield,
} from "@fortawesome/free-solid-svg-icons";

import { loginAliaUser } from "../api/aliaApi";
import "./LoginPage.css";

function LoginAliaVisual() {
  return (
    <div className="login-alia-visual" aria-label="ALIA assistant médical IA">
      <div className="login-alia-glow" />
      <div className="login-alia-ring login-alia-ring-one" />
      <div className="login-alia-ring login-alia-ring-two" />

      <div className="login-alia-stack">
        <img
          src="/assets/8.png"
          alt="ALIA assistant médical IA"
          className="login-alia-image login-alia-neutral"
          draggable="false"
        />

        <img
          src="/assets/9.png"
          alt=""
          aria-hidden="true"
          className="login-alia-image login-alia-smile"
          draggable="false"
        />
      </div>
    </div>
  );
}

const LoginPage = () => {
  const { role } = useParams();
  const navigate = useNavigate();

  const allowedRoles = ["delegate", "doctor", "admin"];
  const currentRole = allowedRoles.includes(role) ? role : "delegate";
  const [adminMode, setAdminMode] = useState(currentRole === "admin");
  const selectedRole = adminMode ? "admin" : currentRole;

  const [formData, setFormData] = useState({
    email: "",
    password: "",
    rememberMe: false,
  });

  const [errors, setErrors] = useState({});
  const [globalError, setGlobalError] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [focusedField, setFocusedField] = useState(null);

  const validateForm = () => {
    const newErrors = {};

    if (!formData.email) newErrors.email = "Email requis";
    else if (!formData.email.includes("@")) {
      newErrors.email = "Adresse email invalide";
    }

    if (!formData.password) newErrors.password = "Mot de passe requis";
    else if (formData.password.length < 4) {
      newErrors.password = "Minimum 4 caractères";
    }

    return newErrors;
  };

  const handleChange = (e) => {
    const { name, value, type, checked } = e.target;

    setFormData((previous) => ({
      ...previous,
      [name]: type === "checkbox" ? checked : value,
    }));

    if (errors[name]) {
      setErrors((previous) => ({ ...previous, [name]: "" }));
    }

    if (globalError) setGlobalError("");
  };

  const redirectByRole = (userRole) => {
    if (userRole === "doctor") {
      navigate("/catalogue-produits");
      return;
    }

    if (userRole === "admin") {
      navigate("/dashboard");
      return;
    }

    navigate("/delegate-dashboard");
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    const newErrors = validateForm();

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setIsLoading(true);
    setGlobalError("");

    try {
      const data = await loginAliaUser(
        formData.email.trim(),
        formData.password
      );

      const userRole = data?.user?.role;

      if (!userRole) {
        setGlobalError("Rôle utilisateur introuvable.");
        setIsLoading(false);
        return;
      }

      if (userRole !== selectedRole) {
        setGlobalError(
          `Ce compte est associé au rôle "${userRole}". Veuillez choisir le bon espace.`
        );
        setIsLoading(false);
        return;
      }

      redirectByRole(userRole);
    } catch (error) {
      setGlobalError(error.message || "Connexion impossible.");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <main className="login-page">
      <section className="login-container">
        <div className="login-left">
          <div className="login-light login-light-one" />
          <div className="login-light login-light-two" />

          <Link to="/" className="back-link">
            <FontAwesomeIcon icon={faArrowLeft} />
            Retour à l’accueil
          </Link>

          <div className="login-form-wrapper">
            <div className="welcome-section">
              <div className="welcome-badge">
                <FontAwesomeIcon icon={faBuildingShield} />
                <span>Accès entreprise sécurisé</span>
              </div>

              <h1>
                {adminMode ? (
                  <>Connexion <span className="gradient-text">administrateur</span></>
                ) : (
                  <>Connexion à <span className="gradient-text">ALIA</span></>
                )}
              </h1>

              <p>
                {adminMode
                  ? "Accès réservé à l’administration de la plateforme."
                  : "Accédez à votre espace privé de simulation médicale."}
              </p>
            </div>

            {!adminMode && (
              <>
                <div className="role-selector-enhanced">
                  <Link
                    to="/login/doctor"
                    className={`role-card ${
                      selectedRole === "doctor" ? "active" : ""
                    }`}
                  >
                    <div className="role-card-icon">
                      <FontAwesomeIcon icon={faUserDoctor} />
                    </div>

                    <div className="role-card-info">
                      <span className="role-title">Médecin</span>
                      <span className="role-desc">Professionnel de santé</span>
                    </div>

                    {selectedRole === "doctor" && (
                      <div className="active-check">
                        <FontAwesomeIcon icon={faCheckCircle} />
                      </div>
                    )}
                  </Link>

                  <Link
                    to="/login/delegate"
                    className={`role-card ${
                      selectedRole === "delegate" ? "active" : ""
                    }`}
                  >
                    <div className="role-card-icon delegate">
                      <FontAwesomeIcon icon={faBriefcase} />
                    </div>

                    <div className="role-card-info">
                      <span className="role-title">Délégué</span>
                      <span className="role-desc">Représentant médical</span>
                    </div>

                    {selectedRole === "delegate" && (
                      <div className="active-check">
                        <FontAwesomeIcon icon={faCheckCircle} />
                      </div>
                    )}
                  </Link>
                </div>

                <button
                  type="button"
                  className="admin-access-link"
                  onClick={() => {
                    setAdminMode(true);
                    setGlobalError("");
                    setErrors({});
                  }}
                >
                  Accès admin
                </button>
              </>
            )}

            {adminMode && (
              <div className="admin-mode-panel">
                <div className="admin-mode-icon">
                  <FontAwesomeIcon icon={faUserShield} />
                </div>
                <div>
                  <span>Mode administrateur</span>
                  <strong>Connectez-vous avec un compte admin.</strong>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setAdminMode(false);
                    setGlobalError("");
                    setErrors({});
                    navigate("/login/delegate");
                  }}
                >
                  Retour aux accès utilisateur
                </button>
              </div>
            )}

            {globalError && (
              <div className="login-global-error">{globalError}</div>
            )}

            <form onSubmit={handleSubmit} className="login-form-enhanced">
              <div className="input-group-enhanced">
                <label htmlFor="email">
                  <FontAwesomeIcon icon={faEnvelope} />
                  Adresse email
                </label>

                <div
                  className={`input-field-enhanced ${
                    focusedField === "email" ? "focused" : ""
                  } ${errors.email ? "error" : ""}`}
                >
                  <input
                    id="email"
                    type="email"
                    name="email"
                    value={formData.email}
                    onChange={handleChange}
                    onFocus={() => setFocusedField("email")}
                    onBlur={() => setFocusedField(null)}
                    placeholder="nom@laboratoire.com"
                    autoComplete="email"
                  />
                  <div className="input-focus-border" />
                </div>

                {errors.email && (
                  <span className="error-message">{errors.email}</span>
                )}
              </div>

              <div className="input-group-enhanced">
                <label htmlFor="password">
                  <FontAwesomeIcon icon={faLock} />
                  Mot de passe
                </label>

                <div
                  className={`input-field-enhanced ${
                    focusedField === "password" ? "focused" : ""
                  } ${errors.password ? "error" : ""}`}
                >
                  <input
                    id="password"
                    type={showPassword ? "text" : "password"}
                    name="password"
                    value={formData.password}
                    onChange={handleChange}
                    onFocus={() => setFocusedField("password")}
                    onBlur={() => setFocusedField(null)}
                    placeholder="Entrez votre mot de passe"
                    autoComplete="current-password"
                  />

                  <button
                    type="button"
                    className="password-toggle"
                    onClick={() => setShowPassword((value) => !value)}
                    aria-label={
                      showPassword
                        ? "Masquer le mot de passe"
                        : "Afficher le mot de passe"
                    }
                  >
                    <FontAwesomeIcon icon={showPassword ? faEyeSlash : faEye} />
                  </button>

                  <div className="input-focus-border" />
                </div>

                {errors.password && (
                  <span className="error-message">{errors.password}</span>
                )}
              </div>

              <div className="form-options-enhanced">
                <label className="checkbox-enhanced">
                  <input
                    type="checkbox"
                    name="rememberMe"
                    checked={formData.rememberMe}
                    onChange={handleChange}
                  />
                  <span>Se souvenir de moi</span>
                </label>

                <a href="#" className="forgot-link-enhanced">
                  Mot de passe oublié ?
                </a>
              </div>

              <button
                type="submit"
                className="submit-btn-enhanced"
                disabled={isLoading}
              >
                {isLoading ? (
                  <div className="btn-loading-enhanced">
                    <div className="dot" />
                    <div className="dot" />
                    <div className="dot" />
                    <span>Connexion...</span>
                  </div>
                ) : (
                  <>
                    <span>Se connecter</span>
                    <FontAwesomeIcon icon={faArrowRight} className="btn-arrow" />
                  </>
                )}
              </button>
            </form>

            <div className="enterprise-access-note">
              <FontAwesomeIcon icon={faLock} />
              <span>
                Accès réservé aux utilisateurs créés par l’administrateur.
              </span>
            </div>
          </div>
        </div>

        <aside className="login-right">
          <LoginAliaVisual />
        </aside>
      </section>
    </main>
  );
};

export default LoginPage;