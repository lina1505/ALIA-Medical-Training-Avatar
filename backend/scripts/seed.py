import sys, os, json
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from dotenv import load_dotenv
load_dotenv()

from app.db.supabase_client import supabase

# ── Config ────────────────────────────────────────────────
STORAGE_BASE_URL = os.getenv("SUPABASE_STORAGE_URL")

json_path = os.path.join(os.path.dirname(__file__), "Catalogue.json")

with open(json_path, "r", encoding="utf-8") as f:
    catalogue = json.load(f)

# ── Map fields ────────────────────────────────────────────
def map_product(item):
    image = item.get("image") or {}
    web   = item.get("web_enrichment") or {}
    fname = image.get("file_name")

    return {
        "name":            item["product_name"],
        "product_key":     item["product_id"],
        "gamme":           item.get("gamme"),
        "medical_domains": web.get("medical_domains") or [],
        "image_file_name": fname,
        "image_url":       f"{STORAGE_BASE_URL}/{fname}" if fname and STORAGE_BASE_URL else None,
        "is_active":       True,
    }

products = [map_product(item) for item in catalogue]

# ── Upsert in batches ─────────────────────────────────────
batch_size = 20
total = 0
for i in range(0, len(products), batch_size):
    batch = products[i:i + batch_size]
    res = supabase.table("products").upsert(batch, on_conflict="product_key").execute()
    total += len(res.data)
    print(f"  ✅ Batch {i//batch_size + 1}: {len(res.data)} products")

print(f"\n🎉 Done — {total} products upserted")