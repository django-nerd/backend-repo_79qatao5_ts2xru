"""
Database Schemas for Lip Oil E‑commerce

Each Pydantic model name maps to a MongoDB collection with the lowercase name.
Example: Product -> "product"
"""
from typing import List, Optional, Literal
from pydantic import BaseModel, Field


class Shade(BaseModel):
    name: str = Field(..., description="Shade name, e.g. Rosé Glow")
    hex: str = Field(..., description="#HEX color for swatch")
    sku: str = Field(..., description="SKU for this variant")
    stock: int = Field(0, ge=0, description="Units in stock for this variant")


class Image(BaseModel):
    url: str
    alt: str = ""


class Product(BaseModel):
    title: str
    slug: str
    subtitle: Optional[str] = None
    description: str
    ingredients: List[str] = []
    benefits: List[str] = []
    claims: List[str] = []  # e.g. Cruelty-free, Toxin-free
    usage: Optional[str] = None
    images: List[Image] = []
    price: float = Field(..., ge=0)
    compare_at_price: Optional[float] = Field(None, ge=0)
    sizes: List[str] = ["10ml"]
    shades: List[Shade] = []
    status: Literal["active", "draft", "archived"] = "active"
    rating: float = 0
    reviews_count: int = 0


class Review(BaseModel):
    product_slug: str
    name: str
    rating: int = Field(..., ge=1, le=5)
    comment: str = ""
    photos: List[str] = []


class CartItem(BaseModel):
    product_slug: str
    shade_sku: str
    size: str
    quantity: int = Field(1, ge=1)
    price: float


class Cart(BaseModel):
    session_id: str
    items: List[CartItem] = []
    coupon_code: Optional[str] = None


class Address(BaseModel):
    full_name: str
    phone: str
    line1: str
    line2: Optional[str] = None
    city: str
    state: str
    postal_code: str
    country: str = "India"


class Order(BaseModel):
    session_id: str
    email: str
    shipping: Address
    billing: Optional[Address] = None
    items: List[CartItem]
    subtotal: float
    shipping_fee: float
    tax: float
    discount: float = 0
    total: float
    payment_provider: Literal["razorpay", "cashfree", "cod"] = "razorpay"
    status: Literal["created", "paid", "failed", "refunded"] = "created"


class Wishlist(BaseModel):
    session_id: str
    product_slugs: List[str] = []
