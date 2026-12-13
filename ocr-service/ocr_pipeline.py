# ============================================================
# ocr_pipeline.py — OCR Service
# DSO9 v13 — copie exacte du notebook ocr-alia
# Seuls changements :
#   - rag_metadata / rag_chunks → rag_loader (plus de globals)
#   - identify_product() wrap base64 → fichier temp → pipeline
# ============================================================

import re
import unicodedata
import numpy as np
import base64
import tempfile
import os
from PIL import Image, ImageEnhance

from rag_loader  import get_rag_chunks, get_rag_metadata
from rag_search  import get_product_context_by_id

try:
    from paddleocr import PaddleOCR
    _paddle_available = True
except ImportError:
    _paddle_available = False

try:
    import easyocr
    _easyocr_available = True
except ImportError:
    _easyocr_available = False

try:
    from rapidfuzz import fuzz
    _rapidfuzz_available = True
except ImportError:
    _rapidfuzz_available = False


# ============================================================
# NORMALISATION — copie exacte notebook ocr-alia
# ============================================================

def _norm(text: str) -> str:
    text = text.lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def _stem(tok: str) -> str:
    if tok.endswith("ules"): return tok[:-1]
    if tok.endswith("aux"):  return tok[:-2] + "al"
    if tok.endswith("es") and len(tok) > 4: return tok[:-1]
    if tok.endswith("s")  and len(tok) > 4: return tok[:-1]
    return tok

def _toks(text: str, min_len: int = 2) -> list:
    return [t for t in _norm(text).split()
            if len(t) >= min_len and not t.isdigit()]

def _is_garbage(tok: str) -> bool:
    if len(tok) < 3: return False
    vowels = set("aeiou")
    if not any(c in vowels for c in tok): return True
    if sum(1 for c in tok if c.isdigit()) / len(tok) > 0.6: return True
    return False


# ============================================================
# CATALOGUE — copie exacte notebook ocr-alia
# Utilise get_rag_chunks() / get_rag_metadata() au lieu des globals
# ============================================================

_dso9_catalog = None

def _build_dso9_catalog() -> list:
    global _dso9_catalog
    if _dso9_catalog is not None:
        return _dso9_catalog

    rag_metadata = get_rag_metadata()
    rag_chunks   = get_rag_chunks()

    NON_PRODUCT = {
        "forbidden_term", "ambiguous_term", "competitor_blacklist",
        "safe_fallback", "session_process", "difficulty_level",
        "visit_process", "lexicon",
    }

    seen = {}
    for meta in rag_metadata:
        pid   = (meta.get("product_id") or "").strip()
        pname = (meta.get("product_name") or "").strip()
        ctype = (meta.get("chunk_type") or meta.get("entry_type") or "").strip()
        if not pid or not pname: continue
        if ctype in NON_PRODUCT: continue
        if pid in seen: continue

        name_toks  = set(_toks(pname))
        name_stems = {_stem(t) for t in name_toks}
        pid_parts  = pid.replace("_", " ")
        # FIX 3: include single-char tokens from pid (e, c, b12, d3)
        pid_toks   = set(t for t in _norm(pid_parts).split()
                         if len(t) >= 1 and not t.isdigit())
        pid_stems  = {_stem(t) for t in pid_toks}

        seen[pid] = {
            "pid":        pid,
            "pname":      pname,
            "pname_norm": _norm(pname),
            "pid_norm":   _norm(pid_parts),
            "name_toks":  name_toks,
            "pid_toks":   pid_toks,
            "all_toks":   name_toks | pid_toks,
            "all_stems":  name_stems | pid_stems,
            "ctx_toks":   set(),
        }

    SKIP = {
        "forbidden_term", "ambiguous_term", "competitor_blacklist",
        "safe_fallback", "session_process", "difficulty_level",
        "visit_process", "lexicon", "scenario_full",
    }
    for chunk in rag_chunks:
        pid   = (chunk.get("product_id") or "").strip()
        ctype = (chunk.get("chunk_type") or chunk.get("entry_type") or "").strip()
        if not pid or pid not in seen or ctype in SKIP: continue
        et = chunk.get("embedding_text", "")
        ct = et.split("content:", 1)[1].strip() if "content:" in et else et
        for tok in _toks(ct, min_len=4): seen[pid]["ctx_toks"].add(tok)
        content = chunk.get("content", chunk.get("raw_payload", {}))
        if isinstance(content, dict):
            for v in content.values():
                if isinstance(v, str):
                    for tok in _toks(v, min_len=4): seen[pid]["ctx_toks"].add(tok)
                elif isinstance(v, list):
                    for item in v:
                        if isinstance(item, str):
                            for tok in _toks(item, min_len=4): seen[pid]["ctx_toks"].add(tok)
        elif isinstance(content, str):
            for tok in _toks(content, min_len=4): seen[pid]["ctx_toks"].add(tok)

    _dso9_catalog = list(seen.values())
    total_ctx = sum(len(e["ctx_toks"]) for e in _dso9_catalog)
    print(f"[DSO9] Catalogue: {len(_dso9_catalog)} products | {total_ctx} ctx tokens")
    return _dso9_catalog


