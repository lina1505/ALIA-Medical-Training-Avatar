import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import CameraWidget from "./CameraWidget";  // ← ajouter cette ligne


const ALIA_FRAME_EXT = (typeof import.meta !== "undefined" && import.meta.env?.VITE_ALIA_FRAME_EXT) || "png";
const FRAME = (n) => `/assets/${n}.${ALIA_FRAME_EXT}`;

const API_BASE_URL =
  (typeof import.meta !== "undefined" && import.meta.env?.VITE_ALIA_API_URL) ||
  "http://localhost:8000";

function getAuthHeaders() {
  const token = typeof window !== "undefined"
    ? window.localStorage.getItem("access_token")
    : null;

  if (!token) {
    throw new Error("Token manquant. Connecte-toi avant de lancer la simulation.");
  }

  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${token}`,
  };
}

async function readApiError(response) {
  try {
    const data = await response.json();
    if (Array.isArray(data?.detail)) {
      return data.detail
        .map((item) => `${item.loc?.join(".") || "field"}: ${item.msg}`)
        .join(" | ");
    }
    return data?.detail || data?.message || JSON.stringify(data);
  } catch (_) {
    return response.statusText || "Erreur API";
  }
}

async function getAliaSession(sessionId) {
  const cleanSessionId = String(sessionId || "").trim();
  if (!cleanSessionId) throw new Error("session_id manquant côté frontend.");

  const response = await fetch(`${API_BASE_URL}/sessions/${cleanSessionId}`, {
    method: "GET",
    headers: getAuthHeaders(),
  });

  if (!response.ok) throw new Error(await readApiError(response));
  return response.json();
}

// Sar changement houni stress
async function sendAliaMessage(sessionId, message, frameBlob = null, audioBlob = null) {
  const cleanSessionId = String(sessionId || "").trim();
  if (!cleanSessionId) throw new Error("session_id manquant côté frontend.");

  // Si frame ou audio dispo → multipart
  if (frameBlob || audioBlob) {
    const token = typeof window !== "undefined"
      ? window.localStorage.getItem("access_token")
      : null;
    const formData = new FormData();
    formData.append("message", message);
    if (frameBlob) formData.append("image", frameBlob, "frame.jpg");
    if (audioBlob) formData.append("audio", audioBlob, "recording.webm"); // ← ajout

    const response = await fetch(
      `${API_BASE_URL}/sessions/${cleanSessionId}/message`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: formData,
      }
    );
    if (!response.ok) throw new Error(await readApiError(response));
    return response.json();
  }

  // Pas de frame ni audio → JSON classique
  const response = await fetch(
    `${API_BASE_URL}/sessions/${cleanSessionId}/message-json`,
    {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({ message }),
    }
  );
  if (!response.ok) throw new Error(await readApiError(response));
  return response.json();
}

async function endAliaSession(sessionId, saveCrm = true) {
  const cleanSessionId = String(sessionId || "").trim();
  if (!cleanSessionId) throw new Error("session_id manquant côté frontend.");

  const response = await fetch(`${API_BASE_URL}/sessions/${cleanSessionId}/end`, {
    method: "POST",
    headers: getAuthHeaders(),
    body: JSON.stringify({ save_crm: saveCrm }),
  });

  if (!response.ok) throw new Error(await readApiError(response));
  return response.json();
}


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

function playAliaAudio(audioBase64) {
  const { base64, mimeType } = normalizeBase64Audio(audioBase64);
  if (!base64) return;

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
    };

    audio.onended = cleanup;
    audio.onerror = cleanup;

    audio.play().catch((err) => {
      console.error("playAliaAudio error:", err);
      cleanup();
    });
  } catch (err) {
    console.error("playAliaAudio error:", err);
    stopAliaAudio();
  }
}


function findFirstHtmlPath(value, depth = 0) {
  if (!value || depth > 8) return null;

  if (typeof value === "string") {
    const normalized = value.replace(/\\/g, "/");
    if (normalized.toLowerCase().endsWith(".html")) return normalized;
    return null;
  }

  if (Array.isArray(value)) {
    for (const item of value) {
      const found = findFirstHtmlPath(item, depth + 1);
      if (found) return found;
    }
    return null;
  }

  if (typeof value === "object") {
    for (const key of ["html_url", "report_url", "report_html_url", "html_path", "report_html", "report_path", "path"]) {
      const found = findFirstHtmlPath(value[key], depth + 1);
      if (found) return found;
    }
    for (const item of Object.values(value)) {
      const found = findFirstHtmlPath(item, depth + 1);
      if (found) return found;
    }
  }

  return null;
}

function buildReportUrl(endResult) {
  const explicitUrl =
    endResult?.report?.html_url ||
    endResult?.report?.public_url ||
    endResult?.report?.url ||
    endResult?.report?.report_url ||
    endResult?.report_url ||
    endResult?.html_url ||
    endResult?.public_html_url ||
    endResult?.scoring?.report?.html_url ||
    endResult?.scoring?.report?.public_url ||
    endResult?.scoring_result?.report?.html_url ||
    endResult?.scoring_result?.report?.public_url;

  if (explicitUrl) {
    const url = String(explicitUrl).trim();
    if (/^https?:\/\//i.test(url)) return url;

    // Seulement les chemins API explicites peuvent être préfixés par le backend.
    // On évite de reconstruire /reports/<fichier>.html parce que cette route
    // exige Authorization ou n'existe pas forcément côté FastAPI.
    if (url.startsWith("/")) return `${API_BASE_URL}${url}`;
    return null;
  }

  const htmlPath = findFirstHtmlPath(endResult);
  if (!htmlPath) return null;

  const normalizedPath = String(htmlPath).replace(/\\/g, "/").trim();

  // Cas idéal : le backend renvoie l'URL publique Supabase complète.
  if (/^https?:\/\//i.test(normalizedPath)) return normalizedPath;

  // Cas local Windows/Linux : ne pas construire /reports/fichier.html ici.
  // L'affichage doit passer par report.html_url Supabase ou le debrief.
  return null;
}

async function getSessionDebrief(sessionId) {
  const cleanSessionId = String(sessionId || "").trim();
  if (!cleanSessionId) return null;

  const response = await fetch(`${API_BASE_URL}/reports/sessions/${cleanSessionId}/debrief`, {
    method: "GET",
    headers: getAuthHeaders(),
  });

  if (!response.ok) return null;
  return response.json();
}

function getSessionIdFromResult(result) {
  return (
    result?.session?.id ||
    result?.session_id ||
    result?.id ||
    result?.scoring?.session_id ||
    result?.scoring_result?.session_id ||
    (typeof window !== "undefined" ? window.localStorage.getItem("alia_session_id") : "") ||
    ""
  );
}

function getScoringSummary(endResult) {
  const result = endResult?.scoring_result || endResult?.scoring?.result || endResult?.scoring || {};
  const score =
    result?.global_score ??
    result?.score_global ??
    result?.score ??
    endResult?.scoring?.global_score ??
    endResult?.scoring?.score_global;
  const level =
    result?.niveau_atteint ??
    result?.level_reached ??
    result?.niveau ??
    endResult?.session?.mode;
  const passed =
    result?.threshold_passed ??
    result?.seuil_passe ??
    result?.passed;

  return {
    score: score !== undefined && score !== null ? String(score) : "—",
    level: level || "—",
    passed,
  };
}


const LAYOUT = {
  panelLeft: "30.5%",
  panelTop: "18vh",
  panelWidth: "min(48vw, 780px)",
  panelHeight: "50vh",

  aliaLeft: "60vw",
  aliaTop: "12vh",
  aliaWidth: "calc(86vh * 1100 / 1430)",

  groundBottom: "4.8vh",
  voiceBottom: "10.5vh",
};

const MODES = {
  // GREETING : nouvelle approche ultra stable.
  // On alterne seulement entre 8 (base calme) et 9 (sourire doux).
  // 10 est retirée du greeting parce que son grand sourire crée un saut visible.
  // Le sourire monte lentement, reste sur 9, puis redescend vers 8 AVANT le passage à listen.
  greet: [
    [8, 8, 8, 8, 9, 9, 9, 9, 8, 8, 8, 8],
  ],

  // Idle/listening : 8 reste l'ancre visuelle. Le blink 2-3-4 est
  // visible et fréquent, mais toujours court.
  listen: [
    [8, 8, 8, 2, 3, 4, 8, 8, 8, 2, 3, 4, 8],
    [8, 8, 5, 6, 5, 8, 8, 2, 3, 4, 8],
    [8, 8, 7, 8, 8, 2, 3, 4, 8, 8],
  ],

  // Talking : un peu rapide, mais pas mitraillette. 11/12/13 forment la bouche,
  // et 2-3-4 ajoutent un blink court pendant la parole.
  talk: [
    [11, 11, 12, 13, 12, 11, 2, 3, 4, 11, 13, 12, 11],
    [11, 12, 12, 11, 13, 13, 12, 11, 2, 3, 4, 11],
    [11, 13, 12, 11, 12, 13, 11, 2, 3, 4, 11],
  ],

  // Goodbye suit la même logique douce : petit sourire 9, puis retour 8 et sortie CSS.
  goodbye: [
    [8, 8, 9, 9, 9, 8, 8],
  ],
};
const THEMES = {
  greet: {
    color: "#67e8f9",
    secondary: "#38bdf8",
    wash: "rgba(103,232,249,0.24)",
    glow: "rgba(103,232,249,0.34)",
    panel: "rgba(12,40,80,0.62)",
    status: "PRÉSENCE INITIALISÉE",
  },
  listen: {
    color: "#38bdf8",
    secondary: "#60a5fa",
    wash: "rgba(56,189,248,0.28)",
    glow: "rgba(56,189,248,0.38)",
    panel: "rgba(12,40,80,0.64)",
    status: "ÉCOUTE UTILISATEUR",
  },
  talk: {
    color: "#2dd4bf",
    secondary: "#5eead4",
    wash: "rgba(45,212,191,0.30)",
    glow: "rgba(45,212,191,0.42)",
    panel: "rgba(8,50,60,0.62)",
    status: "SYNTHÈSE VOCALE",
  },
  goodbye: {
    color: "#94a3b8",
    secondary: "#cbd5e1",
    wash: "rgba(148,163,184,0.16)",
    glow: "rgba(148,163,184,0.18)",
    panel: "rgba(20,35,65,0.64)",
    status: "SESSION TERMINÉE",
  },
};

const LOOP_MODES = new Set(["listen", "talk"]);
const ALL_FRAMES = [...new Set(Object.values(MODES).flat(2))];
const DEFAULT_MODE = "greet";
const DEFAULT_FRAME = 8;

function randomVariant(mode) {
  const variants = MODES[mode] || MODES.listen;
  return variants[Math.floor(Math.random() * variants.length)];
}

function getCrossfadeSeconds(mode) {
  // Pour le greeting, on a uniquement 8 ↔ 9 : on peut donc utiliser un fondu
  // plus long et plus doux sans créer de morph creepy. Pour talk, aucun fondu.
  if (mode === "talk") return 0;
  if (mode === "listen") return 0.025;
  if (mode === "greet") return 0.24;
  if (mode === "goodbye") return 0.16;
  return 0.025;
}

function getDelay(mode, frame) {
  if (mode === "greet") {
    // Greeting cinématique : peu d'images, beaucoup de temps de stabilisation.
    // 8 prépare l'entrée, 9 devient le sourire doux principal, puis 8 revient
    // suffisamment longtemps pour que le passage vers listen ne soit pas brutal.
    if (frame === 8) return 820;
    if (frame === 9) return 980;
    return 760;
  }

  if (mode === "listen") {
    // Blink visible et plus fréquent, sans devenir cartoon.
    if (frame === 2) return 115;
    if (frame === 3) return 135;
    if (frame === 4) return 115;

    // Regard côté / pensée : micro-événements courts.
    if (frame === 5) return 460;
    if (frame === 6) return 560;
    if (frame === 7) return 680;

    // Base sereine longue, mais moins longue qu'avant pour que le blink revienne plus souvent.
    if (frame === 8) return 900 + Math.floor(Math.random() * 520);

    return 650;
  }

  if (mode === "talk") {
    // Blink pendant la parole : court, mais visible.
    if (frame === 2) return 85;
    if (frame === 3) return 105;
    if (frame === 4) return 85;

    // Parole un peu plus rapide, avec de légères variations pour éviter l'effet robot/rap.
    if (frame === 11) return 115 + Math.floor(Math.random() * 32);
    if (frame === 12) return 128 + Math.floor(Math.random() * 36);
    if (frame === 13) return 142 + Math.floor(Math.random() * 42);
    return 125;
  }

  if (mode === "goodbye") {
    if (frame === 8) return 650;
    if (frame === 9) return 720;
    return 560;
  }

  return 500;
}
function makeAnimationState(mode = DEFAULT_MODE) {
  const sequence = randomVariant(mode);
  return {
    mode,
    sequence,
    frameIndex: 0,
    delays: sequence.map((frame) => getDelay(mode, frame)),
    doneMode: null,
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

      if (state.mode === "goodbye") {
        return {
          ...state,
          frameIndex: Math.max(state.sequence.length - 1, 0),
          doneMode: "goodbye",
        };
      }

      if (state.mode === "greet") {
        return makeAnimationState("listen");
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

function useFramePreloader(onProgress) {
  const [ready, setReady] = useState(false);
  const cache = useRef({});

  useEffect(() => {
    let mounted = true;
    let loaded = 0;
    const total = ALL_FRAMES.length;

    Promise.all(
      ALL_FRAMES.map(
        (n) =>
          new Promise((resolve) => {
            if (cache.current[n]) {
              loaded += 1;
              onProgress?.(loaded, total);
              resolve();
              return;
            }
            const img = new Image();
            img.onload = img.onerror = () => {
              cache.current[n] = img;
              loaded += 1;
              onProgress?.(loaded, total);
              resolve();
            };
            img.src = FRAME(n);
          })
      )
    ).then(() => {
      if (mounted) setReady(true);
    });

    return () => { mounted = false; };
  }, [onProgress]);

  return ready;
}

function useSessionTimer(active) {
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    if (!active) return undefined;
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [active]);

  const mm = String(Math.floor(seconds / 60)).padStart(2, "0");
  const ss = String(seconds % 60).padStart(2, "0");
  return `${mm}:${ss}`;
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
      // Some browsers can hit img.complete and then onload again.
      // Without this guard the same frame can be swapped twice, which looks
      // exactly like a blink/flicker during greeting.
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
        width: "100%",
        height: "100%",
        overflow: "visible",
        willChange: "transform, opacity",
        transform: "translateZ(0)",
        WebkitTransform: "translateZ(0)",
        backfaceVisibility: "hidden",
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

function Icon({ type, color }) {
  const common = {
    width: 22,
    height: 22,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: color,
    strokeWidth: 1.8,
    strokeLinecap: "round",
    strokeLinejoin: "round",
  };

  if (type === "mic") {
    return (
      <svg {...common}>
        <path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z" />
        <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
        <path d="M12 19v3" />
      </svg>
    );
  }

  if (type === "cam") {
    return (
      <svg {...common}>
        <path d="M4 7h10a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2Z" />
        <path d="m16 11 5-3v8l-5-3" />
      </svg>
    );
  }

  return (
    <svg {...common}>
      <path d="M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Z" />
      <path d="M7 9h.01M11 9h.01M15 9h.01M19 9h.01M8 13h8" />
    </svg>
  );
}

function HoloCanvas({ mode, color, secondary, showInterface }) {
  const canvasRef = useRef(null);
  const rafRef = useRef(null);
  const particles = useRef([]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext("2d");

    const resize = () => {
      canvas.width = canvas.offsetWidth * window.devicePixelRatio;
      canvas.height = canvas.offsetHeight * window.devicePixelRatio;
      ctx.setTransform(window.devicePixelRatio, 0, 0, window.devicePixelRatio, 0, 0);
    };

    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);

    if (particles.current.length === 0) {
      particles.current = Array.from({ length: 115 }, () => ({
        x: Math.random() * window.innerWidth,
        y: Math.random() * window.innerHeight,
        vx: (Math.random() - 0.5) * 0.18,
        vy: (Math.random() - 0.5) * 0.18,
        r: Math.random() * 1.3 + 0.35,
        a: Math.random() * 0.20 + 0.05,
      }));
    }

    let tick = 0;
    const draw = () => {
      rafRef.current = requestAnimationFrame(draw);
      tick += 1;
      const W = canvas.offsetWidth;
      const H = canvas.offsetHeight;
      const isTalk = mode === "talk";
      const isListen = mode === "listen";
      const speed = isTalk ? 1.35 : isListen ? 1 : 0.65;

      ctx.clearRect(0, 0, W, H);

      if (showInterface) {
        for (let i = 0; i < 6; i += 1) {
          const y = (tick * 0.35 + i * (H / 6)) % H;
          ctx.globalAlpha = isTalk ? 0.055 : 0.04;
          ctx.strokeStyle = i % 2 === 0 ? color : secondary;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(0, y);
          ctx.lineTo(W, y);
          ctx.stroke();
        }
      }

      particles.current.forEach((p, index) => {
        p.x += p.vx * speed;
        p.y += p.vy * speed;
        if (p.x < 0) p.x = W;
        if (p.x > W) p.x = 0;
        if (p.y < 0) p.y = H;
        if (p.y > H) p.y = 0;

        ctx.globalAlpha = p.a;
        ctx.fillStyle = index % 5 === 0 ? secondary : color;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fill();
      });

      ctx.globalAlpha = 1;
    };

    draw();

    return () => {
      cancelAnimationFrame(rafRef.current);
      ro.disconnect();
    };
  }, [mode, color, secondary, showInterface]);

  return <canvas ref={canvasRef} style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none", zIndex: 8 }} />;
}

function TypewriterText({ text, active }) {
  const [visible, setVisible] = useState(active ? 0 : text.length);
  const [finished, setFinished] = useState(!active);

  useEffect(() => {
    if (!active) {
      setVisible(text.length);
      setFinished(true);
      return undefined;
    }

    setVisible(0);
    setFinished(false);

    if (!text) {
      setFinished(true);
      return undefined;
    }

    const interval = setInterval(() => {
      setVisible((current) => {
        const next = current + 1;

        if (next >= text.length) {
          clearInterval(interval);
          window.setTimeout(() => setFinished(true), 120);
          return text.length;
        }

        return next;
      });
    }, 22);

    return () => clearInterval(interval);
  }, [text, active]);

  return (
    <>
      {text.slice(0, visible)}
      {active && !finished && (
        <motion.span
          animate={{ opacity: [0, 1, 0] }}
          transition={{ duration: 0.8, repeat: Infinity }}
        >
          ▌
        </motion.span>
      )}
    </>
  );
}

function InputWave({ color, active }) {
  return (
    <div style={{ height: 28, display: "flex", alignItems: "center", gap: 4 }}>
      {Array.from({ length: 38 }).map((_, i) => (
        <motion.div
          key={i}
          style={{ width: 3, borderRadius: 2, background: color, opacity: active ? 1 : 0.25 }}
          animate={{ height: active ? [`${5 + (i % 3)}px`, `${18 + (i % 6) * 2}px`, `${5 + (i % 3)}px`] : "5px" }}
          transition={{ duration: 0.55 + i * 0.01, repeat: active ? Infinity : 0 }}
        />
      ))}
    </div>
  );
}

function FloatingMessage({ line, color, index, mode }) {
  const isAlia = line.speaker === "ALIA";

  return (
    <motion.div
      initial={{ opacity: 0, y: 18, scale: 0.98, filter: "blur(8px)" }}
      animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
      exit={{ opacity: 0, y: -10, scale: 0.98, filter: "blur(8px)" }}
      transition={{ duration: 0.48, delay: index * 0.055, ease: "easeOut" }}
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: isAlia ? "flex-start" : "flex-end",
        gap: 6,
        width: "100%",
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 8,
          padding: isAlia ? "0 0 0 14px" : "0 14px 0 0",
          color: "rgba(223,246,251,0.90)",
          fontFamily: "'Courier New', monospace",
          fontSize: 12,
          letterSpacing: "0.14em",
          textShadow: "0 1px 14px rgba(2,8,23,0.65)",
        }}
      >
        <span style={{ opacity: 0.7 }}>{line.time}</span>
        <span style={{ color: isAlia ? color : "rgba(255,255,255,0.95)", fontWeight: 900, fontSize: 13 }}>{line.speaker}</span>
      </div>

      <motion.div
        whileHover={{ y: -1 }}
        style={{
          maxWidth: isAlia ? "90%" : "82%",
          borderRadius: isAlia ? "26px 26px 26px 8px" : "26px 26px 8px 26px",
          padding: "16px 20px",
          background: isAlia
            ? `linear-gradient(160deg, rgba(230,252,255,0.92), ${color}30)`
            : "linear-gradient(160deg, rgba(218,245,252,0.94), rgba(180,225,238,0.84))",
          backdropFilter: "blur(24px) saturate(170%)",
          WebkitBackdropFilter: "blur(24px) saturate(170%)",
          color: "#0a1e28",
          fontSize: 17,
          lineHeight: 1.6,
          fontWeight: 650,
          border: isAlia ? `1.5px solid ${color}77` : "1.5px solid rgba(130,220,245,0.62)",
          boxShadow: isAlia
            ? `0 20px 50px rgba(5, 28, 42, 0.28), 0 0 36px ${color}28, inset 0 1px 0 rgba(255,255,255,0.90)`
            : "0 20px 46px rgba(5, 28, 42, 0.24), inset 0 1px 0 rgba(255,255,255,0.90)",
          position: "relative",
          overflow: "hidden",
          letterSpacing: "0.01em",
        }}
      >
        {isAlia && (
          <motion.span
            aria-hidden="true"
            animate={{ x: ["-130%", "130%"] }}
            transition={{ duration: 3.8, repeat: Infinity, ease: "linear" }}
            style={{
              position: "absolute",
              top: 0,
              bottom: 0,
              width: "42%",
              background: "linear-gradient(90deg, transparent, rgba(255,255,255,0.35), transparent)",
              pointerEvents: "none",
            }}
          />
        )}
        <span style={{ position: "relative", zIndex: 1 }}>
          {isAlia ? (
            <TypewriterText text={line.text} active={line.active} />
          ) : (
            line.text
          )}
        </span>
      </motion.div>
    </motion.div>
  );
}

/* ─── REDESIGNED SESSION TOP BAR ─────────────────────────────────────────── */
function SessionTopBar({ color, sessionTime, videoActive, micActive, onExit, onGenerateScoring, docteur, specialite, produit, difficulte }) {
  const items = [
    { label: "VISITE", value: "Visite avec Docteur Alia" },
    { label: "SPÉCIALITÉ", value: specialite || "Spécialité X" },
    { label: "PRODUIT", value: produit || "Produit X" },
    { label: "NIVEAU", value: difficulte || "Niveau X" },
  ];

  return (
    <motion.div
      initial={{ opacity: 0, y: -22 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -22 }}
      transition={{ duration: 0.62, ease: "easeOut" }}
      style={{
        position: "absolute",
        top: 16,
        left: "3vw",
        right: "3vw",
        zIndex: 90,
        display: "flex",
        alignItems: "center",
        gap: 18,
        padding: "13px 20px",
        borderRadius: 24,
        background: `linear-gradient(135deg, rgba(7,28,43,0.88), rgba(10,52,70,0.76), ${color}18)`,
        border: `1px solid ${color}44`,
        backdropFilter: "blur(34px) saturate(190%)",
        WebkitBackdropFilter: "blur(34px) saturate(190%)",
        boxShadow: `0 16px 48px rgba(2,12,24,0.45), 0 0 38px ${color}22, inset 0 1px 0 rgba(255,255,255,0.20)`,
      }}
    >
      

      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 24,
          flex: 1,
          justifyContent: "center",
          minWidth: 0,
          overflow: "hidden",
        }}
      >
        {items.map(({ label, value }) => (
          <div key={label} style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: label === "VISITE" ? 210 : label === "PRODUIT" ? 170 : label === "NIVEAU" ? 120 : 150 }}>
            <span
              style={{
                fontFamily: "'Courier New', monospace",
                fontSize: 10,
                color: `${color}cc`,
                letterSpacing: "0.22em",
                textTransform: "uppercase",
                fontWeight: 900,
                whiteSpace: "nowrap",
              }}
            >
              {label}
            </span>
            <span
              style={{
                fontFamily: "'Courier New', monospace",
                fontSize: 15,
                fontWeight: 900,
                color: "rgba(235,252,255,0.98)",
                letterSpacing: "0.08em",
                whiteSpace: "nowrap",
                textShadow: `0 0 18px ${color}44`,
              }}
            >
              {value}
            </span>
          </div>
        ))}
      </div>

      <button
        type="button"
        onClick={onGenerateScoring}
        style={{
          flexShrink: 0,
          border: "none",
          background: `linear-gradient(135deg, ${color}, #14b8a6)`,
          color: "#001a16",
          borderRadius: 15,
          padding: "11px 20px",
          fontFamily: "'Courier New', monospace",
          fontSize: 13,
          fontWeight: 900,
          letterSpacing: "0.13em",
          cursor: "pointer",
          boxShadow: `0 0 30px ${color}66`,
          whiteSpace: "nowrap",
        }}
      >
        GÉNÉRER SCORING →
      </button>

      <div
        style={{
          flexShrink: 0,
          display: "flex",
          alignItems: "center",
          gap: 10,
          padding: "10px 16px",
          borderRadius: 16,
          background: "rgba(0,20,26,0.72)",
          border: `1px solid ${color}55`,
          boxShadow: `0 0 26px ${color}33, inset 0 1px 0 rgba(255,255,255,0.14)`,
        }}
      >
        <motion.span
          animate={{ opacity: [0.35, 1, 0.35], scale: [1, 1.18, 1] }}
          transition={{ duration: 1.1, repeat: Infinity }}
          style={{
            width: 10,
            height: 10,
            borderRadius: "50%",
            background: color,
            boxShadow: `0 0 16px ${color}`,
          }}
        />
        <span
          style={{
            fontFamily: "'Courier New', monospace",
            fontSize: 25,
            fontWeight: 900,
            color,
            letterSpacing: "0.12em",
            textShadow: `0 0 24px ${color}cc`,
            lineHeight: 1,
          }}
        >
          {sessionTime}
        </span>
        <span
          style={{
            fontFamily: "'Courier New', monospace",
            fontSize: 9,
            fontWeight: 900,
            color: "rgba(180,220,235,0.65)",
            letterSpacing: "0.16em",
          }}
        >
          {videoActive ? "VIDÉO" : micActive ? "MIC" : "SESSION"}
        </span>
      </div>
    </motion.div>
  );
}

