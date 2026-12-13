import { useEffect, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";

// ─── Icônes inline SVG ────────────────────────────────────────────────────────
function IconStar({ filled, size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill={filled ? "currentColor" : "none"} stroke="currentColor" strokeWidth={1.8}>
      <polygon points="12,2 15.09,8.26 22,9.27 17,14.14 18.18,21.02 12,17.77 5.82,21.02 7,14.14 2,9.27 8.91,8.26" />
    </svg>
  );
}
function IconCheck({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round">
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}
function IconArrow({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round">
      <line x1="5" y1="12" x2="19" y2="12" /><polyline points="12 5 19 12 12 19" />
    </svg>
  );
}
function IconShield({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
    </svg>
  );
}
function IconTrophy({ size = 20 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round">
      <path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6" /><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18" />
      <path d="M4 22h16" /><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22" />
      <path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22" />
      <path d="M18 2H6v7a6 6 0 0 0 12 0V2z" />
    </svg>
  );
}
function IconUser({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round">
      <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" /><circle cx="12" cy="7" r="4" />
    </svg>
  );
}
function IconBarChart({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round">
      <line x1="18" y1="20" x2="18" y2="10" /><line x1="12" y1="20" x2="12" y2="4" /><line x1="6" y1="20" x2="6" y2="14" />
    </svg>
  );
}
function IconClipboard({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round">
      <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" />
      <rect x="8" y="2" width="8" height="4" rx="1" ry="1" />
    </svg>
  );
}
function IconZap({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
      <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
    </svg>
  );
}

// ─── Helpers ──────────────────────────────────────────────────────────────────
function scoreColor(score) {
  if (score == null) return "#64748b";
  if (score >= 8) return "#10b981";
  if (score >= 6) return "#f59e0b";
  return "#ef4444";
}

function scoreLabel(score) {
  if (score == null) return "Non disponible";
  if (score >= 8) return "Excellent";
  if (score >= 6) return "En progression";
  return "À renforcer";
}

function qualityColor(q) {
  if (q === "good")    return { bg: "#d1fae5", text: "#065f46", dot: "#10b981" };
  if (q === "partial") return { bg: "#fef3c7", text: "#92400e", dot: "#f59e0b" };
  return                      { bg: "#fee2e2", text: "#991b1b", dot: "#ef4444" };
}

function qualityLabel(q) {
  if (q === "good")    return "Maîtrisé";
  if (q === "partial") return "Partiel";
  return "À travailler";
}

function claimColor(s) {
  if (s === "correct")        return { bg: "#d1fae5", text: "#065f46" };
  if (s === "approximatif")   return { bg: "#fef3c7", text: "#92400e" };
  if (s === "incorrect")      return { bg: "#fee2e2", text: "#991b1b" };
  return                             { bg: "#f1f5f9", text: "#475569" };
}

// ─── Animated score ring ──────────────────────────────────────────────────────
function ScoreRing({ score, size = 160 }) {
  const [animated, setAnimated] = useState(0);
  const r = (size - 20) / 2;
  const circ = 2 * Math.PI * r;
  const pct = score != null ? Math.min(score / 10, 1) : 0;
  const color = scoreColor(score);

  useEffect(() => {
    const t = setTimeout(() => setAnimated(pct), 200);
    return () => clearTimeout(t);
  }, [pct]);

  return (
    <div style={{ position: "relative", width: size, height: size, flexShrink: 0 }}>
      <svg width={size} height={size} style={{ transform: "rotate(-90deg)" }}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#e2e8f0" strokeWidth={10} />
        <circle
          cx={size / 2} cy={size / 2} r={r}
          fill="none" stroke={color} strokeWidth={10}
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={circ * (1 - animated)}
          style={{ transition: "stroke-dashoffset 1.2s cubic-bezier(0.34,1.56,0.64,1)" }}
        />
      </svg>
      <div style={{
        position: "absolute", inset: 0, display: "flex", flexDirection: "column",
        alignItems: "center", justifyContent: "center",
      }}>
        <span style={{ fontSize: 36, fontWeight: 800, color, fontFamily: "'DM Mono', monospace", lineHeight: 1 }}>
          {score != null ? score : "—"}
        </span>
        <span style={{ fontSize: 12, color: "#94a3b8", fontWeight: 600, letterSpacing: "0.05em" }}>/10</span>
      </div>
    </div>
  );
}

// ─── Barre de compétence ──────────────────────────────────────────────────────
function CompBar({ label, score, max, weight }) {
  const pct = max > 0 ? Math.round((score / max) * 100) : 0;
  const col = pct >= 75 ? "#10b981" : pct >= 50 ? "#f59e0b" : "#ef4444";
  const [w, setW] = useState(0);

  useEffect(() => {
    const t = setTimeout(() => setW(pct), 300);
    return () => clearTimeout(t);
  }, [pct]);

  return (
    <div style={{ marginBottom: 14 }}>
      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6, alignItems: "center" }}>
        <span style={{ fontSize: 13, fontWeight: 600, color: "#1e293b" }}>{label}</span>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span style={{ fontSize: 11, color: "#94a3b8" }}>×{weight}</span>
          <span style={{ fontSize: 13, fontWeight: 700, color: col }}>
            {score}/{max}
          </span>
        </div>
      </div>
      <div style={{ height: 8, borderRadius: 99, background: "#f1f5f9", overflow: "hidden" }}>
        <div style={{
          height: "100%", borderRadius: 99, background: col,
          width: `${w}%`, transition: "width 0.9s cubic-bezier(0.34,1.56,0.64,1)",
        }} />
      </div>
    </div>
  );
}

