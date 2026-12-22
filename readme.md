# 🏭 ISA-95 Closed-Loop MES & ERP Orchestration System

An end-to-end **ISA-95 Level 2 → Level 3 → Level 4** manufacturing simulation demonstrating bidirectional **OPC UA** shop-floor interlocking (*Poka-Yoke*), relational unit genealogy, and resilient **MES-to-ERP** reconciliation using the **Transactional Outbox Pattern** and idempotency keys.

---

## 🏗️ ISA-95 System Architecture

```mermaid
flowchart TB
    ERP["<b>Level 4: Simulated ERP / SAP (erp_api.py)</b><br/>FastAPI REST • Production Orders & Idempotent Confirmations"]
    MES["<b>Level 3: Python MES Engine (mes.py)</b><br/>Order Validation • Poka-Yoke Interlocks • Outbox Worker"]
    DB[("<b>SQLite Persistence</b><br/>parts_master • station_logs • erp_outbox")]
    PLC["<b>Level 2: PLC Simulator (sim.py)</b><br/>OPC UA Server • AssemblyLine_01 (Stations 1 → 3)"]
    UI["<b>Orchestration Dashboard (dashboard.py)</b><br/>Live ERP KPIs • Unit Genealogy • Outbox Monitor"]

    ERP -- "1. GET Production Order (PO-2026-100)" --> MES
    PLC -- "2. OPC UA Scan + Test Result" --> MES
    MES -- "3. ACCEPTED / BLOCKED / QUARANTINED" --> PLC
    MES -- "4. Atomic Genealogy + Outbox Write" --> DB
    DB -- "5. POST Idempotent Yield / Scrap" --> ERP
    DB -- "6. Query Live State" --> UI
```

---

## ✨ Key Capabilities

* **ISA-95 Level 4 → Level 3 Order Dispatch (`FastAPI`):** The MES fetches active production schedules (`PO-2026-100`, Material `ECU-CTRL-V2`) via REST API and blocks shop-floor execution unless a `RELEASED` ERP order is active.
* **Bidirectional OPC UA Interlocking (`asyncua`):** Simulates a 3-station assembly line publishing barcode scans and test results over OPC UA while receiving real-time `ACCEPTED`, `QUARANTINED`, or `BLOCKED` control signals back from the MES.
* **Transactional Outbox & Idempotent ERP Sync:** Writes yield (`GOODS_RECEIPT`) and scrap (`SCRAP_CONFIRMATION`) events into a local `erp_outbox` table within the same database transaction as genealogy updates—guaranteeing zero lost messages during ERP downtime and preventing duplicate inventory postings via composite idempotency keys (`OrderID_Serial_Event`).
* **Full Unit Genealogy & Live Dashboard (`Streamlit`):** Displays live Level 4 ERP order progress alongside Level 3 unit genealogy, append-only audit logs, and outbox sync states.

---

## 🛠️ Tech Stack

| ISA-95 Layer | Technology | Role |
| :--- | :--- | :--- |
| **Level 4 (Enterprise / ERP)** | FastAPI, Pydantic, SQLite | Production order dispatch & idempotent confirmation API |
| **Level 3 (MES Operations)** | Python 3, `asyncio`, SQLite | Routing rules, quality holds, genealogy & outbox worker |
| **Level 2 (Shop-Floor Control)** | OPC UA (`asyncua`) | Bidirectional PLC ↔ MES tag exchange |
| **Visualization** | Streamlit, Pandas, Requests | Real-time ERP/MES KPIs & serial number lookup |

---

## 🚀 How to Run Locally

1. **Install dependencies:**
   ```bash
   pip install asyncua fastapi uvicorn requests streamlit pandas
   ```
2. **Start Level 4 ERP Server (Terminal 1):**
   ```bash
   python erp_api.py
   ```
3. **Start Level 2 PLC OPC UA Simulator (Terminal 2):**
   ```bash
   python sim.py
   ```
4. **Start Level 3 MES Engine within 5 seconds (Terminal 3):**
   ```bash
   python mes.py
   ```
5. **Launch the Orchestration Dashboard (Terminal 4):**
   ```bash
   streamlit run dashboard.py
   ```