/* ─── FLOATING VIDEO WINDOW — repositioned to bottom-right to avoid overlap ─ */
function FloatingVideoWindow({ color, secondary, active, cameraEnabled, onCameraEnabledChange }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [cameraError, setCameraError] = useState("");

  useEffect(() => {
    let cancelled = false;

    const stopCamera = () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
      }
      if (videoRef.current) videoRef.current.srcObject = null;
    };

    if (!active || !cameraEnabled) {
      stopCamera();
      return stopCamera;
    }

    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError("CAMÉRA NON SUPPORTÉE");
      onCameraEnabledChange(false);
      return stopCamera;
    }

    navigator.mediaDevices.getUserMedia({ video: true, audio: false })
      .then((stream) => {
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        setCameraError("");
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play?.().catch(() => {});
        }
      })
      .catch(() => {
        if (!cancelled) {
          setCameraError("AUTORISEZ LA CAMÉRA");
          onCameraEnabledChange(false);
        }
      });

    return () => {
      cancelled = true;
      stopCamera();
    };
  }, [active, cameraEnabled, onCameraEnabledChange]);

  return (
    <motion.div
      initial={{ opacity: 0, y: -10, scale: 0.98, filter: "blur(10px)" }}
      animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
      exit={{ opacity: 0, y: -10, scale: 0.98, filter: "blur(10px)" }}
      transition={{ duration: 0.48, ease: "easeOut" }}
      style={{
        position: "relative",
        width: "100%",
        height: cameraEnabled ? "350px" : "112px",
        borderRadius: cameraEnabled ? "30px 30px 18px 18px" : "28px 28px 18px 18px",
        overflow: "hidden",
        border: `1px solid ${cameraEnabled ? `${color}70` : "rgba(185,235,255,0.30)"}`,
        background: cameraEnabled
          ? `radial-gradient(circle at 50% 30%, ${color}22, transparent 60%), rgba(8,34,50,0.62)`
          : `linear-gradient(135deg, rgba(230,250,255,0.14), rgba(8,35,52,0.58)), radial-gradient(circle at 50% 35%, ${secondary}18, transparent 65%)`,
        backdropFilter: "blur(30px) saturate(185%)",
        WebkitBackdropFilter: "blur(30px) saturate(185%)",
        boxShadow: `0 16px 44px rgba(2,12,24,0.34), 0 0 42px ${color}22, inset 0 1px 0 rgba(255,255,255,0.26)`,
        pointerEvents: "auto",
        flexShrink: 0,
      }}
    >
      {cameraEnabled && !cameraError ? (
        <video
          ref={videoRef}
          muted
          playsInline
          autoPlay
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", opacity: 0.9 }}
        />
      ) : (
        <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", gap: 18, color: "rgba(230,252,255,0.92)", fontFamily: "'Courier New', monospace" }}>
          <motion.div
            animate={{ scale: [1, 1.04, 1], opacity: [0.56, 0.95, 0.56] }}
            transition={{ duration: 2.2, repeat: Infinity }}
            style={{ width: 54, height: 54, borderRadius: 18, display: "grid", placeItems: "center", border: `1px solid ${secondary}88`, boxShadow: `0 0 34px ${secondary}55`, background: "rgba(255,255,255,0.07)" }}
          >
            <Icon type="cam" color={secondary} />
          </motion.div>
          <div style={{ textAlign: "left" }}>
            <div style={{ fontSize: 12, fontWeight: 900, letterSpacing: "0.22em", color: "rgba(235,252,255,0.98)" }}>{cameraError || "CAMÉRA DÉSACTIVÉE"}</div>
            <div style={{ marginTop: 7, fontSize: 9, letterSpacing: "0.16em", color: "rgba(185,225,240,0.66)" }}>ZONE VIDÉO DU DÉLÉGUÉ · ACTIVEZ DEPUIS LE BOUTON CAMÉRA</div>
          </div>
        </div>
      )}

      <div style={{ position: "absolute", inset: 0, opacity: 0.09, backgroundImage: `linear-gradient(${color}99 1px, transparent 1px), linear-gradient(90deg, ${color}99 1px, transparent 1px)`, backgroundSize: "32px 32px", pointerEvents: "none" }} />
      <div style={{ position: "absolute", left: 16, top: 12, display: "flex", alignItems: "center", gap: 8, color: "#dffaff", fontFamily: "'Courier New', monospace", fontSize: 9, letterSpacing: "0.18em", fontWeight: 900 }}>
        <motion.span animate={{ opacity: [0.35, 1, 0.35] }} transition={{ duration: 1, repeat: Infinity }} style={{ width: 8, height: 8, borderRadius: "50%", background: cameraEnabled ? "#22c55e" : "#ef4444", boxShadow: `0 0 12px ${cameraEnabled ? "#22c55e" : "#ef4444"}` }} />
        {cameraEnabled ? "CAMÉRA ACTIVE" : "CAMÉRA OFF"}
      </div>
    </motion.div>
  );
}


