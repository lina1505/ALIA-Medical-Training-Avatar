# ============================================================
# rag_loader.py — OCR Service
# Copie autonome du RAG (source: malakfinal notebook)
# Chargé une seule fois au démarrage via @lru_cache
# ============================================================

import faiss
import numpy as np
import json
import os
from functools import lru_cache
from sentence_transformers import SentenceTransformer

# ── Chemins des fichiers RAG ─────────────────────────────────
# En prod Docker : monter le dossier data/ en volume read-only
FAISS_INDEX_PATH = os.getenv("RAG_FAISS_PATH",  "data/rag_faiss.index")
CHUNKS_PATH      = os.getenv("RAG_CHUNKS_PATH", "data/rag_chunks_with_embedding_text.jsonl")
METADATA_PATH    = os.getenv("RAG_METADATA_PATH","data/rag_metadata.json")


@lru_cache(maxsize=1)
def load_rag():
    """
    Charge FAISS index + chunks + metadata + embed_model.
    Appelé une seule fois au démarrage (lifespan FastAPI).
    Toutes les fonctions du service utilisent ce singleton.
    """
    print("⏳ [RAG] Chargement FAISS index...")
    faiss_index = faiss.read_index(FAISS_INDEX_PATH)

    print("⏳ [RAG] Chargement chunks JSONL...")
    rag_chunks = []
    with open(CHUNKS_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rag_chunks.append(json.loads(line))

    print("⏳ [RAG] Chargement metadata...")
    with open(METADATA_PATH, "r", encoding="utf-8") as f:
        rag_metadata = json.load(f)

    print("⏳ [RAG] Chargement SentenceTransformer...")
    embed_model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")

    print(f"✅ [RAG] Prêt — {len(rag_chunks)} chunks | {len(rag_metadata)} metadata")
    return faiss_index, rag_chunks, rag_metadata, embed_model


# ── Helpers d'accès rapide ───────────────────────────────────

def get_faiss_index():
    return load_rag()[0]

def get_rag_chunks():
    return load_rag()[1]

def get_rag_metadata():
    return load_rag()[2]

def get_embed_model():
    return load_rag()[3]
