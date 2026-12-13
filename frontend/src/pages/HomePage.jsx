import React from "react";
import { useNavigate } from "react-router-dom";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  faArrowRight,
  faBrain,
  faChartLine,
  faComments,
  faGlobe,
  faGraduationCap,
  faHandHoldingMedical,
  faLeaf,
  faLock,
  faShieldHeart,
  faStethoscope,
  faUserDoctor,
  faBriefcaseMedical,
  faLanguage,
} from "@fortawesome/free-solid-svg-icons";
import "./HomePage.css";

function AliaHologramPreview() {
  return (
    <div className="alia-preview" aria-label="Aperçu holographique ALIA">
      <div className="alia-ambient-glow" />
      <div className="alia-scan-line" />

      <div className="alia-platform">
        <div className="alia-floor-glow" />
        <div className="alia-ring alia-ring-one" />
        <div className="alia-ring alia-ring-two" />
      </div>

      <div className="alia-avatar-stack">
        <img
          src="/assets/8.png"
          alt="ALIA assistant médical IA"
          className="alia-image alia-image-neutral"
          draggable="false"
        />

        <img
          src="/assets/9.png"
          alt=""
          aria-hidden="true"
          className="alia-image alia-image-smile"
          draggable="false"
        />
      </div>

      <div className="alia-status-card">
        <span className="status-dot" />
        <div>
          <strong>ALIA active</strong>
          <p>Simulation médicale personnalisée</p>
        </div>
      </div>
    </div>
  );
}

