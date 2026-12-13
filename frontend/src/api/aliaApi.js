const API_BASE_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

const TOKEN_KEY = "access_token";
const USER_KEY = "alia_user";
const SESSION_KEY = "alia_session_id";

async function readApiError(res) {
  try {
    const data = await res.json();

    if (Array.isArray(data?.detail)) {
      return data.detail
        .map((item) => `${item.loc?.join(".") || "field"}: ${item.msg}`)
        .join(" | ");
    }

    return data?.detail || data?.message || JSON.stringify(data);
  } catch {
    return res.statusText || "Erreur API";
  }
}

export function setAliaToken(token) {
  if (!token) return;
  localStorage.setItem(TOKEN_KEY, token);
}

export function getAliaToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function getStoredUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || "null");
  } catch {
    return null;
  }
}

export function isAuthenticated() {
  return Boolean(getAliaToken());
}

export function logoutAliaUser() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  localStorage.removeItem(SESSION_KEY);
}

export function getAuthHeaders() {
  const token = getAliaToken();

  if (!token) {
    throw new Error("Token manquant. Connecte-toi avant d'appeler le backend.");
  }

  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${token}`,
  };
}

export async function loginAliaUser(email, password) {
  const res = await fetch(`${API_BASE_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });

  if (!res.ok) {
    const error = await readApiError(res);
    throw new Error(`Erreur login: ${error}`);
  }

  const data = await res.json();

  localStorage.setItem(TOKEN_KEY, data.access_token);
  localStorage.setItem(USER_KEY, JSON.stringify(data.user));

  return data;
}