function SessionConnectionBar({ color, backendSessionId, backendStatus, onReconnect, loading, onExit }) {
  const connected = Boolean(backendSessionId);
  const statusLabel = connected ? "ALIA CONNECTÉE" : "ALIA NON CONNECTÉE";
  const statusText = connected
    ? "Simulation prête · vous pouvez commencer la conversation."
    : "Démarrez la simulation depuis le tableau de bord délégué.";

  return (
    <div
      style={{
        width: "100%",
        flexShrink: 0,
        borderRadius: 18,
        padding: "10px 12px",
        display: "grid",
        gridTemplateColumns: "1fr auto",
        gap: 10,
        alignItems: "center",
        background: connected
          ? `linear-gradient(135deg, ${color}18, rgba(5,24,38,0.52))`
          : "linear-gradient(135deg, rgba(255,90,105,0.14), rgba(5,24,38,0.62))",
        border: connected ? `1px solid ${color}44` : "1px solid rgba(255,120,135,0.36)",
        backdropFilter: "blur(24px) saturate(170%)",
        WebkitBackdropFilter: "blur(24px) saturate(170%)",
        boxShadow: `0 12px 34px rgba(2,12,24,0.24), inset 0 1px 0 rgba(255,255,255,0.16)`,
        fontFamily: "'Courier New', monospace",
      }}
    >
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: 9, letterSpacing: "0.18em", fontWeight: 900, color: connected ? `${color}cc` : "#ff9aa5" }}>
          {statusLabel}
        </div>
        <div
          title={statusText}
          style={{
            marginTop: 3,
            fontSize: 11,
            color: "rgba(235,252,255,0.90)",
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
          }}
        >
          {statusText}
        </div>
      </div>

      <button
        type="button"
        onClick={connected ? onReconnect : onExit}
        disabled={loading}
        style={{
          height: 40,
          border: "none",
          borderRadius: 14,
          padding: "0 16px",
          background: connected ? "rgba(255,255,255,0.12)" : "rgba(255,90,105,0.18)",
          color: connected ? "rgba(235,252,255,0.86)" : "#ffb8c0",
          fontFamily: "'Courier New', monospace",
          fontSize: 11,
          fontWeight: 900,
          letterSpacing: "0.13em",
          cursor: loading ? "not-allowed" : "pointer",
          opacity: loading ? 0.6 : 1,
          whiteSpace: "nowrap",
        }}
      >
        {connected ? (loading ? "..." : "REVÉRIFIER") : "RETOUR"}
      </button>

      {backendStatus && (
        <div
          style={{
            gridColumn: "1 / -1",
            marginTop: -2,
            fontSize: 9,
            letterSpacing: "0.12em",
            color: backendStatus.type === "error" ? "#ff9aa5" : "rgba(185,225,240,0.72)",
          }}
        >
          {backendStatus.text}
        </div>
      )}
    </div>
  );
}

