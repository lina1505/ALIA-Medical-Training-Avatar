import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  endAliaSession,
  getAliaSession,
  getStoredUser,
  logoutAliaUser,
  sendAliaMessage,
} from "../api/aliaApi";

const FRAME = (n) => `/assets/${n}.png`;


let currentAliaAudio = null;
let currentAliaAudioUrl = null;

function stopAliaAudio() {
  try {
    if (currentAliaAudio) {
      currentAliaAudio.pause();
      currentAliaAudio.currentTime = 0;
      currentAliaAudio.src = "";
      currentAliaAudio.load?.();
    }
  } catch (err) {
    console.error("stopAliaAudio error:", err);
  }

  if (currentAliaAudioUrl) {
    URL.revokeObjectURL(currentAliaAudioUrl);
  }

  currentAliaAudio = null;
  currentAliaAudioUrl = null;
}

function normalizeBase64Audio(audioBase64) {
  const raw = String(audioBase64 || "").trim();
  if (!raw) return { base64: "", mimeType: "audio/mpeg" };

  const match = raw.match(/^data:([^;]+);base64,(.*)$/i);
  if (match) {
    return {
      mimeType: match[1] || "audio/mpeg",
      base64: match[2] || "",
    };
  }

  return { base64: raw, mimeType: "audio/mpeg" };
}

function playAliaAudio(audioBase64, onDone) {
  const { base64, mimeType } = normalizeBase64Audio(audioBase64);
  if (!base64) return false;

  try {
    stopAliaAudio();

    const binary = window.atob(base64);
    const bytes = new Uint8Array(binary.length);

    for (let i = 0; i < binary.length; i += 1) {
      bytes[i] = binary.charCodeAt(i);
    }

    const blob = new Blob([bytes], { type: mimeType || "audio/mpeg" });
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);

    currentAliaAudio = audio;
    currentAliaAudioUrl = url;

    const cleanup = () => {
      if (currentAliaAudio === audio) {
        currentAliaAudio = null;
      }
      if (currentAliaAudioUrl === url) {
        URL.revokeObjectURL(url);
        currentAliaAudioUrl = null;
      }
      onDone?.();
    };

    audio.onended = cleanup;
    audio.onerror = cleanup;

    audio.play().catch((err) => {
      console.error("playAliaAudio error:", err);
      cleanup();
    });

    return true;
  } catch (err) {
    console.error("playAliaAudio error:", err);
    stopAliaAudio();
    onDone?.();
    return false;
  }
}

const MODES = {
  listen: [
    [8, 8, 8, 2, 3, 4, 8, 8, 8, 2, 3, 4, 8],
    [8, 8, 5, 6, 5, 8, 8, 2, 3, 4, 8],
    [8, 8, 7, 8, 8, 2, 3, 4, 8, 8],
  ],
  talk: [
    [11, 11, 12, 13, 12, 11, 2, 3, 4, 11, 13, 12, 11],
    [11, 12, 12, 11, 13, 13, 12, 11, 2, 3, 4, 11],
    [11, 13, 12, 11, 12, 13, 11, 2, 3, 4, 11],
  ],
};

const LOOP_MODES = new Set(["listen", "talk"]);

function randomVariant(mode) {
  const variants = MODES[mode] || MODES.listen;
  return variants[Math.floor(Math.random() * variants.length)];
}

function getCrossfadeSeconds(mode) {
  if (mode === "talk") return 0;
  if (mode === "listen") return 0.025;
  return 0.025;
}

function getDelay(mode, frame) {
  if (mode === "listen") {
    if (frame === 2) return 115;
    if (frame === 3) return 135;
    if (frame === 4) return 115;
    if (frame === 5) return 460;
    if (frame === 6) return 560;
    if (frame === 7) return 680;
    if (frame === 8) return 900 + Math.floor(Math.random() * 520);
    return 650;
  }

  if (mode === "talk") {
    if (frame === 2) return 85;
    if (frame === 3) return 105;
    if (frame === 4) return 85;
    if (frame === 11) return 115 + Math.floor(Math.random() * 32);
    if (frame === 12) return 128 + Math.floor(Math.random() * 36);
    if (frame === 13) return 142 + Math.floor(Math.random() * 42);
    return 125;
  }

  return 500;
}

