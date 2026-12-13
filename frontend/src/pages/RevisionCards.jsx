import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  faArrowLeft,
  faArrowRight,
  faBookOpen,
  faCheckCircle,
  faExclamationTriangle,
  faLightbulb,
  faStar,
  faTrophy,
  faPersonCircleQuestion,
} from "@fortawesome/free-solid-svg-icons";

import { getStoredUser, isAuthenticated, logoutAliaUser, getFeedbackCards } from "../api/aliaApi";
import "./RevisionCards.css";

const ALIA_FRAME_EXT = (typeof import.meta !== "undefined" && import.meta.env?.VITE_ALIA_FRAME_EXT) || "png";
const ALIA_IDLE_FRAME = `/assets/8.${ALIA_FRAME_EXT}`;

function ScoreBadge({ score }) {
  let color = "#ef4444";
  let label = "À améliorer";
  if (score >= 8) {
    color = "#10b981";
    label = "Excellent";
  } else if (score >= 6) {
    color = "#f59e0b";
    label = "En progression";
  }
  return (
    <span className="revision-score-badge" style={{ background: color }}>
      <FontAwesomeIcon icon={faStar} />
      {score}/10 - {label}
    </span>
  );
}

function AliaIdleHologram() {
  return (
    <aside className="revision-alia-panel" aria-label="Assistant ALIA en veille">
      <div className="revision-alia-glow" />
      <div className="revision-alia-orbit revision-alia-orbit-one" />
      <div className="revision-alia-orbit revision-alia-orbit-two" />
      <div className="revision-alia-status">
        <span className="revision-alia-dot" />
        ALIA EN VEILLE
      </div>
      <div className="revision-alia-stage">
        <img src={ALIA_IDLE_FRAME} alt="ALIA" className="revision-alia-image" draggable="false" />
        <div className="revision-alia-scan" />
      </div>
      <div className="revision-alia-caption">
        <span>Mode révision</span>
        <strong>Vos fiches restent prêtes pour renforcer vos compétences terrain.</strong>
      </div>
    </aside>
  );
}