/* ─── SCROLLABLE MESSAGE PANEL ──────────────────────────────────────────── */
function FloatingCommunicationScene({ mode, color, secondary, show, sessionTime, onExit, onGenerateScoring, onScoringReady, onAliaListen, onAliaTalk, docteur, specialite, produit, difficulte, initialSessionId, lastFrameRef }) {
  const [inputValue, setInputValue] = useState("");
  const [interactionMode, setInteractionMode] = useState("text");
  const [videoActive, setVideoActive] = useState(false);
  const [cameraEnabled, setCameraEnabled] = useState(false);
  const [micActive, setMicActive] = useState(false);
  const [speechSupported, setSpeechSupported] = useState(false);
  const [transcript, setTranscript] = useState([]);
  const [backendSessionId, setBackendSessionId] = useState(() => {
    if (initialSessionId) return initialSessionId;
    if (typeof window === "undefined") return "";
    const params = new URLSearchParams(window.location.search);
    return params.get("session_id") || window.localStorage.getItem("alia_session_id") || "";
  });
  const [backendStatus, setBackendStatus] = useState(null);
  const [loadingReply, setLoadingReply] = useState(false);
  const [endingRequest, setEndingRequest] = useState(false);
  const [lastEndResult, setLastEndResult] = useState(null);

  const scrollRef = useRef(null);
  const recognitionRef = useRef(null);
  const sendingRef = useRef(false);
  const lastSentRef = useRef({ key: "", at: 0 });
  const speechFinalRef = useRef("");
  const speechInterimRef = useRef("");
  const messageIdRef = useRef(0);
  const transcriptCountRef = useRef(0);
  //tzedou les variales edouma 
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);
  const lastAudioRef = useRef(null);
  const [stressData, setStressData] = useState(null);
  const [stressLoading, setStressLoading] = useState(false); // ← ajouter ici


  const isTalk = mode === "talk";
  const isListen = mode === "listen";

  useEffect(() => {
    return () => {
      stopAliaAudio();
    };
  }, []);

  const nowLabel = useCallback(() => {
    const d = new Date();
    return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}:${String(d.getSeconds()).padStart(2, "0")}`;
  }, []);

  const addMessage = useCallback((speaker, text, active = false) => {
    const clean = text.trim();
    if (!clean) return;

    const id = `${Date.now()}-${messageIdRef.current}`;
    messageIdRef.current += 1;

    setTranscript((items) => [
      ...items.map((item) => ({ ...item, active: false })),
      {
        id,
        time: nowLabel(),
        speaker,
        text: clean,
        active,
      },
    ]);
  }, [nowLabel]);


  const connectSession = useCallback(async () => {
    const cleanId = String(backendSessionId || "").trim();

    if (!cleanId) {
      setBackendStatus({
        type: "error",
        text: "Aucune session backend détectée. Lancez la simulation depuis le tableau de bord délégué.",
      });
      return;
    }

    setBackendStatus({ type: "info", text: "Vérification de la session backend..." });

    try {
      await getAliaSession(cleanId);
      setBackendSessionId(cleanId);
      if (typeof window !== "undefined") {
        window.localStorage.setItem("alia_session_id", cleanId);
      }
      setBackendStatus({
        type: "ok",
        text: "Session prête. Vous pouvez commencer la conversation.",
      });
    } catch (err) {
      console.error(err);
      setBackendStatus({
        type: "error",
        text: `Session introuvable ou backend inaccessible : ${err.message}`
      });
    }
  }, [backendSessionId]);

  useEffect(() => {
    connectSession();
  }, [connectSession]);

  const submitDelegateMessage = useCallback(async (text) => {
    const clean = String(text || "").trim();

    if (!clean || loadingReply || endingRequest || sendingRef.current) return;

    const now = Date.now();
    const messageKey = `${backendSessionId}::${clean}`;

    // Protection forte contre double POST :
    // - double click
    // - Enter + click
    // - key repeat
    // - event vocal qui arrive au même moment
    if (
      lastSentRef.current.key === messageKey &&
      now - lastSentRef.current.at < 2500
    ) {
      return;
    }

    sendingRef.current = true;
    lastSentRef.current = { key: messageKey, at: now };

    if (!backendSessionId) {
      sendingRef.current = false;
      setBackendStatus({
        type: "error",
        text: "Aucune session backend connectée. Revenez au tableau de bord pour démarrer une simulation.",
      });
      return;
    }

    addMessage("DÉLÉGUÉ", clean);
    setLoadingReply(true);
    setBackendStatus({ type: "info", text: "Message envoyé au backend ALIA..." });
    onAliaListen?.();

    try {
      const data = await sendAliaMessage(backendSessionId, clean, lastFrameRef?.current, lastAudioRef.current);
      lastAudioRef.current = null;

      const aliaText =
        data?.message?.text ||
        data?.message?.text_fr ||
        "Réponse vide reçue du backend.";

      if (data?.audio_base64) {
        playAliaAudio(data.audio_base64);
      }

      addMessage("ALIA", aliaText, true);
      onAliaTalk?.(aliaText);
      setBackendStatus({ type: "ok", text: `Réponse reçue · tour ${data?.meta?.turn_count ?? "-"}` });
    } catch (err) {
      console.error(err);
      const errorText = `Erreur backend : ${err.message}`;
      addMessage("ALIA", errorText, true);
      onAliaTalk?.(errorText);
      setBackendStatus({ type: "error", text: `Erreur message : ${err.message}` });

      // En cas d'erreur, on autorise le même message à être renvoyé.
      lastSentRef.current = { key: "", at: 0 };
    } finally {
      setLoadingReply(false);
      sendingRef.current = false;
    }
  }, [backendSessionId, loadingReply, endingRequest, addMessage, onAliaListen, onAliaTalk]);

  const sendCurrentMessage = useCallback(() => {
    const clean = inputValue.trim();
    if (!clean || loadingReply || endingRequest || sendingRef.current) return;

    speechFinalRef.current = "";
    speechInterimRef.current = "";
    setInputValue("");
    setInteractionMode("text");

    const recorder = mediaRecorderRef.current;
    const isRecording = recorder && recorder.state !== "inactive";

    if (isRecording) {
      recorder.onstop = () => {
        lastAudioRef.current = new Blob(audioChunksRef.current, { type: "audio/webm" });
        recorder.stream?.getTracks().forEach((t) => t.stop());
        mediaRecorderRef.current = null;
        setMicActive(false);
        submitDelegateMessage(clean);
      };
      if (recognitionRef.current) {
        recognitionRef.current.onresult = null;
        recognitionRef.current.onerror = null;
        recognitionRef.current.onend = null;
        recognitionRef.current.stop?.();
        recognitionRef.current = null;
      }
      recorder.stop();
    } else {
      submitDelegateMessage(clean);
    }
  }, [inputValue, loadingReply, endingRequest, submitDelegateMessage]);

//sar changement houni stress
  // ── Analyse stress à la demande ──────────────────────────────────
  const stressLoadingRef = useRef(false);

  const fetchStress = useCallback(async () => {
    if (!backendSessionId || stressLoadingRef.current) return;
    stressLoadingRef.current = true;
    setStressLoading(true);
    setStressData(null);
    try {
      const token = window.localStorage.getItem("access_token");
      const res = await fetch(
        `${API_BASE_URL}/sessions/${backendSessionId}/analyze-stress`,
        { 
          method: "POST", 
          headers: { Authorization: `Bearer ${token}` },
          signal: AbortSignal.timeout(180000), // ← 3 minutes timeout explicite
        }
      );
      if (!res.ok) {
        const errText = await res.text();
        console.error("Stress API error:", res.status, errText);
        setBackendStatus({ type: "error", text: `Erreur ${res.status}: ${errText}` });
        return;
      }
      const data = await res.json();
      console.log("Stress result:", data);
      if (data?.error) {
        setBackendStatus({ type: "error", text: data.error });
      } else {
        setStressData(data);
      }
    } catch (err) {
      console.error("fetchStress catch:", err);
      setBackendStatus({ type: "error", text: `Erreur stress : ${err.message}` });
    } finally {
      stressLoadingRef.current = false;
      setStressLoading(false);
    }
  }, [backendSessionId]);        

  // Auto-scroll only when a new message is added.
  // This avoids the cursor/typewriter animation pushing the scroll position up/down.
  useEffect(() => {
    if (!scrollRef.current) return;

    if (transcript.length !== transcriptCountRef.current) {
      transcriptCountRef.current = transcript.length;

      window.requestAnimationFrame(() => {
        scrollRef.current?.scrollTo({
          top: scrollRef.current.scrollHeight,
          behavior: "smooth",
        });
      });
    }
  }, [transcript.length]);

  useEffect(() => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    setSpeechSupported(Boolean(Recognition));
  }, []);

  useEffect(() => {
    if (!micActive) {
      speechInterimRef.current = "";
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
        mediaRecorderRef.current.stop();
        mediaRecorderRef.current = null;
      }
      if (recognitionRef.current) {
        recognitionRef.current.onresult = null;
        recognitionRef.current.onerror = null;
        recognitionRef.current.onend = null;
        recognitionRef.current.stop?.();
        recognitionRef.current = null;
      }
      return undefined;
    }

    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) {
      setSpeechSupported(false);
      setMicActive(false);
      setInputValue("Votre navigateur ne supporte pas la dictée vocale.");
      return undefined;
    }

    let stopped = false;

    const startRecognition = () => {
      if (stopped) return;

      const recognition = new Recognition();
      recognition.lang = "fr-FR";
      recognition.continuous = false;
      recognition.interimResults = true;
      recognitionRef.current = recognition;

      recognition.onresult = (event) => {
        let finalText = "";
        let interimText = "";
        for (let i = 0; i < event.results.length; i += 1) {
          const value = event.results[i][0]?.transcript || "";
          if (event.results[i].isFinal) finalText += ` ${value}`;
          else interimText += ` ${value}`;
        }
        speechFinalRef.current = (speechFinalRef.current + " " + finalText).trim();
        speechInterimRef.current = interimText.trim();
        setInputValue(`${speechFinalRef.current} ${speechInterimRef.current}`.trim());
      };

      recognition.onerror = () => {
        if (!stopped) setTimeout(startRecognition, 100);
      };

      recognition.onend = () => {
        speechInterimRef.current = "";
        setInputValue(`${speechFinalRef.current}`.trim()); // afficher le final propre
        if (!stopped) setTimeout(startRecognition, 150);
      };

      try { recognition.start(); } catch (_) {}
    };

    startRecognition();

    return () => {
      stopped = true;
      if (recognitionRef.current) {
        recognitionRef.current.onresult = null;
        recognitionRef.current.onerror = null;
        recognitionRef.current.onend = null;
        recognitionRef.current.stop?.();
        recognitionRef.current = null;
      }
    };
  }, [micActive]);

  const retrySessionCheck = useCallback(() => {
    connectSession();
  }, [connectSession]);

  //ajout de submitRef  ici
  // ← AJOUTER ICI
  const submitRef = useRef(null);
  submitRef.current = submitDelegateMessage;

  const toggleMic = useCallback(async () => {
    if (loadingReply || endingRequest || !backendSessionId) return;

    if (!micActive) {
      speechFinalRef.current = "";
      speechInterimRef.current = "";
      audioChunksRef.current = [];
      lastAudioRef.current = null;

      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
            sampleRate: 16000,
          },
        });

        const mimeType = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg"]
          .find((m) => MediaRecorder.isTypeSupported(m)) || "";

        const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);

        recorder.ondataavailable = (e) => {
          if (e.data.size > 0) audioChunksRef.current.push(e.data);
        };
        recorder.onstop = () => {
          lastAudioRef.current = new Blob(audioChunksRef.current, { type: "audio/webm" });
          stream.getTracks().forEach((t) => t.stop());
        };
        recorder.start();
        mediaRecorderRef.current = recorder;
      } catch (err) {
        setBackendStatus({ type: "error", text: "Accès au microphone refusé." });
        return;
      }

      setMicActive(true);
      setInteractionMode("vocal");
    } else {
      speechInterimRef.current = "";
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
        mediaRecorderRef.current.stop();
        mediaRecorderRef.current = null;
      }
      setMicActive(false);
      setInteractionMode("text");
    }
  }, [loadingReply, endingRequest, backendSessionId, micActive]);

  // Active/désactive uniquement l'affichage du CameraWidget.
  // La logique interne caméra/capture reste dans CameraWidget.jsx.
  const toggleVideo = useCallback(() => {
    if (endingRequest) return;

    setVideoActive((prev) => {
      const next = !prev;
      setCameraEnabled(next);

      if (!next && lastFrameRef?.current) {
        lastFrameRef.current = null;
      }

      return next;
    });
  }, [endingRequest, lastFrameRef]);

  const handleGenerateScoring = async () => {
    if (endingRequest) return;

    if (!backendSessionId) {
      setBackendStatus({ type: "error", text: "Impossible de générer le scoring : aucun session_id connecté." });
      return;
    }

    stopAliaAudio();
    setMicActive(false);
    setVideoActive(false);
    setCameraEnabled(false);

    if (lastFrameRef?.current) {
      lastFrameRef.current = null;
    }

    setEndingRequest(true);
    setBackendStatus({ type: "info", text: "Fin de session en cours : scoring + CRM..." });
    const closingText = "Je clôture la simulation et je prépare l'analyse de scoring.";
    addMessage("ALIA", closingText, true);
    onAliaTalk?.(closingText);

    try {
      const result = await endAliaSession(backendSessionId, true);
      setLastEndResult(result);
      setBackendStatus({ type: "ok", text: "Session terminée. Scoring généré et CRM traité si activé." });
      console.log("ALIA END SESSION RESULT:", result);
      const doneText = "Analyse terminée. J'affiche maintenant le scoring de la session.";
      addMessage("ALIA", doneText, true);
      onAliaTalk?.(doneText);
      if (onScoringReady) onScoringReady(result);
      setEndingRequest(false);
    } catch (err) {
      console.error(err);
      const scoringErrorText = `Erreur pendant la génération du scoring : ${err.message}`;
      addMessage("ALIA", scoringErrorText, true);
      onAliaTalk?.(scoringErrorText);
      setBackendStatus({ type: "error", text: `Erreur end/scoring : ${err.message}` });
      setEndingRequest(false);
    }
  };

  const scrollBy = (dir) => {
    if (scrollRef.current) {
      scrollRef.current.scrollBy({ top: dir * 120, behavior: "smooth" });
    }
  };

  return (
    <AnimatePresence>
      {show && (
        <>
          <SessionTopBar
            color={color}
            sessionTime={sessionTime}
            videoActive={videoActive}
            micActive={micActive}
            onExit={() => {
              stopAliaAudio();
              setVideoActive(false);
              setCameraEnabled(false);
              if (lastFrameRef?.current) {
                lastFrameRef.current = null;
              }
              onExit?.();
            }}
            onGenerateScoring={handleGenerateScoring}
            docteur={docteur}
            specialite={specialite}
            produit={produit}
            difficulte={difficulte}
          />

          <AnimatePresence>
            {endingRequest && (
              <ScoringGenerationOverlay color={color} secondary={secondary} />
            )}
          </AnimatePresence>

          {/* ── COMMUNICATION FRAME: caméra en haut, messages au centre, input en bas ── */}
          <motion.section
            className="alia-stage-communication-frame"
            initial={{ opacity: 0, x: "-50%", y: 22, filter: "blur(12px)" }}
            animate={{ opacity: 1, x: "-50%", y: 0, filter: "blur(0px)" }}
            exit={{ opacity: 0, x: "-50%", y: 22, filter: "blur(12px)" }}
            transition={{ duration: 0.7, ease: "easeOut" }}
            style={{
              position: "absolute",
              /* centre visuel de la zone libre, pas centre mathématique de l'écran */
              left: "35.5%",
              top: "12vh",
              width: "min(48vw, 780px)",
              height: "calc(100vh - 15vh - 3vh)",
              zIndex: 76,
              display: "flex",
              flexDirection: "column",
              gap: 10,
              pointerEvents: "auto",
            }}
          >
            <motion.div
              aria-hidden="true"
              animate={{ opacity: [0.28, 0.55, 0.28] }}
              transition={{ duration: isTalk ? 1.6 : 4.8, repeat: Infinity, ease: "easeInOut" }}
              style={{
                position: "absolute",
                inset: "-4% -5%",
                background: `radial-gradient(ellipse at 50% 45%, ${color}20, transparent 72%)`,
                filter: "blur(28px)",
                pointerEvents: "none",
                zIndex: 0,
              }}
            />

            <style>{`
              .alia-stage-communication-frame .cam-widget {
                position: absolute;
                right: 14px;
                bottom: 104px;
                z-index: 35;
              }
            `}</style>

            <SessionConnectionBar
              color={color}
              backendSessionId={backendSessionId}
              backendStatus={backendStatus}
              onReconnect={retrySessionCheck}
              loading={loadingReply || endingRequest}
              onExit={() => {
                stopAliaAudio();
                setVideoActive(false);
                setCameraEnabled(false);
                if (lastFrameRef?.current) {
                  lastFrameRef.current = null;
                }
                onExit?.();
              }}
            />

            <CameraWidget
              visible={show && videoActive && cameraEnabled && !endingRequest}
              onFrame={(blob) => {
                if (lastFrameRef) {
                  lastFrameRef.current = blob;
                }
              }}
              onClose={() => {
                setVideoActive(false);
                setCameraEnabled(false);
                if (lastFrameRef) {
                  lastFrameRef.current = null;
                }
              }}
            />

            <div
              style={{
                position: "relative",
                flex: 1,
                minHeight: 0,
                borderRadius: 24,
                background: "linear-gradient(145deg, rgba(222,246,252,0.13), rgba(5,22,35,0.50))",
                border: `1px solid ${color}33`,
                backdropFilter: "blur(24px) saturate(170%)",
                WebkitBackdropFilter: "blur(24px) saturate(170%)",
                boxShadow: `0 18px 54px rgba(2,12,24,0.30), inset 0 1px 0 rgba(255,255,255,0.18)`,
                overflow: "hidden",
              }}
            >
              <div
                ref={scrollRef}
                className="msg-scroll"
                style={{
                  position: "absolute",
                  inset: 0,
                  overflowY: "auto",
                  display: "flex",
                  flexDirection: "column",
                  gap: 12,
                  padding: "20px 22px",
                  scrollbarWidth: "thin",
                  scrollbarColor: `${color}66 rgba(255,255,255,0.08)`,
                }}
              >
                <style>{`
                  .msg-scroll::-webkit-scrollbar { width: 6px; }
                  .msg-scroll::-webkit-scrollbar-track { background: rgba(255,255,255,0.06); border-radius: 99px; }
                  .msg-scroll::-webkit-scrollbar-thumb { background: ${color}88; border-radius: 99px; }
                `}</style>
                <AnimatePresence initial={false}>
                  {transcript.map((line, index) => (
                    <FloatingMessage
                      key={line.id || `${line.speaker}-${line.time}-${index}`}
                      line={line}
                      color={color}
                      index={index}
                      mode={mode}
                    />
                  ))}
                </AnimatePresence>
              </div>
            </div>

            <motion.div
              initial={{ opacity: 0, y: 20, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 20, scale: 0.98 }}
              transition={{ duration: 0.58, ease: "easeOut" }}
              style={{
                width: "100%",
                flexShrink: 0,
                borderRadius: "18px 18px 30px 30px",
                padding: 10,
                display: "grid",
                gridTemplateColumns: videoActive ? "56px 56px 56px 1fr 56px" : "56px 56px 1fr 56px",
                gap: 8,
                alignItems: "center",
                background: "linear-gradient(135deg, rgba(235,250,255,0.14), rgba(5,24,38,0.78))",
                border: `1px solid ${color}44`,
                backdropFilter: "blur(30px) saturate(180%)",
                WebkitBackdropFilter: "blur(30px) saturate(180%)",
                boxShadow: `0 16px 46px rgba(2,12,24,0.42), 0 0 34px ${color}22, inset 0 1px 0 rgba(255,255,255,0.22)`,
              }}
            >
              <button type="button" onClick={toggleMic} disabled={!backendSessionId || loadingReply || endingRequest} style={{ width: 56, height: 56, borderRadius: "50%", border: `1px solid ${color}66`, background: micActive ? `linear-gradient(180deg, ${color}, ${secondary})` : "rgba(255,255,255,0.14)", color: micActive ? "#ffffff" : "#087f9b", display: "grid", placeItems: "center", cursor: (!backendSessionId || loadingReply || endingRequest) ? "not-allowed" : "pointer", opacity: (!backendSessionId || loadingReply || endingRequest) ? 0.48 : 1, boxShadow: micActive ? `0 0 32px ${color}88` : "none" }}>
                <Icon type="mic" color={micActive ? "#ffffff" : color} />
              </button>

              <button type="button" onClick={toggleVideo} style={{ width: 56, height: 56, borderRadius: 18, border: `1px solid ${videoActive ? `${color}88` : "rgba(255,255,255,0.24)"}`, background: videoActive ? `${color}24` : "rgba(255,255,255,0.12)", display: "grid", placeItems: "center", cursor: "pointer" }}>
                <Icon type="cam" color={videoActive ? color : "rgba(170,220,235,0.72)"} />
              </button>

              {videoActive && (
                <button type="button" onClick={() => { setVideoActive(false); setCameraEnabled(false); if (lastFrameRef?.current) lastFrameRef.current = null; }} style={{ width: 56, height: 56, borderRadius: 18, border: "1px solid rgba(225,75,90,0.34)", background: "rgba(225,75,90,0.16)", color: "#ff8a96", fontSize: 22, fontWeight: 900, cursor: "pointer" }}>×</button>
              )}

              <div style={{ height: 56, borderRadius: 999, background: "rgba(255,255,255,0.13)", border: "1px solid rgba(210,245,255,0.22)", display: "flex", alignItems: "center", gap: 12, padding: "0 18px", minWidth: 0 }}>
                {micActive && <InputWave color={color} active={isListen || isTalk || micActive} />}
                <input
                  value={inputValue}
                  onChange={(e) => {
                    speechFinalRef.current = "";
                    speechInterimRef.current = "";
                    setInputValue(e.target.value);
                    if (interactionMode !== "text") setInteractionMode("text");
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.repeat) {
                      e.preventDefault();
                      e.stopPropagation();
                      sendCurrentMessage();
                    }
                  }}
                  placeholder={!backendSessionId ? "Session backend requise..." : loadingReply ? "ALIA réfléchit..." : micActive ? "Je vous écoute..." : "Parlez ou tapez votre message..."}
                  disabled={!backendSessionId || loadingReply || endingRequest}
                  style={{ flex: 1, minWidth: 0, border: "none", outline: "none", background: "transparent", color: "rgba(235,252,255,0.98)", fontSize: 15, fontWeight: 700, opacity: (!backendSessionId || loadingReply || endingRequest) ? 0.62 : 1 }}
                />
              </div>

              <button type="button" onClick={sendCurrentMessage} disabled={!backendSessionId || loadingReply || endingRequest} style={{ width: 56, height: 56, borderRadius: "50%", border: "none", background: `linear-gradient(180deg, ${color}, #14b8a6)`, color: "#001a12", fontSize: 22, fontWeight: 900, cursor: (!backendSessionId || loadingReply || endingRequest) ? "not-allowed" : "pointer", opacity: (!backendSessionId || loadingReply || endingRequest) ? 0.55 : 1, boxShadow: `0 0 30px ${color}66` }}>{loadingReply ? "…" : "➤"}</button>
            </motion.div>
             {/* ajout l bouton voir mon stress w lel bouton eli ta7ttha */}
             {/* Bouton Voir mon stress */}
            <button
              type="button"
              onClick={fetchStress}
              disabled={!backendSessionId || stressLoading}
              style={{
                width: "100%",
                flexShrink: 0,
                borderRadius: 12,
                padding: "10px 0",
                border: `1px solid ${color}55`,
                background: stressLoading
                  ? "rgba(255,255,255,0.05)"
                  : `linear-gradient(135deg, ${color}18, ${color}33)`,
                color: stressLoading ? "rgba(255,255,255,0.35)" : color,
                fontSize: 13,
                fontWeight: 700,
                letterSpacing: "0.08em",
                cursor: (!backendSessionId || stressLoading) ? "not-allowed" : "pointer",
                backdropFilter: "blur(10px)",
                transition: "all 0.3s ease",
              }}
            >
              {stressLoading ? "⏳ Analyse en cours (~2 min)..." : "📊 Voir mon stress"}
            </button>
            {/* ── Stress ← ICI en dernier, après l'input ── */}
            {stressData && (
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                style={{
                  borderRadius: 18,
                  padding: "14px 20px",
                  background: stressData.alert
                    ? "rgba(255,80,80,0.15)"
                    : "rgba(45,212,191,0.12)",
                  border: stressData.alert
                    ? "1px solid rgba(255,80,80,0.5)"
                    : `1px solid ${color}55`,
                  backdropFilter: "blur(20px)",
                  display: "flex",
                  alignItems: "center",
                  gap: 18,
                  fontFamily: "'Courier New', monospace",
                  flexShrink: 0,
                }}
              >
                <div style={{ textAlign: "center" }}>
                  <div style={{
                    fontSize: 26, fontWeight: 900,
                    color: stressData.alert ? "#ff6b6b" : color,
                    textShadow: `0 0 18px ${stressData.alert ? "#ff6b6b" : color}`,
                  }}>
                    {stressData.score !== null ? `${stressData.score}/10` : "—"}
                  </div>
                  <div style={{ fontSize: 10, color: "rgba(255,255,255,0.5)", letterSpacing: "0.2em" }}>
                    STRESS
                  </div>
                </div>

                <div style={{ width: 1, height: 36, background: "rgba(255,255,255,0.15)" }} />

                <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <div style={{ fontSize: 13, color: "rgba(255,255,255,0.85)", letterSpacing: "0.1em" }}>
                    {stressData.emotion || "—"}
                    {stressData.alert && (
                      <span style={{ marginLeft: 8, color: "#ff6b6b", fontSize: 11 }}>
                        ⚠ ALERTE
                      </span>
                    )}
                  </div>
                </div>
              </motion.div>
            )}
          </motion.section>
        </>
      )}
    </AnimatePresence>
  );
}

function VoiceIndicator({ mode, color, showInterface }) {
  const isTalk = mode === "talk";
  const isListen = mode === "listen";

  return (
    <AnimatePresence>
      {showInterface && (isTalk || isListen) && (
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: isTalk ? 1 : 0.62, y: 0 }} exit={{ opacity: 0, y: 8 }} style={{ position: "absolute", left: LAYOUT.aliaLeft, bottom: LAYOUT.voiceBottom, transform: "translateX(-60%)", zIndex: 65, display: "flex", alignItems: "center", gap: 5 }}>
          {Array.from({ length: 32 }).map((_, i) => (
            <motion.div key={i} style={{ width: 3, borderRadius: 2, background: color, boxShadow: `0 0 11px ${color}` }} animate={{ height: isTalk ? [`${5 + (i % 4) * 2}px`, `${20 + (i % 7) * 5}px`, `${5 + (i % 4) * 2}px`] : [`${5 + (i % 3)}px`, `${10 + (i % 4) * 2}px`, `${5 + (i % 3)}px`], opacity: isTalk ? [0.35, 1, 0.35] : [0.25, 0.70, 0.25] }} transition={{ duration: isTalk ? 0.34 + i * 0.012 : 1.05 + i * 0.02, repeat: Infinity }} />
          ))}
        </motion.div>
      )}
    </AnimatePresence>
  );
}