# ============================================================
# SCORING v13 — copie exacte notebook ocr-alia (4 fixes)
# ============================================================

def _score(ocr_norm: str, entry: dict,
           fuzzy_name_threshold: int = 72,
           fuzzy_ctx_threshold:  int = 72) -> float:
    ocr_toks  = [t for t in ocr_norm.split() if len(t) >= 1]
    ocr_clean = [t for t in ocr_toks if not _is_garbage(t) and len(t) >= 2]
    ocr_set   = set(ocr_toks)
    ocr_stems = {_stem(t) for t in ocr_toks}

    name_toks  = entry["name_toks"]
    pid_toks   = entry["pid_toks"]
    all_toks   = entry["all_toks"] | pid_toks
    ctx_toks   = entry["ctx_toks"]
    pname_norm = entry["pname_norm"]
    pid_norm   = entry["pid_norm"]

    # FIX 2: OCR bigrams
    ocr_bigrams = set()
    for i in range(len(ocr_clean) - 1):
        ocr_bigrams.add(ocr_clean[i] + ocr_clean[i+1])
        ocr_bigrams.add(ocr_clean[i+1] + ocr_clean[i])
    ocr_extended = ocr_set | ocr_bigrams | ocr_stems

    # Signal 0 — FIX 1: Exact name bonus
    exact_bonus = 0.0
    if pname_norm and pname_norm in ocr_norm:
        exact_bonus = 0.50
    elif pid_norm and len(pid_norm) >= 4 and pid_norm in ocr_norm:
        exact_bonus = 0.45
    else:
        sig_toks = [t for t in pname_norm.split() if len(t) >= 4]
        if sig_toks:
            all_present = all(t in ocr_norm for t in sig_toks)
            if all_present and len(sig_toks) >= 2:
                exact_bonus = 0.35
            elif len(sig_toks) == 1 and sig_toks[0] in ocr_norm:
                exact_bonus = 0.30

    # Signal 1 — Fuzzy name coverage
    covered = 0
    for nt in name_toks:
        nt_stem = _stem(nt)
        if nt in ocr_extended or nt_stem in ocr_stems:
            covered += 1
            continue
        # FIX 3: single-char pid tokens
        if len(nt) == 1:
            if any(nt in ot for ot in ocr_clean if len(ot) >= 2):
                covered += 1
                continue
        matched = False
        for ot in ocr_clean:
            if len(ot) < 2: continue
            r1 = fuzz.ratio(ot, nt)
            r2 = fuzz.ratio(_stem(ot), nt_stem)
            r3 = fuzz.partial_ratio(ot, nt) if len(ot) >= 4 else 0
            if max(r1, r2, r3) >= fuzzy_name_threshold:
                covered += 1
                matched = True
                break
        # FIX 2: bigrams
        if not matched:
            for bg in ocr_bigrams:
                if len(bg) < 4: continue
                r = fuzz.ratio(bg, nt)
                if r >= fuzzy_name_threshold:
                    covered += 1
                    break

    coverage  = covered / max(len(name_toks), 1)
    unmatched = len(name_toks) - covered
    penalty   = unmatched * 0.12

    # Signal 2 — Context token hits
    ctx_hits = 0
    for ct in ctx_toks:
        ct_stem = _stem(ct)
        if ct in ocr_set or ct_stem in ocr_stems:
            ctx_hits += 1
            continue
        for ot in ocr_clean:
            if len(ot) < 3: continue
            r1 = fuzz.ratio(ot, ct)
            r2 = fuzz.ratio(_stem(ot), ct_stem)
            r3 = fuzz.partial_ratio(ot, ct) if len(ot) >= 4 else 0
            if max(r1, r2, r3) >= fuzzy_ctx_threshold:
                ctx_hits += 1
                break
    ctx_score = min(ctx_hits * 0.15, 0.60)

    return exact_bonus + coverage + ctx_score - penalty