function FlashCard({ card, isFlipped, onFlip }) {
  return (
    <div className={`revision-flashcard ${isFlipped ? "flipped" : ""}`} onClick={onFlip}>
      <div className="revision-flashcard-inner">
        {/* Face avant */}
        <div className="revision-flashcard-front">
          <div className="revision-card-header">
            <span className="revision-product-name">{card.product_name}</span>
            <ScoreBadge score={card.score} />
          </div>
          <div className="revision-card-level">
            <FontAwesomeIcon icon={faTrophy} />
            <span>Niveau: {card.level} - Difficulté: {card.difficulty}</span>
          </div>
          <div className="revision-card-feedback-preview">
            <p>{card.feedback?.substring(0, 140)}...</p>
          </div>
          <div className="revision-card-tip">
            <FontAwesomeIcon icon={faLightbulb} />
            <span>Cliquez pour voir les détails</span>
          </div>
        </div>

        {/* Face arrière */}
        <div className="revision-flashcard-back">
          <div className="revision-card-strengths">
            <h4>
              <FontAwesomeIcon icon={faCheckCircle} /> Points forts
            </h4>
            <ul>
              {card.strengths?.length > 0 ? (
                card.strengths.map((s, i) => <li key={i}>✓ {s}</li>)
              ) : (
                <li>Aucun point fort identifié</li>
              )}
            </ul>
          </div>

          <div className="revision-card-weaknesses">
            <h4>
              <FontAwesomeIcon icon={faExclamationTriangle} /> À améliorer
            </h4>
            <ul>
              {card.weaknesses?.length > 0 ? (
                card.weaknesses.map((w, i) => <li key={i}>⚠ {w}</li>)
              ) : (
                <li>Aucun axe d'amélioration identifié</li>
              )}
            </ul>
          </div>

          <div className="revision-card-feedback-full">
            <h4>
              <FontAwesomeIcon icon={faLightbulb} /> Conseils du coach
            </h4>
            <p>{card.feedback}</p>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function RevisionCards() {
  const navigate = useNavigate();
  const [cards, setCards] = useState([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [flippedState, setFlippedState] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const storedUser = getStoredUser();
  const userName = storedUser?.full_name || "Délégué";

  useEffect(() => {
    if (!isAuthenticated()) {
      navigate("/login/delegate");
      return;
    }

    const loadCards = async () => {
      try {
        const data = await getFeedbackCards();
        setCards(data);
        if (data.length === 0) {
          setError("Aucune session terminée avec feedback.");
        }
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    loadCards();
  }, [navigate]);

  const logout = () => {
    logoutAliaUser();
    navigate("/login/delegate");
  };

  const toggleFlip = (index) => {
    setFlippedState((prev) => ({ ...prev, [index]: !prev[index] }));
  };

  const nextCard = () => {
    if (currentIndex < cards.length - 1) {
      setCurrentIndex(currentIndex + 1);
      setFlippedState((prev) => ({ ...prev, [currentIndex + 1]: false }));
    }
  };

  const prevCard = () => {
    if (currentIndex > 0) {
      setCurrentIndex(currentIndex - 1);
      setFlippedState((prev) => ({ ...prev, [currentIndex - 1]: false }));
    }
  };

  const currentCard = cards[currentIndex];

  return (
    <div className="revision-page">
      <div className="revision-bg" />
      <div className="revision-glow revision-glow-left" />
      <div className="revision-glow revision-glow-right" />

      {/* Header */}
      <header className="revision-header">
        <button type="button" className="revision-back" onClick={() => navigate("/delegate-dashboard")}>
          <FontAwesomeIcon icon={faArrowLeft} />
          <span>Retour au dashboard</span>
        </button>

        <div className="revision-brand-banner">
          <img src="/logoDelexa.png" alt="Delexa" className="revision-delexa-logo" />
          <div className="revision-brand-divider" />
          <div className="revision-logo">
            <span className="revision-logo-name">ALIA</span>
          </div>
        </div>

        <div className="revision-user">
          <span>{userName}</span>
          <FontAwesomeIcon icon={faPersonCircleQuestion} />
        </div>
      </header>

      {/* Main content */}
      <main className="revision-shell">
        <section className="revision-workspace">
          <div className="revision-title">
            <FontAwesomeIcon icon={faBookOpen} />
            <div>
              <h1>Révisez bien vos fiches, {userName}</h1>
              <p>Retrouvez ici les conseils personnalisés de vos simulations précédentes</p>
            </div>
          </div>

          {loading && (
            <div className="revision-loading">
              <div className="revision-spinner" />
              <p>Chargement de vos flashcards...</p>
            </div>
          )}

          {error && !loading && (
            <div className="revision-empty">
              <FontAwesomeIcon icon={faBookOpen} />
              <h3>Aucune fiche de révision disponible</h3>
              <p>{error}</p>
              <button onClick={() => navigate("/delegate-dashboard")}>Démarrer une première simulation</button>
            </div>
          )}

          {!loading && !error && cards.length === 0 && (
            <div className="revision-empty">
              <FontAwesomeIcon icon={faBookOpen} />
              <h3>Aucune fiche de révision</h3>
              <p>Terminez d'abord une simulation pour obtenir un feedback personnalisé.</p>
              <button onClick={() => navigate("/delegate-dashboard")}>Commencer une simulation</button>
            </div>
          )}

          {!loading && !error && cards.length > 0 && (
            <>
              <div className="revision-counter">Carte {currentIndex + 1} / {cards.length}</div>

              {cards.length > 1 && (
                <div className="revision-pagination" aria-label="Pagination des fiches">
                  {cards.map((_, index) => (
                    <button
                      key={index}
                      type="button"
                      className={`revision-page-dot ${index === currentIndex ? "active" : ""}`}
                      aria-label={`Aller à la carte ${index + 1}`}
                      onClick={() => {
                        setCurrentIndex(index);
                        setFlippedState((prev) => ({ ...prev, [index]: false }));
                      }}
                    />
                  ))}
                </div>
              )}

              <FlashCard card={currentCard} isFlipped={flippedState[currentIndex] || false} onFlip={() => toggleFlip(currentIndex)} />

              <div className="revision-nav">
                <button type="button" className="revision-nav-prev" onClick={prevCard} disabled={currentIndex === 0}>
                  <FontAwesomeIcon icon={faArrowLeft} />
                  Précédent
                </button>
                <button type="button" className="revision-nav-next" onClick={nextCard} disabled={currentIndex === cards.length - 1}>
                  Suivant
                  <FontAwesomeIcon icon={faArrowRight} />
                </button>
              </div>
            </>
          )}
        </section>

        <AliaIdleHologram />
      </main>
    </div>
  );
}
