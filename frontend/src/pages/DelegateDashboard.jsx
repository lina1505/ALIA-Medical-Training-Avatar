import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  faBookOpen,
  faChartLine,
  faCheck,
  faFlask,
  faGlobe,
  faImage,
  faLayerGroup,
  faMagnifyingGlass,
  faRightFromBracket,
  faStethoscope,
  faTablets,
  faTimes,
  faUser,
  faUserDoctor,
} from "@fortawesome/free-solid-svg-icons";

import {
  getProducts,
  getStoredUser,
  getCurrentUser,
  isAuthenticated,
  logoutAliaUser,
  startAliaSession,
} from "../api/aliaApi";

import "./DelegateDashboard.css";

const TYPING_TEXT = "La consultation va commencer. Préparez votre visite.";
const ALIA_FRAMES = ["/assets/1.png", "/assets/2.png", "/assets/3.png"];

const STORAGE_BASE =
  `${import.meta.env.VITE_SUPABASE_URL}/storage/v1/object/public/product-images`;

const LANGUAGE_OPTIONS = [
  { value: "fr", label: "Français" },
  { value: "ar", label: "Arabe" },
  { value: "en", label: "Anglais" },
];

function buildProductImageUrl(product) {
  const imageUrl = product?.image_url?.trim();
  const fileName = product?.image_file_name?.trim();

  if (imageUrl && imageUrl.startsWith("http")) return imageUrl;
  if (fileName) return `${STORAGE_BASE}/${encodeURIComponent(fileName)}`;

  return "";
}

function normalizeProduct(product) {
  const domains = Array.isArray(product.medical_domains)
    ? product.medical_domains
    : [];

  return {
    ...product,
    id: String(product.id || ""),
    name: product.name || "Produit sans nom",
    product_key: product.product_key || "",
    gamme: product.gamme || "Sans gamme",
    medical_domains: domains,
    specialty: domains[0] || "Sans spécialité",
    form: product.gamme || "Produit médical",
    status: product.is_active === false ? "Inactif" : "Produit actif",
    image_url: buildProductImageUrl(product),
    image_file_name: product.image_file_name || "",
    description:
      domains.length > 0
        ? `Produit associé à : ${domains.join(", ")}.`
        : "Produit disponible pour la simulation médicale.",
  };
}

function ProductImage({ product }) {
  const [hasError, setHasError] = useState(false);

  useEffect(() => {
    setHasError(false);
  }, [product.image_url]);

  if (!product.image_url || hasError) {
    return (
      <div className="dd-product-image-placeholder">
        <FontAwesomeIcon icon={faImage} />
        <span>Image indisponible</span>
      </div>
    );
  }

  return (
    <img
      src={product.image_url}
      alt={product.name}
      loading="lazy"
      onError={() => setHasError(true)}
    />
  );
}

function TypingLine() {
  const [displayed, setDisplayed] = useState("");
  const [done, setDone] = useState(false);

  useEffect(() => {
    let i = 0;

    const id = setInterval(() => {
      i += 1;
      setDisplayed(TYPING_TEXT.slice(0, i));

      if (i >= TYPING_TEXT.length) {
        clearInterval(id);
        setDone(true);
      }
    }, 30);

    return () => clearInterval(id);
  }, []);

  return (
    <p className="dd-typing">
      {displayed}
      {!done && <span className="dd-cursor" />}
    </p>
  );
}