def _fuzzy_tiebreak(ocr_norm: str, entries: list) -> dict:
    best_entry, best_fuzz = None, -1
    for e in entries:
        f = fuzz.partial_ratio(ocr_norm, e["pname_norm"])
        if f > best_fuzz:
            best_fuzz  = f
            best_entry = e
    print(f"[DSO9] Tiebreak → {best_entry['pname']} ({best_fuzz}%)")
    return best_entry


def match_product_from_ocr(ocr_text: str) -> dict:
    if not _rapidfuzz_available:
        raise RuntimeError("rapidfuzz not installed: pip install rapidfuzz")

    catalog  = _build_dso9_catalog()
    ocr_norm = _norm(ocr_text)

    if not ocr_norm.strip():
        return _dso9_no_match()

    scored = [(e, _score(ocr_norm, e)) for e in catalog]
    scored.sort(key=lambda x: -x[1])

    best_entry, best_score = scored[0]

    if best_score < 0.15:
        print(f"[DSO9] No match — score={round(best_score, 3)}")
        return _dso9_no_match()

    print("[DSO9] Top 3:")
    for e, s in scored[:3]:
        print(f"  {e['pname']}: {round(s, 3)}")

    tied = [e for e, s in scored if abs(s - best_score) <= 0.05]
    if len(tied) > 1:
        best_entry = _fuzzy_tiebreak(ocr_norm, tied)

    confidence = min(100.0, best_score * 100.0)
    print(f"[DSO9] Match: {best_entry['pname']} (score={round(best_score,3)} conf={round(confidence,1)}%)")

    return {
        "product_id":   best_entry["pid"],
        "product_name": best_entry["pname"],
        "confidence":   confidence,
        "method":       "direct_v13",
    }

def _dso9_no_match() -> dict:
    return {"product_id": None, "product_name": None,
            "confidence": 0.0,  "method": "none"}


# ============================================================
# OCR ENGINE — copie exacte notebook ocr-alia
# PaddleOCR primary, EasyOCR fallback
# ============================================================

_paddle_reader = None
_easy_reader   = None

def _get_paddle_reader():
    global _paddle_reader
    if _paddle_reader is None:
        if not _paddle_available:
            raise RuntimeError(
                "PaddleOCR not installed.\n"
                "Run: pip install paddlepaddle paddleocr"
            )
        print("[DSO9] Loading PaddleOCR...")
        _paddle_reader = PaddleOCR(
            use_angle_cls=True,
            lang="fr",
            use_gpu=False,
            show_log=False,
        )
        print("[DSO9] PaddleOCR ready")
    return _paddle_reader

def _get_easy_reader():
    global _easy_reader
    if _easy_reader is None:
        if not _easyocr_available:
            raise RuntimeError("easyocr not installed: pip install easyocr")
        print("[DSO9] Loading EasyOCR fallback...")
        _easy_reader = easyocr.Reader(["fr", "en"], gpu=False)
        print("[DSO9] EasyOCR ready")
    return _easy_reader

# Mots pharma pour filtrer le bruit OCR — copie exacte notebook
PHARMA_WORDS = {
    "oligovit","bactol","uniderm","dermacne","phytophane","pediakids",
    "savon","creme","gelule","gelules","capsule","spray","lotion",
    "vitamine","vitamin","magnesium","zinc","selenium","melatonine",
    "chrome","carnitine","manganese","professionnel","desinfectant",
    "antichute","alcool","chlorure","benzalkonium","salicylique",
    "calcium","croissance","immunite","antioxydant","fatigue",
    "fersang","plantalgic","bisglycinate","sommeil","globules",
    "energetique","crampes","thyroide","argiderm","fongiderm",
    "dermagyn","dermalo","dermasoufre","ferbiotic","vitonic",
    "melatonin","melaton","selen","seleniu","magnesi","ferbiotic",
}

def _token_quality(text: str) -> float:
    n    = _norm(text)
    toks = n.split()
    if not toks: return 0.0
    hits    = sum(1 for t in toks if t in PHARMA_WORDS)
    letters = sum(1 for c in n if c.isalpha())
    total   = max(len(n), 1)
    garbage = sum(1 for c in n if not c.isalnum() and c != " ") / total
    return (letters / total) * 1.5 - garbage * 2.0 + hits * 1.5

