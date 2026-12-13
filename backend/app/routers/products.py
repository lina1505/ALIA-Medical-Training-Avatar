from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List
from app.auth.dependencies import get_current_user, require_role
from app.db.supabase_client import supabase
from app.core.config import settings

router = APIRouter(prefix="/products", tags=["Products"])


# ── Schemas ───────────────────────────────────────────────
class ProductCreate(BaseModel):
    name: str
    product_key: str
    gamme: Optional[str] = None
    medical_domains: Optional[List[str]] = []
    image_url: Optional[str] = None
    image_file_name: Optional[str] = None
    is_active: Optional[bool] = True


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    gamme: Optional[str] = None
    medical_domains: Optional[List[str]] = None
    image_url: Optional[str] = None
    image_file_name: Optional[str] = None
    is_active: Optional[bool] = None


# ── Routes ────────────────────────────────────────────────

@router.get("/")
def list_products(
    gamme: Optional[str] = Query(None),
    medical_domain: Optional[str] = Query(None),
    user=Depends(get_current_user),
):
    query = supabase.table("products").select(
        "id, name, product_key, gamme, medical_domains, image_url, image_file_name, is_active"
    ).eq("is_active", True)

    if gamme:
        query = query.eq("gamme", gamme)

    res = query.order("name").execute()
    data = res.data

    if medical_domain:
        data = [p for p in data if medical_domain in (p.get("medical_domains") or [])]

    BASE = f"{settings.SUPABASE_URL}/storage/v1/object/public/product-images"

    for p in data:
        if not p.get("image_url") and p.get("image_file_name"):
            p["image_url"] = f"{BASE}/{p['image_file_name']}"

    return data


@router.get("/{product_id}")
def get_product(product_id: str, user=Depends(get_current_user)):
    res = (
        supabase.table("products")
        .select("*")
        .eq("id", product_id)
        .single()
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="Product not found")
    return res.data


@router.get("/{product_id}/scenarios")
def get_scenarios(
    product_id: str,
    difficulty: Optional[str] = Query(None),
    interlocuteur_type: Optional[str] = Query(None),
    user=Depends(get_current_user),
):
    check = (
        supabase.table("products")
        .select("id")
        .eq("id", product_id)
        .execute()
    )
    if not check.data:
        raise HTTPException(status_code=404, detail="Product not found")

    query = (
        supabase.table("scenarios")
        .select("*")
        .eq("product_id", product_id)
        .eq("is_active", True)
    )
    if difficulty:
        query = query.eq("difficulty", difficulty)
    if interlocuteur_type:
        query = query.eq("interlocuteur_type", interlocuteur_type)

    return query.execute().data


@router.post("/", status_code=201)
def create_product(req: ProductCreate, user=Depends(require_role("admin"))):
    res = (
        supabase.table("products")
        .insert(req.model_dump())
        .execute()
    )
    return res.data[0]


@router.patch("/{product_id}")
def update_product(
    product_id: str,
    req: ProductUpdate,
    user=Depends(require_role("admin")),
):
    updates = req.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="Nothing to update")

    res = (
        supabase.table("products")
        .update(updates)
        .eq("id", product_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="Product not found")
    return res.data[0]


@router.delete("/{product_id}", status_code=200)
def delete_product(product_id: str, user=Depends(require_role("admin"))):
    # Soft delete — keeps data integrity with sessions
    res = (
        supabase.table("products")
        .update({"is_active": False})
        .eq("id", product_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"message": "Product deactivated", "id": product_id}


@router.post("/import", status_code=201)
def import_products(user=Depends(require_role("admin"))):
    from app.data.catalogue_loader import load_catalogue
    products, scenarios = load_catalogue()

    p_res = (
        supabase.table("products")
        .upsert(products, on_conflict="product_key")
        .execute()
    )
    inserted = p_res.data
    key_to_id = {p["product_key"]: p["id"] for p in inserted}

    scenario_rows = [
        {
            "product_id": key_to_id[s["product_key"]],
            "difficulty": s["difficulty"],
            "interlocuteur_type": s["interlocuteur_type"],
            "is_active": True,
        }
        for s in scenarios
        if s["product_key"] in key_to_id
    ]

    s_res = (
        supabase.table("scenarios")
        .upsert(scenario_rows, on_conflict="product_id,difficulty,interlocuteur_type")
        .execute()
    )

    return {
        "products_upserted": len(inserted),
        "scenarios_upserted": len(s_res.data),
    }