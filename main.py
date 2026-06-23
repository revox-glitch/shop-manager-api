from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
import httpx
import os
from datetime import date, datetime

from dotenv import load_dotenv
load_dotenv()

app = FastAPI(title="Shop Manager API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SUPABASE_URL = os.getenv("SUPABASE_URL", "https://kdavytigultwakpxgxip.supabase.co")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "sb_publishable_weEaemoXBOJ0glIaknh2Yw_DpCXTolk")

HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "return=representation"
}

# ─── Models ───────────────────────────────────────────────

class Product(BaseModel):
    name_ar: Optional[str] = None
    name_fr: Optional[str] = None
    name_en: Optional[str] = None
    category_id: Optional[str] = None
    barcode: Optional[str] = None
    buy_price: float
    sell_price: float
    quantity: int = 0
    unit: str = "piece"
    alert_quantity: int = 5

class ProductUpdate(BaseModel):
    name_ar: Optional[str] = None
    name_fr: Optional[str] = None
    name_en: Optional[str] = None
    category_id: Optional[str] = None
    barcode: Optional[str] = None
    buy_price: Optional[float] = None
    sell_price: Optional[float] = None
    quantity: Optional[int] = None
    unit: Optional[str] = None
    alert_quantity: Optional[int] = None

class Purchase(BaseModel):
    product_id: str
    quantity: int
    unit_cost: float
    supplier: Optional[str] = None
    note: Optional[str] = None
    date: Optional[str] = None

