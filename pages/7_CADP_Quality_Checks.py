import streamlit as st

st.set_page_config(page_title="CADP — Quality Checks", layout="wide")

st.markdown("""
<style>
.stButton>button { width: 100%; height: 45px; border-radius: 8px; font-size: 15px; }
</style>
""", unsafe_allow_html=True)

_qc_origin = st.session_state.get("cadp_qc_origin", "cadp_full")

nav_l, _, nav_r = st.columns([1, 4, 1.5])
with nav_l:
    if st.button("← Back"):
        if _qc_origin == "cadp_full":
            st.switch_page("pages/cadp_flow.py")
        else:
            st.session_state.home_screen = "specific"
            st.switch_page("app.py")
with nav_r:
    if _qc_origin == "cadp_full":
        if st.button("Back to CADP Flow", type="primary"):
            st.switch_page("pages/cadp_flow.py")

st.title("CADP — Quality Checks")
st.markdown("---")

st.info("""
**Coming Soon**

Define data quality rules and validation checks for your **consumer-aligned** data product.

Planned features:
- Rule builder (not-null, uniqueness, range checks, regex patterns)
- Dimension and measure-level checks linked to your Semantic Model
- YAML output compatible with the DataOS Quality Check spec
""")

st.caption("Planned for a future release.")