/* ─── GROUND PROJECTION — fixed z-index so it renders under Alia ─────── */
function GroundProjection({ mode, color, secondary }) {
  const isGoodbye = mode === "goodbye";
  const isTalk = mode === "talk";
  const isListen = mode === "listen";

  const groundX = LAYOUT.aliaLeft;
  const groundY = LAYOUT.groundBottom;

  return (
    <>
      {/* Soft glow blob — zIndex 26, below Alia (zIndex 45) */}
      <motion.div
        style={{
          position: "absolute",
          left: groundX,
          bottom: groundY,
          width: 580,
          height: 96,
          marginLeft: -290,
          borderRadius: "50%",
          background: `radial-gradient(ellipse at center, ${color}44 0%, ${secondary}28 38%, transparent 74%)`,
          filter: "blur(18px)",
          zIndex: 26,
          pointerEvents: "none",
        }}
        animate={{
          opacity: isGoodbye ? 0 : isTalk ? [0.22, 0.38, 0.22] : isListen ? [0.18, 0.30, 0.18] : [0.14, 0.24, 0.14],
          scale: isGoodbye ? 0.3 : isTalk ? [1, 1.06, 1] : [1, 1.025, 1],
        }}
        transition={{ duration: isGoodbye ? 2.6 : isTalk ? 1.4 : 4.8, repeat: isGoodbye ? 0 : Infinity, ease: "easeInOut" }}
      />

      {/* Outer ring — zIndex 27 */}
      <motion.div
        style={{
          position: "absolute",
          left: groundX,
          bottom: groundY,
          width: 520,
          height: 72,
          marginLeft: -260,
          borderRadius: "50%",
          border: `1.5px solid ${color}`,
          boxShadow: `0 0 34px ${color}55, inset 0 0 20px ${color}2f`,
          zIndex: 27,
          pointerEvents: "none",
        }}
        animate={{
          opacity: isGoodbye ? 0 : [0.36, 0.62, 0.36],
          scale: isGoodbye ? 0.25 : isTalk ? [1, 1.045, 1] : [1, 1.018, 1],
          rotate: [0, 0.25, 0],
        }}
        transition={{ duration: isGoodbye ? 2.6 : isTalk ? 1.55 : 6.2, repeat: isGoodbye ? 0 : Infinity, ease: "easeInOut" }}
      />

      {/* Inner ring — zIndex 28 */}
      <motion.div
        style={{
          position: "absolute",
          left: groundX,
          bottom: "2.1vh",
          width: 350,
          height: 42,
          marginLeft: -175,
          borderRadius: "50%",
          border: `1px solid ${secondary}`,
          boxShadow: `0 0 22px ${secondary}44`,
          zIndex: 28,
          pointerEvents: "none",
        }}
        animate={{
          opacity: isGoodbye ? 0 : [0.24, 0.48, 0.24],
          scale: isGoodbye ? 0.25 : [1.02, 0.98, 1.02],
          rotate: [0.45, -0.45, 0.45],
        }}
        transition={{ duration: isGoodbye ? 2.6 : 7.5, repeat: isGoodbye ? 0 : Infinity, ease: "easeInOut" }}
      />
    </>
  );
}

function PageEnergy({ mode, color, secondary, wash }) {
  const isTalk = mode === "talk";
  const isListen = mode === "listen";

  return (
    <>
      <motion.div style={{ position: "absolute", inset: 0, pointerEvents: "none", zIndex: 6 }} animate={{ background: [`radial-gradient(ellipse 54% 74% at ${LAYOUT.aliaLeft} 44%, ${wash}, transparent 70%), radial-gradient(ellipse 44% 66% at 24% 48%, rgba(255,255,255,0.050), transparent 65%)`, `radial-gradient(ellipse 70% 90% at ${LAYOUT.aliaLeft} 42%, ${wash}, transparent 78%), radial-gradient(ellipse 55% 78% at 24% 50%, ${color}18, transparent 72%)`, `radial-gradient(ellipse 54% 74% at ${LAYOUT.aliaLeft} 44%, ${wash}, transparent 70%), radial-gradient(ellipse 44% 66% at 24% 48%, rgba(255,255,255,0.050), transparent 65%)`] }} transition={{ duration: isTalk ? 1.5 : isListen ? 3.8 : 5.2, repeat: Infinity, ease: "easeInOut" }} />
      <motion.div style={{ position: "absolute", inset: 0, pointerEvents: "none", zIndex: 7, mixBlendMode: "screen" }} animate={{ background: [`linear-gradient(110deg, transparent 0%, ${color}00 22%, ${color}18 45%, transparent 72%)`, `linear-gradient(110deg, transparent 0%, ${secondary}00 18%, ${secondary}22 52%, transparent 78%)`, `linear-gradient(110deg, transparent 0%, ${color}00 22%, ${color}18 45%, transparent 72%)`], opacity: isTalk ? [0.24, 0.48, 0.24] : isListen ? [0.16, 0.34, 0.16] : [0.10, 0.22, 0.10] }} transition={{ duration: isTalk ? 2.6 : 5.8, repeat: Infinity, ease: "easeInOut" }} />
    </>
  );
}

function BootScreen({ progress }) {
  const pct = Math.round(progress * 100);
  return (
    <motion.div exit={{ opacity: 0, transition: { duration: 0.7 } }} style={{ position: "fixed", inset: 0, zIndex: 200, background: "#000", display: "flex", alignItems: "center", justifyContent: "center", flexDirection: "column", gap: 28 }}>
      <motion.div initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.6 }} style={{ fontFamily: "'Courier New', monospace", fontSize: "clamp(2.8rem, 9vw, 5rem)", letterSpacing: "0.55em", color: "#22d3ee", textShadow: "0 0 50px rgba(34,211,238,0.9)" }}>ALIA</motion.div>
      <div style={{ width: "min(340px, 70vw)", height: 2, background: "rgba(34,211,238,0.14)", overflow: "hidden", borderRadius: 99 }}>
        <motion.div animate={{ width: `${pct}%` }} style={{ height: "100%", background: "#22d3ee", boxShadow: "0 0 18px #22d3ee" }} />
      </div>
      <div style={{ fontFamily: "'Courier New', monospace", fontSize: 10, color: "rgba(103,232,249,0.55)", letterSpacing: "0.2em" }}>INITIALISATION HOLOGRAMME MÉDICAL · {pct}%</div>
    </motion.div>
  );
}



function getReportPayload(result) {
  if (!result || typeof result !== "object") return {};
  return (
    result?.scoring_result ||
    result?.scoring?.result ||
    result?.scoring ||
    result?.result ||
    result
  );
}

function asArray(value) {
  return Array.isArray(value) ? value : [];
}

function asObject(value) {
  return value && typeof value === "object" && !Array.isArray(value) ? value : {};
}

function textValue(value, fallback = "—") {
  if (value === null || value === undefined || value === "") return fallback;
  if (typeof value === "boolean") return value ? "Oui" : "Non";
  if (typeof value === "object") {
    try { return JSON.stringify(value, null, 2); } catch (_) { return fallback; }
  }
  return String(value);
}

function normalizeLevelLabel(level) {
  const raw = String(level || "").trim();
  const key = raw.toLowerCase();
  const map = {
    debutant: "Débutant",
    débutant: "Débutant",
    junior: "Junior",
    confirme: "Confirmé",
    confirmé: "Confirmé",
    expert: "Expert",
    non_determine: "Non certifié",
    non_détermine: "Non certifié",
    "n/a": "N/A",
  };
  return map[key] || raw || "N/A";
}

function scoreNumberFrom(value) {
  if (value === null || value === undefined || value === "" || value === "not_applicable") return null;
  const n = Number.parseFloat(String(value).replace(",", "."));
  return Number.isFinite(n) ? n : null;
}

function getIndicatorScore(indicator) {
  const raw = indicator?.score;
  const evidence = String(indicator?.evidence || "").toLowerCase();
  if (raw === "not_applicable" || raw === null || raw === undefined) return null;
  if (evidence.includes("non évalué") || evidence.includes("non evalue")) return null;
  if (evidence.includes("aucune occurrence")) return 0;
  const n = scoreNumberFrom(raw);
  return n === null ? 0 : n;
}

function computeCompetencyScore(comp) {
  const indicators = asArray(comp?.indicators);
  const numericScores = indicators
    .map(getIndicatorScore)
    .filter((score) => typeof score === "number" && Number.isFinite(score));

  if (comp?.is_evaluated === false || numericScores.length === 0) {
    return { score: null, max: 0, pct: 0, label: "N/A", success: 0, missed: 0, partial: 0, na: indicators.length };
  }

  const score = numericScores.reduce((sum, item) => sum + item, 0);
  const max = numericScores.length * 2;
  const pct = max > 0 ? Math.max(0, Math.min(100, (score / max) * 100)) : 0;
  return {
    score,
    max,
    pct,
    label: `${score.toFixed(1)}/${max}`,
    success: numericScores.filter((n) => n >= 2).length,
    partial: numericScores.filter((n) => n > 0 && n < 2).length,
    missed: numericScores.filter((n) => n <= 0).length,
    na: indicators.length - numericScores.length,
  };
}

const SCORING_UI = {
  bg: "radial-gradient(circle at 18% 8%, rgba(45, 212, 191, 0.22), transparent 30%), radial-gradient(circle at 88% 18%, rgba(56, 189, 248, 0.18), transparent 34%), linear-gradient(135deg, #082833 0%, #0d3f4c 48%, #125565 100%)",
  pageGlow: "radial-gradient(circle at 55% 12%, rgba(34, 211, 238, 0.12), transparent 36%), linear-gradient(90deg, rgba(45,212,191,0.06), transparent 45%, rgba(56,189,248,0.08))",
  shell: "#0b3440",
  panel: "rgba(8, 41, 51, 0.82)",
  panelAlt: "rgba(15, 66, 78, 0.72)",
  panelSoft: "rgba(20, 83, 96, 0.42)",
  header: "rgba(7, 36, 46, 0.90)",
  header2: "rgba(12, 58, 71, 0.82)",
  ink: "#eefcff",
  text: "#c9e5ec",
  muted: "#94b8c2",
  faint: "#6b929d",
  line: "rgba(99, 221, 225, 0.20)",
  lineSoft: "rgba(99, 221, 225, 0.10)",
  accent: "#2dd4bf",
  accent2: "#38bdf8",
  accentDark: "#a7fff3",
  good: "#34d399",
  warn: "#f6a313",
  bad: "#fb7185",
  neutral: "#9fb6c1",
  shadow: "0 34px 90px rgba(0, 12, 20, 0.34)",
  glow: "0 0 0 1px rgba(45, 212, 191, 0.12), 0 24px 80px rgba(0, 12, 20, 0.32), 0 0 70px rgba(34, 211, 238, 0.10)",
  font: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
};

function toneFromScore(score, max = 10) {
  const n = scoreNumberFrom(score);
  if (n === null) return "neutral";
  const pct = max > 0 ? n / max : 0;
  if (pct >= 0.75) return "good";
  if (pct >= 0.4) return "warn";
  return "bad";
}

function toneColor(tone) {
  if (tone === "good") return SCORING_UI.good;
  if (tone === "warn") return SCORING_UI.warn;
  if (tone === "bad") return SCORING_UI.bad;
  if (tone === "info") return SCORING_UI.accent;
  return SCORING_UI.neutral;
}

