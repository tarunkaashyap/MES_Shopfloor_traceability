import sqlite3
import pandas as pd
import streamlit as st

DB_NAME = "traceability.db"

st.set_page_config(page_title="MES Shop-Floor Traceability", layout="wide")
st.title("🏭 Shop-Floor Traceability & Interlock Dashboard")
st.caption("OPC UA PLC Simulation → Python MES Interlock Engine → SQLite Genealogy Database")

# Connect to SQLite and load tables
conn = sqlite3.connect(DB_NAME)
parts_df = pd.read_sql_query("SELECT * FROM parts_master ORDER BY last_updated DESC", conn)
logs_df = pd.read_sql_query("SELECT * FROM station_logs ORDER BY id DESC", conn)
conn.close()

# Top KPI Summary Cards
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Parts Tracked", len(parts_df))
col2.metric("Completed (OK)", len(parts_df[parts_df["overall_status"] == "COMPLETED"]))
col3.metric("On Quality Hold", len(parts_df[parts_df["overall_status"] == "QUALITY_HOLD"]))
col4.metric("Total Station Scans", len(logs_df))

st.divider()

# Serial Number Genealogy Search
st.subheader("🔍 Part Genealogy Lookup")
serial_list = ["ALL"] + list(parts_df["serial_number"].unique())
selected_serial = st.selectbox("Select or type a Serial Number to trace:", serial_list)

if selected_serial != "ALL":
    st.write(f"**Master Status for `{selected_serial}`:**")
    st.dataframe(parts_df[parts_df["serial_number"] == selected_serial], use_container_width=True, hide_index=True)

    st.write(f"**Complete Station Audit Trail for `{selected_serial}`:**")
    filtered_logs = logs_df[logs_df["serial_number"] == selected_serial].sort_values(by="id")
    st.dataframe(filtered_logs, use_container_width=True, hide_index=True)
else:
    col_left, col_right = st.columns([1, 2])
    with col_left:
        st.write("**Master Part Status (`parts_master`)**")
        st.dataframe(parts_df, use_container_width=True, hide_index=True)
    with col_right:
        st.write("**Live Station Interlock Logs (`station_logs`)**")
        st.dataframe(logs_df, use_container_width=True, hide_index=True)

if st.button("🔄 Refresh Live Data"):
    st.rerun()
