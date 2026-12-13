import asyncio
import sqlite3
from datetime import datetime
from asyncua import Client

DB_NAME = "traceability.db"

def init_database():
    """Creates SQLite tables for Master Genealogy and Audit Logs."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS parts_master (
            serial_number TEXT PRIMARY KEY,
            current_station INTEGER,
            overall_status TEXT,
            last_updated TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS station_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            serial_number TEXT,
            station INTEGER,
            machine_result TEXT,
            mes_decision TEXT,
            reason TEXT
        )
    """)

    conn.commit()
    conn.close()

def evaluate_interlock(serial, station, machine_result):
    """Validates station routing and quality status against SQLite history."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("SELECT current_station, overall_status FROM parts_master WHERE serial_number = ?", (serial,))
    record = cursor.fetchone()

    mes_decision = "ACCEPTED"
    reason = "OK - Process step validated"

    if record is None:
        if station != 1:
            mes_decision = "BLOCKED"
            reason = f"Routing Error: Skipped Station 1 (Arrived directly at Station {station})"
            cursor.execute("INSERT INTO parts_master VALUES (?, ?, ?, ?)", (serial, 0, "QUALITY_HOLD", now))
        elif machine_result == "FAIL":
            mes_decision = "QUARANTINED"
            reason = "Quality Fail at Station 1"
            cursor.execute("INSERT INTO parts_master VALUES (?, ?, ?, ?)", (serial, 1, "QUALITY_HOLD", now))
        else:
            cursor.execute("INSERT INTO parts_master VALUES (?, ?, ?, ?)", (serial, 1, "IN_PROGRESS", now))
    else:
        last_station, current_status = record

        if current_status == "QUALITY_HOLD":
            mes_decision = "BLOCKED"
            reason = "Interlock Active: Part is already on QUALITY_HOLD"
        elif station != last_station + 1:
            mes_decision = "BLOCKED"
            reason = f"Sequence Error: Expected Station {last_station + 1}, got Station {station}"
            cursor.execute("UPDATE parts_master SET overall_status = ?, last_updated = ? WHERE serial_number = ?", ("QUALITY_HOLD", now, serial))
        elif machine_result == "FAIL":
            mes_decision = "QUARANTINED"
            reason = f"Test Failed at Station {station} -> Placed on QUALITY_HOLD"
            cursor.execute("UPDATE parts_master SET current_station = ?, overall_status = ?, last_updated = ? WHERE serial_number = ?", (station, "QUALITY_HOLD", now, serial))
        else:
            new_status = "COMPLETED" if station == 3 else "IN_PROGRESS"
            cursor.execute("UPDATE parts_master SET current_station = ?, overall_status = ?, last_updated = ? WHERE serial_number = ?", (station, new_status, now, serial))

    cursor.execute("""
        INSERT INTO station_logs (timestamp, serial_number, station, machine_result, mes_decision, reason)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (now, serial, station, machine_result, mes_decision, reason))

    conn.commit()
    conn.close()
    return mes_decision, reason

async def main():
    init_database()
    url = "opc.tcp://localhost:4840/freeopcua/server/"
    print("MES Engine initialized. Connecting to Shop-Floor OPC UA Server...")

    async with Client(url=url) as client:
        idx = await client.get_namespace_index("http://emden-mes-project.local")

        serial_node = await client.nodes.root.get_child(["0:Objects", f"{idx}:AssemblyLine_01", f"{idx}:CurrentSerialNumber"])
        station_node = await client.nodes.root.get_child(["0:Objects", f"{idx}:AssemblyLine_01", f"{idx}:CurrentStation"])
        status_node = await client.nodes.root.get_child(["0:Objects", f"{idx}:AssemblyLine_01", f"{idx}:TestResult"])
        trigger_node = await client.nodes.root.get_child(["0:Objects", f"{idx}:AssemblyLine_01", f"{idx}:ScanTrigger"])
        feedback_node = await client.nodes.root.get_child(["0:Objects", f"{idx}:AssemblyLine_01", f"{idx}:InterlockFeedback"])

        print("Connected! Monitoring live shop-floor scans...\n")
        last_trigger = 0

        while True:
            current_trigger = await trigger_node.read_value()
            if current_trigger != last_trigger and current_trigger > 0:
                serial = await serial_node.read_value()
                station = await station_node.read_value()
                result = await status_node.read_value()

                decision, reason = evaluate_interlock(serial, station, result)

                # Write MES Interlock decision BACK to the PLC
                await feedback_node.write_value(decision)

                print(f"[MES Scan #{current_trigger}] {serial} @ Station {station} ({result}) -> Sent '{decision}' to PLC | {reason}")
                last_trigger = current_trigger

            await asyncio.sleep(0.3)

if __name__ == "__main__":
    asyncio.run(main())
