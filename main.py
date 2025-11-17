import os
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from bson import ObjectId

from database import db, create_document, get_documents
from schemas import Product, Review, Cart, CartItem, Wishlist, Order

app = FastAPI(title="Lip Oil Store API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def obj_to_dict(doc):
    if not doc:
        return doc
    d = dict(doc)
    if d.get("_id"):
        d["id"] = str(d.pop("_id"))
    return d


@app.get("/")
def root():
    return {"status": "ok", "service": "lip-oil-store"}


# ---------- Products ----------
@app.get("/api/products", response_model=List[Product])
def list_products(q: Optional[str] = None):
    filt = {"status": "active"}
    if q:
        filt["$or"] = [
            {"title": {"$regex": q, "$options": "i"}},
            {"description": {"$regex": q, "$options": "i"}},
        ]
    items = db["product"].find(filt).sort("title")
    return [Product(**{k: v for k, v in obj_to_dict(it).items() if k != 'id'}) for it in items]


@app.get("/api/products/{slug}", response_model=Product)
def get_product(slug: str):
    doc = db["product"].find_one({"slug": slug})
    if not doc:
        raise HTTPException(404, "Product not found")
    d = obj_to_dict(doc)
    d.pop('id', None)
    return Product(**d)


# ---------- Reviews ----------
@app.get("/api/reviews/{product_slug}", response_model=List[Review])
def list_reviews(product_slug: str):
    docs = db["review"].find({"product_slug": product_slug}).sort("_id", -1)
    return [Review(**{k: v for k, v in obj_to_dict(x).items() if k != 'id'}) for x in docs]


@app.post("/api/reviews", response_model=dict)
def add_review(review: Review):
    create_document("review", review)
    # recompute rating
    product = db["product"].find_one({"slug": review.product_slug})
    if product:
        all_reviews = list(db["review"].find({"product_slug": review.product_slug}))
        if all_reviews:
            avg = sum(r.get("rating", 0) for r in all_reviews) / len(all_reviews)
            db["product"].update_one({"slug": review.product_slug}, {"$set": {"rating": round(avg, 1), "reviews_count": len(all_reviews)}})
    return {"ok": True}


# ---------- Cart ----------
@app.get("/api/cart/{session_id}", response_model=Cart)
def get_cart(session_id: str):
    doc = db["cart"].find_one({"session_id": session_id})
    if not doc:
        cart = Cart(session_id=session_id, items=[])
        create_document("cart", cart)
        return cart
    d = obj_to_dict(doc)
    d.pop('id', None)
    return Cart(**d)


class AddToCartPayload(BaseModel):
    session_id: str
    item: CartItem


@app.post("/api/cart/add", response_model=Cart)
def add_to_cart(payload: AddToCartPayload):
    doc = db["cart"].find_one({"session_id": payload.session_id})
    if not doc:
        cart = Cart(session_id=payload.session_id, items=[payload.item])
        create_document("cart", cart)
        return cart
    items = doc.get("items", [])
    # merge if same product+sku+size
    merged = False
    for it in items:
        if it["product_slug"] == payload.item.product_slug and it["shade_sku"] == payload.item.shade_sku and it["size"] == payload.item.size:
            it["quantity"] += payload.item.quantity
            merged = True
            break
    if not merged:
        items.append(payload.item.model_dump())
    db["cart"].update_one({"_id": doc["_id"]}, {"$set": {"items": items}})
    updated = db["cart"].find_one({"_id": doc["_id"]})
    d = obj_to_dict(updated)
    d.pop('id', None)
    return Cart(**d)


class UpdateCartPayload(BaseModel):
    session_id: str
    items: List[CartItem]


@app.post("/api/cart/update", response_model=Cart)
def update_cart(payload: UpdateCartPayload):
    doc = db["cart"].find_one({"session_id": payload.session_id})
    if not doc:
        raise HTTPException(404, "Cart not found")
    db["cart"].update_one({"_id": doc["_id"]}, {"$set": {"items": [it.model_dump() for it in payload.items]}})
    updated = db["cart"].find_one({"_id": doc["_id"]})
    d = obj_to_dict(updated)
    d.pop('id', None)
    return Cart(**d)


# ---------- Wishlist ----------
@app.get("/api/wishlist/{session_id}", response_model=Wishlist)
def get_wishlist(session_id: str):
    doc = db["wishlist"].find_one({"session_id": session_id})
    if not doc:
        wl = Wishlist(session_id=session_id)
        create_document("wishlist", wl)
        return wl
    d = obj_to_dict(doc)
    d.pop('id', None)
    return Wishlist(**d)


class WishlistToggle(BaseModel):
    session_id: str
    product_slug: str


@app.post("/api/wishlist/toggle", response_model=Wishlist)
def toggle_wishlist(payload: WishlistToggle):
    doc = db["wishlist"].find_one({"session_id": payload.session_id})
    if not doc:
        wl = Wishlist(session_id=payload.session_id, product_slugs=[payload.product_slug])
        create_document("wishlist", wl)
        return wl
    slugs = set(doc.get("product_slugs", []))
    if payload.product_slug in slugs:
        slugs.remove(payload.product_slug)
    else:
        slugs.add(payload.product_slug)
    db["wishlist"].update_one({"_id": doc["_id"]}, {"$set": {"product_slugs": list(slugs)}})
    updated = db["wishlist"].find_one({"_id": doc["_id"]})
    d = obj_to_dict(updated)
    d.pop('id', None)
    return Wishlist(**d)


# ---------- Orders & Checkout (Mock integrations) ----------
class CheckoutInit(BaseModel):
    session_id: str
    provider: str = "razorpay"  # or cashfree
    order: Order


@app.post("/api/checkout/init")
def checkout_init(payload: CheckoutInit):
    oid = create_document("order", payload.order)
    # return a mock payment intent for demo purposes
    return {
        "ok": True,
        "order_id": oid,
        "provider": payload.provider,
        "payment_intent": {
            "id": f"demo_{payload.provider}_intent_{oid}",
            "amount": int(payload.order.total * 100),
            "currency": "INR",
            "notes": {"session": payload.session_id},
        },
    }


@app.post("/api/orders", response_model=dict)
def create_order(order: Order):
    oid = create_document("order", order)
    return {"ok": True, "order_id": oid}


@app.get("/api/orders", response_model=List[dict])
def list_orders(limit: int = Query(50, ge=1, le=200)):
    docs = db["order"].find().sort("_id", -1).limit(limit)
    return [obj_to_dict(x) for x in docs]


# ---------- Demo seed ----------

def ensure_seed_products():
    if db["product"].count_documents({}) > 0:
        return
    demo_products: List[Product] = [
        Product(
            title="Lustre Lip Oil – Rosé Glow",
            slug="lustre-rose-glow",
            subtitle="Gloss + Care with a soft pink sheen",
            description="A plush, non-sticky lip oil infused with jojoba, squalane and vitamin E for cushiony shine and long-lasting moisture.",
            ingredients=["Jojoba Oil", "Squalane", "Vitamin E", "Rosehip Extract"],
            benefits=["Hydrates up to 8H", "Non-sticky glossy finish", "Plumps & smooths"],
            claims=["Cruelty-Free", "Toxin-Free", "Dermat Tested"],
            usage="Swipe on bare lips or layer over color. Reapply as desired.",
            images=[
                {"url": "https://images.unsplash.com/photo-1585238342028-4bbc8652d86d?q=80&w=1200&auto=format&fit=crop", "alt": "Lip oil bottle"},
                {"url": "https://images.unsplash.com/photo-1604882357860-7372d12e883f?q=80&w=1200&auto=format&fit=crop", "alt": "Texture swipe"},
            ],
            price=699,
            compare_at_price=899,
            sizes=["10ml", "15ml"],
            shades=[
                {"name": "Rosé Glow", "hex": "#E9A2B2", "sku": "ROSE-10", "stock": 42},
                {"name": "Rosé Glow Intense", "hex": "#D17B8B", "sku": "ROSE-15", "stock": 20},
            ],
            rating=4.7,
            reviews_count=128,
        ),
        Product(
            title="Lustre Lip Oil – Honey Nectar",
            slug="lustre-honey-nectar",
            subtitle="Warm golden glaze",
            description="Nourishing lip oil with a warm, golden tint for a sunlit glow.",
            ingredients=["Meadowfoam Seed Oil", "Squalane", "Vitamin E"],
            benefits=["Softens lines", "Comfort-wear", "Glass-like sheen"],
            claims=["Vegan", "Cruelty-Free"],
            usage="Apply generously across lips.",
            images=[
                {"url": "https://images.unsplash.com/photo-1611930022073-b7a4ba5fcccd?q=80&w=1200&auto=format&fit=crop", "alt": "Honey lip oil"}
            ],
            price=729,
            compare_at_price=None,
            sizes=["10ml"],
            shades=[
                {"name": "Honey Nectar", "hex": "#F2BE7E", "sku": "HONE-10", "stock": 35}
            ],
            rating=4.6,
            reviews_count=86,
        ),
        Product(
            title="Lustre Lip Oil – Peach Kiss",
            slug="lustre-peach-kiss",
            subtitle="Soft peachy flush",
            description="Juicy, sheer-peach lip oil that kisses lips with moisture.",
            ingredients=["Apricot Kernel Oil", "Squalane"],
            benefits=["Comfort-cushion", "Sheer tint"],
            claims=["Paraben-free", "Phthalate-free"],
            usage="Swipe on.",
            images=[{"url": "https://images.unsplash.com/photo-1618355776460-2b7b66044e86?q=80&w=1200&auto=format&fit=crop", "alt": "Peach oil"}],
            price=699,
            sizes=["10ml"],
            shades=[{"name": "Peach Kiss", "hex": "#F6B39A", "sku": "PEAK-10", "stock": 50}],
            rating=4.8,
            reviews_count=203,
        ),
        Product(
            title="Lustre Lip Oil – Berry Tint",
            slug="lustre-berry-tint",
            subtitle="Cool berry sheen",
            description="A playful berry tint with a glossy, healthy finish.",
            ingredients=["Cranberry Seed Oil", "Vitamin E"],
            benefits=["Shine + care", "Tinted"],
            claims=["Clean", "Cruelty-Free"],
            usage="Apply on the go.",
            images=[{"url": "https://images.unsplash.com/photo-1603575449297-7a61c7a0d9e0?q=80&w=1200&auto=format&fit=crop", "alt": "Berry tint"}],
            price=749,
            sizes=["10ml"],
            shades=[{"name": "Berry Tint", "hex": "#B35B7A", "sku": "BERR-10", "stock": 18}],
            rating=4.5,
            reviews_count=64,
        ),
        Product(
            title="Lustre Lip Oil – Clear Quartz",
            slug="lustre-clear-quartz",
            subtitle="Crystal-clear shine",
            description="The ultimate daily lip conditioner with a mirror-shine finish.",
            ingredients=["Squalane", "Jojoba", "Vitamin E"],
            benefits=["Cushiony gloss", "Hydration"],
            claims=["Fragrance-free", "Dermat Tested"],
            usage="Wear alone or over lip color.",
            images=[{"url": "https://images.unsplash.com/photo-1604335399105-a0d7f0b0f5ee?q=80&w=1200&auto=format&fit=crop", "alt": "Clear"}],
            price=649,
            sizes=["10ml"],
            shades=[{"name": "Clear Quartz", "hex": "#FFFFFF", "sku": "CLEA-10", "stock": 60}],
            rating=4.4,
            reviews_count=40,
        ),
        Product(
            title="Lustre Lip Oil – Cocoa Kiss",
            slug="lustre-cocoa-kiss",
            subtitle="Warm nude-brown glaze",
            description="Neutral cocoa tint for an elevated everyday look.",
            ingredients=["Cocoa Seed Butter", "Squalane"],
            benefits=["Nourishing shine"],
            claims=["Vegan", "Cruelty-Free"],
            usage="Glide on generously.",
            images=[{"url": "https://images.unsplash.com/photo-1611930021550-d11b5b62cf9f?q=80&w=1200&auto=format&fit=crop", "alt": "Cocoa"}],
            price=729,
            sizes=["10ml"],
            shades=[{"name": "Cocoa Kiss", "hex": "#A1746B", "sku": "COCO-10", "stock": 22}],
            rating=4.6,
            reviews_count=91,
        ),
    ]
    for p in demo_products:
        create_document("product", p)


@app.on_event("startup")
def on_startup():
    try:
        ensure_seed_products()
    except Exception as e:
        print("Seed error:", e)


@app.get("/test")
def test_database():
    response = {
        "backend": "✅ Running",
        "database": "❌ Not Available",
        "database_url": None,
        "database_name": None,
        "connection_status": "Not Connected",
        "collections": []
    }
    try:
        if db is not None:
            response["database"] = "✅ Available"
            response["database_url"] = "✅ Set"
            response["database_name"] = getattr(db, 'name', 'db')
            response["connection_status"] = "Connected"
            try:
                collections = db.list_collection_names()
                response["collections"] = collections[:10]
                response["database"] = "✅ Connected & Working"
            except Exception as e:
                response["database"] = f"⚠️  Connected but Error: {str(e)[:50]}"
        else:
            response["database"] = "⚠️  Available but not initialized"
    except Exception as e:
        response["database"] = f"❌ Error: {str(e)[:50]}"
    import os as _os
    response["database_url"] = "✅ Set" if _os.getenv("DATABASE_URL") else "❌ Not Set"
    response["database_name"] = "✅ Set" if _os.getenv("DATABASE_NAME") else "❌ Not Set"
    return response


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
