import sqlite3
import requests
import pandas as pd
import streamlit as st

DB_NAME = "traceability.db"
ERP_ORDER_URL = "http://localhost:8000/api/isa95/orders/PO-2026-100"

st.set_page_config(page_title="ISA-95 MES & ERP Integration", layout="wide")
st.title("🏭 ISA-95 Closed-Loop MES & ERP Orchestration Dashboard")
st.caption("Level 2 PLC (OPC UA) ⇄ Level 3 MES (Python + Outbox SQL) ⇄ Level 4 ERP (FastAPI REST)")

# Top Section: Live Level 4 ERP Production Order Status
st.subheader("📦 Level 4 ERP Production Order (`PO-2026-100`)")
try:
    erp_data = requests.get(ERP_ORDER_URL, timeout=1).json()
    e1, e2, e3, e4, e5 = st.columns(5)
    e1.metric("Order ID", erp_data["order_id"])
    e2.metric("Material", erp_data["material_id"])
    e3.metric("Target Qty", erp_data["target_qty"])
    e4.metric("ERP Good Receipt", erp_data["good_qty"])
    e5.metric("ERP Scrap Posted", erp_data["scrap_qty"])
except Exception:
    st.warning("ERP API (port 8000) not currently reachable — showing local MES database only.")

st.divider()

# Load Level 3 MES Tables
conn = sqlite3.connect(DB_NAME)
parts_df = pd.read_sql_query("SELECT * FROM parts_master ORDER BY last_updated DESC", conn)
logs_df = pd.read_sql_query("SELECT * FROM station_logs ORDER BY id DESC", conn)
outbox_df = pd.read_sql_query("SELECT * FROM erp_outbox ORDER BY created_at DESC", conn)
conn.close()

# Serial Lookup & Genealogy
st.subheader("🔍 Level 3 Unit Genealogy & Outbox Sync")
serial_list = ["ALL"] + list(parts_df["serial_number"].unique())
selected_serial = st.selectbox("Filter by Serial Number:", serial_list)

if selected_serial != "ALL":
    st.write(f"**Part Master (`{selected_serial}`):**")
    st.dataframe(parts_df[parts_df["serial_number"] == selected_serial], use_container_width=True, hide_index=True)
    st.write(f"**Station Audit Log (`{selected_serial}`):**")
    st.dataframe(logs_df[logs_df["serial_number"] == selected_serial].sort_values(by="id"), use_container_width=True, hide_index=True)
else:
    c1, c2 = st.columns(2)
    with c1:
        st.write("**Master Part Genealogy (`parts_master`)**")
        st.dataframe(parts_df, use_container_width=True, hide_index=True)
    with c2:
        st.write("**Transactional ERP Outbox (`erp_outbox`)**")
        st.dataframe(outbox_df, use_container_width=True, hide_index=True)

    st.write("**Append-Only Shop-Floor Audit Trail (`station_logs`)**")
    st.dataframe(logs_df, use_container_width=True, hide_index=True)

if st.button("🔄 Refresh ISA-95 Data"):
    st.rerun()