function makeAnimationState(mode = "listen") {
  const sequence = randomVariant(mode);
  return {
    mode,
    sequence,
    frameIndex: 0,
    delays: sequence.map((frame) => getDelay(mode, frame)),
  };
}

function animationReducer(state, action) {
  switch (action.type) {
    case "CHANGE_MODE": {
      if (action.mode === state.mode && !action.force) return state;
      return makeAnimationState(action.mode);
    }

    case "ADVANCE": {
      const next = state.frameIndex + 1;
      if (next < state.sequence.length) {
        return { ...state, frameIndex: next };
      }

      if (LOOP_MODES.has(state.mode)) {
        return makeAnimationState(state.mode);
      }

      return makeAnimationState("listen");
    }

    default:
      return state;
  }
}

function CrossFadeImage({ src, mode }) {
  const [layers, setLayers] = useState({ a: src, b: src, front: "a" });
  const previousSrc = useRef(src);

  useEffect(() => {
    if (src === previousSrc.current) return undefined;
    previousSrc.current = src;

    let cancelled = false;
    const img = new Image();
    img.decoding = "sync";
    img.loading = "eager";

    let swapped = false;
    const swap = () => {
      if (cancelled || swapped) return;
      swapped = true;
      setLayers((current) => {
        if (current.front === "a") {
          return { a: current.a, b: src, front: "b" };
        }
        return { a: src, b: current.b, front: "a" };
      });
    };

    img.onload = swap;
    img.onerror = swap;
    img.src = src;

    if (img.complete) swap();

    return () => {
      cancelled = true;
      img.onload = null;
      img.onerror = null;
    };
  }, [src]);

  const crossfade = getCrossfadeSeconds(mode);
  const transition = crossfade <= 0 ? "none" : `opacity ${crossfade}s cubic-bezier(0.22, 1, 0.36, 1)`;

  const imgStyle = {
    position: "absolute",
    inset: 0,
    width: "100%",
    height: "100%",
    objectFit: "contain",
    userSelect: "none",
    pointerEvents: "none",
    transition,
    willChange: "opacity, transform",
    transform: "translateZ(0)",
    WebkitTransform: "translateZ(0)",
    backfaceVisibility: "hidden",
  };

  return (
    <div
      style={{
        position: "relative",
        zIndex: 2,
        width: "min(112%, 520px)",
        height: "100%",
        overflow: "visible",
        willChange: "transform, opacity",
        transform: "translateZ(0)",
        WebkitTransform: "translateZ(0)",
        backfaceVisibility: "hidden",
        filter: "drop-shadow(0 0 42px rgba(103,232,249,.28))",
      }}
    >
      <img
        src={layers.a}
        alt=""
        draggable="false"
        decoding="sync"
        loading="eager"
        style={{ ...imgStyle, opacity: layers.front === "a" ? 1 : 0 }}
      />
      <img
        src={layers.b}
        alt=""
        draggable="false"
        decoding="sync"
        loading="eager"
        style={{ ...imgStyle, opacity: layers.front === "b" ? 1 : 0 }}
      />
    </div>
  );
}

function normalizeText(value) {
  return String(value || "").trim();
}