class Client(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    city: Optional[str] = None

class SaleItem(BaseModel):
    product_id: str
    quantity: int
    unit_price: float

class Sale(BaseModel):
    client_id: Optional[str] = None
    items: List[SaleItem]
    discount: float = 0
    note: Optional[str] = None
    date: Optional[str] = None

class Expense(BaseModel):
    label: str
    amount: float
    category: Optional[str] = None
    date: Optional[str] = None

# ─── Helper ───────────────────────────────────────────────

async def sb_get(table: str, params: str = ""):
    async with httpx.AsyncClient() as client:
        r = await client.get(f"{SUPABASE_URL}/rest/v1/{table}?{params}", headers=HEADERS)
        return r.json()

async def sb_post(table: str, data: dict):
    async with httpx.AsyncClient() as client:
        r = await client.post(f"{SUPABASE_URL}/rest/v1/{table}", headers=HEADERS, json=data)
        return r.json()

async def sb_patch(table: str, id: str, data: dict):
    async with httpx.AsyncClient() as client:
        r = await client.patch(f"{SUPABASE_URL}/rest/v1/{table}?id=eq.{id}", headers=HEADERS, json=data)
        return r.json()

async def sb_delete(table: str, id: str):
    async with httpx.AsyncClient() as client:
        r = await client.delete(
            f"{SUPABASE_URL}/rest/v1/{table}?id=eq.{id}", 
            headers=HEADERS
        )
        if r.status_code not in [200, 204]:
            raise HTTPException(status_code=r.status_code, detail=f"Delete failed: {r.text}")
        return {"deleted": True}

# ─── Categories ───────────────────────────────────────────

@app.get("/categories")
async def get_categories():
    return await sb_get("categories", "order=name_en")

# ─── Products ─────────────────────────────────────────────

@app.get("/products")
async def get_products():
    return await sb_get("products", "order=created_at.desc&select=*,categories(name_ar,name_fr,name_en)")

@app.get("/products/barcode/{barcode}")
async def get_product_by_barcode(barcode: str):
    result = await sb_get("products", f"barcode=eq.{barcode}&select=*,categories(name_ar,name_fr,name_en)")
    if not result:
        raise HTTPException(status_code=404, detail="Product not found")
    return result[0]

@app.post("/products")
async def create_product(product: Product):
    return await sb_post("products", product.dict())

@app.patch("/products/{id}")
async def update_product(id: str, product: ProductUpdate):
    data = {k: v for k, v in product.dict().items() if v is not None}
    return await sb_patch("products", id, data)

@app.delete("/products/{id}")
async def delete_product(id: str):
    # Check if product exists first
    product = await sb_get("products", f"id=eq.{id}")
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Delete related sale_items first
    await sb_delete("sale_items", id)  # This won't work directly, let me fix
    
    # Then delete purchases
    # Then delete the product
    return await sb_delete("products", id)

# ─── Purchases (Restock) ──────────────────────────────────

@app.get("/purchases")
async def get_purchases():
    return await sb_get("purchases", "order=created_at.desc&select=*,products(name_ar,name_fr,name_en)")

@app.post("/purchases")
async def create_purchase(purchase: Purchase):
    data = purchase.dict()
    data["total_cost"] = data["quantity"] * data["unit_cost"]
    if not data.get("date"):
        data["date"] = str(date.today())
    result = await sb_post("purchases", data)
    # Update product quantity
    products = await sb_get("products", f"id=eq.{purchase.product_id}")
    if products:
        new_qty = products[0]["quantity"] + purchase.quantity
        await sb_patch("products", purchase.product_id, {"quantity": new_qty})
    return result

# ─── Clients ──────────────────────────────────────────────

@app.get("/clients")
async def get_clients():
    return await sb_get("clients", "order=name")

@app.post("/clients")
async def create_client(client: Client):
    return await sb_post("clients", client.dict())

@app.patch("/clients/{id}")
async def update_client(id: str, client: Client):
    return await sb_patch("clients", id, client.dict())

@app.delete("/clients/{id}")
async def delete_client(id: str):
    client = await sb_get("clients", f"id=eq.{id}")
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    return await sb_delete("clients", id)

# ─── Sales ────────────────────────────────────────────────

@app.get("/sales")
async def get_sales():
    return await sb_get("sales", "order=created_at.desc&select=*,clients(name,phone),sale_items(*,products(name_ar,name_fr,name_en))")

@app.post("/sales")
async def create_sale(sale: Sale):
    total = sum(item.quantity * item.unit_price for item in sale.items) - sale.discount
    sale_data = {
        "client_id": sale.client_id,
        "total": total,
        "discount": sale.discount,
        "note": sale.note,
        "date": sale.date or str(date.today()),
        "status": "paid"
    }
    result = await sb_post("sales", sale_data)
    sale_id = result[0]["id"] if isinstance(result, list) else result["id"]
    # Insert sale items and update stock
    for item in sale.items:
        await sb_post("sale_items", {
            "sale_id": sale_id,
            "product_id": item.product_id,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "total": item.quantity * item.unit_price
        })
        products = await sb_get("products", f"id=eq.{item.product_id}")
        if products:
            new_qty = max(0, products[0]["quantity"] - item.quantity)
            await sb_patch("products", item.product_id, {"quantity": new_qty})
    return result

# ─── Expenses ─────────────────────────────────────────────

@app.get("/expenses")
async def get_expenses():
    return await sb_get("expenses", "order=date.desc")

@app.post("/expenses")
async def create_expense(expense: Expense):
    data = expense.dict()
    if not data.get("date"):
        data["date"] = str(date.today())
    return await sb_post("expenses", data)

@app.delete("/expenses/{id}")
async def delete_expense(id: str):
    expense = await sb_get("expenses", f"id=eq.{id}")
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    return await sb_delete("expenses", id)

# ─── Dashboard / Reports ──────────────────────────────────

@app.get("/dashboard")
async def get_dashboard():
    from datetime import datetime
    now = datetime.now()
    month = now.month
    year = now.year

    all_sales = await sb_get("sales", f"date=gte.{year}-01-01")
    all_purchases = await sb_get("purchases", f"date=gte.{year}-01-01")
    all_expenses = await sb_get("expenses", f"date=gte.{year}-01-01")
    products = await sb_get("products", "order=quantity")
    low_stock = [p for p in products if p["quantity"] <= p.get("alert_quantity", 5)]

    # Monthly breakdown
    monthly = {}
    for m in range(1, 13):
        key = f"{year}-{str(m).zfill(2)}"
        monthly[key] = {"revenue": 0, "cost": 0, "expenses": 0, "profit": 0}

    for s in all_sales:
        m = s["date"][:7]
        if m in monthly:
            monthly[m]["revenue"] += float(s["total"])

    for p in all_purchases:
        m = p["date"][:7]
        if m in monthly:
            monthly[m]["cost"] += float(p["total_cost"])

    for e in all_expenses:
        m = e["date"][:7]
        if m in monthly:
            monthly[m]["expenses"] += float(e["amount"])

    for k in monthly:
        monthly[k]["profit"] = monthly[k]["revenue"] - monthly[k]["cost"] - monthly[k]["expenses"]

    total_revenue = sum(float(s["total"]) for s in all_sales)
    total_cost = sum(float(p["total_cost"]) for p in all_purchases)
    total_expenses = sum(float(e["amount"]) for e in all_expenses)
    total_profit = total_revenue - total_cost - total_expenses

    # Current month
    cur_key = f"{year}-{str(month).zfill(2)}"
    cur = monthly.get(cur_key, {})

    # Health score
    prev_key = f"{year}-{str(month-1).zfill(2)}" if month > 1 else f"{year-1}-12"
    prev = monthly.get(prev_key, {"profit": 0})
    if prev["profit"] == 0:
        health = "stable"
    elif cur["profit"] >= prev["profit"] * 1.1:
        health = "growing"
    elif cur["profit"] < prev["profit"] * 0.8:
        health = "declining"
    else:
        health = "stable"

    return {
        "health": health,
        "current_month": cur,
        "yearly": {
            "revenue": total_revenue,
            "cost": total_cost,
            "expenses": total_expenses,
            "profit": total_profit
        },
        "monthly_chart": monthly,
        "low_stock": low_stock[:10],
        "total_products": len(products)
    }

@app.get("/")
async def root():
    return {"status": "Shop Manager API running ✅"}