function tryParseStructuredText(value) {
  if (typeof value !== "string") return value;
  const raw = value.trim();
  if (!raw) return "";
  if (!raw.startsWith("{") && !raw.startsWith("[")) return raw;
  try {
    return JSON.parse(raw);
  } catch (_) {
    try {
      const normalized = raw
        .replace(/None/g, "null")
        .replace(/True/g, "true")
        .replace(/False/g, "false")
        .replace(/'/g, '"');
      return JSON.parse(normalized);
    } catch (_) {
      const obj = {};
      [
        ["axe", /["']?axe["']?\s*:\s*["']([^"']+)["']/i],
        ["etape_VITAL", /["']?(?:étape_VITAL|etape_VITAL)["']?\s*:\s*["']([^"']+)["']/i],
        ["commentaire", /["']?(?:commentaire|description)["']?\s*:\s*["']([^"']+)["']/i],
      ].forEach(([key, regex]) => {
        const match = raw.match(regex);
        if (match?.[1]) obj[key] = match[1];
      });
      return Object.keys(obj).length ? obj : raw;
    }
  }
}

function cleanFeedbackItems(items) {
  return asArray(items).map((item) => tryParseStructuredText(item));
}

function feedbackTitle(item, fallback) {
  if (typeof item === "object" && item) {
    return item.axe || item.title || item.titre || item.etape_VITAL || item["étape_VITAL"] || fallback;
  }
  return fallback;
}

function feedbackBody(item) {
  if (typeof item === "object" && item) {
    return item.commentaire || item.description || item.feedback || item.text || item.message || "";
  }
  return textValue(item);
}

function feedbackMeta(item) {
  if (typeof item === "object" && item) {
    return item.etape_VITAL || item["étape_VITAL"] || item.step || item.phase || "";
  }
  return "";
}

function normalizeStatusText(value) {
  return String(value ?? "")
    .trim()
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[\s-]+/g, "_");
}

function getClaimStatus(claim) {
  if (!claim || typeof claim !== "object") return "non_verifiable";

  const raw = normalizeStatusText(
    claim.status ??
    claim.verification_status ??
    claim.result ??
    claim.verdict ??
    claim.label ??
    claim.etat ??
    claim.state
  );

  if (raw.includes("incorrect") || raw.includes("false") || raw.includes("faux") || raw.includes("a_corriger") || raw.includes("corriger")) return "incorrect";
  if (raw.includes("approximatif") || raw.includes("approx") || raw.includes("partiel") || raw.includes("partial")) return "approximatif";
  if (raw.includes("non_verifiable") || raw.includes("nonverifiable") || raw.includes("non_verifie") || raw.includes("unknown") || raw.includes("n_a")) return "non_verifiable";
  if (raw.includes("correct") || raw.includes("valid") || raw.includes("vrai") || raw.includes("true")) return "correct";

  if (claim.is_correct === true || claim.correct === true || claim.valid === true || claim.rag_verified === true) return "correct";
  if (claim.is_correct === false || claim.correct === false || claim.valid === false) return "incorrect";

  return "non_verifiable";
}

function claimStatusLabel(status) {
  if (status === "correct") return "Correct";
  if (status === "approximatif") return "Approximatif";
  if (status === "incorrect") return "Incorrect";
  return "À vérifier";
}

function claimStatusTone(status) {
  if (status === "correct") return "good";
  if (status === "approximatif") return "warn";
  if (status === "incorrect") return "bad";
  return "neutral";
}

function claimTextValue(claim) {
  if (claim && typeof claim === "object") {
    return textValue(claim.claim || claim.text || claim.affirmation || claim.statement || claim.value || "");
  }
  return textValue(claim);
}

function valueFromAny(obj, keys, fallback = "") {
  if (!obj || typeof obj !== "object") return fallback;
  for (const key of keys) {
    if (Object.prototype.hasOwnProperty.call(obj, key) && obj[key] !== undefined && obj[key] !== null && obj[key] !== "") {
      return obj[key];
    }
  }
  return fallback;
}

function formatTurnLabel(value, fallbackIndex = 0) {
  const raw = textValue(value, "").trim();
  if (!raw) return `Tour ${fallbackIndex + 1}`;
  if (/^tour\s+/i.test(raw)) return raw.replace(/^tour/i, "Tour");
  return `Tour ${raw}`;
}

function formatConfidence(value) {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number.parseFloat(String(value).replace(",", "."));
  if (Number.isFinite(n)) {
    const pct = n <= 1 ? n * 100 : n;
    return `${Math.round(pct)}%`;
  }
  const raw = String(value).trim();
  return raw.endsWith("%") ? raw : raw;
}

function normalizeVitalStep(step, index = 0) {
  if (!step || typeof step !== "object") {
    return {
      turnLabel: `Tour ${index + 1}`,
      excerpt: textValue(step, "—"),
      vitalLabel: "—",
      confidenceLabel: "—",
      raw: step,
    };
  }

  const turnValue = valueFromAny(step, ["turn", "tour", "turn_number", "tour_number", "round", "message_turn", "index"]);
  const excerpt = valueFromAny(step, ["excerpt", "extrait", "text", "utterance", "message", "quote", "content"], "—");
  const vital = valueFromAny(step, ["étape_VITAL", "etape_VITAL", "etape_vital", "step_vital", "vital_step", "step", "etape", "label", "classification"], "—");
  const confidence = valueFromAny(step, ["confidence", "confiance", "score", "probability", "proba"], "—");

  return {
    turnLabel: formatTurnLabel(turnValue, index),
    excerpt: textValue(excerpt),
    vitalLabel: textValue(vital),
    confidenceLabel: formatConfidence(confidence),
    raw: step,
  };
}

const CRM_LABELS = {
  captured_need: "Besoin identifié",
  need_identified: "Besoin identifié",
  besoin_identifie: "Besoin identifié",
  besoin_identifié: "Besoin identifié",
  captured_message_delivered: "Message délivré",
  message_delivered: "Message délivré",
  message_delivre: "Message délivré",
  message_délivré: "Message délivré",
  captured_objections_and_treatment: "Objections traitées",
  objections_treated: "Objections traitées",
  objections_traitees: "Objections traitées",
  objections_traitées: "Objections traitées",
  captured_engagement_or_reason_of_non_engagement: "Engagement capturé",
  engagement_captured: "Engagement capturé",
  engagement_capture: "Engagement capturé",
  engagement_capturé: "Engagement capturé",
  captured_next_step_and_date: "Prochaine étape",
  next_step: "Prochaine étape",
  prochaine_etape: "Prochaine étape",
  prochaine_étape: "Prochaine étape",
  captured_doctor_typology_if_observable: "Typologie médecin",
  doctor_typology: "Typologie médecin",
  typologie_medecin: "Typologie médecin",
  typologie_médecin: "Typologie médecin",
  crm_quality: "Qualité CRM",
  crm_comment: "Commentaire CRM",
};

function humanizeCrmKey(key) {
  const raw = String(key || "").trim();
  const normalized = raw
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return CRM_LABELS[raw] || CRM_LABELS[normalized] || raw.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function normalizeCrmEntries(crm) {
  return Object.entries(asObject(crm || {})).map(([key, value]) => ({
    key,
    label: humanizeCrmKey(key),
    value,
  }));
}

function getReportData(result) {
  return (
    result?.scoring_result?.result ||
    result?.scoring_result ||
    result?.scoring?.result ||
    result?.scoring ||
    result?.result ||
    result ||
    {}
  );
}

function extractScoringModel(result) {
  const data = getReportData(result);
  const score = scoreNumberFrom(data.global_score ?? data.score_global ?? data.score ?? result?.scoring_result?.global_score ?? result?.scoring?.global_score);
  const safeScore = score ?? 0;
  const scoreTone = toneFromScore(safeScore, 10);
  const evaluatedLevel = normalizeLevelLabel(data.evaluated_level || data.niveau_evalue || data.level || result?.session?.difficulty || result?.session?.mode || "simulation");
  const levelAchieved = normalizeLevelLabel(data.level_achieved || data.niveau_atteint || data.level_reached || data.niveau || "N/A");
  const threshold = asObject(data.threshold_check || data.threshold || data.seuil || {});
  const passed = data.threshold_passed ?? data.seuil_passe ?? threshold.passed ?? threshold.seuil_passe;
  const statusLabel = data.scoring_unavailable ? "Scoring indisponible" : safeScore >= 8 ? "Excellent" : safeScore >= 6 ? "En progression" : "À renforcer";
  const competencies = asArray(data.competency_scores || data.competencies || data.competences);
  const strengths = cleanFeedbackItems(data.strengths || data.points_forts || data.strong_points);
  const improvements = cleanFeedbackItems(data.improvement_areas || data.axes_amelioration || data.axes_d_amelioration || data.improvements);
  const claims = asArray(data.product_claim_check || data.product_claims || data.claims_check || data.claims);
  const steps = asArray(data.t5_step_labels || data.step_analysis || data.vital_steps || data.classification_vital).map((step, index) => normalizeVitalStep(step, index));
  const crm = asObject(data.crm_evaluation || data.crm_summary || data.crm || {});
  const coachFeedback = data.coach_feedback || data.message_coach || data.feedback_global || data.final_feedback || "Aucun message coach disponible.";
  const productAccuracyFeedback = data.product_accuracy_feedback || data.feedback_precision_produit || data.product_feedback || "";
  const generatedAt = data.generated_at || result?.generated_at || new Date().toLocaleString("fr-FR");
  const priority = improvements[0];

  return {
    data,
    score,
    safeScore,
    scoreTone,
    evaluatedLevel,
    levelAchieved,
    passed,
    statusLabel,
    competencies,
    strengths,
    improvements,
    claims,
    steps,
    crm,
    coachFeedback,
    productAccuracyFeedback,
    generatedAt,
    priorityTitle: feedbackTitle(priority, "Axes d’amélioration à consulter"),
    priorityBody: feedbackBody(priority),
  };
}

function Pill({ children, tone = "neutral", style = {} }) {
  const color = toneColor(tone);
  return (
    <span style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", padding: "7px 11px", borderRadius: 999, background: `${color}0f`, border: `1px solid ${color}26`, color, fontSize: 12, fontWeight: 800, lineHeight: 1, whiteSpace: "nowrap", ...style }}>
      {children}
    </span>
  );
}

function ScoreMark({ score, max = 10, compact = false }) {
  const n = scoreNumberFrom(score);
  const tone = toneFromScore(n, max);
  const color = toneColor(tone);
  const pct = n === null || !max ? 0 : Math.max(0, Math.min(100, (n / max) * 100));
  return (
    <div style={{ display: "flex", alignItems: "center", gap: compact ? 9 : 14 }}>
      <div style={{ width: compact ? 48 : 76, height: compact ? 48 : 76, borderRadius: "50%", border: `6px solid ${SCORING_UI.lineSoft}`, borderTopColor: color, borderRightColor: pct > 45 ? color : SCORING_UI.lineSoft, display: "grid", placeItems: "center", flexShrink: 0 }}>
        <span style={{ color, fontSize: compact ? 15 : 24, fontWeight: 900, letterSpacing: "-0.06em" }}>{n === null ? "—" : n.toFixed(1)}</span>
      </div>
      <div>
        <div style={{ color: SCORING_UI.ink, fontSize: compact ? 14 : 20, fontWeight: 850, letterSpacing: "-0.03em" }}>{n === null ? "N/A" : `${n.toFixed(1)}/${max}`}</div>
        <div style={{ color: SCORING_UI.muted, fontSize: compact ? 11 : 12, fontWeight: 700, marginTop: 3 }}>Score global</div>
      </div>
    </div>
  );
}

function SectionTitle({ title, subtitle, right }) {
  return (
    <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 18, marginBottom: 22 }}>
      <div>
        <h2 style={{ margin: 0, color: SCORING_UI.ink, fontSize: 28, fontWeight: 850, letterSpacing: "-0.045em" }}>{title}</h2>
        {subtitle ? <p style={{ margin: "7px 0 0", color: SCORING_UI.muted, fontSize: 14.5, lineHeight: 1.55, fontWeight: 550 }}>{subtitle}</p> : null}
      </div>
      {right}
    </div>
  );
}

function DirectoryCard({ card, active, onOpen }) {
  return (
    <motion.button
      type="button"
      onClick={onOpen}
      whileHover={{ y: -2, scale: 1.005 }}
      whileTap={{ scale: 0.992 }}
      style={{
        border: `1px solid ${active ? SCORING_UI.accent : SCORING_UI.line}`,
        background: active ? "linear-gradient(135deg, rgba(45,212,191,0.18), rgba(56,189,248,0.09))" : "linear-gradient(145deg, rgba(13,58,71,0.74), rgba(8,38,50,0.70))",
        boxShadow: active ? "0 20px 50px rgba(45,212,191,0.13), inset 0 1px 0 rgba(255,255,255,0.06)" : "0 12px 30px rgba(0, 8, 14, 0.16)",
        borderRadius: 22,
        padding: 18,
        textAlign: "left",
        cursor: "pointer",
        minHeight: 122,
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        gap: 14,
        fontFamily: SCORING_UI.font,
        color: SCORING_UI.ink,
      }}
    >
      <div>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, marginBottom: 14 }}>
          <span style={{ width: 30, height: 4, borderRadius: 99, background: active ? SCORING_UI.accent : "rgba(99,221,225,0.20)", boxShadow: active ? `0 0 18px ${SCORING_UI.accent}66` : "none" }} />
          <Pill tone={card.tone || "neutral"}>{card.badge}</Pill>
        </div>
        <h3 style={{ margin: "0 0 8px", color: SCORING_UI.ink, fontSize: 17, fontWeight: 820, letterSpacing: "-0.035em" }}>{card.title}</h3>
        <p style={{ margin: 0, color: SCORING_UI.muted, fontSize: 13, lineHeight: 1.55, fontWeight: 540 }}>{card.description}</p>
      </div>
      <div style={{ color: active ? SCORING_UI.accentDark : SCORING_UI.text, fontSize: 13, fontWeight: 800 }}>Ouvrir la fiche</div>
    </motion.button>
  );
}

function DetailShell({ title, subtitle, children, right }) {
  return (
    <motion.section
      key={title}
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, ease: "easeOut" }}
      style={{ borderRadius: 30, background: "linear-gradient(145deg, rgba(8,37,48,0.88), rgba(14,66,78,0.78))", border: `1px solid ${SCORING_UI.line}`, boxShadow: SCORING_UI.glow, overflow: "hidden", minHeight: 0, display: "flex", flexDirection: "column", backdropFilter: "blur(24px) saturate(150%)", WebkitBackdropFilter: "blur(24px) saturate(150%)" }}
    >
      <header style={{ padding: "32px 38px", display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 20, background: "linear-gradient(135deg, rgba(6,34,44,0.92), rgba(13,74,86,0.70))", borderBottom: `1px solid ${SCORING_UI.line}` }}>
        <SectionTitle title={title} subtitle={subtitle} right={right} />
      </header>
      <div className="alia-score-scroll" style={{ padding: 34, overflowY: "auto", minHeight: 0 }}>{children}</div>
    </motion.section>
  );
}

function ScoreBadge({ score }) {
  if (score === "not_applicable" || score === null || score === undefined) return <Pill>N/A</Pill>;
  const n = scoreNumberFrom(score);
  const tone = toneFromScore(n, 2);
  return <Pill tone={tone}>{n === null ? textValue(score) : `${n}/2`}</Pill>;
}

function IndicatorRow({ ind, compact = false }) {
  const score = getIndicatorScore(ind);
  const na = score === null;
  const tone = na ? "neutral" : toneFromScore(score, 2);
  return (
    <div style={{ display: "grid", gridTemplateColumns: compact ? "84px 1fr auto" : "105px 1fr auto", gap: 18, alignItems: "start", padding: compact ? "13px 0" : "17px 0", borderBottom: `1px solid ${SCORING_UI.lineSoft}` }}>
      <div style={{ color: SCORING_UI.muted, fontSize: 12, fontWeight: 800, paddingTop: 2 }}>{textValue(ind?.indicator_id || ind?.id)}</div>
      <div>
        <div style={{ color: na ? SCORING_UI.muted : SCORING_UI.ink, fontSize: compact ? 13.4 : 14.2, lineHeight: 1.55, fontWeight: 680 }}>{textValue(ind?.comment)}</div>
        <div style={{ marginTop: 7, color: SCORING_UI.muted, fontSize: compact ? 12.5 : 13, lineHeight: 1.55, fontStyle: "italic" }}>Preuve : « {textValue(ind?.evidence)} »</div>
      </div>
      <ScoreBadge score={ind?.score} tone={tone} />
    </div>
  );
}

function IndicatorList({ indicators }) {
  const [showNa, setShowNa] = useState(false);
  const rows = asArray(indicators);
  const applicable = rows.filter((row) => getIndicatorScore(row) !== null);
  const naRows = rows.filter((row) => getIndicatorScore(row) === null);
  if (!rows.length) return <div style={{ color: SCORING_UI.muted, fontStyle: "italic" }}>Aucun indicateur disponible.</div>;
  return (
    <div>
      <div style={{ borderTop: `1px solid ${SCORING_UI.lineSoft}` }}>
        {(applicable.length ? applicable : rows).filter((row) => applicable.length || getIndicatorScore(row) !== null).map((ind, idx) => <IndicatorRow key={`${textValue(ind?.indicator_id || ind?.id)}-${idx}`} ind={ind} />)}
      </div>
      {naRows.length ? (
        <div style={{ marginTop: 18, border: `1px solid ${SCORING_UI.line}`, borderRadius: 16, background: SCORING_UI.panelAlt, overflow: "hidden" }}>
          <button type="button" onClick={() => setShowNa((v) => !v)} style={{ width: "100%", padding: "14px 16px", border: "none", background: "transparent", display: "flex", justifyContent: "space-between", alignItems: "center", color: SCORING_UI.text, fontWeight: 760, cursor: "pointer" }}>
            <span>Critères non applicables conservés</span>
            <span style={{ color: SCORING_UI.muted }}>{naRows.length} élément(s)</span>
          </button>
          {showNa ? <div style={{ padding: "0 16px 6px" }}>{naRows.map((ind, idx) => <IndicatorRow key={`na-${idx}`} ind={ind} compact />)}</div> : null}
        </div>
      ) : null}
    </div>
  );
}

function FeedbackList({ items, emptyText, tone = "info" }) {
  const color = toneColor(tone);
  const clean = asArray(items);
  if (!clean.length) return <div style={{ color: SCORING_UI.muted, fontStyle: "italic" }}>{emptyText}</div>;
  return (
    <div style={{ display: "grid", gap: 14 }}>
      {clean.map((item, index) => {
        const meta = feedbackMeta(item);
        return (
          <div key={`${feedbackTitle(item, "item")}-${index}`} style={{ border: `1px solid ${SCORING_UI.line}`, borderLeft: `4px solid ${color}`, borderRadius: 16, background: SCORING_UI.panel, padding: "17px 18px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "start" }}>
              <div style={{ color: SCORING_UI.ink, fontSize: 15.5, fontWeight: 800, lineHeight: 1.35 }}>{feedbackTitle(item, tone === "good" ? `Point fort ${index + 1}` : `Axe ${index + 1}`)}</div>
              {meta ? <Pill tone="info">{meta}</Pill> : null}
            </div>
            <div style={{ marginTop: 8, color: SCORING_UI.text, fontSize: 14, lineHeight: 1.65, fontWeight: 500 }}>{feedbackBody(item)}</div>
          </div>
        );
      })}
    </div>
  );
}

function KeyValueGrid({ items }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 14 }}>
      {items.map((item) => (
        <div key={item.label} style={{ border: `1px solid ${SCORING_UI.line}`, background: SCORING_UI.panelAlt, borderRadius: 16, padding: "16px 17px" }}>
          <div style={{ color: SCORING_UI.muted, fontSize: 12, fontWeight: 750, marginBottom: 7 }}>{item.label}</div>
          <div style={{ color: item.color || SCORING_UI.ink, fontSize: 17, fontWeight: 820, letterSpacing: "-0.02em" }}>{item.value}</div>
        </div>
      ))}
    </div>
  );
}

function OverviewFiche({ model }) {
  return (
    <DetailShell title="Vue d’ensemble" subtitle="Résumé global de la performance, avec les indicateurs principaux et la priorité pédagogique." right={<Pill tone={model.scoreTone}>{model.statusLabel}</Pill>}>
      <div style={{ display: "grid", gridTemplateColumns: "minmax(230px, 0.8fr) 1.4fr", gap: 28, alignItems: "start" }}>
        <div style={{ border: `1px solid ${SCORING_UI.line}`, borderRadius: 20, background: SCORING_UI.panelAlt, padding: 24 }}>
          <ScoreMark score={model.safeScore} />
        </div>
        <div style={{ display: "grid", gap: 18 }}>
          <KeyValueGrid items={[
            { label: "Niveau évalué", value: model.evaluatedLevel },
            { label: "Niveau atteint", value: model.levelAchieved },
            { label: "Seuil", value: model.passed ? "Atteint" : "Non atteint", color: model.passed ? SCORING_UI.good : SCORING_UI.warn },
            { label: "Généré", value: model.generatedAt },
          ]} />
          <div style={{ border: `1px solid ${SCORING_UI.line}`, borderRadius: 18, padding: 20, background: SCORING_UI.panelAlt }}>
            <div style={{ color: SCORING_UI.muted, fontSize: 12, fontWeight: 800, marginBottom: 7 }}>Priorité de progression</div>
            <div style={{ color: SCORING_UI.ink, fontSize: 19, fontWeight: 820, marginBottom: 8 }}>{model.priorityTitle}</div>
            <div style={{ color: SCORING_UI.text, fontSize: 14.5, lineHeight: 1.65 }}>{model.priorityBody || "Consultez les axes d’amélioration pour identifier les points à travailler."}</div>
          </div>
        </div>
      </div>
    </DetailShell>
  );
}

function FeedbackFiche({ model, kind }) {
  const isStrength = kind === "strengths";
  return (
    <DetailShell title={isStrength ? "Points forts" : "Axes d’amélioration"} subtitle={isStrength ? "Éléments positifs détectés dans la simulation." : "Pistes de progression conservées depuis le rapport complet."} right={<Pill tone={isStrength ? "good" : "warn"}>{(isStrength ? model.strengths : model.improvements).length} élément(s)</Pill>}>
      <FeedbackList items={isStrength ? model.strengths : model.improvements} emptyText={isStrength ? "Aucun point fort identifié." : "Aucun axe d’amélioration identifié."} tone={isStrength ? "good" : "warn"} />
    </DetailShell>
  );
}

function CompetencyChip({ comp, active, onOpen }) {
  const stats = computeCompetencyScore(comp);
  const tone = stats.score === null ? "neutral" : toneFromScore(stats.score, stats.max || 1);
  const color = active ? SCORING_UI.accent : toneColor(tone);
  return (
    <button type="button" onClick={onOpen} style={{ border: `1px solid ${active ? SCORING_UI.accent : SCORING_UI.line}`, background: active ? "linear-gradient(135deg, rgba(45,212,191,0.18), rgba(56,189,248,0.08))" : SCORING_UI.panelAlt, borderRadius: 16, padding: 14, textAlign: "left", cursor: "pointer", boxShadow: active ? "0 12px 28px rgba(15,118,110,0.10)" : "none" }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 10, alignItems: "start" }}>
        <div style={{ color: SCORING_UI.ink, fontSize: 13.5, fontWeight: 820, lineHeight: 1.35 }}>{comp?.label || "Compétence"}</div>
        <span style={{ color, fontSize: 12, fontWeight: 850, whiteSpace: "nowrap" }}>{stats.label}</span>
      </div>
      <div style={{ height: 4, borderRadius: 99, background: "rgba(125,211,221,0.14)", overflow: "hidden", marginTop: 13 }}>
        <div style={{ width: `${stats.pct}%`, height: "100%", background: color }} />
      </div>
    </button>
  );
}

function CompetenciesFiche({ model }) {
  const [activeIndex, setActiveIndex] = useState(0);
  const active = model.competencies[activeIndex] || model.competencies[0];
  const stats = active ? computeCompetencyScore(active) : null;
  return (
    <DetailShell title="Compétences évaluées" subtitle="Toutes les compétences et tous les critères du rapport sont conservés. Sélectionnez une compétence pour ouvrir sa fiche détaillée." right={<Pill tone="info">{model.competencies.length} bloc(s)</Pill>}>
      <div style={{ display: "grid", gap: 28 }}>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 14 }}>
          {model.competencies.map((comp, index) => <CompetencyChip key={`${comp?.label || 'comp'}-${index}`} comp={comp} active={activeIndex === index} onOpen={() => setActiveIndex(index)} />)}
        </div>
        {active ? (
          <div style={{ border: `1px solid ${SCORING_UI.line}`, borderRadius: 20, background: SCORING_UI.panelAlt, overflow: "hidden" }}>
            <div style={{ padding: "22px 24px", borderBottom: `1px solid ${SCORING_UI.lineSoft}`, display: "flex", justifyContent: "space-between", gap: 18, alignItems: "start" }}>
              <div>
                <h3 style={{ margin: 0, color: SCORING_UI.ink, fontSize: 23, fontWeight: 850, letterSpacing: "-0.04em" }}>{active.label || "Compétence"}</h3>
                {stats ? <div style={{ color: SCORING_UI.muted, fontSize: 13.5, fontWeight: 600, marginTop: 7 }}>{stats.success} validé(s) · {stats.partial} partiel(s) · {stats.missed} à renforcer · {stats.na} N/A</div> : null}
              </div>
              {stats ? <Pill tone={stats.score === null ? "neutral" : toneFromScore(stats.score, stats.max)}>{stats.label}</Pill> : null}
            </div>
            <div style={{ padding: "0 24px 12px" }}>
              <IndicatorList indicators={active.indicators} />
            </div>
          </div>
        ) : <div style={{ color: SCORING_UI.muted }}>Aucune compétence disponible.</div>}
      </div>
    </DetailShell>
  );
}

