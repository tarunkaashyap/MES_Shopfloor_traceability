# 🏭 Shop-Floor Traceability & MES Interlocking System (OPC UA + Python + SQL)

A closed-loop **Manufacturing Execution System (MES)** simulation demonstrating real-time shop-floor traceability, bidirectional **OPC UA handshaking**, and automated station interlocking (*Poka-Yoke*).

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    PLC["<b>PLC Simulator (sim.py)</b><br/>OPC UA Server<br/>Stations 1 → 2 → 3"]
    MES["<b>Python MES Engine (mes.py)</b><br/>OPC UA Client<br/>Routing & Interlock Rules"]
    DB[("<b>SQLite Database</b><br/>parts_master<br/>station_logs")]
    UI["<b>Streamlit Dashboard (dashboard.py)</b><br/>Live KPIs & Serial Lookup"]

    PLC -- "1. Serial Scan + Test Result" --> MES
    MES -- "2. ACCEPTED / BLOCKED / QUARANTINED" --> PLC
    MES -- "3. Genealogy & Audit Logs" --> DB
    DB -- "4. Query History" --> UI
```

---

## ✨ Key Features

* **Bidirectional OPC UA Handshaking:** Simulates a 3-station assembly line publishing barcode scans and test results over OPC UA (`asyncua`), while receiving live `ACCEPTED`, `QUARANTINED`, or `BLOCKED` feedback commands back from the MES.
* **Automated Station Interlocking (*Poka-Yoke*):** Enforces strict sequential routing (**Station 1 → Station 2 → Station 3**) and automatically locks downstream stations if a unit skips a step or enters `QUALITY_HOLD`.
* **Complete Part Genealogy & Audit Trail:** Persists current unit status (`parts_master`) and timestamped scan decisions (`station_logs`) in a relational SQLite database.
* **Interactive Traceability UI:** Provides a Streamlit web dashboard displaying live production KPIs and full audit histories per serial number (`SN-1001`, `SN-1002`, `SN-1003`).

---

## 🛠️ Tech Stack

| Layer | Technology | Role |
| :--- | :--- | :--- |
| **Shop-Floor Communication** | OPC UA (`asyncua`) | Bidirectional PLC ↔ MES tag exchange |
| **MES Core & Logic** | Python 3, `asyncio` | Routing validation, quality holds, and event loop |
| **Data Persistence** | SQLite (`sqlite3`) | Relational genealogy and audit trail storage |
| **Visualization** | Streamlit, Pandas | Live shop-floor KPIs and serial genealogy search |

---

## 📂 Project Structure

```text
MES_Shopfloor_traceability/
├── sim.py           # Simulated shop-floor PLC hosting the OPC UA server
├── mes.py           # Core MES client enforcing routing & interlock rules
├── dashboard.py     # Streamlit dashboard for live serial number lookup
└── README.md        # Project documentation and architecture
```

---

## 🚀 How to Run Locally

1. **Install the required Python libraries:**
   ```bash
   pip install asyncua streamlit pandas
   ```

2. **Start the simulated PLC OPC UA server (Terminal 1):**
   ```bash
   python sim.py
   ```

3. **Start the MES Interlock Engine within 5 seconds (Terminal 2):**
   ```bash
   python mes.py
   ```

4. **Launch the Traceability Dashboard (Terminal 3):**
   ```bash
   streamlit run dashboard.py
   ```

---

## 🧪 Simulated Test Scenarios

* **`SN-1001` (Happy Path):** Passes Stations 1, 2, and 3 sequentially → Status marked **`COMPLETED`**.
* **`SN-1002` (Quality Hold Interlock):** Passes Station 1, fails torque test at Station 2 (`QUARANTINED`), and gets physically **`BLOCKED`** when attempting to enter Station 3.
* **`SN-1003` (Routing Interlock):** Skips Station 1 and arrives directly at Station 2 → Immediately **`BLOCKED`** and placed on **`QUALITY_HOLD`**.
