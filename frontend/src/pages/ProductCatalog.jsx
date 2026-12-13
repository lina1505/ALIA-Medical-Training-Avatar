import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  faArrowLeft,
  faCapsules,
  faFlask,
  faMagnifyingGlass,
  faShieldHeart,
  faStethoscope,
  faTablets,
  faPlay,
  faSpinner,
  faTriangleExclamation,
  faLayerGroup,
  faUserDoctor,
  faRocket,
  faCircleCheck,
  faUser,
  faRightFromBracket,
  faRotateLeft,
} from "@fortawesome/free-solid-svg-icons";

import {
  getProducts,
  startAliaSession,
  getStoredUser,
  logoutAliaUser,
} from "../api/aliaApi";
import "./ProductCatalog.css";

const EXPERT_STAGE_ROUTE = "/expert-session";
const PRODUCTS_PER_PAGE = 8;

function normalizeText(value) {
  return String(value || "").trim();
}

function normalizeLower(value) {
  return normalizeText(value).toLowerCase();
}

function getDisplayName(user) {
  if (!user) return "Docteur";

  const fullName =
    user.full_name ||
    user.name ||
    user.username ||
    [user.first_name, user.last_name].filter(Boolean).join(" ");

  if (fullName && String(fullName).trim()) {
    return String(fullName).trim();
  }

  if (user.email) {
    return String(user.email).split("@")[0];
  }

  return "Docteur";
}

function getProductDomains(product) {
  const domains = product?.medical_domains;

  if (Array.isArray(domains)) {
    return domains.map(normalizeText).filter(Boolean);
  }

  if (typeof domains === "string" && domains.trim()) {
    return domains
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
  }

  return [];
}

function getProductSpecialty(product) {
  const domains = getProductDomains(product);

  if (domains.length > 0) {
    return domains[0];
  }

  return "Médecine générale";
}

function getProductGamme(product) {
  return normalizeText(product?.gamme) || "Sans gamme";
}

function getProductImage(product) {
  if (product?.image_url) {
    return product.image_url;
  }

  if (product?.image_file_name) {
    return `${import.meta.env.VITE_SUPABASE_URL}/storage/v1/object/public/product-images/${product.image_file_name}`;
  }

  return "";
}

function getProductKey(product) {
  return normalizeText(product?.product_key || product?.id);
}

function getProductSubtitle(product) {
  const domains = getProductDomains(product);
  const gamme = getProductGamme(product);

  if (domains.length > 0 && gamme !== "Sans gamme") {
    return `${domains.join(" · ")} · ${gamme}`;
  }

  if (domains.length > 0) {
    return domains.join(" · ");
  }

  return gamme;
}

function ProductVisual({ product, variant = "card" }) {
  const imageUrl = getProductImage(product);
  const imageKey = `${getProductKey(product)}-${imageUrl}`;
  const [failedImageKey, setFailedImageKey] = useState("");

  const imageFailed = failedImageKey === imageKey;

  if (imageUrl && !imageFailed) {
    return (
      <div className={`product-image-box ${variant === "detail" ? "detail-product-image-box" : ""}`}>
        <img
          key={imageKey}
          src={imageUrl}
          alt={product?.name || "Produit"}
          loading="lazy"
          onError={() => setFailedImageKey(imageKey)}
        />
      </div>
    );
  }

  const specialty = getProductSpecialty(product).toLowerCase();

  return (
    <div className={`product-icon ${variant === "detail" ? "detail-product-icon" : ""}`}>
      <FontAwesomeIcon
        icon={
          specialty.includes("derma") || specialty.includes("crème")
            ? faFlask
            : specialty.includes("gastro") || specialty.includes("gélule")
            ? faCapsules
            : faTablets
        }
      />
    </div>
  );
}


