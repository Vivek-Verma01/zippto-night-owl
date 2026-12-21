"""Streamlit entry point for the interactive Zippto dashboard."""
from pathlib import Path
import streamlit as st
from streamlit.components.v1 import html

st.set_page_config(page_title="Zippto | Night Owl",page_icon="🌙",layout="wide")
st.markdown(
    "<style>.block-container{max-width:1500px;padding-top:.6rem;padding-bottom:.2rem}"
    "iframe{border:0;}</style>",unsafe_allow_html=True
)
dashboard = Path(__file__).resolve().parent / "dashboard" / "zippto_dashboard.html"
if not dashboard.exists():
    st.error("Dashboard file missing. Run python src/build_dashboard.py after the analysis.")
else:
    html(dashboard.read_text(encoding="utf-8"),height=1450,scrolling=True)
