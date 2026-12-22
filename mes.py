import asyncio
import sqlite3
import requests
from datetime import datetime
from asyncua import Client

DB_NAME = "traceability.db"
ERP_BASE_URL = "http://localhost:8000/api/isa95"
ACTIVE_ORDER_ID = "PO-2026-100"

def init_database():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # 1. Master Part Genealogy (Linked to ISA-95 Production Order)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS parts_master (
            serial_number TEXT PRIMARY KEY,
            order_id TEXT,
            material_id TEXT,
            current_station INTEGER,
            overall_status TEXT,
            last_updated TEXT
        )
    """)

    # 2. Append-Only Shop-Floor Audit Log
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS station_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            order_id TEXT,
            serial_number TEXT,
            station INTEGER,
            machine_result TEXT,
            mes_decision TEXT,
            reason TEXT
        )
    """)

    # 3. Transactional Outbox Table (Guarantees reliable, idempotent ERP sync)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS erp_outbox (
            idempotency_key TEXT PRIMARY KEY,
            order_id TEXT,
            serial_number TEXT,
            work_center TEXT,
            event_type TEXT,
            sync_status TEXT DEFAULT 'PENDING',
            created_at TEXT
        )
    """)

    conn.commit()
    conn.close()

def fetch_active_erp_order(order_id):
    """Level 4 -> Level 3: Fetches Production Schedule from ERP."""
    try:
        res = requests.get(f"{ERP_BASE_URL}/orders/{order_id}", timeout=2)
        if res.status_code == 200 and "order_id" in res.json():
            return res.json()
    except Exception:
        pass
    return None

def queue_erp_outbox(cursor, order_id, serial, event_type, now):
    """Writes confirmation to local Outbox table inside the same DB transaction."""
    idem_key = f"{order_id}_{serial}_{event_type}"
    cursor.execute("""
        INSERT OR IGNORE INTO erp_outbox (idempotency_key, order_id, serial_number, work_center, event_type, sync_status, created_at)
        VALUES (?, ?, ?, 'AssemblyLine_01', ?, 'PENDING', ?)
    """, (idem_key, order_id, serial, event_type, now))

def flush_erp_outbox():
    """Background worker: Pushes PENDING outbox events to ERP with idempotency keys."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT idempotency_key, order_id, serial_number, work_center, event_type FROM erp_outbox WHERE sync_status = 'PENDING'")
    pending = cursor.fetchall()

    for idem_key, order_id, serial, work_center, event_type in pending:
        payload = {
            "idempotency_key": idem_key,
            "order_id": order_id,
            "serial_number": serial,
            "work_center": work_center,
            "event_type": event_type
        }
        try:
            res = requests.post(f"{ERP_BASE_URL}/confirmations", json=payload, timeout=2)
            if res.status_code == 200:
                cursor.execute("UPDATE erp_outbox SET sync_status = 'SYNCED' WHERE idempotency_key = ?", (idem_key,))
                print(f"   >>> [ERP OUTBOX SYNCED] {event_type} for {serial} (Key: {idem_key})")
        except Exception:
            print(f"   >>> [ERP OFFLINE] Kept {idem_key} safely in Outbox for retry.")

    conn.commit()
    conn.close()

