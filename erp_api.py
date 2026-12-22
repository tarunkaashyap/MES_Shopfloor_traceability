import sqlite3
from datetime import datetime
from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn

app = FastAPI(title="ISA-95 Level 4 Simulated ERP (SAP Interface)")
ERP_DB = "erp_system.db"

def init_erp_db():
    conn = sqlite3.connect(ERP_DB)
    cursor = conn.cursor()

    # Level 4 Production Orders Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS erp_production_orders (
            order_id TEXT PRIMARY KEY,
            material_id TEXT,
            target_qty INTEGER,
            good_qty INTEGER DEFAULT 0,
            scrap_qty INTEGER DEFAULT 0,
            status TEXT
        )
    """)

    # Idempotency Log Table (Prevents duplicate Goods Receipt / Scrap postings)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS erp_processed_events (
            idempotency_key TEXT PRIMARY KEY,
            order_id TEXT,
            serial_number TEXT,
            event_type TEXT,
            processed_at TEXT
        )
    """)

    # Seed one active ISA-95 Production Order if not present
    cursor.execute("""
        INSERT OR IGNORE INTO erp_production_orders (order_id, material_id, target_qty, good_qty, scrap_qty, status)
        VALUES ('PO-2026-100', 'ECU-CTRL-V2', 10, 0, 0, 'RELEASED')
    """)
    conn.commit()
    conn.close()

class ProductionConfirmation(BaseModel):
    idempotency_key: str
    order_id: str
    serial_number: str
    work_center: str
    event_type: str  # "GOODS_RECEIPT" or "SCRAP_CONFIRMATION"

@app.on_event("startup")
def startup_event():
    init_erp_db()
    print("ISA-95 Level 4 ERP Server running. Active Order: PO-2026-100 (Material: ECU-CTRL-V2)")

@app.get("/api/isa95/orders/{order_id}")
def get_production_order(order_id: str):
    """Level 4 -> Level 3: MES fetches active Production Schedule from ERP."""
    conn = sqlite3.connect(ERP_DB)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM erp_production_orders WHERE order_id = ?", (order_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return {"error": "Order not found"}
    return {
        "order_id": row[0],
        "material_id": row[1],
        "target_qty": row[2],
        "good_qty": row[3],
        "scrap_qty": row[4],
        "status": row[5]
    }

@app.post("/api/isa95/confirmations")
def receive_mes_confirmation(payload: ProductionConfirmation):
    """Level 3 -> Level 4: Idempotent endpoint receiving Yield/Scrap from MES."""
    conn = sqlite3.connect(ERP_DB)
    cursor = conn.cursor()

    # Idempotency Check: Has this exact event already been posted?
    cursor.execute("SELECT 1 FROM erp_processed_events WHERE idempotency_key = ?", (payload.idempotency_key,))
    if cursor.fetchone():
        conn.close()
        return {"status": "DUPLICATE_IGNORED", "idempotency_key": payload.idempotency_key}

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        "INSERT INTO erp_processed_events VALUES (?, ?, ?, ?, ?)",
        (payload.idempotency_key, payload.order_id, payload.serial_number, payload.event_type, now)
    )

    if payload.event_type == "GOODS_RECEIPT":
        cursor.execute("UPDATE erp_production_orders SET good_qty = good_qty + 1 WHERE order_id = ?", (payload.order_id,))
    elif payload.event_type == "SCRAP_CONFIRMATION":
        cursor.execute("UPDATE erp_production_orders SET scrap_qty = scrap_qty + 1 WHERE order_id = ?", (payload.order_id,))

    conn.commit()
    conn.close()
    print(f"[ERP POSTED] {payload.event_type} | Order: {payload.order_id} | Serial: {payload.serial_number} | Key: {payload.idempotency_key}")
    return {"status": "POSTED_TO_ERP", "idempotency_key": payload.idempotency_key}

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
