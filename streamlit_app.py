"""
Streamlit UI – Document Parser MVP

Run with:
    streamlit run streamlit_app.py
"""
from __future__ import annotations

import json
import time

import requests
import streamlit as st

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

API_URL = "http://localhost:8000/parse"

# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Document Parser MVP",
    page_icon="📄",
    layout="centered",
)

st.title("📄 Document Parser MVP")
st.caption("Powered by Gemini 1.5 Flash + FastAPI + BigQuery")

# ---------------------------------------------------------------------------
# File uploader
# ---------------------------------------------------------------------------

uploaded_file = st.file_uploader(
    "Upload a document",
    type=["pdf", "txt"],
    help="Supported formats: PDF, TXT",
)

if uploaded_file is not None:
    st.write(f"**File:** `{uploaded_file.name}` ({uploaded_file.size:,} bytes)")

    if st.button("🔍 Parse document", type="primary"):
        with st.spinner("Sending to parser…"):
            t0 = time.perf_counter()
            try:
                response = requests.post(
                    API_URL,
                    files={"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)},
                    timeout=120,
                )
                elapsed_client = (time.perf_counter() - t0) * 1000
                response.raise_for_status()
                data = response.json()
            except requests.ConnectionError:
                st.error("❌ Could not connect to the FastAPI backend. Is it running on localhost:8000?")
                st.stop()
            except requests.HTTPError as exc:
                st.error(f"❌ Server error: {exc}")
                try:
                    st.json(response.json())
                except Exception:
                    st.text(response.text)
                st.stop()
            except Exception as exc:
                st.error(f"❌ Unexpected error: {exc}")
                st.stop()

        # ----------------------------------------------------------------
        # Results
        # ----------------------------------------------------------------

        status = data.get("status", "UNKNOWN")
        if status == "SUCCESS":
            st.success("✅ Parsing successful")
        else:
            st.error(f"⚠️ Parsing error: {data.get('error_message', 'unknown')}")

        # Metrics
        col1, col2, col3 = st.columns(3)
        col1.metric("Latency (server)", f"{data.get('latency_ms', 0):.0f} ms")
        col2.metric("Prompt tokens",   data.get("prompt_tokens",  "–"))
        col3.metric("Output tokens",   data.get("output_tokens",  "–"))

        # Parsed JSON
        if data.get("parsed_data"):
            st.subheader("Extracted data")
            st.json(data["parsed_data"])

            # Line items table
            line_items = data["parsed_data"].get("line_items", [])
            if line_items:
                st.subheader("Line items")
                st.dataframe(line_items, use_container_width=True)
        else:
            st.warning("No structured data returned.")
