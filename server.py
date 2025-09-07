"""
server.py
FastAPI app that exposes a thin HTTP API by delegating *all* business logic to ecommerce_sdk.EcomSDK.

Run:
  uvicorn server:app --host 0.0.0.0 --port 8085 --reload

The server is intentionally light; restart to reset all in-memory state.
"""

from typing import List, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, validator

from ecommerce_sdk import EcomSDK, CartItem as SDKCartItem

# single global SDK instance (in-memory)
sdk = EcomSDK()

app = FastAPI(title="PyStore API", version="1.0")

# CORS for local demos
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in real deployments
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- Request models ----------

class UserCreate(BaseModel):
    name: str = Field(..., min_length=1)
    balance: float = Field(0, ge=0)

class SellerCreate(BaseModel):
    name: str = Field(..., min_length=1)

class ProductCreate(BaseModel):
    name: str = Field(..., min_length=1)
    price: float = Field(..., ge=0)
    quantity: int = Field(..., ge=0)
    seller_id: Optional[int] = Field(None, ge=1)

class Restock(BaseModel):
    delta: int

    @validator("delta")
    def delta_not_zero(cls, v):
        if not isinstance(v, int):
            raise ValueError("delta must be integer")
        if v == 0:
            raise ValueError("delta must not be 0")
        return v

class AddToCart(BaseModel):
    user_id: int = Field(..., ge=1)
    product_id: int = Field(..., ge=1)
    quantity: int = Field(..., ge=1)

class BuyPayload(BaseModel):
    user_id: int = Field(..., ge=1)
    items: Optional[List[AddToCart]] = None  # optional override list


# ---------- Error helpers ----------

def _translate_exceptions(fn):
    try:
        return fn()
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ---------- Routes ----------

# health
@app.get("/")
def root():
    return {"ok": True, "service": "PyStore API", "version": "1.0"}

# users
@app.post("/users")
def create_user(payload: UserCreate):
    return _translate_exceptions(lambda: sdk.create_user(payload.name, payload.balance))

@app.get("/users")
def list_users():
    return sdk.list_users()

@app.get("/users/{user_id}")
def get_user(user_id: int):
    return _translate_exceptions(lambda: sdk.get_user(user_id))

# sellers
@app.post("/sellers")
def create_seller(payload: SellerCreate):
    return _translate_exceptions(lambda: sdk.create_seller(payload.name))

@app.get("/sellers")
def list_sellers():
    return sdk.list_sellers()

@app.get("/sellers/{seller_id}")
def get_seller(seller_id: int):
    return _translate_exceptions(lambda: sdk.get_seller(seller_id))

# products
@app.post("/products")
def create_product(payload: ProductCreate):
    return _translate_exceptions(lambda: sdk.create_product(payload.name, payload.price, payload.quantity, payload.seller_id))

@app.get("/products")
def list_products():
    return sdk.list_products()

@app.get("/products/{product_id}")
def get_product(product_id: int):
    return _translate_exceptions(lambda: sdk.get_product(product_id))

@app.post("/products/{product_id}/restock")
def restock_product(product_id: int, payload: Restock):
    return _translate_exceptions(lambda: sdk.restock(product_id, payload.delta))

# cart
@app.post("/cart/add")
def add_to_cart(payload: AddToCart):
    return _translate_exceptions(lambda: sdk.add_to_cart(payload.user_id, payload.product_id, payload.quantity))

@app.get("/cart/{user_id}")
def get_cart(user_id: int):
    return _translate_exceptions(lambda: sdk.get_cart(user_id))

@app.delete("/cart/{user_id}")
def clear_cart(user_id: int):
    return _translate_exceptions(lambda: (sdk.clear_cart(user_id) or {"ok": True}))

@app.post("/quote")
def quote(payload: BuyPayload):
    return _translate_exceptions(lambda: sdk.quote_cart(payload.user_id))

# buy/orders
@app.post("/buy")
def buy(payload: BuyPayload):
    def _buy():
        if payload.items is not None:
            items = [SDKCartItem(product_id=i.product_id, quantity=i.quantity) for i in payload.items]
        else:
            items = None
        return sdk.buy(payload.user_id, items)
    return _translate_exceptions(_buy)

@app.get("/orders/{user_id}")
def list_orders(user_id: int):
    return _translate_exceptions(lambda: sdk.list_orders(user_id))