// ─── Composant principal ──────────────────────────────────────────────────────
/**
 * Props :
 *   result      — le scoring_result complet de agents.py
 *   sessionMeta — { product_name, difficulty, specialite, delegate_name }
 *   onClose     — callback fermeture
 */
export default function ScoringReport({ result = {}, sessionMeta = {}, onClose }) {
  const [tab, setTab] = useState("overview");
  const scrollRef = useRef(null);

  const score         = result.global_score;
  const level         = result.level_achieved      ?? "—";
  const strengths     = result.strengths            ?? [];
  const improvements  = result.improvement_areas    ?? [];
  const coachFeedback = result.coach_feedback       ?? "";
  const competencies  = result.competency_scores    ?? [];
  const stepAnalysis  = result.step_analysis        ?? [];
  const claims        = result.product_claim_check  ?? [];
  const threshold     = result.threshold_check      ?? {};
  const crmEval       = result.crm_evaluation       ?? {};
  const unavailable   = result.scoring_unavailable  ?? false;

  const tabs = [
    { id: "overview",      label: "Vue d'ensemble", icon: <IconTrophy size={15} /> },
    { id: "competencies",  label: "Compétences",    icon: <IconBarChart size={15} /> },
    { id: "steps",         label: "Étapes VITAL",   icon: <IconClipboard size={15} /> },
    { id: "claims",        label: "Produit",         icon: <IconShield size={15} /> },
    { id: "coach",         label: "Coach",           icon: <IconUser size={15} /> },
  ];

  const accentColor = scoreColor(score);

  return (
    <div style={{
      fontFamily: "'DM Sans', 'Segoe UI', sans-serif",
      background: "#f8fafc",
      minHeight: "100vh",
      color: "#0f172a",
    }}>

      {/* ── En-tête ────────────────────────────────────────────────────────── */}
      <div style={{
        background: "linear-gradient(135deg, #0f172a 0%, #1e293b 60%, #0f2744 100%)",
        padding: "32px 36px 28px",
        position: "sticky", top: 0, zIndex: 50,
        boxShadow: "0 4px 24px rgba(0,0,0,0.18)",
      }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
            <ScoreRing score={score} size={90} />
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: "0.18em", color: accentColor, textTransform: "uppercase", marginBottom: 4 }}>
                Fiche de scoring ALIA
              </div>
              <div style={{ fontSize: 26, fontWeight: 800, color: "#f8fafc", lineHeight: 1.2 }}>
                {unavailable ? "Scoring indisponible" : scoreLabel(score)}
              </div>
              <div style={{ marginTop: 8, display: "flex", gap: 10, flexWrap: "wrap" }}>
                {sessionMeta.product_name && (
                  <span style={{ fontSize: 12, background: "rgba(255,255,255,0.10)", color: "#cbd5e1", padding: "3px 10px", borderRadius: 99 }}>
                    {sessionMeta.product_name}
                  </span>
                )}
                {sessionMeta.difficulty && (
                  <span style={{ fontSize: 12, background: "rgba(255,255,255,0.10)", color: "#cbd5e1", padding: "3px 10px", borderRadius: 99 }}>
                    {sessionMeta.difficulty}
                  </span>
                )}
                <span style={{
                  fontSize: 12, padding: "3px 10px", borderRadius: 99, fontWeight: 700,
                  background: threshold.passed ? "#d1fae5" : "#fee2e2",
                  color: threshold.passed ? "#065f46" : "#991b1b",
                }}>
                  {threshold.passed ? "✓ Seuil atteint" : "✗ Seuil non atteint"}
                </span>
                <span style={{ fontSize: 12, background: "rgba(255,255,255,0.10)", color: "#cbd5e1", padding: "3px 10px", borderRadius: 99 }}>
                  Niveau : {level}
                </span>
              </div>
            </div>
          </div>

          {onClose && (
            <button onClick={onClose} style={{
              background: "rgba(255,255,255,0.08)", border: "1px solid rgba(255,255,255,0.15)",
              color: "#94a3b8", borderRadius: 12, padding: "10px 18px", cursor: "pointer",
              fontSize: 13, fontWeight: 600,
            }}>
              ✕ Fermer
            </button>
          )}
        </div>

        {/* Tabs */}
        <div style={{ display: "flex", gap: 4, marginTop: 24, borderBottom: "1px solid rgba(255,255,255,0.10)", paddingBottom: 0 }}>
          {tabs.map((t) => (
            <button key={t.id} onClick={() => setTab(t.id)} style={{
              display: "flex", alignItems: "center", gap: 6,
              padding: "8px 14px",
              background: "none", border: "none",
              borderBottom: tab === t.id ? `2px solid ${accentColor}` : "2px solid transparent",
              color: tab === t.id ? "#f1f5f9" : "#64748b",
              fontWeight: tab === t.id ? 700 : 500,
              fontSize: 13, cursor: "pointer",
              transition: "all 0.18s",
              marginBottom: -1,
            }}>
              {t.icon} {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* ── Contenu ────────────────────────────────────────────────────────── */}
      <div ref={scrollRef} style={{ padding: "32px 36px", maxWidth: 960, margin: "0 auto" }}>

        <AnimatePresence mode="wait">
          <motion.div
            key={tab}
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.22 }}
          >

            {/* ── TAB : Vue d'ensemble ──────────────────────────────────── */}
            {tab === "overview" && (
              <div style={{ display: "grid", gap: 20 }}>

                {unavailable && (
                  <div style={{ background: "#fef3c7", border: "1px solid #fcd34d", borderRadius: 16, padding: "18px 22px" }}>
                    <div style={{ fontWeight: 700, color: "#92400e", marginBottom: 4 }}>⚠ Scoring temporairement indisponible</div>
                    <div style={{ fontSize: 13, color: "#78350f" }}>{result.scoring_unavailable_reason}</div>
                  </div>
                )}

                {/* Score + stats */}
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 14 }}>
                  {[
                    { label: "Score global",   value: score != null ? `${score}/10` : "—", color: accentColor },
                    { label: "Niveau atteint", value: level, color: "#6366f1" },
                    { label: "Points forts",   value: strengths.length, color: "#10b981" },
                    { label: "Axes d'amélio.", value: improvements.length, color: "#f59e0b" },
                  ].map((s) => (
                    <div key={s.label} style={{
                      background: "#fff", border: "1px solid #e2e8f0", borderRadius: 16,
                      padding: "18px 20px",
                      boxShadow: "0 1px 4px rgba(0,0,0,0.04)",
                    }}>
                      <div style={{ fontSize: 11, fontWeight: 700, color: "#94a3b8", letterSpacing: "0.12em", textTransform: "uppercase", marginBottom: 8 }}>{s.label}</div>
                      <div style={{ fontSize: 28, fontWeight: 800, color: s.color, fontFamily: "'DM Mono', monospace" }}>{s.value}</div>
                    </div>
                  ))}
                </div>

                {/* Points forts */}
                {strengths.length > 0 && (
                  <div style={{ background: "#fff", border: "1px solid #e2e8f0", borderRadius: 16, padding: "22px 24px", boxShadow: "0 1px 4px rgba(0,0,0,0.04)" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 16 }}>
                      <span style={{ color: "#10b981" }}><IconCheck size={18} /></span>
                      <span style={{ fontWeight: 700, fontSize: 15, color: "#0f172a" }}>Points forts</span>
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                      {strengths.map((s, i) => (
                        <motion.div key={i}
                          initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }}
                          transition={{ delay: i * 0.07 }}
                          style={{
                            display: "flex", gap: 10, alignItems: "flex-start",
                            background: "#f0fdf4", border: "1px solid #bbf7d0",
                            borderRadius: 12, padding: "12px 14px",
                          }}>
                          <span style={{ color: "#10b981", flexShrink: 0, marginTop: 1 }}><IconCheck size={14} /></span>
                          <span style={{ fontSize: 13, color: "#166534", lineHeight: 1.55 }}>{s}</span>
                        </motion.div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Axes d'amélioration */}
                {improvements.length > 0 && (
                  <div style={{ background: "#fff", border: "1px solid #e2e8f0", borderRadius: 16, padding: "22px 24px", boxShadow: "0 1px 4px rgba(0,0,0,0.04)" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 16 }}>
                      <span style={{ color: "#f59e0b" }}><IconArrow size={18} /></span>
                      <span style={{ fontWeight: 700, fontSize: 15, color: "#0f172a" }}>Axes d'amélioration</span>
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                      {improvements.map((s, i) => (
                        <motion.div key={i}
                          initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }}
                          transition={{ delay: i * 0.07 }}
                          style={{
                            display: "flex", gap: 10, alignItems: "flex-start",
                            background: "#fffbeb", border: "1px solid #fde68a",
                            borderRadius: 12, padding: "12px 14px",
                          }}>
                          <span style={{ color: "#f59e0b", flexShrink: 0, marginTop: 2 }}><IconArrow size={13} /></span>
                          <span style={{ fontSize: 13, color: "#78350f", lineHeight: 1.55 }}>{s}</span>
                        </motion.div>
                      ))}
                    </div>
                  </div>
                )}

                {/* CRM mini-bilan */}
                {Object.keys(crmEval).length > 0 && (
                  <div style={{ background: "#fff", border: "1px solid #e2e8f0", borderRadius: 16, padding: "22px 24px", boxShadow: "0 1px 4px rgba(0,0,0,0.04)" }}>
                    <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 14, color: "#0f172a" }}>📋 Synthèse CRM</div>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                      {[
                        ["Besoin identifié",       crmEval.captured_need],
                        ["Message délivré",        crmEval.captured_message_delivered],
                        ["Objections traitées",    crmEval.captured_objections_and_treatment],
                        ["Engagement capturé",     crmEval.captured_engagement_or_reason_of_non_engagement],
                        ["Prochaine étape",        crmEval.captured_next_step_and_date],
                        ["Typologie médecin",      crmEval.captured_doctor_typology_if_observable],
                      ].map(([label, val]) => (
                        <div key={label} style={{
                          display: "flex", alignItems: "center", gap: 8,
                          padding: "8px 12px", borderRadius: 10,
                          background: val ? "#f0fdf4" : "#fafafa",
                          border: `1px solid ${val ? "#bbf7d0" : "#e2e8f0"}`,
                        }}>
                          <span style={{ fontSize: 14 }}>{val ? "✅" : "⬜"}</span>
                          <span style={{ fontSize: 12, color: val ? "#166534" : "#64748b", fontWeight: 500 }}>{label}</span>
                        </div>
                      ))}
                    </div>
                    {crmEval.crm_comment && (
                      <div style={{ marginTop: 12, fontSize: 13, color: "#64748b", fontStyle: "italic" }}>{crmEval.crm_comment}</div>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* ── TAB : Compétences ─────────────────────────────────────── */}
            {tab === "competencies" && (
              <div style={{ display: "grid", gap: 16 }}>
                {competencies.length === 0 ? (
                  <Empty text="Aucune donnée de compétence disponible." />
                ) : competencies.map((comp, ci) => {
                  const compScore = comp.competency_score ?? 0;
                  const compMax   = comp.competency_max   ?? 0;
                  const indicators = comp.indicators       ?? [];

                  return (
                    <motion.div key={ci}
                      initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: ci * 0.06 }}
                      style={{ background: "#fff", border: "1px solid #e2e8f0", borderRadius: 16, padding: "20px 22px", boxShadow: "0 1px 4px rgba(0,0,0,0.04)" }}>

                      <CompBar
                        label={comp.label ?? comp.competency_id}
                        score={compScore}
                        max={compMax}
                        weight={comp.competency_weight ?? 1}
                      />

                      {indicators.length > 0 && (
                        <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 12 }}>
                          {indicators.map((ind, ii) => {
                            const s = ind.score;
                            const col = s === 2 ? "#10b981" : s === 1 ? "#f59e0b" : s === 0 ? "#ef4444" : "#94a3b8";
                            return (
                              <div key={ii} style={{
                                display: "flex", gap: 10, padding: "10px 14px",
                                background: "#f8fafc", borderRadius: 10,
                                borderLeft: `3px solid ${col}`,
                              }}>
                                <div style={{ width: 26, height: 26, borderRadius: "50%", background: col, display: "grid", placeItems: "center", flexShrink: 0 }}>
                                  <span style={{ color: "#fff", fontSize: 11, fontWeight: 800, fontFamily: "'DM Mono', monospace" }}>
                                    {s === "not_applicable" ? "—" : s}
                                  </span>
                                </div>
                                <div style={{ flex: 1, minWidth: 0 }}>
                                  <div style={{ fontSize: 12, fontWeight: 600, color: "#374151" }}>{ind.indicator_id}</div>
                                  {ind.comment && <div style={{ fontSize: 12, color: "#64748b", marginTop: 2 }}>{ind.comment}</div>}
                                  {ind.evidence && <div style={{ fontSize: 11, color: "#94a3b8", marginTop: 3, fontStyle: "italic" }}>« {ind.evidence} »</div>}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </motion.div>
                  );
                })}
              </div>
            )}

            {/* ── TAB : Étapes VITAL ────────────────────────────────────── */}
            {tab === "steps" && (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                {stepAnalysis.length === 0 ? (
                  <Empty text="Aucune étape VITAL analysée." />
                ) : stepAnalysis.map((step, si) => {
                  const qc = qualityColor(step.quality);
                  return (
                    <motion.div key={si}
                      initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: si * 0.06 }}
                      style={{ background: "#fff", border: "1px solid #e2e8f0", borderRadius: 16, overflow: "hidden", boxShadow: "0 1px 4px rgba(0,0,0,0.04)" }}>
                      <div style={{ padding: "14px 20px", borderBottom: "1px solid #f1f5f9", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                        <div>
                          <div style={{ fontSize: 13, fontWeight: 700, color: "#0f172a" }}>{step.step_label ?? step.step_id}</div>
                          <div style={{ fontSize: 11, color: "#94a3b8", marginTop: 2 }}>{step.step_id}</div>
                        </div>
                        <span style={{
                          fontSize: 11, fontWeight: 700, padding: "4px 12px", borderRadius: 99,
                          background: qc.bg, color: qc.text,
                          display: "flex", alignItems: "center", gap: 5,
                        }}>
                          <span style={{ width: 6, height: 6, borderRadius: "50%", background: qc.dot }} />
                          {qualityLabel(step.quality)}
                        </span>
                      </div>
                      <div style={{ padding: "14px 20px", display: "flex", flexDirection: "column", gap: 10 }}>
                        {step.evidence?.length > 0 && (
                          <div>
                            <div style={{ fontSize: 11, fontWeight: 700, color: "#64748b", letterSpacing: "0.08em", textTransform: "uppercase", marginBottom: 6 }}>Observations</div>
                            {step.evidence.map((e, ei) => (
                              <div key={ei} style={{ fontSize: 12, color: "#374151", padding: "6px 10px", background: "#f8fafc", borderRadius: 8, marginBottom: 4, fontStyle: "italic" }}>
                                « {e} »
                              </div>
                            ))}
                          </div>
                        )}
                        {step.issues?.length > 0 && (
                          <div>
                            <div style={{ fontSize: 11, fontWeight: 700, color: "#ef4444", letterSpacing: "0.08em", textTransform: "uppercase", marginBottom: 6 }}>Points manquants</div>
                            {step.issues.map((iss, ii) => (
                              <div key={ii} style={{ fontSize: 12, color: "#991b1b", padding: "6px 10px", background: "#fef2f2", borderRadius: 8, marginBottom: 4 }}>
                                {iss}
                              </div>
                            ))}
                          </div>
                        )}
                        {step.recommendation && (
                          <div style={{ fontSize: 12, color: "#1d4ed8", padding: "10px 12px", background: "#eff6ff", borderRadius: 10, borderLeft: "3px solid #3b82f6" }}>
                            <span style={{ fontWeight: 700 }}>Conseil : </span>{step.recommendation}
                          </div>
                        )}
                      </div>
                    </motion.div>
                  );
                })}
              </div>
            )}

            {/* ── TAB : Produit / Claims ────────────────────────────────── */}
            {tab === "claims" && (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                {/* Alerte scientifique */}
                {result.rag_product_available === false && (
                  <div style={{ background: "#fef3c7", border: "1px solid #fcd34d", borderRadius: 14, padding: "14px 18px", fontSize: 13, color: "#78350f" }}>
                    ⚠ Aucun référentiel produit chargé — vérification scientifique désactivée.
                  </div>
                )}
                {claims.length === 0 ? (
                  <Empty text="Aucune affirmation produit vérifiée lors de cette session." />
                ) : claims.map((cl, ci) => {
                  const cc = claimColor(cl.status);
                  return (
                    <motion.div key={ci}
                      initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: ci * 0.05 }}
                      style={{ background: "#fff", border: "1px solid #e2e8f0", borderRadius: 14, padding: "16px 18px", boxShadow: "0 1px 3px rgba(0,0,0,0.04)" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, marginBottom: 8 }}>
                        <div style={{ fontSize: 13, fontWeight: 600, color: "#1e293b", flex: 1 }}>« {cl.claim} »</div>
                        <span style={{ fontSize: 11, fontWeight: 700, padding: "3px 10px", borderRadius: 99, background: cc.bg, color: cc.text, whiteSpace: "nowrap" }}>
                          {cl.status}
                        </span>
                      </div>
                      {cl.reference && (
                        <div style={{ fontSize: 12, color: "#64748b", fontStyle: "italic", padding: "8px 10px", background: "#f8fafc", borderRadius: 8 }}>
                          Référence : {cl.reference}
                        </div>
                      )}
                    </motion.div>
                  );
                })}

                {/* Feedback précision produit */}
                {result.product_accuracy_feedback && (
                  <div style={{ background: "#eff6ff", border: "1px solid #bfdbfe", borderRadius: 14, padding: "16px 18px" }}>
                    <div style={{ fontWeight: 700, fontSize: 13, color: "#1d4ed8", marginBottom: 6 }}>📋 Feedback précision produit</div>
                    <div style={{ fontSize: 13, color: "#1e40af", lineHeight: 1.6 }}>{result.product_accuracy_feedback}</div>
                  </div>
                )}
              </div>
            )}

            {/* ── TAB : Coach ───────────────────────────────────────────── */}
            {tab === "coach" && (
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                {/* Message coach */}
                <div style={{ background: "#fff", border: "1px solid #e2e8f0", borderRadius: 16, padding: "24px 26px", boxShadow: "0 1px 4px rgba(0,0,0,0.04)" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16 }}>
                    <div style={{ width: 38, height: 38, borderRadius: "50%", background: "linear-gradient(135deg, #6366f1, #8b5cf6)", display: "grid", placeItems: "center" }}>
                      <IconUser size={18} />
                    </div>
                    <div>
                      <div style={{ fontWeight: 700, fontSize: 15, color: "#0f172a" }}>Message de votre coach ALIA</div>
                      <div style={{ fontSize: 11, color: "#94a3b8" }}>Retour personnalisé sur votre session</div>
                    </div>
                  </div>
                  {coachFeedback ? (
                    Array.isArray(coachFeedback)
                      ? coachFeedback.map((line, i) => (
                          <p key={i} style={{ fontSize: 14, color: "#374151", lineHeight: 1.7, marginBottom: 10 }}>{line}</p>
                        ))
                      : coachFeedback.split(/\n+/).map((line, i) => (
                          <p key={i} style={{ fontSize: 14, color: "#374151", lineHeight: 1.7, marginBottom: 8 }}>{line}</p>
                        ))
                  ) : (
                    <p style={{ color: "#94a3b8", fontSize: 13 }}>Aucun feedback disponible.</p>
                  )}
                </div>

                {/* Threshold details */}
                {threshold.blocking_criteria?.length > 0 && (
                  <div style={{ background: "#fef2f2", border: "1px solid #fecaca", borderRadius: 16, padding: "18px 20px" }}>
                    <div style={{ fontWeight: 700, color: "#991b1b", marginBottom: 10 }}>⛔ Critères bloquants</div>
                    {threshold.blocking_criteria.map((bc, i) => (
                      <div key={i} style={{ fontSize: 13, color: "#7f1d1d", padding: "6px 0", borderBottom: i < threshold.blocking_criteria.length - 1 ? "1px solid #fecaca" : "none" }}>
                        {bc}
                      </div>
                    ))}
                  </div>
                )}

                {/* Stars */}
                <div style={{ background: "#fff", border: "1px solid #e2e8f0", borderRadius: 16, padding: "20px 22px", boxShadow: "0 1px 4px rgba(0,0,0,0.04)" }}>
                  <div style={{ fontWeight: 700, fontSize: 14, marginBottom: 14, color: "#0f172a" }}>Évaluation globale</div>
                  <div style={{ display: "flex", gap: 4, color: accentColor }}>
                    {Array.from({ length: 10 }).map((_, i) => (
                      <IconStar key={i} filled={score != null && i < Math.round(score)} size={22} />
                    ))}
                  </div>
                  <div style={{ marginTop: 8, fontSize: 13, color: "#64748b" }}>
                    {score != null ? `${score}/10 — ${scoreLabel(score)}` : "Score non disponible"}
                  </div>
                </div>
              </div>
            )}

          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}

// ─── Empty state ──────────────────────────────────────────────────────────────
function Empty({ text }) {
  return (
    <div style={{ textAlign: "center", padding: "48px 24px", color: "#94a3b8", fontSize: 14 }}>
      <div style={{ fontSize: 32, marginBottom: 12 }}>📭</div>
      {text}
    </div>
  );
}