function ClaimsFiche({ model }) {
  return (
    <DetailShell title="Produit et conformité" subtitle="Affirmations produit, vérifications et feedback de précision." right={<Pill tone="info">{model.claims.length} affirmation(s)</Pill>}>
      <div style={{ display: "grid", gap: 16 }}>
        {model.claims.length ? model.claims.map((claim, index) => {
          const status = getClaimStatus(claim);
          const tone = claimStatusTone(status);
          const statusColor = toneColor(tone);
          return (
            <div key={`claim-${index}`} style={{ border: `1px solid ${SCORING_UI.line}`, borderLeft: `4px solid ${statusColor}`, borderRadius: 16, padding: "17px 18px", background: SCORING_UI.panelAlt }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 14, alignItems: "flex-start" }}>
                <div style={{ color: SCORING_UI.ink, fontSize: 14.5, fontWeight: 760, lineHeight: 1.6 }}>{claimTextValue(claim)}</div>
                <Pill tone={tone}>{claimStatusLabel(status)}</Pill>
              </div>
              {claim && typeof claim === "object" && (claim.reference || claim.rag_source || claim.source) && normalizeStatusText(textValue(claim.reference || claim.rag_source || claim.source)) !== normalizeStatusText(claimTextValue(claim)) ? (
                <div style={{ marginTop: 10, color: SCORING_UI.muted, fontSize: 12.5, lineHeight: 1.55 }}>Référence : {textValue(claim.reference || claim.rag_source || claim.source)}</div>
              ) : null}
            </div>
          );
        }) : <div style={{ color: SCORING_UI.muted, fontStyle: "italic" }}>Aucune affirmation produit disponible.</div>}
        {model.productAccuracyFeedback ? <div style={{ border: `1px solid ${SCORING_UI.line}`, background: SCORING_UI.panelAlt, borderRadius: 16, padding: 18, color: SCORING_UI.text, lineHeight: 1.65 }}>{textValue(model.productAccuracyFeedback)}</div> : null}
      </div>
    </DetailShell>
  );
}

function VitalFiche({ model }) {
  return (
    <DetailShell title="Classification VITAL" subtitle="Étapes détectées pendant les tours de conversation, fidèles au rapport HTML." right={<Pill tone="info">{model.steps.length} tour(s)</Pill>}>
      <div style={{ display: "grid", gap: 12 }}>
        {model.steps.length ? model.steps.map((step, index) => (
          <div key={`step-${index}`} style={{ display: "grid", gridTemplateColumns: "110px 1fr auto auto", gap: 16, alignItems: "center", border: `1px solid ${SCORING_UI.line}`, borderRadius: 18, background: SCORING_UI.panelAlt, padding: "16px 18px" }}>
            <div style={{ color: SCORING_UI.accentDark, fontSize: 12.5, fontWeight: 850 }}>{step.turnLabel}</div>
            <div style={{ minWidth: 0 }}>
              <div style={{ color: SCORING_UI.ink, fontSize: 14.2, fontWeight: 740, lineHeight: 1.55, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{step.excerpt}</div>
            </div>
            <Pill tone="info">{step.vitalLabel}</Pill>
            <Pill tone="neutral">{step.confidenceLabel}</Pill>
          </div>
        )) : <div style={{ color: SCORING_UI.muted, fontStyle: "italic" }}>Aucune classification VITAL disponible.</div>}
      </div>
    </DetailShell>
  );
}

function CrmFiche({ model }) {
  const entries = normalizeCrmEntries(model.crm || {});
  return (
    <DetailShell title="Synthèse CRM" subtitle="Éléments de traçabilité et suite de l’échange, avec libellés alignés sur la fiche HTML." right={<Pill tone="info">{entries.length} champ(s)</Pill>}>
      {entries.length ? (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 14 }}>
          {entries.map(({ key, label, value }) => (
            <div key={key} style={{ border: `1px solid ${SCORING_UI.line}`, borderRadius: 18, background: SCORING_UI.panelAlt, padding: 18 }}>
              <div style={{ color: SCORING_UI.muted, fontSize: 12, fontWeight: 800, marginBottom: 8 }}>{label}</div>
              <div style={{ color: SCORING_UI.ink, fontSize: 14.2, fontWeight: 650, lineHeight: 1.6, whiteSpace: typeof value === "object" ? "pre-wrap" : "normal" }}>{textValue(value)}</div>
            </div>
          ))}
        </div>
      ) : <div style={{ color: SCORING_UI.muted, fontStyle: "italic" }}>Aucune synthèse CRM disponible.</div>}
    </DetailShell>
  );
}

function CoachFiche({ model }) {
  return (
    <DetailShell title="Coach ALIA" subtitle="Message pédagogique final issu du rapport." right={<Pill tone="info">Feedback</Pill>}>
      <div style={{ border: `1px solid ${SCORING_UI.line}`, borderRadius: 18, background: SCORING_UI.panelAlt, padding: 24, color: SCORING_UI.text, fontSize: 15.5, lineHeight: 1.8, fontWeight: 520 }}>{textValue(model.coachFeedback)}</div>
    </DetailShell>
  );
}

function ScoringGenerationOverlay({ color = "#2dd4bf", secondary = "#38bdf8" }) {
  const steps = ["Clôture de la simulation", "Analyse des échanges", "Calcul du score", "Préparation du dossier pédagogique"];
  const [idx, setIdx] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setIdx((v) => (v + 1) % steps.length), 1400);
    return () => clearInterval(t);
  }, []);
  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} style={{ position: "fixed", inset: 0, zIndex: 180, background: "radial-gradient(circle at 50% 20%, rgba(45,212,191,0.18), transparent 34%), rgba(5, 22, 30, 0.78)", backdropFilter: "blur(20px)", display: "grid", placeItems: "center", fontFamily: SCORING_UI.font }}>
      <motion.div initial={{ y: 18, scale: 0.98 }} animate={{ y: 0, scale: 1 }} style={{ width: "min(520px, 88vw)", borderRadius: 28, background: SCORING_UI.header, border: `1px solid ${SCORING_UI.line}`, boxShadow: SCORING_UI.shadow, padding: 34, textAlign: "center" }}>
        <div style={{ color: SCORING_UI.accent, fontSize: 12, fontWeight: 850, letterSpacing: "0.16em", textTransform: "uppercase", marginBottom: 12 }}>Passage au scoring</div>
        <h2 style={{ margin: 0, color: SCORING_UI.ink, fontSize: 30, fontWeight: 850, letterSpacing: "-0.04em" }}>{steps[idx]}</h2>
        <div style={{ margin: "26px auto 0", width: "100%", height: 6, borderRadius: 999, background: "rgba(125,211,221,0.14)", overflow: "hidden" }}>
          <motion.div animate={{ x: ["-25%", "115%"] }} transition={{ duration: 1.35, repeat: Infinity, ease: "easeInOut" }} style={{ width: "40%", height: "100%", borderRadius: 999, background: `linear-gradient(90deg, ${color}, ${secondary})` }} />
        </div>
      </motion.div>
    </motion.div>
  );
}

function ScoringReportOverlay({ result, reportUrl, color, onClose, onBackToConversation }) {
  const model = useMemo(() => extractScoringModel(result), [result]);
  const [activeCard, setActiveCard] = useState("overview");
  const reportHref = reportUrl || buildReportUrl(result);

  const cards = [
    { id: "overview", title: "Vue d’ensemble", badge: `${model.safeScore.toFixed(1)}/10`, tone: model.scoreTone, description: "Score, niveau, seuil et priorité pédagogique." },
    { id: "strengths", title: "Points forts", badge: `${model.strengths.length}`, tone: "good", description: "Ce qui a été détecté positivement." },
    { id: "improvements", title: "Axes d’amélioration", badge: `${model.improvements.length}`, tone: "warn", description: "Actions et comportements à renforcer." },
    { id: "competencies", title: "Compétences", badge: `${model.competencies.length}`, tone: "info", description: "Toutes les compétences et critères détaillés." },
    { id: "claims", title: "Produit & conformité", badge: `${model.claims.length}`, tone: "neutral", description: "Claims produit et exactitude des affirmations." },
    { id: "vital", title: "Classification VITAL", badge: `${model.steps.length}`, tone: "neutral", description: "Étapes reconnues dans le dialogue." },
    { id: "crm", title: "Synthèse CRM", badge: `${Object.keys(model.crm || {}).length}`, tone: "neutral", description: "Traçabilité et suite commerciale." },
    { id: "coach", title: "Coach ALIA", badge: "Feedback", tone: "info", description: "Message pédagogique final." },
  ];

  const renderActive = () => {
    if (activeCard === "overview") return <OverviewFiche model={model} />;
    if (activeCard === "strengths") return <FeedbackFiche model={model} kind="strengths" />;
    if (activeCard === "improvements") return <FeedbackFiche model={model} kind="improvements" />;
    if (activeCard === "competencies") return <CompetenciesFiche model={model} />;
    if (activeCard === "claims") return <ClaimsFiche model={model} />;
    if (activeCard === "vital") return <VitalFiche model={model} />;
    if (activeCard === "crm") return <CrmFiche model={model} />;
    return <CoachFiche model={model} />;
  };

  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} style={{ position: "fixed", inset: 0, zIndex: 210, background: SCORING_UI.bg, color: SCORING_UI.ink, fontFamily: SCORING_UI.font, overflow: "hidden" }}>
      <div aria-hidden="true" style={{ position: "absolute", inset: 0, background: SCORING_UI.pageGlow, pointerEvents: "none" }} />
      <div aria-hidden="true" style={{ position: "absolute", inset: 0, opacity: 0.055, backgroundImage: `linear-gradient(${SCORING_UI.accent} 1px, transparent 1px), linear-gradient(90deg, ${SCORING_UI.accent2} 1px, transparent 1px)`, backgroundSize: "58px 58px", pointerEvents: "none" }} />
      <style>{`
        .alia-score-scroll::-webkit-scrollbar { width: 8px; height: 8px; }
        .alia-score-scroll::-webkit-scrollbar-track { background: rgba(99,221,225,0.08); border-radius: 99px; }
        .alia-score-scroll::-webkit-scrollbar-thumb { background: rgba(45,212,191,0.48); border-radius: 99px; }
        .alia-score-scroll::-webkit-scrollbar-thumb:hover { background: rgba(56,189,248,0.64); }
      `}</style>
      <header style={{ position: "relative", zIndex: 1, height: 96, padding: "0 34px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 24, background: "linear-gradient(90deg, rgba(5,31,42,0.96), rgba(8,50,63,0.92), rgba(11,77,88,0.72))", borderBottom: `1px solid ${SCORING_UI.line}`, boxShadow: "0 14px 44px rgba(0, 10, 18, 0.24)" }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, color: SCORING_UI.accent, fontSize: 12, fontWeight: 850, letterSpacing: "0.14em", textTransform: "uppercase" }}>
            <span style={{ width: 7, height: 7, borderRadius: "50%", background: SCORING_UI.accent }} />
            Scoring ALIA · session terminée
          </div>
          <h1 style={{ margin: "8px 0 0", color: SCORING_UI.ink, fontSize: 28, fontWeight: 850, letterSpacing: "-0.045em" }}>Dossier pédagogique du délégué</h1>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <ScoreMark score={model.safeScore} compact />
          <Pill tone={model.scoreTone} style={{ height: 42, paddingInline: 16 }}>{model.statusLabel}</Pill>
          <button type="button" onClick={() => reportHref && window.open(reportHref, "_blank", "noopener,noreferrer")} disabled={!reportHref} style={{ height: 46, border: "none", borderRadius: 999, padding: "0 20px", background: reportHref ? `linear-gradient(135deg, ${SCORING_UI.accent}, ${SCORING_UI.accent2})` : SCORING_UI.line, color: "#05242a", fontWeight: 850, cursor: reportHref ? "pointer" : "not-allowed" }}>Ouvrir HTML</button>
          <button type="button" onClick={onClose || onBackToConversation} style={{ height: 46, borderRadius: 999, padding: "0 20px", background: SCORING_UI.panelAlt, border: `1px solid ${SCORING_UI.line}`, color: SCORING_UI.ink, fontWeight: 800, cursor: "pointer" }}>Retour dashboard</button>
        </div>
      </header>

      <main style={{ position: "relative", zIndex: 1, height: "calc(100vh - 96px)", display: "grid", gridTemplateColumns: "360px 1fr", gap: 0, overflow: "hidden" }}>
        <aside className="alia-score-scroll" style={{ borderRight: `1px solid ${SCORING_UI.line}`, background: "linear-gradient(180deg, rgba(5,28,38,0.86), rgba(7,43,54,0.78))", padding: 24, overflowY: "auto", boxShadow: "18px 0 50px rgba(0,10,18,0.18)" }}>
          <div style={{ marginBottom: 22 }}>
            <div style={{ color: SCORING_UI.muted, fontSize: 12, fontWeight: 800, letterSpacing: "0.1em", textTransform: "uppercase", marginBottom: 8 }}>Répertoire</div>
            <div style={{ color: SCORING_UI.text, fontSize: 14, lineHeight: 1.6 }}>Chaque fiche conserve son contenu complet, sans afficher tout le rapport en un seul bloc.</div>
          </div>
          <div style={{ display: "grid", gap: 14 }}>
            {cards.map((card) => <DirectoryCard key={card.id} card={card} active={activeCard === card.id} onOpen={() => setActiveCard(card.id)} />)}
          </div>
        </aside>
        <section className="alia-score-scroll" style={{ padding: "38px 46px", overflowY: "auto" }}>
          <AnimatePresence mode="wait">
            <motion.div
              key={activeCard}
              initial={{ opacity: 0, x: 28, filter: "blur(8px)" }}
              animate={{ opacity: 1, x: 0, filter: "blur(0px)" }}
              exit={{ opacity: 0, x: -20, filter: "blur(8px)" }}
              transition={{ duration: 0.34, ease: "easeOut" }}
              style={{ minHeight: "100%" }}
            >
              {renderActive()}
            </motion.div>
          </AnimatePresence>
        </section>
      </main>
    </motion.div>
  );
}


