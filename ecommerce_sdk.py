"""
ecommerce_sdk.py
A lightweight in-memory SDK that encapsulates all business logic for a demo e-commerce app.

Design goals
------------
- Keep *all* state in memory so restarting the server resets everything.
- Centralize validation and orchestration here, so the API server (FastAPI) is thin.
- Provide simple, Pythonic methods that the server can call directly.

This SDK is **not** an HTTP client. It is a local service layer used *by* the API.
"""

from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Tuple


# ---------- Data models (dataclasses) ----------

@dataclass
class User:
    id: int
    name: str
    balance: float

@dataclass
class Seller:
    id: int
    name: str
    earnings: float = 0.0

@dataclass
class Product:
    id: int
    name: str
    price: float
    quantity: int
    seller_id: Optional[int] = None

@dataclass
class CartItem:
    product_id: int
    quantity: int


# ---------- SDK implementation ----------

class EcomSDK:
    def __init__(self) -> None:
        # in-memory stores
        self._users: Dict[int, User] = {}
        self._sellers: Dict[int, Seller] = {}
        self._products: Dict[int, Product] = {}
        self._carts: Dict[int, List[CartItem]] = {}   # user_id -> list[CartItem]
        self._orders: Dict[int, List[dict]] = {}      # user_id -> list of order dicts

        # sequences
        self._user_seq = 1
        self._seller_seq = 1
        self._product_seq = 1
        self._order_seq = 1

    # ----- utils -----
    @staticmethod
    def _ensure_positive_int(name: str, value: int) -> None:
        if not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")

    @staticmethod
    def _ensure_non_negative_number(name: str, value: float) -> None:
        if not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"{name} must be a non-negative number")

    # ----- users -----
    def create_user(self, name: str, balance: float = 0.0) -> dict:
        self._ensure_non_negative_number("balance", balance)
        if not name or not name.strip():
            raise ValueError("name is required")
        uid = self._user_seq
        self._user_seq += 1
        user = User(id=uid, name=name.strip(), balance=float(balance))
        self._users[uid] = user
        return asdict(user)

    def get_user(self, user_id: int) -> dict:
        self._ensure_positive_int("user_id", user_id)
        user = self._users.get(user_id)
        if not user:
            raise KeyError("User not found")
        return asdict(user)

    def list_users(self) -> List[dict]:
        return [asdict(u) for u in self._users.values()]

    # ----- sellers -----
    def create_seller(self, name: str) -> dict:
        if not name or not name.strip():
            raise ValueError("name is required")
        sid = self._seller_seq
        self._seller_seq += 1
        seller = Seller(id=sid, name=name.strip(), earnings=0.0)
        self._sellers[sid] = seller
        return asdict(seller)

    def get_seller(self, seller_id: int) -> dict:
        self._ensure_positive_int("seller_id", seller_id)
        seller = self._sellers.get(seller_id)
        if not seller:
            raise KeyError("Seller not found")
        return asdict(seller)

    def list_sellers(self) -> List[dict]:
        return [asdict(s) for s in self._sellers.values()]

    # ----- products -----
    def create_product(self, name: str, price: float, quantity: int, seller_id: Optional[int] = None) -> dict:
        self._ensure_non_negative_number("price", price)
        if not isinstance(quantity, int) or quantity < 0:
            raise ValueError("quantity must be an integer >= 0")
        if not name or not name.strip():
            raise ValueError("name is required")
        if seller_id is not None:
            self._ensure_positive_int("seller_id", seller_id)
            if seller_id not in self._sellers:
                raise KeyError("Seller not found")

        pid = self._product_seq
        self._product_seq += 1
        product = Product(id=pid, name=name.strip(), price=float(price), quantity=int(quantity), seller_id=seller_id)
        self._products[pid] = product
        return asdict(product)

    def get_product(self, product_id: int) -> dict:
        self._ensure_positive_int("product_id", product_id)
        p = self._products.get(product_id)
        if not p:
            raise KeyError("Product not found")
        return asdict(p)

    def list_products(self) -> List[dict]:
        return [asdict(p) for p in self._products.values()]

    def restock(self, product_id: int, delta_quantity: int) -> dict:
        if not isinstance(delta_quantity, int):
            raise ValueError("delta_quantity must be an integer")
        p = self._products.get(product_id)
        if not p:
            raise KeyError("Product not found")
        new_qty = p.quantity + delta_quantity
        if new_qty < 0:
            raise ValueError("restock would make quantity negative")
        p.quantity = new_qty
        return asdict(p)

    # ----- cart -----
    def add_to_cart(self, user_id: int, product_id: int, quantity: int) -> dict:
        self._ensure_positive_int("user_id", user_id)
        self._ensure_positive_int("product_id", product_id)
        self._ensure_positive_int("quantity", quantity)
        if user_id not in self._users:
            raise KeyError("User not found")
        if product_id not in self._products:
            raise KeyError("Product not found")

        cart = self._carts.setdefault(user_id, [])
        # merge if exists
        for item in cart:
            if item.product_id == product_id:
                item.quantity += quantity
                break
        else:
            cart.append(CartItem(product_id=product_id, quantity=quantity))
        return self.get_cart(user_id)

    def set_cart(self, user_id: int, items: List[CartItem]) -> dict:
        self._ensure_positive_int("user_id", user_id)
        if user_id not in self._users:
            raise KeyError("User not found")
        # basic validation
        for it in items:
            self._ensure_positive_int("product_id", it.product_id)
            self._ensure_positive_int("quantity", it.quantity)
            if it.product_id not in self._products:
                raise KeyError(f"Product {it.product_id} not found")
        self._carts[user_id] = list(items)
        return self.get_cart(user_id)

    def clear_cart(self, user_id: int) -> None:
        self._carts.pop(user_id, None)

    def get_cart(self, user_id: int) -> dict:
        self._ensure_positive_int("user_id", user_id)
        if user_id not in self._users:
            raise KeyError("User not found")
        items = self._carts.get(user_id, [])
        enriched = []
        subtotal = 0.0
        for it in items:
            p = self._products.get(it.product_id)
            if not p:
                # skip deleted products silently
                continue
            line_total = p.price * it.quantity
            subtotal += line_total
            enriched.append({
                "product_id": p.id,
                "name": p.name,
                "price": p.price,
                "requested_qty": it.quantity,
                "available_qty": p.quantity,
                "line_total": round(line_total, 2),
                "in_stock": p.quantity >= it.quantity
            })
        return {"user_id": user_id, "items": enriched, "subtotal": round(subtotal, 2)}

    # ----- checkout -----
    def quote_cart(self, user_id: int) -> dict:
        cart = self.get_cart(user_id)
        # recompute valid flags
        all_in_stock = all(row["in_stock"] for row in cart["items"]) if cart["items"] else True
        return {
            **cart,
            "all_in_stock": all_in_stock,
            "can_buy": all_in_stock and self._users[user_id].balance >= cart["subtotal"]
        }

    def _apply_purchase(self, user_id: int, lines: List[Tuple[Product, int]]) -> dict:
        # deduct stock and user balance, compute earnings
        subtotal = 0.0
        for p, qty in lines:
            if qty <= 0:
                raise ValueError("quantity must be > 0")
            if p.quantity < qty:
                raise ValueError(f"Insufficient stock for '{p.name}'")
            subtotal += p.price * qty

        user = self._users[user_id]
        if user.balance < subtotal:
            raise ValueError("Insufficient balance")

        # commit
        for p, qty in lines:
            p.quantity -= qty
            if p.seller_id and p.seller_id in self._sellers:
                self._sellers[p.seller_id].earnings += p.price * qty
        user.balance -= subtotal

        oid = self._order_seq
        self._order_seq += 1
        order = {
            "order_id": oid,
            "user_id": user_id,
            "items": [{"product_id": p.id, "name": p.name, "price": p.price, "quantity": qty} for p, qty in lines],
            "total": round(subtotal, 2),
            "remaining_balance": round(user.balance, 2),
        }
        self._orders.setdefault(user_id, []).append(order)
        return order

    def buy(self, user_id: int, items: Optional[List[CartItem]] = None) -> dict:
        self._ensure_positive_int("user_id", user_id)
        if user_id not in self._users:
            raise KeyError("User not found")

        # Use provided items or the user's cart
        if items is None:
            items = list(self._carts.get(user_id, []))

        if not items:
            raise ValueError("Cart is empty")

        # build product list w/ validation
        lines: List[Tuple[Product, int]] = []
        for it in items:
            self._ensure_positive_int("product_id", it.product_id)
            self._ensure_positive_int("quantity", it.quantity)
            p = self._products.get(it.product_id)
            if not p:
                raise KeyError(f"Product {it.product_id} not found")
            lines.append((p, it.quantity))

        order = self._apply_purchase(user_id, lines)

        # if we used the cart, clear it
        if items == self._carts.get(user_id, []):
            self.clear_cart(user_id)
        return order

    # ----- orders -----
    def list_orders(self, user_id: int) -> List[dict]:
        self._ensure_positive_int("user_id", user_id)
        if user_id not in self._users:
            raise KeyError("User not found")
        return list(self._orders.get(user_id, []))