export async function registerAliaUser(payload) {
  const res = await fetch(`${API_BASE_URL}/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const error = await readApiError(res);
    throw new Error(`Erreur inscription: ${error}`);
  }

  const data = await res.json();

  localStorage.setItem(TOKEN_KEY, data.access_token);
  localStorage.setItem(USER_KEY, JSON.stringify(data.user));

  return data;
}

export async function getCurrentUser() {
  const res = await fetch(`${API_BASE_URL}/users/me`, {
    method: "GET",
    headers: getAuthHeaders(),
  });

  if (!res.ok) {
    const error = await readApiError(res);
    throw new Error(`Erreur profil: ${error}`);
  }

  const user = await res.json();
  localStorage.setItem(USER_KEY, JSON.stringify(user));

  return user;
}

export async function getProducts(filters = {}) {
  const params = new URLSearchParams();

  if (filters.gamme) {
    params.append("gamme", filters.gamme);
  }

  if (filters.medical_domain) {
    params.append("medical_domain", filters.medical_domain);
  }

  const queryString = params.toString();
  const url = queryString
    ? `${API_BASE_URL}/products/?${queryString}`
    : `${API_BASE_URL}/products/`;

  const res = await fetch(url, {
    method: "GET",
    headers: getAuthHeaders(),
  });

  if (!res.ok) {
    const error = await readApiError(res);
    throw new Error(`Erreur produits: ${error}`);
  }

  return res.json();
}

export async function startAliaSession(payload) {
  const res = await fetch(`${API_BASE_URL}/sessions/start`, {
    method: "POST",
    headers: getAuthHeaders(),
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const error = await readApiError(res);
    throw new Error(`Erreur création session: ${error}`);
  }

  const data = await res.json();

  if (data?.session?.id) {
    localStorage.setItem(SESSION_KEY, data.session.id);
  }

  return data;
}

export async function getAliaSession(sessionId) {
  const cleanSessionId = sessionId || localStorage.getItem(SESSION_KEY);

  if (!cleanSessionId) {
    throw new Error("Session ID manquant.");
  }

  const res = await fetch(`${API_BASE_URL}/sessions/${cleanSessionId}`, {
    method: "GET",
    headers: getAuthHeaders(),
  });

  if (!res.ok) {
    const error = await readApiError(res);
    throw new Error(`Erreur récupération session: ${error}`);
  }

  return res.json();
}

export async function sendAliaMessage(sessionId, message) {
  const cleanSessionId = sessionId || localStorage.getItem(SESSION_KEY);

  if (!cleanSessionId) {
    throw new Error("Session ID manquant.");
  }

  const res = await fetch(`${API_BASE_URL}/sessions/${cleanSessionId}/message`, {
    method: "POST",
    headers: getAuthHeaders(),
    body: JSON.stringify({ message }),
  });

  if (!res.ok) {
    const error = await readApiError(res);
    throw new Error(`Erreur message: ${error}`);
  }

  return res.json();
}

export async function endAliaSession(sessionId, saveCrm = true) {
  const cleanSessionId = sessionId || localStorage.getItem(SESSION_KEY);

  if (!cleanSessionId) {
    throw new Error("Session ID manquant.");
  }

  const res = await fetch(`${API_BASE_URL}/sessions/${cleanSessionId}/end`, {
    method: "POST",
    headers: getAuthHeaders(),
    body: JSON.stringify({ save_crm: saveCrm }),
  });

  if (!res.ok) {
    const error = await readApiError(res);
    throw new Error(`Erreur scoring: ${error}`);
  }

  return res.json();
}

export function clearAliaSession() {
  localStorage.removeItem(SESSION_KEY);
}

export function playAliaAudio(base64Audio) {
  if (!base64Audio) return;

  try {
    const raw = String(base64Audio).trim();
    const src = raw.startsWith("data:audio/")
      ? raw
      : `data:audio/mpeg;base64,${raw}`;

    const audio = new Audio(src);
    audio.play().catch(() => {});
  } catch (e) {
    console.warn("Lecture audio échouée:", e);
  }
}

export async function getUserLastScore() {
  try {
    const res = await fetch(`${API_BASE_URL}/reports/last-score`, {
      method: "GET",
      headers: getAuthHeaders(),
    });

    if (!res.ok) return null;

    const data = await res.json();

    if (data?.score == null) return null;

    return {
      score: data.score,
      level: data.level,
      sessionId: data.session_id,
    };
  } catch (error) {
    console.error("getUserLastScore - Erreur:", error);
    return null;
  }
}

export async function getSessionDebrief(sessionId) {
  try {
    const cleanSessionId = sessionId || localStorage.getItem(SESSION_KEY);

    if (!cleanSessionId) {
      throw new Error("Session ID manquant.");
    }

    const res = await fetch(`${API_BASE_URL}/reports/sessions/${cleanSessionId}/debrief`, {
      method: "GET",
      headers: getAuthHeaders(),
    });

    if (!res.ok) {
      const error = await readApiError(res);
      throw new Error(`Erreur debrief: ${error}`);
    }

    return res.json();
  } catch (error) {
    console.error("getSessionDebrief - Erreur:", error);
    return null;
  }
}

export function getReportHtmlUrlFromResult(result) {
  const explicitUrl =
    result?.report?.html_url ||
    result?.report?.public_url ||
    result?.report?.url ||
    result?.report?.report_url ||
    result?.report_url ||
    result?.html_url ||
    result?.public_html_url ||
    result?.scoring?.report?.html_url ||
    result?.scoring?.report?.public_url ||
    result?.scoring_result?.report?.html_url ||
    result?.scoring_result?.report?.public_url;

  if (!explicitUrl) return null;

  const url = String(explicitUrl).trim();
  if (/^https?:\/\//i.test(url)) return url;
  if (url.startsWith("/")) return `${API_BASE_URL}${url}`;

  return null;
}



export async function getFeedbackCards() {
  try {
    const res = await fetch(`${API_BASE_URL}/reports/feedback-cards`, {
      method: "GET",
      headers: getAuthHeaders(),
    });

    if (!res.ok) {
      const error = await readApiError(res);
      throw new Error(`Erreur flashcards: ${error}`);
    }

    const data = await res.json();
    return data.cards || [];
  } catch (error) {
    console.error("getFeedbackCards - Erreur:", error);
    return [];
  }
}

// ── Nouveau — envoie message + audio + image (multipart) ──────
export async function sendAliaMessageWithMedia(
  sessionId,
  message,
  audioBlob = null,
  imageBlob = null
) {
  const cleanSessionId = sessionId || localStorage.getItem(SESSION_KEY);
  if (!cleanSessionId) throw new Error("Session ID manquant.");

  const token = getAliaToken();
  if (!token) throw new Error("Token manquant.");

  const formData = new FormData();
  formData.append("message", message);
  if (audioBlob) formData.append("audio", audioBlob, "audio.webm");
  if (imageBlob) formData.append("image", imageBlob, "frame.jpg");

  const res = await fetch(
    `${API_BASE_URL}/sessions/${cleanSessionId}/message`,
    {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      // pas de Content-Type — browser le gère pour multipart
      body: formData,
    }
  );

  if (!res.ok) {
    const error = await readApiError(res);
    throw new Error(`Erreur message média: ${error}`);
  }

  return res.json();
}


