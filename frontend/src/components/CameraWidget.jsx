import { useState, useRef, useEffect, useCallback } from "react";
import "./CameraWidget.css";

/**
 * CameraWidget — Petit widget flottant et déplaçable pour la caméra.
 *
 * Props :
 *   onFrame(blob)  — appelé chaque fois qu'une frame est capturée (toutes les 2s)
 *   visible        — booléen pour afficher/cacher le widget
 *   onClose()      — appelé quand l'utilisateur ferme le widget
 */
export default function CameraWidget({ onFrame, visible, onClose }) {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);
  const intervalRef = useRef(null);
  const widgetRef = useRef(null);

  const [isActive, setIsActive] = useState(false);
  const [error, setError] = useState(null);
  const [frameCount, setFrameCount] = useState(0);
  const [position, setPosition] = useState({ x: null, y: null }); // null = positionnement CSS par défaut
  const [isDragging, setIsDragging] = useState(false);
  const dragOffset = useRef({ x: 0, y: 0 });

  // Démarrer la caméra dès que le widget devient visible
  useEffect(() => {
    if (visible) {
      startCamera();
    } else {
      stopCamera();
    }
    return () => stopCamera();
  }, [visible]);

  async function startCamera() {
    try {
      setError(null);
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 320, height: 240, facingMode: "user" },
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      setIsActive(true);

      // Capture une frame toutes les 2 secondes
      intervalRef.current = setInterval(() => captureFrame(), 2000);
    } catch (err) {
      setError("Caméra inaccessible");
      console.error("Camera error:", err);
    }
  }

  function stopCamera() {
    clearInterval(intervalRef.current);
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setIsActive(false);
    setFrameCount(0);
  }

  const captureFrame = useCallback(() => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || video.readyState < 2) return;

    const ctx = canvas.getContext("2d");
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    canvas.toBlob(
      (blob) => {
        if (blob && onFrame) onFrame(blob);
        setFrameCount((n) => n + 1);
      },
      "image/jpeg",
      0.8
    );
  }, [onFrame]);

  // ── Drag & Drop ──────────────────────────────────────────────────────────

  function handleMouseDown(e) {
    if (e.target.closest(".cam-close-btn")) return;
    setIsDragging(true);
    const rect = widgetRef.current.getBoundingClientRect();
    dragOffset.current = { x: e.clientX - rect.left, y: e.clientY - rect.top };
    e.preventDefault();
  }

  useEffect(() => {
    function onMouseMove(e) {
      if (!isDragging) return;
      setPosition({ x: e.clientX - dragOffset.current.x, y: e.clientY - dragOffset.current.y });
    }
    function onMouseUp() { setIsDragging(false); }
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, [isDragging]);

  if (!visible) return null;

  const posStyle =
    position.x !== null
      ? { left: position.x, top: position.y, right: "auto", bottom: "auto" }
      : {};

  return (
    <div
      className={`cam-widget ${isDragging ? "dragging" : ""}`}
      ref={widgetRef}
      style={posStyle}
    >
      {/* En-tête draggable */}
      <div className="cam-header" onMouseDown={handleMouseDown}>
        <div className="cam-title">
          <span className={`cam-dot ${isActive ? "live" : "off"}`} />
          {isActive ? "CAMÉRA ACTIVE" : "CAMÉRA"}
        </div>
        <button
          className="cam-close-btn"
          onClick={() => { stopCamera(); onClose?.(); }}
          aria-label="Fermer la caméra"
        >
          ×
        </button>
      </div>

      {/* Zone vidéo */}
      <div className="cam-video-area">
        {error ? (
          <div className="cam-error">
            <span>📵</span>
            <p>{error}</p>
          </div>
        ) : (
          <>
            <video
              ref={videoRef}
              className="cam-video"
              autoPlay
              muted
              playsInline
            />
            {isActive && <div className="cam-scan-line" />}
          </>
        )}
        <canvas ref={canvasRef} width={320} height={240} className="cam-canvas-hidden" />
      </div>

      {/* Pied : infos */}
      <div className="cam-footer">
        {isActive ? (
          <>
            <span className="cam-badge active">● Live</span>
            <span className="cam-frame-info">Frame #{frameCount}</span>
          </>
        ) : (
          <span className="cam-badge off">Inactif</span>
        )}
      </div>

      {/* Poignée de redimensionnement (visuelle) */}
      <div className="cam-resize-handle" />
    </div>
  );
}