def _paddle_extract(path: str) -> list:
    reader = _get_paddle_reader()
    try:
        result = reader.ocr(path, cls=True)
    except Exception as e:
        print(f"[OCR-Paddle] ERROR: {e}")
        return []
    if not result or not result[0]:
        return []
    detections = []
    for det in result[0]:
        if not det or len(det) < 2: continue
        bbox, (text, conf) = det[0], det[1]
        text = (text or "").strip()
        if not text or conf < 0.25: continue
        y_pos = bbox[0][1] if bbox else 0
        detections.append((text, conf, y_pos))
    detections.sort(key=lambda x: x[2])
    for text, conf, _ in detections:
        print(f"[OCR-Paddle] '{text}' conf={round(conf, 2)}")
    return [(text, conf) for text, conf, _ in detections]

def _easyocr_fallback(path: str) -> list:
    from PIL import ImageFilter
    reader = _get_easy_reader()
    img    = Image.open(path).convert("L")
    img    = ImageEnhance.Contrast(img).enhance(2.5)
    img    = img.filter(ImageFilter.SHARPEN)
    arr    = np.array(img)
    arr    = np.where(arr > 140, 255, 0).astype(np.uint8)
    lines  = [r.strip() for r in reader.readtext(arr, detail=0, paragraph=False) if r.strip()]
    return [(line, 0.5) for line in lines]

def extract_text_from_image(path: str) -> str:
    if _paddle_available:
        detections = _paddle_extract(path)
    elif _easyocr_available:
        print("[OCR] PaddleOCR not available — using EasyOCR")
        detections = _easyocr_fallback(path)
    else:
        raise RuntimeError("No OCR engine. Install: pip install paddlepaddle paddleocr")

    if not detections:
        print("[OCR] No detections")
        return ""

    lines = []
    for text, conf in detections:
        n = _norm(text)
        if not n: continue
        pharma  = any(t in PHARMA_WORDS for t in n.split())
        quality = _token_quality(text)
        if conf >= 0.60:
            lines.append(text)
        elif conf >= 0.25 and (pharma or quality > 0.5):
            lines.append(text)

    result = "\n".join(lines)
    print(f"[OCR] Final text: {result.replace(chr(10), ' | ')[:120]}")
    return result


# ============================================================
# FULL PIPELINE — copie exacte notebook ocr-alia
# ============================================================

def identify_product_from_image(image_path: str) -> dict:
    """
    Pipeline complet : image_path → OCR → DSO9 scoring → chunks RAG.
    Utilisé en interne par identify_product() (qui gère le base64).
    """
    print(f"\n{'='*50}")
    print(f"[DSO9] START: {image_path}")
    print(f"{'='*50}")
    try:
        raw = extract_text_from_image(image_path)
    except Exception as e:
        print(f"[DSO9] OCR ERROR: {e}")
        return _dso9_empty("")

    if not raw.strip():
        print("[DSO9] No text extracted")
        return _dso9_empty(raw)

    match = match_product_from_ocr(raw)
    if not match["product_id"]:
        print("[DSO9] Not identified")
        return _dso9_empty(raw)

    chunks = get_product_context_by_id(match["product_id"])
    print(f"[RESULT] {match['product_name']} | conf={round(match['confidence'],1)}%")
    return {
        "product_id":     match["product_id"],
        "product_name":   match["product_name"],
        "product_chunks": chunks,
        "confidence":     match["confidence"],
        "method":         match["method"],
        "ocr_text":       raw,
    }

def _dso9_empty(raw: str) -> dict:
    return {
        "product_id":     None,
        "product_name":   None,
        "product_chunks": [],
        "confidence":     0.0,
        "method":         "none",
        "ocr_text":       raw,
    }


# ============================================================
# POINT D'ENTRÉE FastAPI — accepte base64
# ============================================================

def identify_product(image_base64: str, image_format: str = "jpg") -> dict:
    """
    Reçoit l'image en base64 depuis FastAPI.
    Écrit dans un fichier temp → pipeline DSO9 → retourne résultat.
    """
    img_bytes = base64.b64decode(image_base64)
    suffix    = f".{image_format.lower().lstrip('.')}"

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(img_bytes)
        tmp_path = tmp.name

    try:
        result = identify_product_from_image(tmp_path)
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass

    return result