function DoorZone() {
  const [frame, setFrame] = useState(0);

  useEffect(() => {
    let mainTimeout;
    const frameTimeouts = [];

    const blink = () => {
      const delay = 3200 + Math.random() * 3600;

      mainTimeout = setTimeout(() => {
        setFrame(1);
        frameTimeouts.push(setTimeout(() => setFrame(2), 45));
        frameTimeouts.push(setTimeout(() => setFrame(1), 95));
        frameTimeouts.push(setTimeout(() => setFrame(0), 145));
        blink();
      }, delay);
    };

    blink();

    return () => {
      clearTimeout(mainTimeout);
      frameTimeouts.forEach(clearTimeout);
    };
  }, []);

  return (
    <aside className="dd-door-zone">
      <div className="dd-door-glow" />

      <img
        src={ALIA_FRAMES[frame]}
        className="dd-alia-presence"
        alt=""
        aria-hidden="true"
        draggable="false"
      />

      <div className="dd-alia-waiting">
        <span className="dd-hint-line" />
        <p>ALIA vous attend.</p>
      </div>
    </aside>
  );
}
function ProductCatalogModal({
  open,
  products,
  loading,
  error,
  selectedId,
  onClose,
  onSelect,
  onRetry,
}) {
  const [search, setSearch] = useState("");
  const [specialtyFilter, setSpecialtyFilter] = useState("Tous");
  const [gammeFilter, setGammeFilter] = useState("Toutes");

  const specialties = useMemo(() => {
    const values = products.flatMap((p) =>
      p.medical_domains?.length ? p.medical_domains : [p.specialty]
    );

    return ["Tous", ...new Set(values.filter(Boolean))];
  }, [products]);

  const gammes = useMemo(() => {
    const values = products.map((p) => p.gamme).filter(Boolean);
    return ["Toutes", ...new Set(values)];
  }, [products]);

  const filteredProducts = useMemo(() => {
    return products.filter((product) => {
      const searchValue = search.trim().toLowerCase();

      const matchesSearch =
        !searchValue ||
        product.name.toLowerCase().includes(searchValue) ||
        product.product_key.toLowerCase().includes(searchValue) ||
        product.gamme.toLowerCase().includes(searchValue) ||
        product.medical_domains.join(" ").toLowerCase().includes(searchValue);

      const matchesSpecialty =
        specialtyFilter === "Tous" ||
        product.medical_domains.includes(specialtyFilter) ||
        product.specialty === specialtyFilter;

      const matchesGamme =
        gammeFilter === "Toutes" || product.gamme === gammeFilter;

      return matchesSearch && matchesSpecialty && matchesGamme;
    });
  }, [products, search, specialtyFilter, gammeFilter]);

  useEffect(() => {
    if (!open) return;

    const closeOnEscape = (event) => {
      if (event.key === "Escape") onClose();
    };

    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="dd-product-modal">
      <button
        type="button"
        className="dd-product-modal-backdrop"
        onClick={onClose}
        aria-label="Fermer le catalogue"
      />

      <section className="dd-product-modal-panel">
        <div className="dd-product-modal-header">
          <div>
            <span>Catalogue produits</span>
            <h2>Choisir un produit Vital</h2>
            <p>Le produit choisi sera utilisé pour générer la simulation.</p>
          </div>

          <button
            type="button"
            className="dd-product-close"
            onClick={onClose}
            aria-label="Fermer"
          >
            <FontAwesomeIcon icon={faTimes} />
          </button>
        </div>

        <div className="dd-product-tools">
          <label className="dd-product-search">
            <FontAwesomeIcon icon={faMagnifyingGlass} />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Rechercher un produit..."
              autoFocus
            />
          </label>

          <div className="dd-product-specialties">
            {specialties.map((item) => (
              <button
                type="button"
                key={item}
                className={specialtyFilter === item ? "active" : ""}
                onClick={() => setSpecialtyFilter(item)}
              >
                {item}
              </button>
            ))}
          </div>

          <div className="dd-product-specialties">
            {gammes.map((item) => (
              <button
                type="button"
                key={item}
                className={gammeFilter === item ? "active" : ""}
                onClick={() => setGammeFilter(item)}
              >
                {item}
              </button>
            ))}
          </div>
        </div>

        {loading && (
          <div className="dd-product-empty">Chargement du catalogue...</div>
        )}

        {!loading && error && (
          <div className="dd-product-empty">
            {error}
            <br />
            <button type="button" onClick={onRetry}>
              Réessayer
            </button>
          </div>
        )}

        {!loading && !error && (
          <div className="dd-product-grid">
            {filteredProducts.map((product) => (
              <button
                type="button"
                key={product.id}
                className={`dd-product-card ${
                  selectedId === product.id ? "selected" : ""
                }`}
                onClick={() => onSelect(product)}
              >
                <div className="dd-product-visual">
                  <ProductImage product={product} />
                </div>

                <div className="dd-product-icon">
                  <FontAwesomeIcon
                    icon={
                      product.form.toLowerCase().includes("crème")
                        ? faFlask
                        : faTablets
                    }
                  />
                </div>

                <div className="dd-product-card-top">
                  <span>{product.specialty}</span>
                  <strong>{product.status}</strong>
                </div>

                <h3>{product.name}</h3>
                <p>{product.description}</p>

                <div className="dd-product-meta">
                  <span>{product.gamme}</span>
                  <span>{product.product_key}</span>
                </div>

                <div className="dd-product-select-line">
                  <FontAwesomeIcon icon={faCheck} />
                  Sélectionner ce produit
                </div>
              </button>
            ))}

            {filteredProducts.length === 0 && (
              <div className="dd-product-empty">
                Aucun produit trouvé pour cette recherche.
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}


function UserProfileModal({ open, user, level, onClose }) {
  if (!open) return null;

  const fullName = user?.full_name || "Délégué";
  const displayLevel = level || user?.current_level || "debutant";

  return (
    <div className="dd-user-modal" role="dialog" aria-modal="true" aria-labelledby="dd-user-modal-title">
      <button
        type="button"
        className="dd-user-modal-backdrop"
        onClick={onClose}
        aria-label="Fermer la fiche utilisateur"
      />

      <section className="dd-user-modal-panel">
        <button
          type="button"
          className="dd-user-close"
          onClick={onClose}
          aria-label="Fermer"
        >
          <FontAwesomeIcon icon={faTimes} />
        </button>

        <div className="dd-user-modal-brand">
          <img src="/logoVital.png" alt="VITAL" draggable="false" />
        </div>

        <div className="dd-user-modal-icon">
          <FontAwesomeIcon icon={faUser} />
        </div>

        <span className="dd-user-modal-kicker">Espace utilisateur</span>
        <h2 id="dd-user-modal-title">{fullName}</h2>
        <p>Délégué médical de la marque VITAL</p>

        <div className="dd-user-modal-details">
          <div>
            <span>Nom</span>
            <strong>{fullName}</strong>
          </div>
          <div>
            <span>Niveau</span>
            <strong>{displayLevel}</strong>
          </div>
          <div>
            <span>Titre</span>
            <strong>Délégué médical</strong>
          </div>
        </div>
      </section>
    </div>
  );
}

export default function DelegateDashboard() {
  const navigate = useNavigate();
  const [storedUser, setStoredUser] = useState(getStoredUser());
  useEffect(() => {

  async function refreshUser() {

    try {

      const freshUser = await getCurrentUser();

      setStoredUser(freshUser);

      localStorage.setItem(
        "alia_user",
        JSON.stringify(freshUser)
      );

    } catch (error) {

      console.error("Erreur refresh user:", error);

    }
  }

  refreshUser();

}, []);

  const userLevel = storedUser?.current_level || "debutant";

  const [products, setProducts] = useState([]);
  const [productsLoading, setProductsLoading] = useState(false);
  const [productsError, setProductsError] = useState("");

  const [specialty, setSpecialty] = useState(
    storedUser?.specialite || "Dermatologie"
  );

  const [selectedProduct, setSelectedProduct] = useState(null);
  const [language, setLanguage] = useState(
    ["fr", "ar", "en"].includes(storedUser?.language)
      ? storedUser.language
      : "fr"
  );

  const [isProductModalOpen, setIsProductModalOpen] = useState(false);
  const [isUserModalOpen, setIsUserModalOpen] = useState(false);
  const [isEntering, setIsEntering] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [startError, setStartError] = useState("");

  const loadProducts = async () => {
    setProductsLoading(true);
    setProductsError("");

    try {
      const data = await getProducts();

      const normalized = Array.isArray(data)
        ? data.map(normalizeProduct).filter((p) => p.product_key)
        : [];

      if (normalized.length === 0) {
        setProducts([]);
        setProductsError("Aucun produit actif avec product_key trouvé.");
        return;
      }

      setProducts(normalized);

      setSelectedProduct((prev) => {
        if (prev) return prev;

        const firstProduct = normalized[0];
        setSpecialty(firstProduct.specialty);
        return firstProduct;
      });
    } catch (error) {
      setProducts([]);
      setProductsError(error.message || "Impossible de charger les produits.");
    } finally {
      setProductsLoading(false);
    }
  };

  useEffect(() => {
    if (!isAuthenticated()) {
      navigate("/login/delegate");
      return;
    }

    const timer = setTimeout(() => setMounted(true), 80);
    loadProducts();

    return () => clearTimeout(timer);
  }, [navigate]);

  const delegateName = storedUser?.full_name || "Délégué";

  const logout = () => {
    logoutAliaUser();
    navigate("/login/delegate");
  };

  const handleSelectProduct = (product) => {
    setSelectedProduct(product);
    setSpecialty(product.specialty || specialty);
    setIsProductModalOpen(false);
    setStartError("");
  };

  const startSimulation = async () => {
    if (isEntering) return;

    const cleanSpecialty = specialty.trim();
    const cleanProductId = selectedProduct?.product_key?.trim();
    const cleanProductLabel = selectedProduct?.name?.trim() || cleanProductId;
    const cleanLanguage = ["fr", "ar", "en"].includes(language) ? language : "fr";
    const cleanDifficulty = userLevel || "debutant";

    if (!cleanProductId) {
      setStartError("Veuillez sélectionner un produit.");
      return;
    }

    if (!cleanSpecialty) {
      setStartError("Spécialité obligatoire.");
      return;
    }

    setStartError("");
    setIsEntering(true);

    try {
      const audio = new Audio("/sounds/door.mp3");
      audio.volume = 0.45;
      audio.play().catch(() => {});
    } catch {
      // Son optionnel.
    }

    try {
      const payload = {
        mode: "simulation",
        language: cleanLanguage,
        difficulty: cleanDifficulty,
        interlocuteur_type: "medecin",
        product_id: cleanProductId,
        specialite: cleanSpecialty,
        save_crm: true,
      };

      const result = await startAliaSession(payload);
      const sessionId = result?.session?.id;

      if (!sessionId) {
        throw new Error("Le backend n'a pas retourné session.id.");
      }

      navigate(
        `/simulation?session_id=${encodeURIComponent(sessionId)}` +
          `&specialite=${encodeURIComponent(cleanSpecialty)}` +
          `&produit=${encodeURIComponent(cleanProductLabel)}` +
          `&product_id=${encodeURIComponent(cleanProductId)}` +
          `&product_key=${encodeURIComponent(cleanProductId)}` +
          `&supabase_product_id=${encodeURIComponent(selectedProduct?.id || "")}` +
          `&langue=${encodeURIComponent(cleanLanguage)}` +
          `&language=${encodeURIComponent(cleanLanguage)}` +
          `&niveau=${encodeURIComponent(cleanDifficulty)}` +
          `&difficulty=${encodeURIComponent(cleanDifficulty)}`
      );
    } catch (error) {
      setStartError(error.message || "Impossible de créer la session.");
      setIsEntering(false);
    }
  };

  return (
    <main
      className={`dd-root ${mounted ? "dd-mounted" : ""} ${
        isEntering ? "dd-entering" : ""
      }`}
    >
      <div className="dd-bg-photo" />
      <div className="dd-bg-overlay" />
      <div className="dd-noise" />

      <header className="dd-topbar">
        <button type="button" className="dd-brand" onClick={() => navigate("/")}>
          <img
            src="/logoDelexa.png"
            alt="DELEXA"
            className="dd-brand-logo"
            draggable="false"
          />
          <span className="dd-brand-name">ALIA</span>
        </button>

        <div className="dd-topbar-center">
          <span className="dd-live-dot" />
          <span className="dd-topbar-label">Salle d’attente</span>
        </div>

        <nav className="dd-nav-actions" aria-label="Navigation utilisateur">
          <button
            type="button"
            className="dd-nav-link"
            onClick={() => setIsUserModalOpen(true)}
          >
            <FontAwesomeIcon icon={faUser} />
            <span>Espace utilisateur</span>
          </button>

          <button
            type="button"
            className="dd-nav-link"
            onClick={() => navigate("/revision")}
          >
            <FontAwesomeIcon icon={faChartLine} />
            <span>Scoring</span>
          </button>

          <button type="button" className="dd-quit" onClick={logout}>
            <FontAwesomeIcon icon={faRightFromBracket} />
            <span>Déconnexion</span>
          </button>
        </nav>
      </header>

      <div className="dd-body">
        <section className="dd-left">
          <div className="dd-content-panel dd-waiting-panel">
            <div className="dd-greeting dd-reveal dd-reveal-1">
              <span className="dd-eyebrow">Espace de préparation</span>

              <h1 className="dd-name">
                Bonjour,
                <br />
                {delegateName}
              </h1>

              <TypingLine />
            </div>

            <div className="dd-revision-card dd-reveal dd-reveal-2">
              <div className="dd-revision-icon">
                <FontAwesomeIcon icon={faBookOpen} />
              </div>

              <div className="dd-revision-content">
                <span>Avant de commencer</span>
                <strong>Révisez vos fiches dans l’espace scoring.</strong>
                <button
                  type="button"
                  className="dd-revision-btn"
                  onClick={() => navigate("/revision")}
                >
                  Accéder à l’espace scoring
                </button>
                <p>
                  La simulation sera adaptée automatiquement à votre niveau actuel :
                  <b> {userLevel}</b>.
                </p>
              </div>
            </div>

            <div className="dd-config dd-reveal dd-reveal-3">
              <p className="dd-config-label">Brief avant consultation</p>

              <div className="dd-config-list">
                <label className="dd-field">
                  <span className="dd-field-lbl">
                    <FontAwesomeIcon icon={faUserDoctor} />
                    Spécialité
                  </span>

                  <input
                    className="dd-input"
                    value={specialty}
                    onChange={(e) => setSpecialty(e.target.value)}
                    placeholder="Dermatologie"
                  />
                </label>

                <button
                  type="button"
                  className="dd-product-picker"
                  onClick={() => {
                    setIsProductModalOpen(true);
                    loadProducts();
                  }}
                >
                  <span className="dd-field-lbl">
                    <FontAwesomeIcon icon={faLayerGroup} />
                    Produit sélectionné
                  </span>

                  <span className="dd-product-picker-main">
                    {selectedProduct?.name || "Choisir un produit"}
                  </span>

                  <span className="dd-product-picker-sub">
                    {selectedProduct?.product_key ||
                      "Aucun product_key sélectionné"}
                  </span>

                  <span className="dd-product-picker-action">Changer</span>
                </button>

                <label className="dd-field">
                  <span className="dd-field-lbl">
                    <FontAwesomeIcon icon={faGlobe} />
                    Langue
                  </span>

                  <select
                    className="dd-input dd-select"
                    value={language}
                    onChange={(e) => setLanguage(e.target.value)}
                  >
                    {LANGUAGE_OPTIONS.map((item) => (
                      <option key={item.value} value={item.value}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="dd-field dd-field-readonly">
                  <span className="dd-field-lbl">
                    <FontAwesomeIcon icon={faStethoscope} />
                    Difficulté
                  </span>

                  <input
                    className="dd-input dd-input-accent"
                    value={userLevel}
                    readOnly
                  />
                </label>
              </div>
            </div>

            {startError && (
              <div className="dd-start-error dd-reveal dd-reveal-4">
                {startError}
              </div>
            )}

            <div className="dd-actions dd-reveal dd-reveal-4">
              <button
                type="button"
                className="dd-enter-btn"
                onClick={startSimulation}
                disabled={isEntering}
              >
                <span className="dd-enter-text">
                  {isEntering
                    ? "Création de la session…"
                    : "Entrer en consultation"}
                </span>
                <span className="dd-enter-arrow">→</span>
              </button>
            </div>
          </div>
        </section>

        <DoorZone />
      </div>

      <ProductCatalogModal
        open={isProductModalOpen}
        products={products}
        loading={productsLoading}
        error={productsError}
        selectedId={selectedProduct?.id}
        onClose={() => setIsProductModalOpen(false)}
        onSelect={handleSelectProduct}
        onRetry={loadProducts}
      />

      <UserProfileModal
        open={isUserModalOpen}
        user={storedUser}
        level={userLevel}
        onClose={() => setIsUserModalOpen(false)}
      />

      {isEntering && (
        <div className="dd-transition">
          <div className="dd-transition-light" />
          <div className="dd-transition-inner">
            <span className="dd-live-dot" />
            Ouverture du cabinet…
          </div>
        </div>
      )}
    </main>
  );
}