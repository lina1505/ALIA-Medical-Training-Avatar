# ALIA — AI Avatar for Medical & Pharma Excellence

🎥 **Demo:** [watch on LinkedIn](https://lnkd.in/p/eKm27xFP)

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C)
![React](https://img.shields.io/badge/React-Vite-61DAFB?logo=react&logoColor=black)
![Supabase](https://img.shields.io/badge/Supabase-3FCF8E?logo=supabase&logoColor=white)

> **Integrated project (PI)** · ESPRIT · Academic year 2025–2026 · TDSP methodology
> Industrial context: **Vital Tunisia**, a pharmaceutical laboratory specialised in phytotherapy and natural healthcare products.
> Research prototype — formative use only, no automated decisions about individuals.

ALIA is an AI platform that modernises **medical detailing**. It addresses two problems:

1. **Training medical representatives** under realistic field conditions (time pressure, varied doctor profiles, difficult objections).
2. **Giving healthcare professionals** who are busy or far away continuous access to compliant product information.

A LangGraph multi-agent pipeline generates the dialogue, grounds it in the product catalogue with RAG, checks every answer for regulatory compliance, then **scores the delegate on four competencies** and tracks their progression in a Supabase CRM.

---

## ✨ Two modes

| Mode | User | What ALIA does |
|---|---|---|
| **1 — Training & Simulation** | Medical representative | The avatar plays a doctor or pharmacist with a generated profile, difficulty level and objections. The session ends with scoring, explainable feedback and revision cards. |
| **2 — Medical Presentation** | Healthcare professional | A virtual medical delegate presents products and answers questions within regulatory boundaries. |

**Other features:** voice interaction (speech-to-text, edge-tts voice, animated avatar) · paraverbal stress analysis from voice and camera · product recognition from a photo of the box (OCR) · FR / EN / AR support · manager dashboard.

---

## 🏗️ Architecture

```
React / Vite frontend  (delegate space · simulation · presentation mode · revision cards · manager dashboard)
        │  JWT (Supabase Auth)
        ▼
FastAPI backend  ── /auth · /sessions · /products · /users · /reports · /dashboard
        │
        ├── LangGraph pipeline (typed shared state: session · rag · dialogue · compliance · scoring)
        │     router ─► Agent 1: scenario generator (first turn)
        │            ─► translate input (French pivot)
        │            ─► Agent 0: dialogue agent (Observer → Decider → Generator, model fallback)
        │            ─► Agent 2a: compliance guard (Python precheck + LLM judge) ──FAIL──► regenerate
        │            ─► translate output ─► CRM writer
        │
        ├── RAG: sentence-transformers embeddings + FAISS over the product catalogue
        ├── Scoring agent (end of session): 4 competencies + RAG claim verification + feedback
        └── Supabase: users, sessions, scores, dialogues, product images (Storage)

OCR microservice (FastAPI, Docker) ── PaddleOCR / EasyOCR ─► product matching ─► RAG context injection
Stress microservice (FastAPI, Docker) ── Whisper · ECAPA-TDNN vocal model · MediaPipe face · XGBoost fusion ─► stress score
```

**Data:** 8 structured JSON files built from official Vital documents (PDF, PowerPoint) and web scraping: a product catalogue (253 products), competency framework, scoring rubric, scenarios, difficulty levels, session process, medical lexicon and annotated dialogues.

---

## 📊 Key results

| Component | Result |
|---|---|
| **Compliance guard (Agent 2a)** | LLaMA 3.3-70B selected: **F1 92.9 %**, precision 94.2 %, false-positive rate 5.8 %, 1.2 s. Benchmarked against Mistral Large (F1 88.7 %) and LLaMA 3.1-8B (F1 79.3 %). The Python precheck cuts LLM calls by about 40 %. |
| **Scenario generator (Agent 1)** | QLoRA fine-tuned LLaMA 3.1 8B for HCP profiles: profile generation 0 % → **70 %**, difficulty merge 30 % → **100 %** vs. the prompt-only baseline. |
| **Dialogue agent (Agent 0)** | Task success **1.0** thanks to model fallback. First-pass success 0.667, about 4.3 LLM calls per turn. |
| **Product recognition (OCR)** | Matching v10 vs. v8: accuracy **60 % → 73.3 %** (fuzzy matching at 72 %, flat architecture, no LLM required). |
| **Paraverbal stress analysis** | Vocal stress with ECAPA-TDNN on CREMA-D: AUC-ROC **0.889**, F1 0.880. Transcription with Whisper-small: WER 5.05 %. |

Figures come from the project report and were measured on the team's evaluation sets.

---

## 👩‍💻 My contribution

**Role:** Data Scientist. I was responsible for the **evaluation, feedback and progression layer** (DSO2 explainable feedback, DSO3 multi-criteria scoring).

**Scoring agent** (`backend/app/ai/agents.py` → `ScoringAgent`)
- Multi-criteria evaluation of a full visit on **four competencies**: communication clarity, argumentation quality, objection handling and product knowledge. It is driven by the competency framework and scoring rubric (`backend/app/data/Scoring/`).
- Segmentation of the visit into pedagogical steps (introduction, objections, argumentation…), with **evidence quoted from the transcript**.
- **RAG-based claim verification**: the delegate's product claims are checked against the catalogue. An invalid claim triggers a compliance override (eliminatory rule).
- Level achieved (beginner → junior → confirmed → expert) and **explainable, personalised feedback**, exported as a structured HTML report.

**Reporting & progression backend** (FastAPI + Supabase)
- Endpoints for session history, per-session debrief, personal analytics, last score, feedback cards and HTML reports (`backend/app/routers/reports.py`).
- Persistence of sessions, scores and dialogues, and time-series tracking of performance across sessions (`crm_service`, `report_service`, `dashboard_service`).
- Manager dashboard data: overview, progress per delegate, results by difficulty, top products, mode statistics.
- Supabase Auth integration (JWT verification) and Storage access.

---

## 🛠️ Tech stack

**AI:** LangGraph, LangChain, Groq (LLaMA 3.3-70B), Mistral Large, LLaMA 3.1 8B (QLoRA), sentence-transformers, FAISS, PaddleOCR / EasyOCR, Whisper, SpeechBrain, MediaPipe, XGBoost, edge-tts
**Backend:** Python, FastAPI, Supabase (PostgreSQL, Auth, Storage), Docker
**Frontend:** React, Vite, Chart.js, Framer Motion

---

## 📁 Repository structure

```
├── backend/        FastAPI API + LangGraph agents + RAG + scoring
│   ├── app/ai/         agents, graph, RAG, LLM clients, TTS
│   ├── app/routers/    auth, sessions, products, users, reports
│   ├── app/services/   CRM, reports, dashboard, users
│   └── app/data/       RAG index, scoring framework, generated HCP profiles
├── frontend/       React / Vite application
├── ocr-service/    OCR microservice (Dockerfile)
├── alia-service/   paraverbal stress analysis microservice (Dockerfile)
├── notebooks/      data understanding and early experiments
└── data/           structured scenario and catalogue datasets
```

---

## 🚀 Run locally

**Backend**
```bash
cd backend
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                              # fill in Groq, Mistral and Supabase keys
uvicorn app.main:app --reload --port 8000
```

**OCR service**
```bash
cd ocr-service
docker build -t alia-ocr .
docker run -p 8002:8001 -v "$(pwd)/data:/app/data" alia-ocr
```

**Frontend**
```bash
cd frontend
npm install
cp .env.example .env                              # API URL and Supabase URL
npm run dev
```

**Stress service:** see [`alia-service/README.md`](alia-service/README.md) (port 8001).

A Supabase project with the expected tables (users, sessions, scores, products) is required.

---

## ⚠️ Limitations

- Only 7 annotated dialogues were available as references, so scores come from LLM agents guided by a rubric and are not validated against expert ratings at scale.
- Agent 0 is slow (about 46 s average latency) because of multiple LLM calls and fallbacks.
- The trained vocal stress model (93 MB) is not stored in Git; see `alia-service/README.md`.
- The manager dashboard endpoints (`/dashboard/*`) are not yet protected by authentication. They must be secured before any deployment outside a local demo.
- Product data comes from Vital Tunisia documents and is used for academic purposes only.

---

## 👥 Team

| Member | Role |
|---|---|
| Malak Zaalouni | TDSP Project Manager |
| Eya Latiri | Project Lead |
| Asma Gueza | Solution Architect |
| Eya Lajimi | Solution Architect |
| Rania Belhassine | Data Scientist |
| **Lina Ben Abdallah** | **Data Scientist — scoring agent, explainable feedback, reporting & progression backend** |