export default function HomePage() {
  const navigate = useNavigate();

  const process = [
    {
      icon: faComments,
      title: "Interaction réaliste",
      text: "L’utilisateur échange avec ALIA dans une situation proche d’une vraie visite médicale.",
    },
    {
      icon: faBrain,
      title: "Analyse intelligente",
      text: "L’IA évalue la qualité scientifique, la clarté du discours et la posture professionnelle.",
    },
    {
      icon: faChartLine,
      title: "Scoring détaillé",
      text: "Chaque session se termine par un rapport avec score, points forts et axes d’amélioration.",
    },
  ];

  const modes = [
    {
      icon: faBriefcaseMedical,
      title: "Mode délégué",
      subtitle: "ALIA joue le rôle du médecin virtuel",
      points: [
        "Entraînement en conditions réelles",
        "Difficultés progressives",
        "Gestion du stress et des objections",
        "Scoring et fiches de révision",
      ],
    },
    {
      icon: faUserDoctor,
      title: "Mode médecin",
      subtitle: "ALIA joue le rôle du délégué virtuel",
      points: [
        "Choix du produit Vital",
        "Visite médicale disponible à tout moment",
        "Simulation en français, anglais ou arabe",
        "Support à la compréhension produit",
      ],
    },
  ];

  const responsibility = [
    {
      icon: faShieldHeart,
      title: "IA responsable",
      text: "ALIA reste un outil d’assistance avec supervision humaine. Elle ne prend aucune décision automatisée impactant les individus.",
    },
    {
      icon: faLock,
      title: "Cadre réglementé",
      text: "La plateforme est conçue pour un usage entreprise, avec accès privé et évaluation formative uniquement.",
    },
    {
      icon: faLeaf,
      title: "Impact durable",
      text: "ALIA soutient la santé, la formation, l’innovation et une consommation plus responsable des ressources pédagogiques.",
    },
  ];

  const sdgs = [
    "SDG 3 — Santé et bien-être",
    "SDG 4 — Éducation de qualité",
    "SDG 9 — Innovation et infrastructure",
    "SDG 12 — Consommation responsable",
  ];

  return (
    <main className="homepage">
      <header className="home-navbar">
        <button
          type="button"
          className="home-brand"
          onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
          aria-label="Retour en haut de page"
        >
          <img src="/logoDelexa.png" alt="DELEXA" />
          <span>ALIA</span>
        </button>

        <nav className="home-nav-actions" aria-label="Navigation principale">
          <button type="button" className="nav-language">
            <FontAwesomeIcon icon={faLanguage} />
            FR / EN
          </button>

          <button
            type="button"
            className="nav-login"
            onClick={() => navigate("/login/delegate")}
          >
            Se connecter
          </button>
        </nav>
      </header>

      <section className="home-hero">
        <div className="home-hero-content">
          <div className="hero-badge">
            <span className="badge-pulse" />
            <span>Solution entreprise de simulation médicale IA</span>
          </div>

          <h1>
            Simuler une visite médicale  avec <span>ALIA</span>
          </h1>

          <p className="hero-description">
            Alia opère en mode médecin virtuel ou délégué médical virtuel.
            Connectez-vous pour profiter de toutes ses fonctionnalités avancées.

          </p>

          <div className="hero-actions">
            <button
              type="button"
              className="btn-primary"
              onClick={() => navigate("/login/delegate")}
            >
              Se connecter
              <FontAwesomeIcon icon={faArrowRight} />
            </button>

            <button
              type="button"
              className="btn-secondary"
              onClick={() =>
                document
                  .getElementById("modes")
                  ?.scrollIntoView({ behavior: "smooth" })
              }
            >
              Voir les modes
            </button>
          </div>

          <div className="hero-partners">
            <span>Développé par DELEXA pour VITAL Laboratoires</span>

            <div className="partner-logos">
              <img src="/logoDelexa.png" alt="DELEXA" />
              <span>×</span>
              <img src="/logoVital.png" alt="VITAL Laboratoires" />
            </div>
          </div>

          <div className="enterprise-note">
            Accès réservé aux utilisateurs créés par l’administrateur de votre
            entreprise. Aucune inscription publique.
          </div>
        </div>

        <div className="home-hero-visual">
          <AliaHologramPreview />

          <div className="hero-info-panel hero-info-panel-top">
            <span>Produit</span>
            <strong>Simulation médicale personnalisée</strong>
            <p>Dialogue, analyse, feedback et progression.</p>
          </div>

          <div className="hero-info-panel hero-info-panel-bottom">
            <span>IA responsable</span>
            <strong>Assistance, pas décision</strong>
            <p>Supervision humaine et conformité réglementaire.</p>
          </div>
        </div>
      </section>

      <section className="modes-section" id="modes">
        <div className="section-header">
          <span className="section-subtitle">DEUX EXPÉRIENCES</span>
          <h2>Une plateforme adaptée au rôle de chaque utilisateur</h2>
          <p>
            Le parcours change selon le profil connecté : délégué, médecin ou
            administrateur.
          </p>
        </div>

        <div className="modes-grid">
          {modes.map((mode) => (
            <article className="mode-card" key={mode.title}>
              <div className="mode-icon">
                <FontAwesomeIcon icon={mode.icon} />
              </div>
              <h3>{mode.title}</h3>
              <p>{mode.subtitle}</p>
              <ul>
                {mode.points.map((point) => (
                  <li key={point}>{point}</li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      </section>

      <section className="how-section" id="how-it-works">
        <div className="section-header">
          <span className="section-subtitle">COMMENT ÇA MARCHE</span>
          <h2>Une simulation complète, du dialogue au scoring</h2>
          <p>
            ALIA accompagne l’utilisateur dans un entraînement structuré :
            échange, analyse, feedback et progression.
          </p>
        </div>

        <div className="process-grid">
          {process.map((item) => (
            <article className="process-card" key={item.title}>
              <div className="process-icon">
                <FontAwesomeIcon icon={item.icon} />
              </div>
              <h3>{item.title}</h3>
              <p>{item.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="responsibility-section">
        <div className="section-header">
          <span className="section-subtitle">ÉTHIQUE & IMPACT</span>
          <h2>Une IA d’assistance, encadrée et durable</h2>
          <p>
            ALIA suit une approche responsable fondée sur la complémentarité
            humain-machine, l’évaluation formative et la conformité.
          </p>
        </div>

        <div className="responsibility-grid">
          {responsibility.map((item) => (
            <article className="responsibility-card" key={item.title}>
              <FontAwesomeIcon icon={item.icon} />
              <h3>{item.title}</h3>
              <p>{item.text}</p>
            </article>
          ))}
        </div>

        <div className="sdg-strip">
          <FontAwesomeIcon icon={faGlobe} />
          {sdgs.map((item) => (
            <span key={item}>{item}</span>
          ))}
        </div>
      </section>

      <footer className="home-footer">
        <div className="footer-logos">
          <img src="/logoDelexa.png" alt="DELEXA" />
          <img src="/logoVital.png" alt="VITAL Laboratoires" />
        </div>

        <div>
          <strong>ALIA</strong>
          <span>
            Solution IA privée pour la simulation médicale, l’entraînement et
            l’évaluation des performances.
          </span>
        </div>
      </footer>
    </main>
  );
}