function cleanAliaDisplayText(value) {
  return String(value || "")
    // Supprime le Markdown qui apparaît parfois dans les réponses du mode expert.
    .replace(/\*\*/g, "")
    .replace(/\*/g, "")

    // Supprime les titres Markdown éventuels.
    .replace(/^#{1,6}\s*/gm, "")

    // Supprime les mots de structure seulement quand ils sont utilisés comme titre.
    // On ne touche pas à une phrase normale contenant ces mots.
    .replace(/^\s*(Introduction|Conclusion|Réponse|Reponse|Conseil|Analyse|Résumé|Resume)\s*:\s*/gim, "")
    .replace(/^\s*(Introduction|Conclusion|Réponse|Reponse|Conseil|Analyse|Résumé|Resume)\s*$/gim, "")

    // Nettoyage léger des espaces créés par les suppressions.
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function getDisplayName(user) {
  if (!user) return "Délégué";

  const fullName =
    user.full_name ||
    user.name ||
    user.username ||
    user.user_metadata?.full_name ||
    [user.first_name, user.last_name].filter(Boolean).join(" ");

  if (fullName && String(fullName).trim()) return String(fullName).trim();
  if (user.email) return String(user.email).split("@")[0];

  return "Délégué";
}

function getProductFromNavigation(location) {
  const state = location.state || {};

  let savedPayload = null;
  try {
    savedPayload = JSON.parse(sessionStorage.getItem("alia_expert_start_payload") || "null");
  } catch {
    savedPayload = null;
  }

  return {
    sessionId:
      state.sessionId ||
      savedPayload?.sessionId ||
      new URLSearchParams(window.location.search).get("session_id") ||
      localStorage.getItem("alia_session_id") ||
      "",

    productName:
      state.productName ||
      state.product?.name ||
      savedPayload?.productName ||
      localStorage.getItem("alia_selected_product_name") ||
      "Produit sélectionné",

    productKey:
      state.productKey ||
      state.product?.product_key ||
      savedPayload?.productKey ||
      localStorage.getItem("alia_selected_product_key") ||
      "",

    gamme:
      state.product?.gamme ||
      savedPayload?.gamme ||
      localStorage.getItem("alia_selected_product_gamme") ||
      "Gamme non précisée",

    specialite:
      state.specialite ||
      state.product?.medical_domains?.[0] ||
      savedPayload?.specialite ||
      localStorage.getItem("alia_selected_specialite") ||
      "Médecine générale",

    startMessage:
      state.startMessage ||
      savedPayload?.message ||
      sessionStorage.getItem("alia_expert_start_message") ||
      "",

    startAudioBase64:
      state.startAudioBase64 ||
      savedPayload?.audioBase64 ||
      null,
  };
}

function nowLabel() {
  const d = new Date();
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function ExpertTopBar({
  productName,
  gamme,
  specialite,
  onBack,
  onLogout,
  onFinish,
  finishing,
}) {
  return (
    <header className="expert-topbar">
      <div className="expert-brand">
        <img src="/logoDelexa.png" alt="ALIA" />
        <div>
          <span>ALIA EXPERT</span>
          <strong>Délégué à votre disposition : ALIA</strong>
        </div>
      </div>

      <div className="expert-session-meta">
        <div>
          <span>Produit</span>
          <strong>{productName}</strong>
        </div>
        <div>
          <span>Gamme</span>
          <strong>{gamme}</strong>
        </div>
        <div>
          <span>Spécialité</span>
          <strong>{specialite}</strong>
        </div>
      </div>

      <nav className="expert-actions">
        
        <button type="button" onClick={onFinish} disabled={finishing} className="primary">
          {finishing ? "Fin en cours..." : "Finir simulation"}
        </button>
        <button type="button" onClick={onLogout} disabled={finishing} className="danger">
          Déconnexion
        </button>
      </nav>
    </header>
  );
}

function AliaPresence({ mode }) {
  const [animState, dispatchAnimation] = useReducer(
    animationReducer,
    null,
    () => makeAnimationState(mode || "listen")
  );

  useEffect(() => {
    dispatchAnimation({ type: "CHANGE_MODE", mode: mode || "listen" });
  }, [mode]);

  useEffect(() => {
    const frame = animState.sequence[animState.frameIndex] ?? 8;
    const delay = animState.delays[animState.frameIndex] ?? getDelay(animState.mode, frame);
    const timer = window.setTimeout(() => {
      dispatchAnimation({ type: "ADVANCE" });
    }, delay);

    return () => window.clearTimeout(timer);
  }, [animState]);

  const frame = animState.sequence[animState.frameIndex] ?? 8;
  const isTalking = animState.mode === "talk";

  return (
    <aside className={`expert-presence ${isTalking ? "is-talking" : "is-listening"}`}>
      <div className="expert-orb" />
      <CrossFadeImage src={FRAME(frame)} mode={animState.mode} />
      <div className="expert-presence-label">
        <span />
        {isTalking ? "ALIA répond" : "ALIA est disponible"}
      </div>
    </aside>
  );
}

function MessageBubble({ message }) {
  const isAlia = message.speaker === "ALIA";

  return (
    <div className={`expert-message ${isAlia ? "alia" : "user"}`}>
      <div className="expert-message-head">
        <span>{message.time}</span>
        <strong>{message.speaker}</strong>
      </div>
      <div className="expert-message-body">{message.text}</div>
    </div>
  );
}

export default function AliaExpertStage() {
  const navigate = useNavigate();
  const location = useLocation();

  const initial = useMemo(() => getProductFromNavigation(location), [location]);
  const user = useMemo(() => getStoredUser(), []);

  const [sessionId, setSessionId] = useState(initial.sessionId);
  const [messages, setMessages] = useState([]);
  const [inputValue, setInputValue] = useState("");
  const [status, setStatus] = useState("Connexion à la session expert...");
  const [loadingReply, setLoadingReply] = useState(false);
  const [finishing, setFinishing] = useState(false);
  const [aliaMode, setAliaMode] = useState(initial.startMessage ? "talk" : "listen");

  const scrollRef = useRef(null);
  const endedRef = useRef(false);
  const initializedRef = useRef(false);
  const aliaSpeechTimerRef = useRef(null);

  const userName = getDisplayName(user);

  const clearAliaSpeechTimer = useCallback(() => {
    if (aliaSpeechTimerRef.current) {
      window.clearTimeout(aliaSpeechTimerRef.current);
      aliaSpeechTimerRef.current = null;
    }
  }, []);

  const addMessage = useCallback((speaker, text) => {
    const clean = normalizeText(text);
    if (!clean) return;

    setMessages((prev) => [
      ...prev,
      {
        id: `${Date.now()}-${prev.length}`,
        speaker,
        text: clean,
        time: nowLabel(),
      },
    ]);
  }, []);

  const addAliaMessage = useCallback((text, audioBase64 = null) => {
    const clean = cleanAliaDisplayText(text);
    if (!clean) return;

    addMessage("ALIA", clean);
    clearAliaSpeechTimer();
    setAliaMode("talk");

    const fallbackDelay = Math.min(8500, Math.max(1800, clean.length * 34));
    let audioStarted = false;

    if (audioBase64) {
      audioStarted = playAliaAudio(audioBase64, () => {
        clearAliaSpeechTimer();
        setAliaMode("listen");
      });
    }

    if (!audioStarted) {
      aliaSpeechTimerRef.current = window.setTimeout(() => {
        setAliaMode("listen");
        aliaSpeechTimerRef.current = null;
      }, fallbackDelay);
    }
  }, [addMessage, clearAliaSpeechTimer]);

  useEffect(() => {
    requestAnimationFrame(() => {
      scrollRef.current?.scrollTo({
        top: scrollRef.current.scrollHeight,
        behavior: "smooth",
      });
    });
  }, [messages.length]);


  useEffect(() => {
    return () => {
      clearAliaSpeechTimer();
      stopAliaAudio();
    };
  }, [clearAliaSpeechTimer]);

  useEffect(() => {
    if (initializedRef.current) return;
    initializedRef.current = true;

    async function boot() {
      if (!sessionId) {
        setStatus("Aucune session expert détectée. Retournez au catalogue produit.");
        return;
      }

      try {
        const state = await getAliaSession(sessionId);
        setSessionId(sessionId);
        localStorage.setItem("alia_session_id", sessionId);
        setStatus("Session expert connectée.");

        const opening =
          initial.startMessage ||
          state?.dialogue?.current_response ||
          state?.message?.text ||
          "";

        if (opening) {
          addAliaMessage(opening, initial.startAudioBase64);
        } else {
          addAliaMessage(
            `Bonjour ${userName}. Je suis à votre disposition pour travailler l’argumentaire de ${initial.productName}. Par quoi souhaitez-vous commencer ?`
          );
        }
      } catch (err) {
        console.error(err);
        setStatus(`Session expert inaccessible : ${err.message}`);
      }
    }

    boot();
  }, [addAliaMessage, initial.productName, initial.startAudioBase64, initial.startMessage, sessionId, userName]);

  async function safeEndSession() {
    if (endedRef.current || !sessionId) return null;

    endedRef.current = true;
    clearAliaSpeechTimer();
    stopAliaAudio();
    setAliaMode("listen");
    setFinishing(true);
    setStatus("Clôture de la session expert...");

    try {
      const result = await endAliaSession(sessionId, true);
      setStatus("Session expert terminée et CRM sauvegardé.");
      return result;
    } catch (err) {
      console.error(err);
      setStatus(`Erreur pendant la clôture : ${err.message}`);
      endedRef.current = false;
      return null;
    } finally {
      setFinishing(false);
    }
  }

  async function handleBack() {
    await safeEndSession();
    navigate("/catalogue-produits");
  }

  async function handleLogout() {
    await safeEndSession();
    logoutAliaUser();
    navigate("/");
  }

  async function handleFinish() {
    await safeEndSession();
    navigate("/catalogue-produits");
  }

  async function handleSend() {
    const clean = normalizeText(inputValue);
    if (!clean || loadingReply || finishing || !sessionId) return;

    setInputValue("");
    setLoadingReply(true);
    setAliaMode("listen");
    setStatus("ALIA prépare une réponse expert...");

    addMessage(userName, clean);

    try {
      const response = await sendAliaMessage(sessionId, clean);
      const aliaText =
        response?.message?.text_fr ||
        response?.message?.text ||
        "Je n’ai pas reçu de réponse exploitable du backend.";

      addAliaMessage(aliaText, response?.audio_base64);
      setStatus(`Réponse reçue · tour ${response?.meta?.turn_count ?? "expert"}`);
    } catch (err) {
      console.error(err);
      addAliaMessage(`Erreur backend : ${err.message}`);
      setStatus(`Erreur message : ${err.message}`);
    } finally {
      setLoadingReply(false);
    }
  }

  return (
    <main className="expert-stage">
      <style>{`
        .expert-stage {
          min-height: 100vh;
          overflow: hidden;
          color: #eaffff;
          background:
            radial-gradient(circle at 68% 45%, rgba(45,212,191,.26), transparent 35%),
            radial-gradient(circle at 24% 18%, rgba(103,232,249,.20), transparent 34%),
            linear-gradient(135deg, #061923 0%, #0d3440 45%, #071a25 100%);
          font-family: Inter, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
          position: relative;
        }

        .expert-stage::before {
          content: "";
          position: absolute;
          inset: 0;
          background-image:
            linear-gradient(rgba(103,232,249,.075) 1px, transparent 1px),
            linear-gradient(90deg, rgba(103,232,249,.055) 1px, transparent 1px);
          background-size: 44px 44px;
          opacity: .72;
          pointer-events: none;
        }

        .expert-topbar {
          position: relative;
          z-index: 20;
          width: min(94%, 1540px);
          margin: 20px auto 0;
          min-height: 76px;
          padding: 14px 18px;
          border-radius: 28px;
          display: grid;
          grid-template-columns: 270px minmax(0, 1fr) auto;
          align-items: center;
          gap: 18px;
          background: rgba(4, 25, 34, .76);
          border: 1px solid rgba(103,232,249,.22);
          backdrop-filter: blur(26px);
          box-shadow: 0 24px 70px rgba(0,0,0,.24);
        }

        .expert-brand {
          display: flex;
          align-items: center;
          gap: 12px;
          min-width: 0;
        }

        .expert-brand img {
          width: 40px;
          height: 40px;
          object-fit: contain;
          border-radius: 12px;
        }

        .expert-brand span,
        .expert-session-meta span {
          display: block;
          color: #67e8f9;
          font-size: 10px;
          font-weight: 950;
          letter-spacing: .18em;
          text-transform: uppercase;
        }

        .expert-brand strong {
          display: block;
          margin-top: 4px;
          color: #ffffff;
          font-size: 13px;
          white-space: nowrap;
        }

        .expert-session-meta {
          display: grid;
          grid-template-columns: 1.2fr .7fr .8fr;
          gap: 12px;
          min-width: 0;
        }

        .expert-session-meta div {
          min-width: 0;
          padding: 10px 12px;
          border-radius: 16px;
          background: rgba(255,255,255,.08);
          border: 1px solid rgba(255,255,255,.10);
        }

        .expert-session-meta strong {
          display: block;
          margin-top: 4px;
          color: #f2ffff;
          font-size: 13px;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }

        .expert-actions {
          display: flex;
          align-items: center;
          justify-content: flex-end;
          gap: 10px;
        }

        .expert-actions button {
          height: 42px;
          padding: 0 15px;
          border-radius: 999px;
          border: 1px solid rgba(235,252,255,.18);
          background: rgba(255,255,255,.08);
          color: #eaffff;
          font-weight: 900;
          cursor: pointer;
          white-space: nowrap;
        }

        .expert-actions button.primary {
          border: 0;
          color: #03161a;
          background: linear-gradient(135deg, #67e8f9, #2dd4bf);
          box-shadow: 0 0 28px rgba(103,232,249,.28);
        }

        .expert-actions button.danger {
          color: #ffd4dc;
          background: rgba(255,90,105,.14);
          border-color: rgba(255,130,145,.26);
        }

        .expert-actions button:disabled {
          opacity: .55;
          cursor: not-allowed;
        }

        .expert-layout {
          position: relative;
          z-index: 5;
          width: min(94%, 1540px);
          height: calc(100vh - 118px);
          margin: 20px auto 0;
          display: grid;
          grid-template-columns: minmax(0, 1fr) 420px;
          gap: 22px;
          align-items: stretch;
        }

        .expert-chat {
          min-width: 0;
          height: 100%;
          border-radius: 34px;
          overflow: hidden;
          display: flex;
          flex-direction: column;
          background:
            linear-gradient(145deg, rgba(235,252,255,.16), rgba(3,20,30,.56)),
            radial-gradient(circle at 20% 10%, rgba(103,232,249,.16), transparent 40%);
          border: 1px solid rgba(103,232,249,.24);
          backdrop-filter: blur(26px);
          box-shadow: 0 28px 86px rgba(0,0,0,.28);
        }

        .expert-chat-head {
          padding: 22px 24px;
          border-bottom: 1px solid rgba(235,252,255,.12);
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 14px;
        }

        .expert-chat-head h1 {
          margin: 0;
          color: #ffffff;
          font-size: clamp(1.6rem, 2.5vw, 2.7rem);
          letter-spacing: -.05em;
        }

        .expert-chat-head p {
          margin: 6px 0 0;
          color: rgba(235,252,255,.72);
          line-height: 1.5;
        }

        .expert-status {
          flex-shrink: 0;
          max-width: 360px;
          padding: 10px 14px;
          border-radius: 999px;
          color: #67e8f9;
          background: rgba(103,232,249,.10);
          border: 1px solid rgba(103,232,249,.22);
          font-weight: 850;
          font-size: 12px;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }

        .expert-messages {
          flex: 1;
          min-height: 0;
          overflow-y: auto;
          padding: 24px;
          display: flex;
          flex-direction: column;
          gap: 16px;
          scrollbar-width: thin;
          scrollbar-color: rgba(103,232,249,.70) rgba(255,255,255,.08);
        }

        .expert-message {
          display: flex;
          flex-direction: column;
          gap: 7px;
        }

        .expert-message.user {
          align-items: flex-end;
        }

        .expert-message-head {
          padding: 0 12px;
          display: flex;
          align-items: center;
          gap: 9px;
          color: rgba(235,252,255,.66);
          font-size: 11px;
          font-family: "Courier New", monospace;
          letter-spacing: .12em;
        }

        .expert-message-head strong {
          color: #67e8f9;
        }

        .expert-message.user .expert-message-head strong {
          color: #ffffff;
        }

        .expert-message-body {
          max-width: min(780px, 86%);
          padding: 17px 20px;
          border-radius: 24px 24px 24px 8px;
          color: #07242f;
          background: linear-gradient(150deg, rgba(236,253,255,.96), rgba(103,232,249,.28));
          border: 1px solid rgba(103,232,249,.38);
          box-shadow: 0 18px 48px rgba(0,0,0,.18), inset 0 1px 0 rgba(255,255,255,.9);
          font-size: 16px;
          line-height: 1.65;
          font-weight: 650;
          white-space: pre-wrap;
        }

        .expert-message.user .expert-message-body {
          border-radius: 24px 24px 8px 24px;
          background: linear-gradient(150deg, rgba(213,246,255,.95), rgba(186,230,253,.78));
        }

        .expert-input-bar {
          padding: 14px;
          display: grid;
          grid-template-columns: minmax(0, 1fr) 58px;
          gap: 10px;
          background: rgba(3,20,30,.62);
          border-top: 1px solid rgba(235,252,255,.12);
        }

        .expert-input-bar input {
          min-width: 0;
          height: 58px;
          border: 1px solid rgba(235,252,255,.20);
          outline: 0;
          border-radius: 999px;
          padding: 0 20px;
          color: #ffffff;
          background: rgba(255,255,255,.10);
          font-size: 15px;
          font-weight: 700;
        }

        .expert-input-bar input::placeholder {
          color: rgba(235,252,255,.48);
        }

        .expert-input-bar button {
          height: 58px;
          width: 58px;
          border-radius: 50%;
          border: 0;
          color: #03161a;
          background: linear-gradient(135deg, #67e8f9, #2dd4bf);
          font-size: 22px;
          font-weight: 950;
          cursor: pointer;
          box-shadow: 0 0 30px rgba(103,232,249,.34);
        }

        .expert-input-bar button:disabled,
        .expert-input-bar input:disabled {
          opacity: .55;
          cursor: not-allowed;
        }

        .expert-side {
          height: 100%;
          min-width: 0;
          display: flex;
          flex-direction: column;
          gap: 18px;
        }

        .expert-presence {
          position: relative;
          flex: 1;
          min-height: 430px;
          border-radius: 34px;
          overflow: hidden;
          display: flex;
          align-items: center;
          justify-content: center;
          background:
            radial-gradient(circle at 50% 42%, rgba(103,232,249,.22), transparent 44%),
            linear-gradient(145deg, rgba(235,252,255,.11), rgba(3,20,30,.58));
          border: 1px solid rgba(103,232,249,.24);
          box-shadow: 0 28px 86px rgba(0,0,0,.24);
          backdrop-filter: blur(26px);
        }

        .expert-orb {
          position: absolute;
          width: 320px;
          height: 320px;
          border-radius: 50%;
          background: radial-gradient(circle, rgba(103,232,249,.18), transparent 65%);
          filter: blur(10px);
          animation: pulseExpert 3.2s ease-in-out infinite;
        }

        .expert-presence img {
          position: relative;
          z-index: 2;
          width: min(112%, 520px);
          height: auto;
          object-fit: contain;
          opacity: .88;
          filter: drop-shadow(0 0 42px rgba(103,232,249,.28));
          user-select: none;
          pointer-events: none;
        }

        .expert-presence.is-talking .expert-orb {
          animation-duration: 1.35s;
          opacity: 1;
        }

        .expert-presence.is-talking .expert-presence-label span {
          background: #2dd4bf;
          box-shadow: 0 0 18px #2dd4bf;
          animation: pulseExpert 1.05s ease-in-out infinite;
        }

        .expert-presence-label {
          position: absolute;
          left: 22px;
          right: 22px;
          bottom: 22px;
          height: 46px;
          border-radius: 999px;
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 10px;
          color: #eaffff;
          background: rgba(3,20,30,.70);
          border: 1px solid rgba(103,232,249,.25);
          font-weight: 900;
          letter-spacing: .08em;
          text-transform: uppercase;
          font-size: 12px;
        }

        .expert-presence-label span {
          width: 9px;
          height: 9px;
          border-radius: 50%;
          background: #67e8f9;
          box-shadow: 0 0 16px #67e8f9;
        }

        .expert-info-card {
          flex-shrink: 0;
          padding: 20px;
          border-radius: 28px;
          background: rgba(235,252,255,.12);
          border: 1px solid rgba(103,232,249,.22);
          backdrop-filter: blur(24px);
        }

        .expert-info-card span {
          color: #67e8f9;
          font-size: 11px;
          font-weight: 950;
          letter-spacing: .16em;
          text-transform: uppercase;
        }

        .expert-info-card h2 {
          margin: 10px 0 0;
          color: #ffffff;
          line-height: 1.05;
        }

        .expert-info-card p {
          color: rgba(235,252,255,.70);
          line-height: 1.6;
        }

        @keyframes pulseExpert {
          0%, 100% { opacity: .62; transform: scale(.98); }
          50% { opacity: 1; transform: scale(1.06); }
        }

        @media (max-width: 1100px) {
          .expert-topbar {
            grid-template-columns: 1fr;
            border-radius: 28px;
          }

          .expert-session-meta {
            grid-template-columns: 1fr;
          }

          .expert-actions {
            justify-content: flex-start;
            flex-wrap: wrap;
          }

          .expert-layout {
            height: auto;
            min-height: calc(100vh - 118px);
            grid-template-columns: 1fr;
            padding-bottom: 30px;
          }

          .expert-chat {
            min-height: 620px;
          }

          .expert-side {
            display: none;
          }
        }

        @media (max-width: 680px) {
          .expert-topbar,
          .expert-layout {
            width: 94%;
          }

          .expert-chat-head {
            flex-direction: column;
            align-items: flex-start;
          }

          .expert-status {
            max-width: 100%;
          }

          .expert-message-body {
            max-width: 94%;
          }
        }
      `}</style>

      <ExpertTopBar
        productName={initial.productName}
        gamme={initial.gamme}
        specialite={initial.specialite}
        onBack={handleBack}
        onLogout={handleLogout}
        onFinish={handleFinish}
        finishing={finishing}
      />

      <section className="expert-layout">
        <section className="expert-chat">
          <div className="expert-chat-head">
            <div>
              <h1>Conversation Expert</h1>
              <p>
                Bonjour {userName}. ALIA commence la session et vous accompagne
                sur l’argumentaire produit, les objections et la conformité.
              </p>
            </div>
            <div className="expert-status" title={status}>
              {status}
            </div>
          </div>

          <div ref={scrollRef} className="expert-messages">
            {messages.map((message) => (
              <MessageBubble key={message.id} message={message} />
            ))}
          </div>

          <div className="expert-input-bar">
            <input
              value={inputValue}
              disabled={loadingReply || finishing || !sessionId}
              placeholder={
                !sessionId
                  ? "Session expert requise..."
                  : loadingReply
                  ? "ALIA prépare la réponse..."
                  : "Écrivez votre question ou demande d’aide à ALIA..."
              }
              onChange={(event) => setInputValue(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.repeat) {
                  event.preventDefault();
                  handleSend();
                }
              }}
            />

            <button
              type="button"
              onClick={handleSend}
              disabled={loadingReply || finishing || !sessionId || !inputValue.trim()}
              aria-label="Envoyer"
            >
              {loadingReply ? "…" : "➤"}
            </button>
          </div>
        </section>

        <aside className="expert-side">
          <AliaPresence mode={aliaMode} />

          <div className="expert-info-card">
            <span>Produit en cours</span>
            <h2>{initial.productName}</h2>
            <p>
              Gamme : <strong>{initial.gamme}</strong>
              <br />
              Spécialité : <strong>{initial.specialite}</strong>
            </p>
          </div>
        </aside>
      </section>
    </main>
  );
}