function UserProfileModal({ open, user, onClose }) {
  const displayName = getDisplayName(user);

  useEffect(() => {
    if (!open) return undefined;

    const closeOnEscape = (event) => {
      if (event.key === "Escape") onClose();
    };

    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="catalog-user-modal" role="dialog" aria-modal="true" aria-label="Espace utilisateur">
      <button
        type="button"
        className="catalog-user-modal-backdrop"
        onClick={onClose}
        aria-label="Fermer l'espace utilisateur"
      />

      <section className="catalog-user-modal-panel">
        <button
          type="button"
          className="catalog-user-modal-close"
          onClick={onClose}
          aria-label="Fermer"
        >
          ×
        </button>

        <div className="catalog-user-modal-brand">
          <img src="/logoVital.png" alt="VITAL" draggable="false" />
        </div>

        <span className="catalog-user-modal-kicker">Espace utilisateur</span>
        <h2>{displayName}</h2>

        <div className="catalog-user-info-grid">
          <div>
            <span>Profession</span>
            <strong>Docteur</strong>
          </div>
          <div>
            <span>Collaboration</span>
            <strong>Laboratoire VITAL</strong>
          </div>
        </div>

        <p>En collaboration avec laboratoire Vital.</p>
      </section>
    </div>
  );
}

export default function ProductCatalog() {
  const navigate = useNavigate();

  const [products, setProducts] = useState([]);
  const [query, setQuery] = useState("");
  const [specialtyFilter, setSpecialtyFilter] = useState("Tous");
  const [gammeFilter, setGammeFilter] = useState("Toutes");
  const [selectedProduct, setSelectedProduct] = useState(null);
  const [currentUser, setCurrentUser] = useState(() => getStoredUser());
  const [isUserModalOpen, setIsUserModalOpen] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);

  const [loadingProducts, setLoadingProducts] = useState(true);
  const [startingSession, setStartingSession] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setCurrentUser(getStoredUser());
  }, []);

  useEffect(() => {
    let mounted = true;

    async function loadProducts() {
      setLoadingProducts(true);
      setError("");

      try {
        const data = await getProducts();
        const list = Array.isArray(data) ? data : [];

        if (!mounted) return;

        setProducts(list);
        setSelectedProduct(list[0] || null);
      } catch (err) {
        console.error(err);

        if (!mounted) return;

        setError(err.message || "Impossible de charger les produits.");
        setProducts([]);
        setSelectedProduct(null);
      } finally {
        if (mounted) {
          setLoadingProducts(false);
        }
      }
    }

    loadProducts();

    return () => {
      mounted = false;
    };
  }, []);

  const specialties = useMemo(() => {
    const values = new Set();

    products.forEach((product) => {
      const domains = getProductDomains(product);

      if (domains.length > 0) {
        domains.forEach((domain) => values.add(domain));
      } else {
        values.add("Médecine générale");
      }
    });

    return ["Tous", ...Array.from(values).sort((a, b) => a.localeCompare(b))];
  }, [products]);

  const gammes = useMemo(() => {
    const values = new Set();

    products.forEach((product) => {
      const gamme = getProductGamme(product);
      if (gamme) values.add(gamme);
    });

    return ["Toutes", ...Array.from(values).sort((a, b) => a.localeCompare(b))];
  }, [products]);

  const filteredProducts = useMemo(() => {
    const cleanQuery = normalizeLower(query);

    return products.filter((product) => {
      const domains = getProductDomains(product);
      const gamme = getProductGamme(product);

      const haystack = [
        product.name,
        product.product_key,
        product.gamme,
        ...domains,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();

      const matchesSearch = !cleanQuery || haystack.includes(cleanQuery);

      const matchesSpecialty =
        specialtyFilter === "Tous" ||
        domains.includes(specialtyFilter) ||
        (!domains.length && specialtyFilter === "Médecine générale");

      const matchesGamme = gammeFilter === "Toutes" || gamme === gammeFilter;

      return matchesSearch && matchesSpecialty && matchesGamme;
    });
  }, [products, query, specialtyFilter, gammeFilter]);

  const totalPages = Math.max(1, Math.ceil(filteredProducts.length / PRODUCTS_PER_PAGE));
  const safeCurrentPage = Math.min(currentPage, totalPages);
  const pageStart = (safeCurrentPage - 1) * PRODUCTS_PER_PAGE;
  const paginatedProducts = filteredProducts.slice(pageStart, pageStart + PRODUCTS_PER_PAGE);

  useEffect(() => {
    setCurrentPage(1);
  }, [query, specialtyFilter, gammeFilter]);

  useEffect(() => {
    if (currentPage > totalPages) {
      setCurrentPage(totalPages);
    }
  }, [currentPage, totalPages]);

  const selectedDomains = getProductDomains(selectedProduct);
  const selectedSpecialite = getProductSpecialty(selectedProduct);
  const selectedGamme = getProductGamme(selectedProduct);
  const selectedProductKey = getProductKey(selectedProduct);
  const userName = getDisplayName(currentUser);
  const hasActiveFilters = specialtyFilter !== "Tous" || gammeFilter !== "Toutes";

  function resetFilters() {
    setSpecialtyFilter("Tous");
    setGammeFilter("Toutes");
  }

  function handleLogout() {
    logoutAliaUser();
    navigate("/");
  }

  async function handleStartExpertSession() {
    if (!selectedProduct || startingSession) return;

    const productKey = getProductKey(selectedProduct);

    if (!productKey) {
      setError("Produit invalide : product_key manquant.");
      return;
    }

    setStartingSession(true);
    setError("");

    try {
      const result = await startAliaSession({
        mode: "expert",
        language: "fr",
        interlocuteur_type: "medecin",
        product_id: productKey,
        specialite: selectedSpecialite,
        save_crm: true,
      });

      const sessionId = result?.session?.id;
      const firstMessage =
        result?.message?.text ||
        result?.message?.text_fr ||
        result?.reply ||
        "";

      if (!sessionId) {
        throw new Error("Le backend n'a pas retourné de session_id.");
      }

      localStorage.setItem("alia_session_id", sessionId);
      localStorage.setItem("alia_mode", "expert");
      localStorage.setItem("alia_selected_product_name", selectedProduct.name || "");
      localStorage.setItem("alia_selected_product_key", productKey);
      localStorage.setItem("alia_selected_specialite", selectedSpecialite);

      sessionStorage.setItem("alia_expert_start_message", firstMessage);
      sessionStorage.setItem(
        "alia_expert_start_payload",
        JSON.stringify({
          sessionId,
          mode: "expert",
          productName: selectedProduct.name,
          productKey,
          specialite: selectedSpecialite,
          message: firstMessage,
          audioBase64: result?.audio_base64 || null,
          audioFormat: result?.audio_format || null,
        })
      );

      navigate(`${EXPERT_STAGE_ROUTE}?session_id=${encodeURIComponent(sessionId)}`, {
        state: {
          mode: "expert",
          sessionId,
          product: selectedProduct,
          productName: selectedProduct.name,
          productKey,
          specialite: selectedSpecialite,
          startMessage: firstMessage,
          startAudioBase64: result?.audio_base64 || null,
          startAudioFormat: result?.audio_format || null,
        },
      });
    } catch (err) {
      console.error(err);
      setError(err.message || "Impossible de lancer la session expert.");
    } finally {
      setStartingSession(false);
    }
  }

  return (
    <main className="catalog-page">
      <header className="catalog-navbar">
        <button className="catalog-brand" onClick={() => navigate("/")}>
          <img src="/logoDelexa.png" alt="DELEXA" />
          <span>ALIA</span>
        </button>

        <nav className="catalog-nav-actions" aria-label="Navigation catalogue">
          <button
            className="catalog-nav-btn"
            type="button"
            onClick={() => setIsUserModalOpen(true)}
          >
            <FontAwesomeIcon icon={faUser} />
            Espace utilisateur
          </button>

          <button
            className="catalog-nav-btn danger"
            type="button"
            onClick={handleLogout}
          >
            <FontAwesomeIcon icon={faRightFromBracket} />
            Se déconnecter
          </button>

          
        </nav>
      </header>

      <section className="catalog-hero catalog-hero-compact">
        <div className="catalog-hero-content">
          <div className="catalog-badge">
            <span className="catalog-badge-dot" />
            Mode expert · catalogue produit
          </div>

          <h1>
            Bienvenue, <span>{userName}</span>
          </h1>

          <p>
            Sélectionnez le produit que vous souhaitez travailler. ALIA Expert
            est à votre disposition, à tout moment et partout, pour préparer une
            visite claire, conforme et orientée terrain.
          </p>
        </div>

        <div className="catalog-hero-card catalog-launch-card">
          <div className="launch-card-icon">
            <FontAwesomeIcon icon={faRocket} />
          </div>

          <strong>Lancer une session expert</strong>

          <p>
            Choisissez un produit dans le catalogue, puis démarrez une session
            où ALIA ouvre directement la conversation avec le contexte produit.
          </p>

          

          <button
            className="hero-launch-action"
            type="button"
            onClick={handleStartExpertSession}
            disabled={!selectedProduct || startingSession}
          >
            {startingSession ? (
              <>
                <FontAwesomeIcon icon={faSpinner} spin />
                Lancement...
              </>
            ) : (
              <>
                <FontAwesomeIcon icon={faPlay} />
                Lancer avec le produit sélectionné
              </>
            )}
          </button>
        </div>
      </section>

      {error && (
        <section className="catalog-error">
          <FontAwesomeIcon icon={faTriangleExclamation} />
          <span>{error}</span>
        </section>
      )}

      <section className="catalog-workspace catalog-workspace-wide">
        <div className="catalog-products-zone">
          <div className="catalog-section-header">
            <div>
              <span>Produits actifs</span>
              <h2>
                {loadingProducts
                  ? "Chargement du catalogue..."
                  : `${filteredProducts.length} produit(s) trouvé(s)`}
              </h2>
              {!loadingProducts && filteredProducts.length > 0 && (
                <p className="catalog-page-count">
                  Page {safeCurrentPage} / {totalPages} · {paginatedProducts.length} affiché(s)
                </p>
              )}
            </div>

            <div className="catalog-section-actions">
              {hasActiveFilters && (
                <button
                  type="button"
                  className="catalog-reset-filters"
                  onClick={resetFilters}
                >
                  <FontAwesomeIcon icon={faRotateLeft} />
                  Réinitialiser
                </button>
              )}
            </div>
          </div>

          <div className="catalog-filters-panel">
            <div className="catalog-search catalog-search-wide">
              <FontAwesomeIcon icon={faMagnifyingGlass} />
              <input
                type="text"
                placeholder="Rechercher par nom, spécialité, gamme ou clé produit..."
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>

            <div className="catalog-filter-row">
              <div className="catalog-filter-block">
                <div className="catalog-filter-title">
                  <FontAwesomeIcon icon={faUserDoctor} />
                  <span>Spécialité</span>
                </div>

                <div className="catalog-filter-chips">
                  {specialties.map((item) => (
                    <button
                      key={item}
                      type="button"
                      className={specialtyFilter === item ? "active" : ""}
                      onClick={() => setSpecialtyFilter(item)}
                    >
                      {item}
                    </button>
                  ))}
                </div>
              </div>

              <div className="catalog-filter-block">
                <div className="catalog-filter-title">
                  <FontAwesomeIcon icon={faLayerGroup} />
                  <span>Gamme</span>
                </div>

                <div className="catalog-filter-chips">
                  {gammes.map((item) => (
                    <button
                      key={item}
                      type="button"
                      className={gammeFilter === item ? "active" : ""}
                      onClick={() => setGammeFilter(item)}
                    >
                      {item}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {loadingProducts ? (
            <div className="catalog-loading">
              <FontAwesomeIcon icon={faSpinner} spin />
              Chargement des produits...
            </div>
          ) : filteredProducts.length === 0 ? (
            <div className="catalog-empty">
              Aucun produit ne correspond à votre recherche.
            </div>
          ) : (
            <>
              <div className="catalog-grid">
                {paginatedProducts.map((product) => {
                const domains = getProductDomains(product);
                const isSelected =
                  selectedProduct &&
                  getProductKey(selectedProduct) === getProductKey(product);

                return (
                  <article
                    key={product.id || product.product_key}
                    className={`product-card ${isSelected ? "selected" : ""}`}
                    onClick={() => setSelectedProduct(product)}
                  >
                    <ProductVisual product={product} />

                    <div className="product-card-header">
                      <span>{getProductSpecialty(product)}</span>
                      <strong>{product.is_active ? "Actif" : "Inactif"}</strong>
                    </div>

                    <h3>{product.name}</h3>

                    <p>
                      {domains.length > 0
                        ? domains.join(" · ")
                        : "Médecine générale"}
                    </p>

                    
                  </article>
                );
                })}
              </div>
              {totalPages > 1 && (
              <div className="catalog-pagination" aria-label="Pagination des produits">
                <button
                  type="button"
                  className="catalog-pagination-btn"
                  onClick={() => setCurrentPage((page) => Math.max(1, page - 1))}
                  disabled={safeCurrentPage === 1}
                >
                  Précédent
                </button>

                <div className="catalog-pagination-pages">
                  {Array.from({ length: totalPages }).map((_, index) => {
                    const page = index + 1;
                    return (
                      <button
                        key={page}
                        type="button"
                        className={`catalog-pagination-dot ${page === safeCurrentPage ? "active" : ""}`}
                        onClick={() => setCurrentPage(page)}
                        aria-label={`Page ${page}`}
                      >
                        {page}
                      </button>
                    );
                  })}
                </div>

                <button
                  type="button"
                  className="catalog-pagination-btn"
                  onClick={() => setCurrentPage((page) => Math.min(totalPages, page + 1))}
                  disabled={safeCurrentPage === totalPages}
                >
                  Suivant
                </button>
              </div>
              )}
            </>
          )}
        </div>

        <aside className="catalog-detail-panel catalog-launch-panel">
          {selectedProduct ? (
            <>
              <span className="detail-label">Produit sélectionné</span>

              <div className="detail-image-preview">
                <ProductVisual
                  key={selectedProductKey || selectedProduct?.id || selectedProduct?.name}
                  product={selectedProduct}
                  variant="detail"
                />
              </div>

              <h2>{selectedProduct.name}</h2>

              <p>{getProductSubtitle(selectedProduct)}</p>

              <div className="detail-stat-grid">
                <div>
                  <span>Spécialité</span>
                  <strong>{selectedSpecialite}</strong>
                </div>

                <div>
                  <span>Gamme</span>
                  <strong>{selectedGamme}</strong>
                </div>

                
              </div>

              

             

              <button
                className="detail-action detail-action-primary"
                type="button"
                onClick={handleStartExpertSession}
                disabled={startingSession}
              >
                {startingSession ? (
                  <>
                    <FontAwesomeIcon icon={faSpinner} spin />
                    Lancement expert...
                  </>
                ) : (
                  <>
                    <FontAwesomeIcon icon={faPlay} />
                    Lancer ALIA Expert
                  </>
                )}
              </button>
            </>
          ) : (
            <div className="catalog-empty-detail">
              Sélectionnez un produit pour lancer ALIA Expert.
            </div>
          )}
        </aside>
      </section>

      <UserProfileModal
        open={isUserModalOpen}
        user={currentUser}
        onClose={() => setIsUserModalOpen(false)}
      />
    </main>
  );
}