def evaluate_interlock(serial, station, machine_result, active_order):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    order_id = active_order["order_id"] if active_order else "NO_ORDER"
    material_id = active_order["material_id"] if active_order else "UNKNOWN"

    cursor.execute("SELECT current_station, overall_status FROM parts_master WHERE serial_number = ?", (serial,))
    record = cursor.fetchone()

    mes_decision = "ACCEPTED"
    reason = "OK - Validated against ISA-95 Order & Routing"

    # Rule 0: Must have a RELEASED ERP Production Order
    if not active_order or active_order.get("status") != "RELEASED":
        mes_decision = "BLOCKED"
        reason = "ISA-95 Order Error: No RELEASED ERP Production Order active"

    # Rule 1: First scan of a serial number
    elif record is None:
        if station != 1:
            mes_decision = "BLOCKED"
            reason = f"Routing Error: Skipped Station 1 (Arrived directly at Station {station})"
            cursor.execute("INSERT INTO parts_master VALUES (?, ?, ?, ?, ?, ?)", (serial, order_id, material_id, 0, "QUALITY_HOLD", now))
            queue_erp_outbox(cursor, order_id, serial, "SCRAP_CONFIRMATION", now)
        elif machine_result == "FAIL":
            mes_decision = "QUARANTINED"
            reason = "Quality Fail at Station 1 -> Placed on QUALITY_HOLD"
            cursor.execute("INSERT INTO parts_master VALUES (?, ?, ?, ?, ?, ?)", (serial, order_id, material_id, 1, "QUALITY_HOLD", now))
            queue_erp_outbox(cursor, order_id, serial, "SCRAP_CONFIRMATION", now)
        else:
            cursor.execute("INSERT INTO parts_master VALUES (?, ?, ?, ?, ?, ?)", (serial, order_id, material_id, 1, "IN_PROGRESS", now))

    # Rule 2: Returning serial number
    else:
        last_station, current_status = record
        if current_status == "QUALITY_HOLD":
            mes_decision = "BLOCKED"
            reason = "Interlock Active: Part is already on QUALITY_HOLD"
        elif station != last_station + 1:
            mes_decision = "BLOCKED"
            reason = f"Sequence Error: Expected Station {last_station + 1}, got Station {station}"
            cursor.execute("UPDATE parts_master SET overall_status = ?, last_updated = ? WHERE serial_number = ?", ("QUALITY_HOLD", now, serial))
            queue_erp_outbox(cursor, order_id, serial, "SCRAP_CONFIRMATION", now)
        elif machine_result == "FAIL":
            mes_decision = "QUARANTINED"
            reason = f"Test Failed at Station {station} -> Placed on QUALITY_HOLD"
            cursor.execute("UPDATE parts_master SET current_station = ?, overall_status = ?, last_updated = ? WHERE serial_number = ?", (station, "QUALITY_HOLD", now, serial))
            queue_erp_outbox(cursor, order_id, serial, "SCRAP_CONFIRMATION", now)
        else:
            new_status = "COMPLETED" if station == 3 else "IN_PROGRESS"
            cursor.execute("UPDATE parts_master SET current_station = ?, overall_status = ?, last_updated = ? WHERE serial_number = ?", (station, new_status, now, serial))
            if new_status == "COMPLETED":
                queue_erp_outbox(cursor, order_id, serial, "GOODS_RECEIPT", now)

    cursor.execute("""
        INSERT INTO station_logs (timestamp, order_id, serial_number, station, machine_result, mes_decision, reason)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (now, order_id, serial, station, machine_result, mes_decision, reason))

    conn.commit()
    conn.close()
    return mes_decision, reason

async def main():
    init_database()
    active_order = fetch_active_erp_order(ACTIVE_ORDER_ID)
    if active_order:
        print(f"[ISA-95 LEVEL 4 -> 3] Loaded ERP Order: {active_order['order_id']} | Material: {active_order['material_id']} | Target: {active_order['target_qty']}")
    else:
        print("[WARNING] Could not reach ERP server on port 8000. All parts will be BLOCKED until ERP is online!")

    url = "opc.tcp://localhost:4840/freeopcua/server/"
    async with Client(url=url) as client:
        idx = await client.get_namespace_index("http://emden-mes-project.local")

        serial_node = await client.nodes.root.get_child(["0:Objects", f"{idx}:AssemblyLine_01", f"{idx}:CurrentSerialNumber"])
        station_node = await client.nodes.root.get_child(["0:Objects", f"{idx}:AssemblyLine_01", f"{idx}:CurrentStation"])
        status_node = await client.nodes.root.get_child(["0:Objects", f"{idx}:AssemblyLine_01", f"{idx}:TestResult"])
        trigger_node = await client.nodes.root.get_child(["0:Objects", f"{idx}:AssemblyLine_01", f"{idx}:ScanTrigger"])
        feedback_node = await client.nodes.root.get_child(["0:Objects", f"{idx}:AssemblyLine_01", f"{idx}:InterlockFeedback"])

        print("Connected to Shop-Floor PLC! Monitoring scans...\n")
        last_trigger = 0

        while True:
            current_trigger = await trigger_node.read_value()
            if current_trigger != last_trigger and current_trigger > 0:
                serial = await serial_node.read_value()
                station = await station_node.read_value()
                result = await status_node.read_value()

                decision, reason = evaluate_interlock(serial, station, result, active_order)
                await feedback_node.write_value(decision)

                print(f"[MES Scan #{current_trigger}] {serial} @ Station {station} ({result}) -> '{decision}' | {reason}")
                flush_erp_outbox()
                last_trigger = current_trigger

            await asyncio.sleep(0.3)

if __name__ == "__main__":
    asyncio.run(main())