export default function AliaStage({ onExit, onSessionEnd, docteur, specialite, produit, difficulte, initialSessionId }) {
  const navigate = useNavigate();
  const routeParams = useMemo(() => {
    if (typeof window === "undefined") return new URLSearchParams();
    return new URLSearchParams(window.location.search);
  }, []);

  const resolvedInitialSessionId =
    initialSessionId ||
    routeParams.get("session_id") ||
    (typeof window !== "undefined" ? window.localStorage.getItem("alia_session_id") : "") ||
    "";

  const resolvedSpecialite =
    specialite ||
    routeParams.get("specialite") ||
    "Dermatologie";

  const resolvedProduit =
    produit ||
    routeParams.get("produit") ||
    routeParams.get("product_id") ||
    "Produit Vital";

  const resolvedDifficulte =
    difficulte ||
    routeParams.get("niveau") ||
    routeParams.get("difficulty") ||
    "Junior";

  const resolvedDocteur =
    docteur ||
    "Docteur Alia";
  const [progress, setProgress] = useState(0);
  const [booting, setBooting] = useState(true);
  const [showInterface, setShowInterface] = useState(false);
  const [ending, setEnding] = useState(false);
  const [animation, dispatchAnimation] = useReducer(animationReducer, undefined, () => makeAnimationState("greet"));
  const animationRef = useRef(animation);
  const [scoringResult, setScoringResult] = useState(null);
  const [reportUrl, setReportUrl] = useState(null);
  const [showScoringReport, setShowScoringReport] = useState(false);
  const aliaTalkTimerRef = useRef(null);
  const lastFrameRef = useRef(null);  //ajout stress houni 
  

  const ready = useFramePreloader(useCallback((loaded, total) => setProgress(loaded / total), []));
  const sessionTime = useSessionTimer(!booting && showInterface && !ending);

  const { mode, sequence, frameIndex } = animation;
  const currentFrame = sequence[frameIndex] ?? DEFAULT_FRAME;
  const theme = THEMES[mode] || THEMES.listen;
  const { color, secondary, glow, wash, panel: panelColor, status } = theme;

  const isTalk = mode === "talk";
  const isListen = mode === "listen";
  const isGreet = mode === "greet";
  const isGoodbye = mode === "goodbye";

  useEffect(() => {
    animationRef.current = animation;
  }, [animation]);

  const setModeSafely = useCallback((nextMode, options = {}) => {
    dispatchAnimation({ type: "CHANGE_MODE", mode: nextMode, force: Boolean(options.force) });
  }, []);

  const clearAliaTalkTimer = useCallback(() => {
    if (aliaTalkTimerRef.current) {
      window.clearTimeout(aliaTalkTimerRef.current);
      aliaTalkTimerRef.current = null;
    }
  }, []);

  const makeAliaListen = useCallback(() => {
    clearAliaTalkTimer();
    setModeSafely("listen");
  }, [clearAliaTalkTimer, setModeSafely]);

  const makeAliaTalk = useCallback((text = "") => {
    clearAliaTalkTimer();
    setModeSafely("talk");

    const estimatedDuration = Math.min(
      Math.max(String(text).length * 55, 2200),
      12000
    );

    aliaTalkTimerRef.current = window.setTimeout(() => {
      aliaTalkTimerRef.current = null;
      setModeSafely("listen");
    }, estimatedDuration);
  }, [clearAliaTalkTimer, setModeSafely]);

  useEffect(() => () => clearAliaTalkTimer(), [clearAliaTalkTimer]);

  const handleScoringReady = useCallback(async (result) => {
    let finalResult = result;
    let htmlUrl = buildReportUrl(result);

    if (!htmlUrl) {
      const sessionId = getSessionIdFromResult(result);
      const debrief = await getSessionDebrief(sessionId);
      const debriefUrl = debrief?.report?.html_url || debrief?.report?.public_url || debrief?.report?.url;

      if (debriefUrl && /^https?:\/\//i.test(String(debriefUrl))) {
        htmlUrl = debriefUrl;
        finalResult = {
          ...result,
          report: {
            ...(result?.report || {}),
            ...(debrief?.report || {}),
          },
          score: debrief?.score || result?.score,
          dialogues: debrief?.dialogues || result?.dialogues,
        };
      }
    }

    setScoringResult(finalResult);
    setReportUrl(htmlUrl);
    setShowScoringReport(true);
  }, []);

  useEffect(() => {
    if (!ready) return undefined;
    const timer = setTimeout(() => setBooting(false), 450);
    return () => clearTimeout(timer);
  }, [ready]);

  useEffect(() => {
    if (booting) return undefined;
    const introTimer = setTimeout(() => {
      // L'interface apparaît pendant que le greeting finit naturellement.
      // On ne force plus "listen" ici, sinon le sourire est coupé et le retour à 8 devient brutal.
      setShowInterface(true);
    }, 2500);
    return () => clearTimeout(introTimer);
  }, [booting]);

  useEffect(() => {
    if (animation.doneMode === "goodbye" && !ending) {
      setEnding(true);
    }
  }, [animation.doneMode, ending]);

  useEffect(() => {
    if (booting || ending) return undefined;

    let rafId = 0;
    let lastTime = performance.now();
    let accumulator = 0;

    const tick = (now) => {
      const delta = Math.min(now - lastTime, 80);
      lastTime = now;

      const state = animationRef.current;
      const delay = state.delays[state.frameIndex] || getDelay(state.mode, state.sequence[state.frameIndex]);
      accumulator += delta;

      if (accumulator >= delay) {
        accumulator %= delay;
        dispatchAnimation({ type: "ADVANCE" });
      }

      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [booting, ending]);

  return (
    <div style={{ position: "relative", width: "100vw", height: "100vh", overflow: "hidden", background: "#06131a" }}>
      {/* Background */}
      <div style={{ position: "absolute", inset: "-10px", background: "url('/room.jpg')", backgroundSize: "cover", backgroundPosition: "center", filter: "blur(3px)", transform: "scale(1.025)", zIndex: 0 }} />
      <div style={{ position: "absolute", inset: 0, background: "linear-gradient(90deg, rgba(226,244,248,0.20) 0%, rgba(5,24,35,0.18) 42%, rgba(2,6,23,0.50) 100%), linear-gradient(180deg, rgba(235,250,252,0.10), rgba(2,6,23,0.30))", zIndex: 1 }} />

      <AnimatePresence>{booting && <BootScreen progress={progress} />}</AnimatePresence>
      <AnimatePresence>{ending && <EndTransition onComplete={onSessionEnd} />}</AnimatePresence>

      <PageEnergy mode={mode} color={color} secondary={secondary} wash={wash} />
      <HoloCanvas mode={mode} color={color} secondary={secondary} showInterface={showInterface} />

      {showInterface && (
        <div style={{ position: "absolute", inset: 0, opacity: 0.026, backgroundImage: `linear-gradient(${color}66 1px, transparent 1px), linear-gradient(90deg, ${color}66 1px, transparent 1px)`, backgroundSize: "58px 58px", pointerEvents: "none", zIndex: 10 }} />
      )}

      <AnimatePresence>
        {showScoringReport && scoringResult && (
          <ScoringReportOverlay
            result={scoringResult}
            reportUrl={reportUrl}
            color={color}
            onClose={() => {
              navigate("/delegate-dashboard");
            }}
            onBackToConversation={() => setShowScoringReport(false)}
          />
        )}
      </AnimatePresence>

      <FloatingCommunicationScene
        mode={mode}
        color={color}
        secondary={secondary}
        show={showInterface && !isGoodbye && !ending}
        sessionTime={sessionTime}
        onExit={onExit}
        onGenerateScoring={() => setModeSafely("goodbye", { force: true })}
        onScoringReady={handleScoringReady}
        onAliaListen={makeAliaListen}
        onAliaTalk={makeAliaTalk}
        docteur={resolvedDocteur}
        specialite={resolvedSpecialite}
        produit={resolvedProduit}
        difficulte={resolvedDifficulte}
        initialSessionId={resolvedInitialSessionId}
        lastFrameRef={lastFrameRef} 

      />
      

      {/* ── ALIA HOLOGRAM — zIndex 45, above ground rings (26-28) ── */}
      <motion.div
        layoutId="alia-hologram"
        style={{
          position: "absolute",
          left: LAYOUT.aliaLeft,
          top: LAYOUT.aliaTop,
          width: LAYOUT.aliaWidth,
          aspectRatio: "1100 / 1430",
          transform: "translate(-50%, -50%)",
          zIndex: 45,
          pointerEvents: "none",
          userSelect: "none",
          transformStyle: "preserve-3d",
          willChange: "transform, opacity, filter",
          backfaceVisibility: "hidden",
        }}
        initial={isGreet ? {
          opacity: 0,
          y: 76,
          scale: 0.965,
          filter: `drop-shadow(0 0 0px ${color}00) blur(4px)`,
        } : false}
        animate={{
          y: isGoodbye ? [0, 18, 48] : isGreet ? [76, 42, 16, 0] : isTalk ? [0, -2, 0] : isListen ? [0, -5, 0] : [0, -4, 0],
          scale: isGoodbye ? [1, 0.985, 0.95] : isGreet ? [0.965, 0.982, 0.996, 1] : isTalk ? [1, 1.003, 1] : [1, 1.004, 1],
          rotateY: isGreet ? [-2.2, 0.8, 0] : isListen ? 1.6 : 0,
          rotateZ: isGreet ? [-0.45, 0.12, 0] : isListen ? -0.25 : 0,
          opacity: booting ? 0 : isGoodbye ? [1, 0.72, 0] : isGreet ? [0, 0.18, 0.68, 1] : isListen ? 0.97 : 1,
          filter: isGoodbye
            ? [
                `drop-shadow(0 0 28px ${color}88) blur(0px)`,
                `drop-shadow(0 0 14px ${color}55) blur(2px)`,
                `drop-shadow(0 0 2px ${color}22) blur(7px)`,
              ]
            : isTalk
            ? [
                `drop-shadow(0 0 24px ${color}88) drop-shadow(0 0 45px ${color}44)`,
                `drop-shadow(0 0 38px ${color}cc) drop-shadow(0 0 70px ${secondary}55)`,
                `drop-shadow(0 0 24px ${color}88) drop-shadow(0 0 45px ${color}44)`,
              ]
            : isGreet
            ? [
                `drop-shadow(0 0 2px ${color}18) blur(4px)`,
                `drop-shadow(0 0 18px ${color}66) drop-shadow(0 0 36px ${secondary}22) blur(1.2px)`,
                `drop-shadow(0 0 30px ${color}8a) drop-shadow(0 0 62px ${secondary}33) blur(0px)`,
                `drop-shadow(0 0 20px ${color}66) drop-shadow(0 0 42px ${color}24) blur(0px)`,
              ]
            : [
                `drop-shadow(0 0 18px ${color}66) drop-shadow(0 0 42px ${color}30)`,
                `drop-shadow(0 0 30px ${color}88) drop-shadow(0 0 65px ${color}38)`,
                `drop-shadow(0 0 18px ${color}66) drop-shadow(0 0 42px ${color}30)`,
              ],
        }}
        transition={{
          duration: isGreet ? 5.8 : isTalk ? 0.82 : isGoodbye ? 2.35 : 4.6,
          repeat: isGreet || isGoodbye ? 0 : Infinity,
          ease: [0.22, 1, 0.36, 1],
          rotateY: { duration: isGreet ? 3.6 : 0.65, repeat: 0, ease: "easeOut" },
          rotateZ: { duration: isGreet ? 3.6 : 0.65, repeat: 0, ease: "easeOut" },
          opacity: { duration: isGoodbye ? 2.35 : isGreet ? 3.25 : 0.7, repeat: 0, ease: "easeOut" },
        }}
      >
        <CrossFadeImage src={FRAME(currentFrame)} mode={mode} />
        <motion.div
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            background: `linear-gradient(to bottom, transparent 0%, ${color}${isGreet ? "08" : "18"} 50%, transparent 100%)`,
            mixBlendMode: "screen",
            opacity: isGreet ? 0.18 : 1,
          }}
          animate={{ y: isGreet ? ["-150%", "20%", "150%"] : ["-135%", "135%"], opacity: isGreet ? [0, 0.22, 0] : 1 }}
          transition={{ duration: isGreet ? 4.8 : isTalk ? 2.3 : 3.5, repeat: isGreet ? 0 : Infinity, ease: "linear" }}
        />
      </motion.div>

      {/* Projection circle removed intentionally */}

      <VoiceIndicator mode={mode} color={color} showInterface={showInterface && !ending} />

      <AnimatePresence>
        {!showInterface && !booting && !ending && (
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ delay: 0.6, duration: 0.8 }}
            style={{
              position: "absolute",
              left: "50%",
              bottom: "8vh",
              transform: "translateX(-60%)",
              zIndex: 80,
              fontFamily: "'Courier New', monospace",
              color: "rgba(103,232,249,0.84)",
              fontSize: 12,
              letterSpacing: "0.34em",
              textAlign: "center",
              pointerEvents: "none",
              textShadow: "0 0 24px rgba(103,232,249,0.60)",
            }}
          >
            ALIA VOUS ACCUEILLE
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
