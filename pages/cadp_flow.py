import streamlit as st

st.set_page_config(page_title="CADP — Full Data Product", layout="wide")

st.markdown("""
<style>
.stButton>button { width: 100%; height: 42px; border-radius: 8px; font-size: 14px; }
.step-card { padding: 20px; border-radius: 12px; margin-bottom: 4px; }
.step-card.complete { background-color: #064e3b; border: 1px solid #059669; }
.step-card.current  { background-color: #1e3a5f; border: 1px solid #3b82f6; }
.step-card.pending  { background-color: #1f2937; border: 1px solid #374151; }
.step-card.locked   { background-color: #111827; border: 1px solid #1f2937; opacity: 0.5; }
.step-card.skipped  { background-color: #292524; border: 1px solid #78350f; }
.step-card h4 { margin: 0 0 4px 0; font-size: 15px; color: white; }
.step-card p  { margin: 0; font-size: 13px; color: #9ca3af; }
.step-badge { display: inline-block; font-size: 11px; font-weight: 600;
    padding: 2px 8px; border-radius: 10px; margin-bottom: 8px; }
.b-complete { background: #059669; color: white; }
.b-current  { background: #3b82f6; color: white; }
.b-pending  { background: #4b5563; color: white; }
.b-locked   { background: #374151; color: #9ca3af; }
.b-skipped  { background: #78350f; color: white; }
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────────────────────
# STATE INIT
# ─────────────────────────────────────────────────────────────────────────────
STEPS = {
    1: {"label": "Depot",          "optional": False},
    2: {"label": "Semantic Model", "optional": False},
    3: {"label": "Quality Checks", "optional": True},
    4: {"label": "Flare Job",      "optional": True},
    5: {"label": "DP Deployment",  "optional": False},
}

if "cadp_completed_steps" not in st.session_state:
    st.session_state.cadp_completed_steps = set()
if "cadp_skipped_steps" not in st.session_state:
    st.session_state.cadp_skipped_steps = set()

completed = st.session_state.cadp_completed_steps
skipped   = st.session_state.cadp_skipped_steps

# ─────────────────────────────────────────────────────────────────────────────
# NAVIGATION HELPER
# ─────────────────────────────────────────────────────────────────────────────
def go_to_step(n):
    if n == 1:
        st.session_state["depot_origin"] = "cadp_full"
        st.switch_page("pages/6_Depot.py")
    elif n == 2:
        st.session_state["sm_mode"]   = "bundle"
        st.session_state["sm_origin"] = "cadp_full"
        st.session_state.pop("semantic_section", None)
        st.switch_page("pages/1_CADP.py")
    elif n == 3:
        st.session_state["cadp_qc_origin"] = "cadp_full"
        st.switch_page("pages/7_CADP_Quality_Checks.py")
    elif n == 4:
        st.session_state["flare_origin"] = "cadp_full"
        st.switch_page("pages/8_CADP_Flare.py")
    elif n == 5:
        st.session_state["dp_origin"] = "cadp_full"
        st.session_state.pop("dp_step", None)
        st.switch_page("pages/9_CADP_DP_Deployment.py")

def is_unlocked(n):
    return True  # All steps always accessible during testing

# ─────────────────────────────────────────────────────────────────────────────
# HEADER
# ─────────────────────────────────────────────────────────────────────────────
st.title("CADP — Full Data Product")

nav_l, _, nav_r = st.columns([1, 4, 1.5])
with nav_l:
    if st.button("← Back to Home"):
        st.session_state.home_screen = "full_dp"
        st.switch_page("app.py")
with nav_r:
    if st.button("Start Over"):
        for k in ["cadp_completed_steps", "cadp_skipped_steps",
                  "cadp_depot_name", "cadp_lens_name"]:
            st.session_state.pop(k, None)
        st.rerun()

st.divider()

done_count = len(completed) + len(skipped)
st.progress(done_count / 5, text=f"{done_count} of 5 steps done")
st.markdown(" ")

# ─────────────────────────────────────────────────────────────────────────────
# STEP CARDS
# ─────────────────────────────────────────────────────────────────────────────
for n, info in STEPS.items():
    is_done     = n in completed
    is_skipped  = n in skipped
    is_optional = info["optional"]
    unlocked    = is_unlocked(n)

    if is_done:
        card_cls, badge_cls, badge_txt = "complete", "b-complete", "Complete"
    elif is_skipped:
        card_cls, badge_cls, badge_txt = "skipped",  "b-skipped",  "Skipped"
    elif not unlocked:
        card_cls, badge_cls, badge_txt = "locked",   "b-locked",   "Locked"
    elif is_optional:
        card_cls, badge_cls, badge_txt = "pending",  "b-pending",  "Optional"
    else:
        card_cls, badge_cls, badge_txt = "current",  "b-current",  "Pending"

    opt_note  = " — optional" if is_optional else ""
    info_line = ""
    if n == 1 and st.session_state.get("cadp_depot_name"):
        info_line = f"Depot: {st.session_state.cadp_depot_name}"
    elif n == 2 and st.session_state.get("cadp_lens_name"):
        info_line = f"Lens: {st.session_state.cadp_lens_name}"

    col_card, col_btn = st.columns([4, 1])
    with col_card:
        st.markdown(f"""
            <div class="step-card {card_cls}">
                <span class="step-badge {badge_cls}">{badge_txt}</span>
                <h4>Step {n} — {info['label']}{opt_note}</h4>
                {"<p>" + info_line + "</p>" if info_line else ""}
            </div>
        """, unsafe_allow_html=True)

    with col_btn:
        st.markdown("<br>", unsafe_allow_html=True)
        if is_done:
            if st.button("Edit", key=f"edit_{n}"):
                go_to_step(n)
        elif is_skipped:
            if st.button("Do it", key=f"doit_{n}"):
                st.session_state.cadp_skipped_steps.discard(n)
                st.rerun()
        elif unlocked:
            if st.button("Start" if not is_done else "Edit",
                         key=f"start_{n}",
                         type="primary" if badge_txt in ("Pending", "Optional") else "secondary"):
                go_to_step(n)
            if is_optional:
                if st.button("Skip", key=f"skip_{n}"):
                    st.session_state.cadp_skipped_steps.add(n)
                    st.rerun()
        else:
            st.button("Locked", key=f"locked_{n}", disabled=True)

    st.markdown(" ")

# ─────────────────────────────────────────────────────────────────────────────
# ALL DONE — Full CADP Download
# ─────────────────────────────────────────────────────────────────────────────
mandatory_done = all(
    n in completed for n, info in STEPS.items() if not info["optional"]
)
if mandatory_done:
    st.success("All mandatory steps complete. Your CADP data product files are ready.")
    st.markdown(" ")

    # ── Collect all generated files from session state ────────────────────────
    import zipfile, io

    depot_name  = st.session_state.get("depot_base_name", "depot")
    lens_name   = st.session_state.get("bundle_lens_name", st.session_state.get("cadp_lens_name", "lens"))
    bundle_name = st.session_state.get("dp_bundle_name", "bundle")
    spec_name   = st.session_state.get("dp_spec_name", "spec")
    flare_name  = st.session_state.get("flare_job_name_for_file", "flare-job")

    files = {}

    # Depot (step 1)
    if st.session_state.get("depot_yaml_r"):
        files[f"depot/{depot_name}-r.yml"]       = st.session_state.depot_yaml_r
    if st.session_state.get("depot_yaml_rw"):
        files[f"depot/{depot_name}-rw.yml"]      = st.session_state.depot_yaml_rw
    if st.session_state.get("depot_yaml_depot"):
        files[f"depot/{depot_name}-depot.yml"]   = st.session_state.depot_yaml_depot
    if st.session_state.get("depot_yaml_scanner"):
        files[f"depot/{depot_name}-scanner.yml"] = st.session_state.depot_yaml_scanner

    # Semantic Model (step 2) — loop over all tables and views
    bundle_tables = st.session_state.get("bundle_tables", [])
    bundle_views  = st.session_state.get("bundle_views", [])
    for tbl in bundle_tables:
        if tbl.get("generated_sql"):
            files[f"semantic-model/sqls/{tbl['name']}.sql"]    = tbl["generated_sql"]
        if tbl.get("generated_table_yaml"):
            files[f"semantic-model/tables/{tbl['name']}.yml"]  = tbl["generated_table_yaml"]
    for v in bundle_views:
        if v.get("generated_view_yaml"):
            files[f"semantic-model/views/{v['name']}.yml"]     = v["generated_view_yaml"]
    if st.session_state.get("bundle_generated_lens_yaml"):
        files[f"semantic-model/{lens_name}.yml"]               = st.session_state.bundle_generated_lens_yaml

    # Quality Checks (step 3 — optional)
    if 3 in completed and st.session_state.get("cadp_qc_generated_yaml"):
        qc_name = st.session_state.get("cadp_qc_name", "quality-checks")
        files[f"quality-checks/{qc_name}.yml"] = st.session_state.cadp_qc_generated_yaml

    # Flare (step 4 — optional)
    if 4 in completed and st.session_state.get("flare_generated_yaml"):
        files[f"flare/{flare_name}.yml"] = st.session_state.flare_generated_yaml

    # DP Deployment (step 5)
    if st.session_state.get("dp_generated_bundle"):
        files[f"dp-deployment/{bundle_name}.yml"]        = st.session_state.dp_generated_bundle
    if st.session_state.get("dp_generated_spec"):
        files[f"dp-deployment/{spec_name}.yml"]          = st.session_state.dp_generated_spec
    if st.session_state.get("dp_generated_scanner"):
        files[f"dp-deployment/scan-{spec_name}.yml"]     = st.session_state.dp_generated_scanner

    # ── Summary of what will be in the ZIP ───────────────────────────────────
    if files:
        st.markdown("**Files included in the full CADP ZIP:**")
        for path in files:
            st.markdown(f"- `{path}`")
        st.markdown(" ")

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w") as zf:
            for path, content in files.items():
                zf.writestr(path, content)
        zip_buf.seek(0)

        product_name = spec_name or depot_name or "cadp"
        st.download_button(
            label=f"⬇ Download Full CADP — {product_name}.zip",
            data=zip_buf,
            file_name=f"{product_name}-cadp-full.zip",
            mime="application/zip",
            use_container_width=True,
            type="primary",
        )
    else:
        st.info("Complete the steps above to generate files for download.")