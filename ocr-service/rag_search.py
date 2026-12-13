# ============================================================
# rag_search.py — OCR Service
# Copie exacte des fonctions RAG du notebook malakfinal:
#   - parse_embedding_text()
#   - extract_chunk_content()
#   - search_rag()
#   - get_product_context_by_id()
#   - get_product_context()
# Les globals rag_chunks / faiss_index / embed_model sont
# remplacés par des appels à rag_loader.load_rag()
# ============================================================

from rag_loader import get_faiss_index, get_rag_chunks, get_embed_model
import numpy as np


# ── Core: parse_embedding_text ───────────────────────────────
# Copie exacte du notebook malakfinal

def parse_embedding_text(chunk: dict) -> str:
    et = chunk.get("embedding_text", "")
    if "content:" in et:
        return et.split("content:", 1)[1].strip()
    return ""


def extract_chunk_content(product_chunks: list, chunk_type: str) -> dict:
    for chunk in product_chunks:
        if chunk.get("chunk_type") == chunk_type:
            chunk = dict(chunk)
            chunk["parsed_content"] = parse_embedding_text(chunk)
            return chunk
    return {}


# ── RAG search ───────────────────────────────────────────────
# Copie exacte du notebook malakfinal
# Les globals remplacés par rag_loader

def search_rag(user_query: str, chunk_type: str = None,
               product_id: str = None, top_k: int = 5) -> list:
    faiss_index = get_faiss_index()
    rag_chunks  = get_rag_chunks()
    embed_model = get_embed_model()

    query_vec = embed_model.encode([user_query], convert_to_numpy=True).astype("float32")
    distances, indices = faiss_index.search(query_vec, top_k * 5)

    results = []
    for idx in indices[0]:
        if idx == -1:
            continue
        chunk = rag_chunks[idx]
        if chunk_type and chunk.get("chunk_type") != chunk_type:
            continue
        if product_id and chunk.get("product_id") != product_id:
            continue
        results.append(chunk)
        if len(results) >= top_k:
            break
    return results


def get_product_context_by_id(product_id: str) -> list:
    """Retourne tous les chunks d'un produit par son product_id exact."""
    rag_chunks = get_rag_chunks()
    return [c for c in rag_chunks if c.get("product_id") == product_id]


def get_product_context(user_query: str, product_id: str) -> list:
    """Retourne les chunks produit — par id si dispo, sinon recherche sémantique."""
    if product_id:
        return get_product_context_by_id(product_id)
    return search_rag(user_query, top_k=15)
