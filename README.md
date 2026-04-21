# ALIA — Adaptive Learning & Interaction Agent

> A multi-agent, retrieval-augmented conversational training platform for pharmaceutical sales representatives (delegates), built on LangGraph, LLaMA, Mistral, and Supabase.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Multimodal Input Pipeline](#multimodal-input-pipeline)
- [Agent Pipeline](#agent-pipeline)
  - [Agent 1 — Scenario Generator](#agent-1--scenario-generator)
  - [Agent 0 — Dialogue Agent](#agent-0--dialogue-agent)
  - [Agent 2a — Compliance Guard](#agent-2a--compliance-guard)
  - [Agent 2b — Evaluator](#agent-2b--evaluator)
- [RAG Pipeline](#rag-pipeline)
- [CRM & Analytics](#crm--analytics)
- [Models & LLMs](#models--llms)
- [Training & Fine-Tuning](#training--fine-tuning)
- [Tech Stack](#tech-stack)
- [Installation](#installation)
- [Environment Variables](#environment-variables)
- [Project Structure](#project-structure)

---

## Overview

ALIA is a multimodal AI training system designed to simulate realistic pharmaceutical visit scenarios. It allows medical delegates to practice interactions with HCPs (Healthcare Professionals) across two modes:

| Mode | Description |
|------|-------------|
| **Mode 1 — HCP Simulator** | ALIA plays the role of a doctor or pharmacist and challenges the delegate |
| **Mode 2 — Delegate Coach** | ALIA coaches the delegate through a structured visit flow |

The system captures voice, camera, and text input simultaneously, processes them through a LangGraph-orchestrated multi-agent pipeline, enforces regulatory compliance on every response, scores performance, and saves everything to a CRM dashboard — fully automatically.

---

## Architecture

```
User (voice · camera · text · mode · difficulty · product image)
        │               │                    │
   Audio + VAD      OCR Model         Stress Feature Extractor
   Whisper ASR    (product_id)        openSMILE + rPPG facial model
        │               │                    │
        └───────── Translation Layer ─────────┘
                  (normalise · detect locale · merge transcript + product_id)
                              │
                     LangGraph Router
                    /                 \
          Agent 1 (sim only)      Agent 0 (dialogue)
          Scenario Generator      Mistral Large
                    \                 /
                      Draft Response
                              │
                      Agent 2a — Compliance Guard
                      Python precheck + LLaMA 3.3-70b
                              │
                    ┌─────────┴──────────┐
                  PASS               FAIL / regen
                    │                    │
          Validated Response →      Agent 2b — Evaluator
                  User           LLaMA Encoder + Decoder
                                        │
                                 CRM / Supabase
```

---

## Multimodal Input Pipeline

### Audio
- **Audio Ingestion + VAD**: splits speech into a raw audio buffer
- **Whisper** (`whisper-large`, loaded once): transcribes speech to text

### Product Image
- **OCR Model**: detects the product name and extracts a `product_id`

### Camera / Stress Detection
- **Stress Feature Extractor**: `openSMILE` + `vocal_model.pkl`
- **Facial Stress Model**: rPPG + `facial_model.pt`
- **Fusion Model**: `fusion_model.pkl` — merges both signals asynchronously into a single **ALIA stress score**

### Translation Layer
Normalises language, detects locale, and merges the transcript with `product_id` into a single **enriched transcript** forwarded to LangGraph.

---

## Agent Pipeline

### Agent 1 — Scenario Generator

Runs **once per session** (simulation mode only). Generates the structured HCP persona and session introduction.

**Best model: RAG + Prompt + LLM + Fine-Tuning**

```
User session input (mode · specialty · difficulty · product_id)
        │
┌───────┼───────────────────┐
│       │                   │
Scenario RAG   Difficulty RAG   Product RAG
(clinical)     (HCP profile)    (drug context)
│       │                   │
└───────┴──── Difficulty merge ←── FT profile gen.
              RAG → FT fallback     LLaMA 3.1 8B + LoRA
                    │
              Prompt assembly
                    │
              Mistral Large (temp=0.7)
                    │
              Session intro (1–2 sentences)
```

| Metric | RAG + Prompt + LLM | RAG + Prompt + LLM + FT |
|--------|-------------------|------------------------|
| Session intro quality | 100% | 100% |
| Scenario retrieval confidence | 80% | 80% |
| Profile generation success | 0% | 70% |
| RAG–FT difficulty merge | 30% | **100%** |
| Context utilisation (LLM) | 40% | 60% |

---

### Agent 0 — Dialogue Agent

Runs **every conversational turn**. Generates the system reply using the shared LLM conditioned on scenario context, RAG chunks, and dialogue history.

- **Model**: Mistral Large (`mistral-large-latest`)
- **Temperature**: 0.7

---

### Agent 2a — Compliance Guard

Two-layer safety pipeline that validates every draft response before delivery.

**Layer 1 — Python Precheck** (< 5ms, zero LLM cost)
- 54-brand blacklist
- Comparative violation patterns (+8 enriched phrases)
- Refusal/question bypass detection
- Triggers R1 and R6 → immediate FAIL

**Layer 2 — LLM Check**
- **Model**: LLaMA 3.3-70b (429-token limit)
- **Fallback**: LLaMA 3.1-8b-instant (on Groq 429 rate limit)
- Checks R2 (unsupported claims), R3 (off-label), R4 (dosage), R5 (hallucinated products)

**Routing**:
- ✅ PASS → validated response to user
- 🔄 FAIL + `regeneration_count < 2` → regenerate
- 🔴 FAIL + max retries → `SAFE_FALLBACK` from RAG

| Model | Precision | Recall | F1 | FPR | Latency |
|-------|-----------|--------|----|-----|---------|
| **LLaMA 3.3-70b** ✅ | 94.2% | 91.7% | **92.9%** | 5.8% | 1.2s |
| GPT-4o | 93.1% | 89.8% | 91.4% | 6.9% | 2.1s |
| Mistral-large | 90.4% | 87.1% | 88.7% | 9.6% | 1.8s |
| LLaMA 3.1-8b | 82.3% | 76.4% | 79.3% | 17.7% | 0.6s |

---

### Agent 2b — Evaluator

Scores the user's performance at the end of each session.

- **Encoder LLM**: embeds user input
- **Decoder LLM**: produces a numeric score + rationale
- **ALIA stress score**: fused from the multimodal pipeline as an additional signal
- Outputs: performance score, rationale, analytics saved to CRM

---

## RAG Pipeline

Four knowledge sources are ingested, chunked, embedded, and stored in a vector database:

| Source | Content |
|--------|---------|
| Catalogue | Product data, drug facts |
| Scenarios | Clinical situations |
| Difficulty levels | HCP behaviour profiles |
| Session process | Visit flow, delegate rules |

**Chunking fields**: `product_id · chunk_type · content · embedding_text`  
**Embedding model**: MiniLM-L12-v2  
**Retrieval**: cosine similarity filtered by `product_id`, `chunk_type`, `mode_usage`

**Vector database collections**:
`identity_core` · `indications_main` · `composition` · `safety` · `administration` · `scenario_full` · `difficulty_level` · `visit_flow` · `question_engine` · `sci.compl.`

| RAG Metric | Value |
|------------|-------|
| Chunk Retrieval Coverage | 100% |
| Scenario Relevance Score (cosine) | 0.354 |
| Difficulty Context Completeness | 100% |
| RAG Family Hit Rate | 3/3 |
| Context Faithfulness | 100% |

---

## CRM & Analytics

Built on **Supabase (PostgreSQL)**. The CRM is embedded across the entire pipeline:

| Stage | Component | Role |
|-------|-----------|------|
| Session start | Scenario Generator | Loads `crm_follow_up` actions from RAG |
| During visit | Orchestrator | Tracks commitments via `build_crm` |
| End of session | Scoring Agent | Evaluates CRM quality on 6 criteria |
| Save to DB | CRM writer node | Saves sessions, dialogues, scores |
| Analytics | `get_time_series()` | Score progression per delegate |

---

## Models & LLMs

| Role | Model |
|------|-------|
| Speech-to-text (ASR) | Whisper large |
| Session intro generation | Mistral Large (`mistral-large-latest`) |
| HCP profile generation | LLaMA 3.1 8B Instruct (fine-tuned, LoRA) |
| Compliance check (primary) | LLaMA 3.3-70b (Groq) |
| Compliance check (fallback) | LLaMA 3.1-8b-instant (Groq) |
| Evaluation scoring | Encoder + Decoder LLM |
| Embeddings (RAG) | MiniLM-L12-v2 |
| Text-to-speech (TTS) | OpenAI TTS (`tts-1`) / ElevenLabs |

---

## Training & Fine-Tuning

The LLaMA 3.1 8B Instruct model (Agent 1) was fine-tuned using **QLoRA**:

**Dataset**
- Sources: internal scenario documents, difficulty level specs, session process guidelines
- Format: instruction → input → output (LLaMA 3 chat format)
- Split: 85% train / 15% eval

**LoRA Configuration**

| Parameter | Value |
|-----------|-------|
| Rank (r) | 16 |
| Alpha | 32 |
| Dropout | 0.05 |
| Target layers | q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj |

**Training Hyperparameters**

| Parameter | Value |
|-----------|-------|
| Epochs | 2 |
| Learning rate | 5e-5 |
| LR scheduler | Cosine |
| Warmup ratio | 0.1 |
| Optimiser | Paged AdamW 8-bit |
| Quantisation | 4-bit NF4 |
| Precision | fp16 + grad checkpointing |
| Max sequence length | 2,048 tokens |
| Hardware | Dual Tesla T4 |

**Evaluation Results**: Valid JSON 80% · BLEU 14.1 · ROUGE-1 0.28

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Orchestration | LangGraph (stateful DAG + cycles) |
| LLM inference | Groq API, OpenAI API |
| Embeddings | MiniLM-L12-v2 (sentence-transformers) |
| Fine-tuning | QLoRA via HuggingFace PEFT |
| ASR | OpenAI Whisper |
| TTS | OpenAI TTS / ElevenLabs |
| Stress analysis | openSMILE, rPPG, custom fusion model |
| OCR | Custom OCR model |
| Database | Supabase (PostgreSQL) |
| Language | Python 3.10+ |

---

## Environment Variables

```env
GROQ_API_KEY=your_groq_key
OPENAI_API_KEY=your_openai_key
SUPABASE_URL=your_supabase_url
SUPABASE_KEY=your_supabase_key
HUGGINGFACE_TOKEN=your_hf_token
```

---

## Project Structure

```
alia/
├── agents/
│   ├── agent0_dialogue.py
│   ├── agent1_scenario.py
│   ├── agent2a_compliance.py
│   └── agent2b_evaluator.py
├── rag/
│   ├── chunking_engine.py
│   ├── embedding.py
│   └── retrieval.py
├── multimodal/
│   ├── whisper_asr.py
│   ├── ocr_model.py
│   └── stress_fusion.py
├── crm/
│   ├── crm_writer.py
│   └── analytics.py
├── state/
│   └── alia_state.py       # ALIAState TypedDict
├── graph/
│   └── langgraph_pipeline.py
├── finetuning/
│   └── train_llama_lora.py
├── translation/
│   └── translation_layer.py
└── main.py
```

---

## Orchestration — Why LangGraph

ALIA requires shared typed state across all agents, built-in cyclic retry loops (compliance regeneration), per-edge conditional routing (simulation vs dialogue mode), and native async support for the parallel stress pipeline. LangGraph is the only framework that natively provides all four capabilities. CrewAI uses a fixed role-based linear pipeline with no shared state. AutoGen supports async but lacks built-in cyclic flows and requires manual message-passing for state sharing.

---

*Built by the ALIA team — Esprit School of Engineering × Delexa*
