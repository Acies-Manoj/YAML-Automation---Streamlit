import streamlit as st

st.set_page_config(layout="wide")

# ---------- Custom CSS ----------
st.markdown("""
<style>
.flow-card {
    padding: 25px;
    border-radius: 12px;
    background-color: #111827;
    color: white;
    height: 180px;
}
.flow-card h3 { margin-bottom: 10px; }
.flow-card p  { font-size: 14px; color: #9ca3af; }
.choice-card {
    padding: 30px;
    border-radius: 12px;
    background-color: #1f2937;
    color: white;
    text-align: center;
    height: 200px;
    display: flex;
    flex-direction: column;
    justify-content: center;
}
.choice-card h3 { margin-bottom: 10px; font-size: 20px; }
.choice-card p  { font-size: 13px; color: #9ca3af; }
.stButton>button {
    width: 100%;
    height: 45px;
    border-radius: 8px;
    font-size: 15px;
}
.arrow { font-size: 36px; text-align: center; margin-top: 65px; }
</style>
""", unsafe_allow_html=True)

st.title("CADP Builder")

# ─────────────────────────────────────────────────────────────────────────────
# This page is always CADP context. Initialise state.
# ─────────────────────────────────────────────────────────────────────────────
if "sm_mode" not in st.session_state:
    st.session_state.sm_mode = None

# ─────────────────────────────────────────────────────────────────────────────
# IMPORTS — utility functions live in utils/ for reuse across pages
# ─────────────────────────────────────────────────────────────────────────────
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.snowflake_utils import (
    sf_map_type, sf_get_connection, sf_connect,
    sf_fetch_databases, sf_fetch_schemas, sf_fetch_tables, sf_fetch_columns,
)
from utils.sql_parser import parse_ddl, parse_sql_file
from utils.generators import generate_table_yaml, generate_view_yaml, generate_lens_yaml
from utils.examples import (
    EXAMPLE_SQL, EXAMPLE_TABLE_YAML, EXAMPLE_VIEW_YAML, EXAMPLE_LENS,
    show_example,
)


# ─────────────────────────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────────
# ROUTING — decide what to show based on sm_mode and origin
# ─────────────────────────────────────────────────────────────────────────────
sm_origin = st.session_state.get("sm_origin", "specific")

BUNDLE_YAML_KEYS = {
    "bundle_generated_sql", "bundle_generated_table_yaml",
    "bundle_generated_view_yaml", "bundle_generated_lens_yaml",
    "bundle_tbl_name", "bundle_view_name", "bundle_lens_name",
}

def clear_bundle_state(keys_to_clear):
    keep = BUNDLE_YAML_KEYS if sm_origin == "cadp_full" else set()
    for k in keys_to_clear:
        if k in keep:
            continue
        st.session_state.pop(k, None)

def back_from_sm():
    st.session_state.sm_mode = None
    st.session_state.pop("semantic_section", None)
    if sm_origin == "cadp_full":
        st.switch_page("pages/cadp_flow.py")
    else:
        st.session_state.home_screen = "specific"
        st.switch_page("app.py")

# If no mode set yet — shouldn't normally happen, just redirect home
if st.session_state.sm_mode is None and st.session_state.get("semantic_section") is None:
    st.session_state.home_screen = "specific"
    st.switch_page("app.py")


# ─────────────────────────────────────────────────────────────────────────────
# FULL BUNDLE MODE — 4-step stepper
# ─────────────────────────────────────────────────────────────────────────────

if st.session_state.sm_mode == "bundle":

    # ── TYPE CONSTANTS ────────────────────────────────────────────────────────
    DIM_TYPES     = ["string", "number", "boolean", "time", "date"]
    MEASURE_TYPES = ["number", "count", "count_distinct", "sum", "avg", "min", "max", "string"]
    JOIN_RELS     = ["many_to_one", "one_to_many", "one_to_one"]
    LOG_LEVELS    = ["info", "debug", "warn", "error"]

    # ── STATE INIT ────────────────────────────────────────────────────────────
    def _new_table():
        return {
            "name": "", "sql_input_mode": "manual",
            "generated_sql": "", "generated_table_yaml": "",
            "tbl_desc": "", "tbl_public": True,
            "dims": [], "measures": [], "joins": [], "segments": [],
            # Snowflake sub-state per table
            "sf_conn": None, "sf_databases": [], "sf_schemas": [], "sf_tables": [],
            "sf_raw_columns": [], "sf_alias_preview": [], "sf_alias_confirmed": False,
            "upload_alias_preview": [], "upload_alias_confirmed": False,
            "sql_preview_mode": False,
            "tbl_preview_mode": False,
        }

    def _new_view():
        return {
            "name": "", "generated_view_yaml": "",
            "view_tags": [""], "view_metric_excludes": [""],
            "view_tables": [],
            "preview_mode": False,
        }

    if "bundle_tables" not in st.session_state:
        st.session_state.bundle_tables = [_new_table()]
    if "bundle_table_idx" not in st.session_state:
        st.session_state.bundle_table_idx = 0
    if "bundle_views" not in st.session_state:
        st.session_state.bundle_views = []
    if "bundle_view_idx" not in st.session_state:
        st.session_state.bundle_view_idx = 0
    if "bundle_step" not in st.session_state:
        st.session_state.bundle_step = 1
    if "bundle_lens_tags"       not in st.session_state: st.session_state.bundle_lens_tags       = ["lens"]
    if "bundle_lens_secrets"    not in st.session_state: st.session_state.bundle_lens_secrets    = [{"name": "", "allKeys": True}]
    if "bundle_lens_sync_flags" not in st.session_state: st.session_state.bundle_lens_sync_flags = ["--ref=main"]
    if "bundle_lens_name"       not in st.session_state: st.session_state.bundle_lens_name       = ""
    if "bundle_generated_lens_yaml" not in st.session_state: st.session_state.bundle_generated_lens_yaml = ""
    if "bundle_lens_preview_mode"   not in st.session_state: st.session_state.bundle_lens_preview_mode   = False

    BUNDLE_KEYS_TO_CLEAR = [
        "bundle_tables", "bundle_table_idx", "bundle_views", "bundle_view_idx",
        "bundle_step", "bundle_lens_tags", "bundle_lens_secrets", "bundle_lens_sync_flags",
        "bundle_lens_name", "bundle_generated_lens_yaml", "bundle_lens_preview_mode",
    ]

    BUNDLE_YAML_KEYS_PRESERVE = {
        "bundle_tables", "bundle_views",
        "bundle_lens_name", "bundle_generated_lens_yaml",
    }

    step = st.session_state.bundle_step
    tidx = st.session_state.bundle_table_idx
    vidx = st.session_state.bundle_view_idx

    # ── PROGRESS + NAV ────────────────────────────────────────────────────────
    STEP_LABELS = ["1. SQL Files", "2. Table YAMLs", "3. View YAMLs", "4. Lens Deployment", "5. Review & Download"]
    label = STEP_LABELS[step - 1] if step <= 5 else "Complete"
    st.progress((step - 1) / 5, text=f"Step {step} of 5 — {label}")

    nav_l, _, nav_r = st.columns([1, 4, 1.5])
    with nav_l:
        if step > 1:
            if st.button("← Back"):
                if step == 2:
                    st.session_state.bundle_table_idx = 0
                elif step == 3:
                    st.session_state.bundle_view_idx = 0
                st.session_state.bundle_step -= 1
                # Clean up any tables added but left empty
                if step == 2:
                    completed_tables = [t for t in st.session_state.bundle_tables if t.get("generated_sql")]
                    if completed_tables:
                        st.session_state.bundle_tables = completed_tables
                        st.session_state.bundle_table_idx = len(completed_tables) - 1
                st.rerun()
    with nav_r:
        if st.button("Cancel / Start Over"):
            # Always clear everything — user explicitly chose to start over
            for k in BUNDLE_KEYS_TO_CLEAR:
                st.session_state.pop(k, None)
            back_from_sm()

    st.divider()

    # ══════════════════════════════════════════════════════════════════════════
    # STEP 1 — SQL FILES (loop over tables)
    # ══════════════════════════════════════════════════════════════════════════
    if step == 1:
        tables = st.session_state.bundle_tables
        t = tables[tidx]

        # ── Summary of completed tables ───────────────────────────────────────
        done_tables = [i for i, tbl in enumerate(tables) if tbl.get("generated_sql")]
        if done_tables:
            st.markdown("**SQL files generated so far:**")
            for i in done_tables:
                col_name, col_edit = st.columns([4, 1])
                with col_name:
                    st.markdown(f"- `{tables[i]['name']}.sql` ✅")
                with col_edit:
                    if st.button("Edit", key=f"sql_edit_{i}"):
                        tables[i]["sql_preview_mode"] = False
                        tables[i]["generated_sql"] = ""
                        st.session_state.bundle_table_idx = i
                        st.rerun()
            st.divider()

        if not t.get("sql_preview_mode"):
            n_label = f"Table {tidx + 1}" if not t.get("name") else t["name"]
            # If this is an extra table (not the first) that has no SQL yet, show discard option
            if tidx > 0 and not t.get("generated_sql"):
                st.info(f"Adding SQL for Table {tidx + 1}. Changed your mind?")
                if st.button("← Discard & Continue with Existing Tables", use_container_width=True):
                    st.session_state.bundle_tables.pop(tidx)
                    st.session_state.bundle_table_idx = len(st.session_state.bundle_tables) - 1
                    st.rerun()
                st.divider()

            st.subheader(f"Step 1 — SQL File for: {n_label}")
            show_example(st, "SQL File", EXAMPLE_SQL)

            # Mode toggle
            mode_col1, mode_col2, mode_col3 = st.columns(3)
            with mode_col1:
                if st.button("Enter Manually", use_container_width=True,
                    type="primary" if t["sql_input_mode"] == "manual" else "secondary"):
                    tables[tidx]["sql_input_mode"] = "manual"
                    tables[tidx]["sf_alias_confirmed"] = False
                    tables[tidx]["upload_alias_confirmed"] = False
                    st.rerun()
            with mode_col2:
                if st.button("Connect to Snowflake", use_container_width=True,
                    type="primary" if t["sql_input_mode"] == "snowflake" else "secondary"):
                    tables[tidx]["sql_input_mode"] = "snowflake"
                    tables[tidx]["upload_alias_confirmed"] = False
                    st.rerun()
            with mode_col3:
                if st.button("Paste DDL", use_container_width=True,
                    type="primary" if t["sql_input_mode"] == "upload" else "secondary"):
                    tables[tidx]["sql_input_mode"] = "upload"
                    tables[tidx]["sf_alias_confirmed"] = False
                    st.rerun()

            st.markdown(" ")

            # ── MANUAL MODE ───────────────────────────────────────────────────
            if t["sql_input_mode"] == "manual":
                if "bundle_sql_columns" not in st.session_state or st.session_state.get("_sql_col_tidx") != tidx:
                    st.session_state.bundle_sql_columns = [""]
                    st.session_state._sql_col_tidx = tidx

                if st.button("Add Column", key=f"b_add_col_{tidx}"):
                    st.session_state.bundle_sql_columns.append("")
                    st.rerun()

                with st.form(f"bundle_sql_form_{tidx}"):
                    bc1, bc2, bc3 = st.columns(3)
                    with bc1: b_db    = st.text_input("Database Name", value=t.get("db", ""), placeholder="e.g. icebase")
                    with bc2: b_schema = st.text_input("Schema Name",  value=t.get("schema", ""), placeholder="e.g. retail")
                    with bc3: b_tname  = st.text_input("Table Name *", value=t.get("name", ""), placeholder="e.g. customer")

                    st.markdown("#### Columns")
                    updated_cols = []
                    for i, col in enumerate(st.session_state.bundle_sql_columns):
                        cc1, cc2 = st.columns([5, 1])
                        with cc1:
                            val = st.text_input(f"Column {i+1}", value=col, key=f"b_col_{tidx}_{i}", placeholder="e.g. customer_id")
                            updated_cols.append(val)
                        with cc2:
                            st.markdown("<br>", unsafe_allow_html=True)
                            if st.form_submit_button("X", key=f"b_rm_col_{tidx}_{i}"):
                                st.session_state.bundle_sql_columns.pop(i); st.rerun()

                    submit1 = st.form_submit_button("Preview SQL", use_container_width=True)

                st.session_state.bundle_sql_columns = updated_cols

                if submit1:
                    final_cols = [c.strip() for c in st.session_state.bundle_sql_columns if c.strip()]
                    if not b_tname:
                        st.error("Table Name is required.")
                    elif not final_cols:
                        st.error("Add at least one column.")
                    else:
                        col_str = ",\n    ".join(final_cols)
                        from_str = ".".join(filter(None, [b_db.strip(), b_schema.strip(), b_tname.strip()]))
                        tables[tidx]["generated_sql"] = f"SELECT\n    {col_str}\nFROM {from_str};"
                        tables[tidx]["name"]   = b_tname.strip()
                        tables[tidx]["db"]     = b_db.strip()
                        tables[tidx]["schema"] = b_schema.strip()
                        tables[tidx]["dims"] = [
                            {"name": c.strip(), "type": "string", "column": c.strip(),
                             "description": "", "primary_key": False, "public": False}
                            for c in final_cols
                        ]
                        tables[tidx]["sql_preview_mode"] = True
                        st.session_state.bundle_sql_columns = [""]
                        st.rerun()

            # ── SNOWFLAKE MODE ────────────────────────────────────────────────
            elif t["sql_input_mode"] == "snowflake":
                if t["sf_conn"] is None:
                    st.markdown("#### Snowflake Credentials")
                    _depot_account   = st.session_state.get("depot_account", "")
                    _depot_user      = st.session_state.get("depot_username", "")
                    _depot_password  = st.session_state.get("depot_password", "")
                    _depot_warehouse = st.session_state.get("depot_warehouse", "")

                    if _depot_account or _depot_user:
                        st.info("Credentials pre-filled from your Depot configuration. Click Connect to proceed.")
                    else:
                        st.caption("Credentials are only held in memory for this session and never stored.")

                    with st.form(f"sf_creds_form_{tidx}"):
                        cr1, cr2 = st.columns(2)
                        with cr1:
                            sf_account = st.text_input("Account Identifier *", value=_depot_account, placeholder="e.g. abc12345.us-east-1.aws")
                            sf_user    = st.text_input("Username *", value=_depot_user, placeholder="e.g. john_doe")
                        with cr2:
                            sf_password  = st.text_input("Password *", value=_depot_password, type="password")
                            sf_role      = st.text_input("Role (optional)", placeholder="e.g. SYSADMIN")
                            sf_warehouse = st.text_input("Warehouse (optional)", value=_depot_warehouse, placeholder="e.g. COMPUTE_WH")
                        connect_btn = st.form_submit_button("Connect to Snowflake", use_container_width=True)

                    if connect_btn:
                        if not sf_account or not sf_user or not sf_password:
                            st.error("Account identifier, username and password are required.")
                        else:
                            with st.spinner("Connecting..."):
                                try:
                                    conn = sf_connect(sf_account.strip(), sf_user.strip(), sf_password, sf_role, sf_warehouse)
                                    tables[tidx]["sf_conn"] = conn
                                    tables[tidx]["sf_databases"] = sf_fetch_databases(conn)
                                    st.success("Connected!")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Connection failed: {e}")

                elif not t["sf_alias_confirmed"]:
                    conn = t["sf_conn"]
                    st.success("Connected to Snowflake")
                    if st.button("Disconnect", key=f"sf_disc_{tidx}"):
                        tables[tidx].update({"sf_conn": None, "sf_databases": [], "sf_schemas": [],
                            "sf_tables": [], "sf_raw_columns": [], "sf_alias_preview": []})
                        st.rerun()

                    st.markdown("#### Select Database → Schema → Table")
                    dd1, dd2, dd3 = st.columns(3)

                    with dd1:
                        sel_db = st.selectbox("Database", ["— select —"] + t["sf_databases"], key=f"sf_db_{tidx}")
                        if sel_db != "— select —" and sel_db != t.get("sf_last_db"):
                            tables[tidx]["sf_last_db"] = sel_db
                            tables[tidx]["sf_schemas"] = sf_fetch_schemas(conn, sel_db)
                            tables[tidx]["sf_tables"] = []
                            tables[tidx]["sf_alias_preview"] = []
                            st.rerun()

                    with dd2:
                        sel_schema = st.selectbox("Schema", ["— select —"] + t["sf_schemas"],
                            key=f"sf_schema_{tidx}", disabled=not t["sf_schemas"])
                        if sel_schema != "— select —" and sel_schema != t.get("sf_last_schema"):
                            tables[tidx]["sf_last_schema"] = sel_schema
                            tables[tidx]["sf_tables"] = sf_fetch_tables(conn, t.get("sf_last_db",""), sel_schema)
                            tables[tidx]["sf_alias_preview"] = []
                            st.rerun()

                    with dd3:
                        sel_table = st.selectbox("Table", ["— select —"] + t["sf_tables"],
                            key=f"sf_table_{tidx}", disabled=not t["sf_tables"])
                        if sel_table != "— select —" and sel_table != t.get("sf_last_table"):
                            tables[tidx]["sf_last_table"] = sel_table
                            raw_cols = sf_fetch_columns(conn, t.get("sf_last_db",""), t.get("sf_last_schema",""), sel_table)
                            tables[tidx]["sf_raw_columns"] = raw_cols
                            tables[tidx]["sf_alias_preview"] = [
                                {"original": c["original"], "snowflake_type": c["snowflake_type"],
                                 "mapped_type": c["mapped_type"], "alias": c["original"].lower(), "include": True}
                                for c in raw_cols
                            ]
                            st.rerun()

                    if t["sf_alias_preview"]:
                        st.divider()
                        st.markdown("#### Preview & Configure Columns")
                        import re as _re
                        def is_valid_name(n): return bool(_re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', n))

                        preview = t["sf_alias_preview"]
                        h1,h2,h3,h4,h5 = st.columns([2.5,2,2,2,0.7])
                        h1.markdown("**Original**"); h2.markdown("**SF Type**")
                        h3.markdown("**Alias**");    h4.markdown("**YAML Type**"); h5.markdown("**Include**")
                        st.markdown("---")

                        aliases_seen = {}; has_errors = False
                        for i, col in enumerate(preview):
                            c1,c2,c3,c4,c5 = st.columns([2.5,2,2,2,0.7])
                            with c1: st.code(col["original"], language=None)
                            with c2: st.caption(col["snowflake_type"])
                            with c3:
                                new_alias = st.text_input("alias", value=col["alias"], key=f"sf_alias_{tidx}_{i}", label_visibility="collapsed")
                                preview[i]["alias"] = new_alias
                                if new_alias:
                                    if not is_valid_name(new_alias): st.error("Invalid name"); has_errors = True
                                    elif new_alias in aliases_seen: st.error("Duplicate"); has_errors = True
                                    else: aliases_seen[new_alias] = True
                            with c4:
                                new_type = st.selectbox("type", DIM_TYPES,
                                    index=DIM_TYPES.index(col["mapped_type"]) if col["mapped_type"] in DIM_TYPES else 0,
                                    key=f"sf_type_{tidx}_{i}", label_visibility="collapsed")
                                preview[i]["mapped_type"] = new_type
                            with c5:
                                new_inc = st.checkbox("inc", value=col["include"], key=f"sf_inc_{tidx}_{i}", label_visibility="collapsed")
                                preview[i]["include"] = new_inc
                        tables[tidx]["sf_alias_preview"] = preview

                        included = [c for c in preview if c["include"]]
                        st.markdown(f"**{len(included)} of {len(preview)} columns selected**")

                        if not has_errors and included:
                            if st.button("Confirm Columns & Generate SQL", use_container_width=True, type="primary"):
                                sf_db     = t.get("sf_last_db","")
                                sf_schema = t.get("sf_last_schema","")
                                sf_table  = t.get("sf_last_table","")
                                col_lines = []
                                for c in included:
                                    if c["alias"].lower() != c["original"].lower():
                                        col_lines.append(f'{c["original"]} AS {c["alias"]}')
                                    else:
                                        col_lines.append(c["original"])
                                col_str = ",\n    ".join(col_lines)
                                tables[tidx]["generated_sql"] = f"SELECT\n    {col_str}\nFROM {sf_db}.{sf_schema}.{sf_table};"
                                tables[tidx]["name"]   = sf_table
                                tables[tidx]["db"]     = sf_db
                                tables[tidx]["schema"] = sf_schema
                                tables[tidx]["dims"] = [
                                    {"name": c["alias"], "type": c["mapped_type"], "column": c["original"],
                                     "description": "", "primary_key": False, "public": False}
                                    for c in included
                                ]
                                tables[tidx]["sf_alias_confirmed"] = True
                                tables[tidx]["sql_preview_mode"] = True
                                st.rerun()

            # ── DDL MODE ──────────────────────────────────────────────────────
            elif t["sql_input_mode"] == "upload":
                if not t["upload_alias_confirmed"]:
                    st.markdown("#### Paste your CREATE TABLE DDL")
                    ddl_input = st.text_area("DDL Statement", height=220,
                        placeholder="CREATE OR REPLACE TABLE DB.SCHEMA.TABLE_NAME (\n\tCOLUMN_ONE VARCHAR(16777216),\n\t...\n);",
                        key=f"b_ddl_{tidx}", label_visibility="collapsed")
                    if st.button("Parse DDL", use_container_width=True, type="primary", key=f"b_parse_{tidx}"):
                        if ddl_input.strip():
                            parsed = parse_ddl(ddl_input)
                            if parsed["columns"]:
                                tables[tidx]["upload_alias_preview"] = [
                                    {"original": c["original"], "alias": c["alias"],
                                     "snowflake_type": c["snowflake_type"], "mapped_type": c["mapped_type"], "include": True}
                                    for c in parsed["columns"]
                                ]
                                tables[tidx]["b_parsed_db"]    = parsed["db"]
                                tables[tidx]["b_parsed_schema"] = parsed["schema"]
                                tables[tidx]["b_parsed_table"]  = parsed["table"]
                                st.rerun()
                            else:
                                st.error("Could not parse columns.")

                    if t["upload_alias_preview"]:
                        st.markdown("#### Source Table")
                        up1,up2,up3 = st.columns(3)
                        with up1: up_db    = st.text_input("Database", value=t.get("b_parsed_db",""),    key=f"up_db_{tidx}")
                        with up2: up_schema = st.text_input("Schema",  value=t.get("b_parsed_schema",""), key=f"up_schema_{tidx}")
                        with up3: up_table  = st.text_input("Table",   value=t.get("b_parsed_table",""),  key=f"up_table_{tidx}")

                        import re as _re2
                        def is_valid_name2(n): return bool(_re2.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', n))

                        st.divider()
                        st.markdown("#### Preview & Configure Columns")
                        preview = t["upload_alias_preview"]
                        h1,h2,h3,h4,h5 = st.columns([2.5,2,2,2,0.7])
                        h1.markdown("**Original**"); h2.markdown("**SF Type**")
                        h3.markdown("**Alias**");    h4.markdown("**YAML Type**"); h5.markdown("**Include**")
                        st.markdown("---")

                        aliases_seen2 = {}; has_errors2 = False
                        for i, col in enumerate(preview):
                            c1,c2,c3,c4,c5 = st.columns([2.5,2,2,2,0.7])
                            with c1: st.code(col["original"], language=None)
                            with c2: st.caption(col["snowflake_type"])
                            with c3:
                                new_alias = st.text_input("alias", value=col["alias"], key=f"up_alias_{tidx}_{i}", label_visibility="collapsed")
                                preview[i]["alias"] = new_alias
                                if new_alias:
                                    if not is_valid_name2(new_alias): st.error("Invalid"); has_errors2 = True
                                    elif new_alias in aliases_seen2: st.error("Duplicate"); has_errors2 = True
                                    else: aliases_seen2[new_alias] = True
                            with c4:
                                new_type = st.selectbox("type", DIM_TYPES,
                                    index=DIM_TYPES.index(col["mapped_type"]) if col["mapped_type"] in DIM_TYPES else 0,
                                    key=f"up_type_{tidx}_{i}", label_visibility="collapsed")
                                preview[i]["mapped_type"] = new_type
                            with c5:
                                new_inc = st.checkbox("inc", value=col["include"], key=f"up_inc_{tidx}_{i}", label_visibility="collapsed")
                                preview[i]["include"] = new_inc
                        tables[tidx]["upload_alias_preview"] = preview

                        included2 = [c for c in preview if c["include"]]
                        st.markdown(f"**{len(included2)} of {len(preview)} selected**")

                        if not has_errors2 and included2 and up_table.strip():
                            if st.button("Confirm & Generate SQL", use_container_width=True, type="primary", key=f"up_confirm_{tidx}"):
                                col_lines = []
                                for c in included2:
                                    if c["alias"].lower() != c["original"].lower():
                                        col_lines.append(f'{c["original"]} AS {c["alias"]}')
                                    else:
                                        col_lines.append(c["original"])
                                col_str  = ",\n    ".join(col_lines)
                                from_str = ".".join(filter(None, [up_db.strip(), up_schema.strip(), up_table.strip()]))
                                tables[tidx]["generated_sql"] = f"SELECT\n    {col_str}\nFROM {from_str};"
                                tables[tidx]["name"]   = up_table.strip()
                                tables[tidx]["db"]     = up_db.strip()
                                tables[tidx]["schema"] = up_schema.strip()
                                tables[tidx]["dims"] = [
                                    {"name": c["alias"], "type": c["mapped_type"], "column": c["original"],
                                     "description": "", "primary_key": False, "public": False}
                                    for c in included2
                                ]
                                tables[tidx]["upload_alias_confirmed"] = True
                                tables[tidx]["sql_preview_mode"] = True
                                st.rerun()

        else:
            # ── SQL PREVIEW ───────────────────────────────────────────────────
            st.subheader(f"SQL Preview — {t['name']}")
            st.code(t["generated_sql"], language="sql")

            all_sql_done = all(tbl.get("generated_sql") for tbl in st.session_state.bundle_tables)
            is_last_table_empty = not t.get("generated_sql") and tidx > 0

            if is_last_table_empty:
                # User added this table but changed their mind — offer to go back
                st.warning("This table has no SQL yet.")
                bc1, bc2 = st.columns(2)
                with bc1:
                    if st.button("← Discard & Go Back", use_container_width=True):
                        st.session_state.bundle_tables.pop(tidx)
                        st.session_state.bundle_table_idx = len(st.session_state.bundle_tables) - 1
                        st.rerun()
                with bc2:
                    if st.button("Continue Filling SQL", use_container_width=True, type="primary"):
                        tables[tidx]["sql_preview_mode"] = False
                        st.rerun()
            else:
                pc1, pc2, pc3 = st.columns(3)
                with pc1:
                    if st.button("Edit SQL"):
                        tables[tidx]["sql_preview_mode"] = False
                        tables[tidx]["generated_sql"] = ""
                        tables[tidx]["sf_alias_confirmed"] = False
                        st.rerun()
                with pc2:
                    if st.button("Add Another Table", use_container_width=True):
                        st.session_state.bundle_tables.append(_new_table())
                        st.session_state.bundle_table_idx = len(st.session_state.bundle_tables) - 1
                        st.rerun()
                with pc3:
                    if all_sql_done:
                        if st.button("Continue to Table YAML", use_container_width=True, type="primary"):
                            st.session_state.bundle_tables = [
                                t for t in st.session_state.bundle_tables if t.get("generated_sql")
                            ]
                            st.session_state.bundle_table_idx = 0
                            st.session_state.bundle_step = 2
                            st.rerun()
                    else:
                        st.info("Complete SQL for all tables first.")

    # ══════════════════════════════════════════════════════════════════════════
    # STEP 2 — TABLE YAMLs (loop over tables)
    # ══════════════════════════════════════════════════════════════════════════
    elif step == 2:
        tables = st.session_state.bundle_tables
        t = tables[tidx]
        n_tables = len(tables)

        # ── Table selector sidebar ────────────────────────────────────────────
        st.markdown(f"**Table YAML — {tidx + 1} of {n_tables}: `{t['name']}`**")
        if n_tables > 1:
            tab_cols = st.columns(n_tables)
            for i, tbl in enumerate(tables):
                with tab_cols[i]:
                    done_mark = "✅" if tbl.get("generated_table_yaml") else ""
                    btn_type = "primary" if i == tidx else "secondary"
                    if st.button(f"{tbl['name']} {done_mark}", key=f"tbl_tab_{i}", type=btn_type, use_container_width=True):
                        st.session_state.bundle_table_idx = i
                        st.rerun()
        st.divider()

        if not t.get("tbl_preview_mode"):
            st.subheader(f"Step 2 — Table YAML: {t['name']}")
            show_example(st, "Table YAML", EXAMPLE_TABLE_YAML)
            if t["sql_input_mode"] == "snowflake":
                st.info(f"{len(t['dims'])} dimensions pre-filled from Snowflake — aliases used as names, types auto-mapped.")
            else:
                st.info(f"Dimensions pre-filled from {len(t['dims'])} SQL columns. Set types, mark primary keys, add measures/joins/segments as needed.")

            # Add buttons outside form
            mab1, mab2, mab3 = st.columns(3)
            with mab1:
                if st.button("Add Measure", key=f"b_add_meas_{tidx}"):
                    tables[tidx]["measures"].append({"name": "", "sql": "", "type": "number", "description": ""}); st.rerun()
            with mab2:
                if st.button("Add Join", key=f"b_add_join_{tidx}"):
                    tables[tidx]["joins"].append({"name": "", "relationship": "many_to_one", "sql": ""}); st.rerun()
            with mab3:
                if st.button("Add Segment", key=f"b_add_seg_{tidx}"):
                    tables[tidx]["segments"].append({"name": "", "sql": "", "description": "", "includes": "", "excludes": ""}); st.rerun()

            with st.form(f"bundle_table_form_{tidx}"):
                st.markdown("#### Table Metadata")
                tm1, tm2 = st.columns(2)
                with tm1:
                    st.text_input("Table Name", value=t["name"], disabled=True)
                    b_tbl_public = st.checkbox("Public", value=t.get("tbl_public", True))
                with tm2:
                    b_tbl_desc = st.text_area("Description", value=t.get("tbl_desc", ""),
                        placeholder="e.g. Contains customer data.", height=100)

                st.divider()
                st.markdown("#### Dimensions (pre-filled from SQL columns)")
                for i, d in enumerate(t["dims"]):
                    dc1,dc2,dc3,dc4,dc5 = st.columns([2,2,1.5,1,3])
                    with dc1:
                        new_name = st.text_input("Name", value=d["name"], key=f"b_dn_{tidx}_{i}")
                        tables[tidx]["dims"][i]["name"] = new_name
                    with dc2:
                        st.text_input("Column", value=d["column"], key=f"b_dc_{tidx}_{i}", disabled=True)
                    with dc3:
                        tables[tidx]["dims"][i]["type"] = st.selectbox("Type", DIM_TYPES,
                            index=DIM_TYPES.index(d["type"]) if d["type"] in DIM_TYPES else 0, key=f"b_dt_{tidx}_{i}")
                    with dc4:
                        tables[tidx]["dims"][i]["primary_key"] = st.checkbox("PK",     value=d["primary_key"], key=f"b_dpk_{tidx}_{i}")
                        tables[tidx]["dims"][i]["public"]      = st.checkbox("Public", value=d["public"],      key=f"b_dpub_{tidx}_{i}")
                    with dc5:
                        tables[tidx]["dims"][i]["description"] = st.text_input("Description", value=d["description"],
                            key=f"b_dd_{tidx}_{i}", placeholder="e.g. Unique customer identifier.")
                    st.markdown("---")

                if t["measures"]:
                    st.divider()
                    st.markdown("#### Measures")
                    for i, m in enumerate(t["measures"]):
                        ms1,ms2,ms3,ms4 = st.columns([2.5,2,3.5,0.8])
                        with ms1:
                            tables[tidx]["measures"][i]["name"] = st.text_input("Name", value=m["name"], key=f"b_mn_{tidx}_{i}", placeholder="e.g. total_revenue")
                            tables[tidx]["measures"][i]["sql"]  = st.text_input("SQL",  value=m["sql"],  key=f"b_ms_{tidx}_{i}", placeholder="SUM({revenue})")
                        with ms2:
                            tables[tidx]["measures"][i]["type"] = st.selectbox("Type", MEASURE_TYPES,
                                index=MEASURE_TYPES.index(m["type"]) if m["type"] in MEASURE_TYPES else 0, key=f"b_mt_{tidx}_{i}")
                        with ms3:
                            tables[tidx]["measures"][i]["description"] = st.text_area("Description", value=m["description"], key=f"b_md_{tidx}_{i}", height=100)
                        with ms4:
                            st.markdown("<br><br>", unsafe_allow_html=True)
                            if st.form_submit_button("X", key=f"b_rm_meas_{tidx}_{i}"):
                                tables[tidx]["measures"].pop(i); st.rerun()
                        st.markdown("---")

                if t["joins"]:
                    st.divider()
                    st.markdown("#### Joins")
                    for i, j in enumerate(t["joins"]):
                        jc1,jc2,jc3,jc4 = st.columns([2.5,2,4,0.8])
                        with jc1: tables[tidx]["joins"][i]["name"]         = st.text_input("Join Name",   value=j["name"],         key=f"b_jn_{tidx}_{i}")
                        with jc2: tables[tidx]["joins"][i]["relationship"] = st.selectbox("Relationship", JOIN_RELS,
                            index=JOIN_RELS.index(j["relationship"]) if j["relationship"] in JOIN_RELS else 0, key=f"b_jr_{tidx}_{i}")
                        with jc3: tables[tidx]["joins"][i]["sql"]          = st.text_input("SQL",          value=j["sql"],         key=f"b_js_{tidx}_{i}")
                        with jc4:
                            st.markdown("<br><br>", unsafe_allow_html=True)
                            if st.form_submit_button("X", key=f"b_rm_join_{tidx}_{i}"):
                                tables[tidx]["joins"].pop(i); st.rerun()

                if t["segments"]:
                    st.divider()
                    st.markdown("#### Segments")
                    for i, s in enumerate(t["segments"]):
                        sc1,sc2,sc3 = st.columns([3,3,0.8])
                        with sc1:
                            tables[tidx]["segments"][i]["name"] = st.text_input("Name", value=s["name"], key=f"b_sn_{tidx}_{i}", placeholder="e.g. high_value")
                            tables[tidx]["segments"][i]["sql"]  = st.text_input("SQL",  value=s["sql"],  key=f"b_ss_{tidx}_{i}", placeholder="{lifetime_value} > 1000")
                        with sc2:
                            tables[tidx]["segments"][i]["description"] = st.text_input("Description", value=s["description"], key=f"b_sd_{tidx}_{i}")
                            sg1, sg2 = st.columns(2)
                            with sg1: tables[tidx]["segments"][i]["includes"] = st.text_input("Includes", value=s.get("includes",""), key=f"b_sinc_{tidx}_{i}")
                            with sg2: tables[tidx]["segments"][i]["excludes"] = st.text_input("Excludes", value=s.get("excludes",""), key=f"b_sexc_{tidx}_{i}")
                        with sc3:
                            st.markdown("<br><br>", unsafe_allow_html=True)
                            if st.form_submit_button("X", key=f"b_rm_seg_{tidx}_{i}"):
                                tables[tidx]["segments"].pop(i); st.rerun()
                        st.markdown("---")

                st.markdown(" ")
                submit2 = st.form_submit_button("Preview Table YAML", use_container_width=True)

            if submit2:
                tables[tidx]["tbl_desc"]   = b_tbl_desc.strip()
                tables[tidx]["tbl_public"]  = b_tbl_public
                segments_data = []
                for s in t["segments"]:
                    if not s.get("name","").strip(): continue
                    segments_data.append({
                        "name": s["name"], "sql": s["sql"], "description": s.get("description",""),
                        "includes": [g.strip() for g in s.get("includes","").split(",") if g.strip()],
                        "excludes": [g.strip() for g in s.get("excludes","").split(",") if g.strip()],
                    })
                tables[tidx]["generated_table_yaml"] = generate_table_yaml({
                    "name": t["name"],
                    "description": b_tbl_desc.strip(),
                    "public": b_tbl_public,
                    "joins":      t["joins"],
                    "dimensions": t["dims"],
                    "measures":   t["measures"],
                    "segments":   segments_data,
                })
                tables[tidx]["tbl_preview_mode"] = True
                st.rerun()

        else:
            st.subheader(f"Table YAML Preview — {t['name']}")
            st.code(t["generated_table_yaml"], language="yaml")
            pc1, pc2 = st.columns(2)
            with pc1:
                if st.button("Edit Table YAML"):
                    tables[tidx]["tbl_preview_mode"] = False
                    st.rerun()
            with pc2:
                all_tbl_done = all(tbl.get("generated_table_yaml") for tbl in st.session_state.bundle_tables)
                next_undone = next((i for i, tbl in enumerate(tables) if not tbl.get("generated_table_yaml")), None)

                if next_undone is not None:
                    if st.button(f"Next Table: {tables[next_undone]['name']}", use_container_width=True, type="primary"):
                        st.session_state.bundle_table_idx = next_undone
                        st.rerun()
                elif all_tbl_done:
                    if st.button("Continue to View YAML", use_container_width=True, type="primary"):
                        st.session_state.bundle_view_idx = 0
                        if not st.session_state.bundle_views:
                            st.session_state.bundle_views = [_new_view()]
                        st.session_state.bundle_step = 3
                        st.rerun()

    # ══════════════════════════════════════════════════════════════════════════
    # STEP 3 — VIEW YAMLs (loop, optional)
    # ══════════════════════════════════════════════════════════════════════════
    elif step == 3:
        views  = st.session_state.bundle_views
        tables = st.session_state.bundle_tables

        # All table names for dropdowns
        table_names = [tbl["name"] for tbl in tables if tbl.get("name")]

        # All fields per table for include multiselect
        def get_table_fields(tbl_name):
            tbl = next((t for t in tables if t["name"] == tbl_name), None)
            if not tbl: return []
            dims = [d["name"] for d in tbl.get("dims", []) if d.get("name")]
            measures = [m["name"] for m in tbl.get("measures", []) if m.get("name")]
            return [("Dimension", d) for d in dims] + [("Measure", m) for m in measures]

        st.subheader("Step 3 — View YAMLs")
        show_example(st, "View YAML", EXAMPLE_VIEW_YAML)
        st.caption("Views are optional. You can skip this step or add multiple views.")

        # Buttons outside form
        vob1, vob2 = st.columns(2)
        with vob1:
            if st.button("Skip Views — Continue to Lens", use_container_width=True):
                st.session_state.bundle_views = []
                st.session_state.bundle_step = 4
                st.rerun()

        # View tabs if multiple views
        if len(views) > 1:
            vtabs = st.columns(len(views))
            for i, v in enumerate(views):
                with vtabs[i]:
                    done_mark = "✅" if v.get("generated_view_yaml") else ""
                    btn_type = "primary" if i == vidx else "secondary"
                    if st.button(f"{v.get('name') or f'View {i+1}'} {done_mark}", key=f"view_tab_{i}", type=btn_type, use_container_width=True):
                        st.session_state.bundle_view_idx = i
                        st.rerun()
            st.divider()

        v = views[vidx] if views else _new_view()

        if not v.get("preview_mode"):

            vn_label = v.get("name") or f"View {vidx + 1}"
            st.markdown(f"**Editing: {vn_label}**")

            with st.expander("See example output — View YAML"):
                st.code("""views:
  - name: customer_lifetime_value
    description: Measures total revenue per customer over their lifetime.
    public: true
    meta:
      title: Customer Lifetime Value
      tags:
        - DPDomain.Retail
      metric:
        expression: "*/45 * * * *"
        timezone: "UTC"
        window: "day"
    tables:
      - join_path: customer
        prefix: true
        includes:
          - customer_id
          - customer_name
          - total_revenue""", language="yaml")

            # Add tag/exclude buttons outside form
            cvb1, cvb2 = st.columns(2)
            with cvb1:
                if st.button("Add Tag", key=f"v_add_tag_{vidx}"):
                    views[vidx]["view_tags"].append(""); st.rerun()
            with cvb2:
                if st.button("Add Metric Exclude", key=f"v_add_exc_{vidx}"):
                    views[vidx]["view_metric_excludes"].append(""); st.rerun()

            with st.form(f"bundle_view_form_{vidx}"):
                st.markdown("#### View Metadata")
                vvm1, vvm2 = st.columns(2)
                with vvm1:
                    b_view_name   = st.text_input("View Name *", value=v.get("name",""), placeholder="e.g. customer_lifetime_value")
                    b_view_public = st.checkbox("Public", value=v.get("public", True))
                with vvm2:
                    b_view_desc = st.text_area("Description", value=v.get("desc","View for the data product semantic model."),
                        placeholder="e.g. Measures total revenue per customer.", height=100)

                st.divider()
                st.markdown("#### Meta")
                b_view_title = st.text_input("Title", value=v.get("title",""), placeholder="e.g. Customer Lifetime Value")

                st.markdown("**Tags**")
                updated_view_tags = []
                for i, tag in enumerate(v.get("view_tags", [""])):
                    vtc1, vtc2 = st.columns([5,1])
                    with vtc1:
                        val = st.text_input(f"Tag {i+1}", value=tag, key=f"b_vtag_{vidx}_{i}", placeholder="e.g. DPDomain.Retail")
                        updated_view_tags.append(val)
                    with vtc2:
                        st.markdown("<br>", unsafe_allow_html=True)
                        if st.form_submit_button("X", key=f"b_rm_vtag_{vidx}_{i}"):
                            views[vidx]["view_tags"].pop(i); st.rerun()

                st.divider()
                st.markdown("#### Metric")
                vm1,vm2,vm3 = st.columns(3)
                with vm1: b_metric_expr = st.text_input("Cron Expression", value=v.get("metric_expr","*/45  * * * *"))
                with vm2: b_metric_tz   = st.text_input("Timezone", value=v.get("metric_tz","UTC"))
                with vm3: b_metric_win  = st.text_input("Window", value=v.get("metric_win","day"))

                st.markdown("**Metric Excludes**")
                updated_view_excl = []
                for i, exc in enumerate(v.get("view_metric_excludes", [""])):
                    vec1, vec2 = st.columns([5,1])
                    with vec1:
                        val = st.text_input(f"Exclude {i+1}", value=exc, key=f"b_vexc_{vidx}_{i}", placeholder="e.g. total_customers")
                        updated_view_excl.append(val)
                    with vec2:
                        st.markdown("<br>", unsafe_allow_html=True)
                        if st.form_submit_button("X", key=f"b_rm_vexc_{vidx}_{i}"):
                            views[vidx]["view_metric_excludes"].pop(i); st.rerun()

                st.divider()
                st.markdown("#### Tables (Join Paths)")
                st.caption("Select tables from your SQL files. For each table, choose which fields to include.")

                # Init view_tables if empty
                if not v.get("view_tables"):
                    views[vidx]["view_tables"] = [{"join_path": table_names[0] if table_names else "", "prefix": True, "includes": []}]

                updated_view_tables = []
                for i, vt in enumerate(v.get("view_tables", [])):
                    vt_col1, vt_col2, vt_col3 = st.columns([2, 1, 0.5])
                    with vt_col1:
                        sel_tbl = st.selectbox(
                            f"Table {i+1}",
                            table_names,
                            index=table_names.index(vt["join_path"]) if vt["join_path"] in table_names else 0,
                            key=f"vt_sel_{vidx}_{i}"
                        )
                    with vt_col2:
                        vt_prefix = st.checkbox("Prefix", value=vt.get("prefix", True), key=f"vt_pre_{vidx}_{i}")
                    with vt_col3:
                        st.markdown("<br><br>", unsafe_allow_html=True)
                        if i > 0 and st.form_submit_button("X", key=f"vt_rm_{vidx}_{i}"):
                            views[vidx]["view_tables"].pop(i); st.rerun()

                    # Field multiselect — grouped by Dimension/Measure
                    fields = get_table_fields(sel_tbl)
                    if fields:
                        dim_fields = [f for label, f in fields if label == "Dimension"]
                        meas_fields = [f for label, f in fields if label == "Measure"]
                        all_field_names = [f for _, f in fields]

                        prev_includes = vt.get("includes", [])

                        selected = []
                        if dim_fields:
                            st.markdown("**Dimensions** (all unselected by default — select to include):")
                            dim_cols = st.columns(min(4, len(dim_fields)))
                            for fi, fname in enumerate(dim_fields):
                                checked = dim_cols[fi % 4].checkbox(fname, value=(fname in prev_includes), key=f"vt_dim_{vidx}_{i}_{fi}")
                                if checked: selected.append(fname)
                        if meas_fields:
                            st.markdown("**Measures**:")
                            meas_cols = st.columns(min(4, len(meas_fields)))
                            for fi, fname in enumerate(meas_fields):
                                checked = meas_cols[fi % 4].checkbox(fname, value=(fname in prev_includes), key=f"vt_meas_{vidx}_{i}_{fi}")
                                if checked: selected.append(fname)

                        updated_view_tables.append({"join_path": sel_tbl, "prefix": vt_prefix, "includes": selected})
                    else:
                        updated_view_tables.append({"join_path": sel_tbl, "prefix": vt_prefix, "includes": []})
                    st.markdown("---")

                views[vidx]["view_tables"] = updated_view_tables

                if st.form_submit_button("Add Another Table to View", key=f"v_add_tbl_{vidx}"):
                    views[vidx]["view_tables"].append({"join_path": table_names[0] if table_names else "", "prefix": True, "includes": []})
                    st.rerun()

                st.markdown(" ")
                submit3 = st.form_submit_button("Preview View YAML", use_container_width=True)

            views[vidx]["view_tags"]            = updated_view_tags
            views[vidx]["view_metric_excludes"] = updated_view_excl

            if submit3:
                if not b_view_name.strip():
                    st.error("View Name is required.")
                else:
                    tables_data = []
                    for vt in views[vidx]["view_tables"]:
                        if not vt.get("join_path"): continue
                        tables_data.append({
                            "join_path": vt["join_path"],
                            "prefix":    vt.get("prefix", True),
                            "includes":  vt.get("includes", []),
                        })
                    view_data = {
                        "name": b_view_name.strip(), "description": b_view_desc.strip(), "public": b_view_public,
                        "meta": {
                            "title": b_view_title.strip(),
                            "tags":  [t.strip() for t in views[vidx]["view_tags"] if t.strip()],
                            "metric": {
                                "expression": b_metric_expr.strip(), "timezone": b_metric_tz.strip(),
                                "window": b_metric_win.strip(),
                                "excludes": [e.strip() for e in views[vidx]["view_metric_excludes"] if e.strip()],
                            }
                        },
                        "tables": tables_data,
                    }
                    views[vidx]["generated_view_yaml"] = generate_view_yaml(view_data)
                    views[vidx]["name"]        = b_view_name.strip()
                    views[vidx]["desc"]        = b_view_desc.strip()
                    views[vidx]["title"]       = b_view_title.strip()
                    views[vidx]["public"]      = b_view_public
                    views[vidx]["metric_expr"] = b_metric_expr.strip()
                    views[vidx]["metric_tz"]   = b_metric_tz.strip()
                    views[vidx]["metric_win"]  = b_metric_win.strip()
                    views[vidx]["preview_mode"] = True
                    st.rerun()

        else:
            st.subheader(f"View YAML Preview — {v.get('name','view')}")
            st.code(v["generated_view_yaml"], language="yaml")
            pc1, pc2, pc3 = st.columns(3)
            with pc1:
                if st.button("Edit View"):
                    views[vidx]["preview_mode"] = False
                    st.rerun()
            with pc2:
                if st.button("Add Another View", use_container_width=True):
                    st.session_state.bundle_views.append(_new_view())
                    st.session_state.bundle_view_idx = len(st.session_state.bundle_views) - 1
                    st.rerun()
            with pc3:
                if st.button("Continue to Lens", use_container_width=True, type="primary"):
                    st.session_state.bundle_step = 4
                    st.rerun()

    # ══════════════════════════════════════════════════════════════════════════
    # STEP 4 — LENS DEPLOYMENT (unchanged — single file)
    # ══════════════════════════════════════════════════════════════════════════
    elif step == 4:
        if not st.session_state.bundle_lens_preview_mode:
            st.subheader("Step 4 — Lens Deployment")
            show_example(st, "Lens Deployment YAML", EXAMPLE_LENS)

            ab1, ab2, ab3 = st.columns(3)
            with ab1:
                if st.button("Add Tag", key="b_add_ltag"):
                    st.session_state.bundle_lens_tags.append(""); st.rerun()
            with ab2:
                if st.button("Add Secret", key="b_add_lsec"):
                    st.session_state.bundle_lens_secrets.append({"name": "", "allKeys": True}); st.rerun()
            with ab3:
                if st.button("Add Sync Flag", key="b_add_lsf"):
                    st.session_state.bundle_lens_sync_flags.append(""); st.rerun()


            with st.expander("See example output — Lens Deployment YAML"):
                st.code("""version: v1alpha
name: "customer-analytics-lens"
layer: user
type: lens
tags:
  - lens
description: Semantic model for the data product.
lens:
  compute: runnable-default
  secrets:
    - name: customer-dp-github-cred
      allKeys: true
  source:
    type: minerva
    name: miniature
    catalog: icebase
  repo:
    url: https://github.com/org/CustomerAnalyticsDP
    lensBaseDir: CustomerAnalyticsDP/build/model
    syncFlags:
      - --ref=main
  api:
    replicas: 1
    logLevel: info
    resources:
      requests:
        cpu: 100m
        memory: 256Mi
      limits:
        cpu: 500m
        memory: 500Mi
  worker:
    replicas: 1
    logLevel: debug
    resources:
      requests:
        cpu: 100m
        memory: 256Mi
      limits:
        cpu: 500m
        memory: 500Mi
  router:
    logLevel: info
    resources:
      requests:
        cpu: 100m
        memory: 256Mi
      limits:
        cpu: 500m
        memory: 500Mi
  metric:
    logLevel: info""", language="yaml")

            with st.form("bundle_lens_form"):
                st.markdown("#### Basic Info")
                bl1, bl2 = st.columns(2)
                with bl1:
                    b_lens_name    = st.text_input("Name *", value=st.session_state.bundle_lens_name, placeholder="e.g. customer-analytics-lens")
                    b_lens_layer   = st.text_input("Layer", value="user")
                    b_lens_compute = st.text_input("Compute", value="runnable-default")
                with bl2:
                    b_lens_desc = st.text_area("Description", value=st.session_state.get("bundle_lens_desc_saved", "Semantic model for the data product."), placeholder="e.g. Semantic model for customer analytics.", height=120)

                st.markdown("**Tags**")
                updated_lens_tags = []
                for i, tag in enumerate(st.session_state.bundle_lens_tags):
                    ltc1, ltc2 = st.columns([5,1])
                    with ltc1:
                        val = st.text_input(f"Tag {i+1}", value=tag, key=f"b_ltag_{i}", placeholder="lens")
                        updated_lens_tags.append(val)
                    with ltc2:
                        st.markdown("<br>", unsafe_allow_html=True)
                        if st.form_submit_button("X", key=f"b_rm_ltag_{i}"):
                            st.session_state.bundle_lens_tags.pop(i); st.rerun()

                st.divider()
                st.markdown("#### Secrets")
                for i, s in enumerate(st.session_state.bundle_lens_secrets):
                    sc1,sc2,sc3 = st.columns([4,2,0.8])
                    with sc1: st.session_state.bundle_lens_secrets[i]["name"]    = st.text_input("Secret Name", value=s["name"], key=f"b_secn_{i}", placeholder="e.g. customer-dp-github-cred")
                    with sc2: st.session_state.bundle_lens_secrets[i]["allKeys"] = st.checkbox("allKeys", value=s.get("allKeys",True), key=f"b_secak_{i}")
                    with sc3:
                        st.markdown("<br><br>", unsafe_allow_html=True)
                        if st.form_submit_button("X", key=f"b_rm_sec_{i}"):
                            st.session_state.bundle_lens_secrets.pop(i); st.rerun()

                st.divider()
                st.markdown("#### Source")
                src1,src2,src3 = st.columns(3)
                with src1: b_src_type    = st.text_input("Type",    value="minerva")
                with src2: b_src_name    = st.text_input("Name",    placeholder="e.g. miniature")
                with src3: b_src_catalog = st.text_input("Catalog", placeholder="e.g. icebase")

                st.divider()
                st.markdown("#### Repo")
                b_repo_url     = st.text_input("URL", placeholder="e.g. https://github.com/org/CustomerAnalyticsDP")
                b_repo_basedir = st.text_input("lensBaseDir", placeholder="e.g. CustomerAnalyticsDP/build/model")

                st.markdown("**Sync Flags**")
                updated_sync_flags = []
                for i, sf_flag in enumerate(st.session_state.bundle_lens_sync_flags):
                    sfc1,sfc2 = st.columns([5,1])
                    with sfc1:
                        val = st.text_input(f"Flag {i+1}", value=sf_flag, key=f"b_lsf_{i}", placeholder="--ref=main")
                        updated_sync_flags.append(val)
                    with sfc2:
                        st.markdown("<br>", unsafe_allow_html=True)
                        if st.form_submit_button("X", key=f"b_rm_lsf_{i}"):
                            st.session_state.bundle_lens_sync_flags.pop(i); st.rerun()

                st.divider()
                st.markdown("#### API, Worker, Router & Metric")
                st.markdown("**API**")
                a1,a2,a3,a4,a5,a6 = st.columns(6)
                with a1: b_api_rep  = st.number_input("Replicas", min_value=1, value=1, key="b_api_rep")
                with a2: b_api_ll   = st.selectbox("Log Level", LOG_LEVELS, index=0, key="b_api_ll")
                with a3: b_api_rcpu = st.text_input("Req CPU",  value="100m",  key="b_api_rcpu")
                with a4: b_api_rmem = st.text_input("Req Mem",  value="256Mi", key="b_api_rmem")
                with a5: b_api_lcpu = st.text_input("Lim CPU",  value="500m",  key="b_api_lcpu")
                with a6: b_api_lmem = st.text_input("Lim Mem",  value="500Mi", key="b_api_lmem")

                st.markdown("**Worker**")
                w1,w2,w3,w4,w5,w6 = st.columns(6)
                with w1: b_wkr_rep  = st.number_input("Replicas", min_value=1, value=1, key="b_wkr_rep")
                with w2: b_wkr_ll   = st.selectbox("Log Level", LOG_LEVELS, index=1, key="b_wkr_ll")
                with w3: b_wkr_rcpu = st.text_input("Req CPU",  value="100m",  key="b_wkr_rcpu")
                with w4: b_wkr_rmem = st.text_input("Req Mem",  value="256Mi", key="b_wkr_rmem")
                with w5: b_wkr_lcpu = st.text_input("Lim CPU",  value="500m",  key="b_wkr_lcpu")
                with w6: b_wkr_lmem = st.text_input("Lim Mem",  value="500Mi", key="b_wkr_lmem")

                st.markdown("**Router**")
                r1,r2,r3,r4,r5 = st.columns(5)
                with r1: b_rtr_ll   = st.selectbox("Log Level", LOG_LEVELS, index=0, key="b_rtr_ll")
                with r2: b_rtr_rcpu = st.text_input("Req CPU",  value="100m",  key="b_rtr_rcpu")
                with r3: b_rtr_rmem = st.text_input("Req Mem",  value="256Mi", key="b_rtr_rmem")
                with r4: b_rtr_lcpu = st.text_input("Lim CPU",  value="500m",  key="b_rtr_lcpu")
                with r5: b_rtr_lmem = st.text_input("Lim Mem",  value="500Mi", key="b_rtr_lmem")

                st.markdown("**Metric**")
                b_met_ll = st.selectbox("Log Level", LOG_LEVELS, index=0, key="b_met_ll")

                st.markdown(" ")
                submit4 = st.form_submit_button("Preview Lens YAML", use_container_width=True)

            st.session_state.bundle_lens_tags       = updated_lens_tags
            st.session_state.bundle_lens_sync_flags = updated_sync_flags

            if submit4:
                if not b_lens_name.strip():
                    st.error("Lens Name is required.")
                else:
                    lens_data = {
                        "name": b_lens_name.strip(), "layer": b_lens_layer.strip(),
                        "description": b_lens_desc.strip(), "compute": b_lens_compute.strip(),
                        "tags":    [t.strip() for t in st.session_state.bundle_lens_tags if t.strip()],
                        "secrets": st.session_state.bundle_lens_secrets,
                        "source":  {"type": b_src_type.strip(), "name": b_src_name.strip(), "catalog": b_src_catalog.strip()},
                        "repo":    {"url": b_repo_url.strip(), "lensBaseDir": b_repo_basedir.strip(),
                                    "syncFlags": [f.strip() for f in st.session_state.bundle_lens_sync_flags if f.strip()]},
                        "api":    {"replicas": b_api_rep, "logLevel": b_api_ll, "req_cpu": b_api_rcpu, "req_mem": b_api_rmem, "lim_cpu": b_api_lcpu, "lim_mem": b_api_lmem},
                        "worker": {"replicas": b_wkr_rep, "logLevel": b_wkr_ll, "req_cpu": b_wkr_rcpu, "req_mem": b_wkr_rmem, "lim_cpu": b_wkr_lcpu, "lim_mem": b_wkr_lmem},
                        "router": {"logLevel": b_rtr_ll, "req_cpu": b_rtr_rcpu, "req_mem": b_rtr_rmem, "lim_cpu": b_rtr_lcpu, "lim_mem": b_rtr_lmem},
                        "metric": {"logLevel": b_met_ll},
                    }
                    st.session_state.bundle_generated_lens_yaml = generate_lens_yaml(lens_data)
                    st.session_state.bundle_lens_name           = b_lens_name.strip()
                    st.session_state.bundle_lens_preview_mode   = True
                    st.rerun()

        else:
            st.subheader("Step 4 — Lens Deployment YAML Preview")
            st.code(st.session_state.bundle_generated_lens_yaml, language="yaml")
            pc1, pc2 = st.columns(2)
            with pc1:
                if st.button("Edit Lens YAML"):
                    st.session_state.bundle_lens_preview_mode = False
                    st.rerun()
            with pc2:
                if st.button("Review All Files", use_container_width=True, type="primary"):
                    st.session_state.bundle_lens_preview_mode = False
                    st.session_state.bundle_step = 5
                    st.rerun()

    # ══════════════════════════════════════════════════════════════════════════
    # STEP 5 — REVIEW ALL + DOWNLOAD
    # ══════════════════════════════════════════════════════════════════════════
    elif step == 5:
        tables = st.session_state.bundle_tables
        views  = st.session_state.bundle_views
        lens   = st.session_state.bundle_lens_name

        st.subheader("Step 5 — Review All Files & Download")
        st.success(f"Generated: {len(tables)} SQL file(s), {len(tables)} Table YAML(s), {len(views)} View YAML(s), 1 Lens YAML.")

        tab_sql, tab_tbl, tab_view, tab_lens = st.tabs(["SQL Files", "Table YAMLs", "View YAMLs", "Lens YAML"])

        with tab_sql:
            if len(tables) == 1:
                st.code(tables[0]["generated_sql"], language="sql")
                st.download_button("Download SQL", data=tables[0]["generated_sql"],
                    file_name=f"{tables[0]['name']}.sql", mime="text/plain", use_container_width=True)
            else:
                sub_tabs = st.tabs([t["name"] for t in tables])
                for i, tbl in enumerate(tables):
                    with sub_tabs[i]:
                        st.code(tbl["generated_sql"], language="sql")
                        st.download_button(f"Download {tbl['name']}.sql", data=tbl["generated_sql"],
                            file_name=f"{tbl['name']}.sql", mime="text/plain", use_container_width=True, key=f"dl_sql_{i}")

        with tab_tbl:
            if len(tables) == 1:
                st.code(tables[0]["generated_table_yaml"], language="yaml")
                st.download_button("Download Table YAML", data=tables[0]["generated_table_yaml"],
                    file_name=f"{tables[0]['name']}.yml", mime="text/yaml", use_container_width=True)
            else:
                sub_tabs = st.tabs([t["name"] for t in tables])
                for i, tbl in enumerate(tables):
                    with sub_tabs[i]:
                        st.code(tbl["generated_table_yaml"], language="yaml")
                        st.download_button(f"Download {tbl['name']}.yml", data=tbl["generated_table_yaml"],
                            file_name=f"{tbl['name']}.yml", mime="text/yaml", use_container_width=True, key=f"dl_tbl_{i}")

        with tab_view:
            if not views:
                st.info("No views generated.")
            elif len(views) == 1:
                st.code(views[0]["generated_view_yaml"], language="yaml")
                st.download_button("Download View YAML", data=views[0]["generated_view_yaml"],
                    file_name=f"{views[0]['name']}.yml", mime="text/yaml", use_container_width=True)
            else:
                sub_tabs = st.tabs([v["name"] for v in views])
                for i, v in enumerate(views):
                    with sub_tabs[i]:
                        st.code(v["generated_view_yaml"], language="yaml")
                        st.download_button(f"Download {v['name']}.yml", data=v["generated_view_yaml"],
                            file_name=f"{v['name']}.yml", mime="text/yaml", use_container_width=True, key=f"dl_view_{i}")

        with tab_lens:
            st.code(st.session_state.bundle_generated_lens_yaml, language="yaml")
            st.download_button("Download Lens YAML", data=st.session_state.bundle_generated_lens_yaml,
                file_name=f"{lens}.yml", mime="text/yaml", use_container_width=True)

        st.divider()

        import zipfile, io
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w") as zf:
            for tbl in tables:
                zf.writestr(f"sqls/{tbl['name']}.sql",   tbl["generated_sql"])
                zf.writestr(f"tables/{tbl['name']}.yml",  tbl["generated_table_yaml"])
            for v in views:
                if v.get("generated_view_yaml"):
                    zf.writestr(f"views/{v['name']}.yml", v["generated_view_yaml"])
            zf.writestr(f"{lens}.yml", st.session_state.bundle_generated_lens_yaml)
        zip_buf.seek(0)

        st.download_button(
            "Download All as ZIP",
            data=zip_buf,
            file_name="semantic_model_bundle.zip",
            mime="application/zip",
            use_container_width=True,
        )

        if sm_origin == "cadp_full":
            st.session_state["cadp_lens_name"] = lens
            if "cadp_completed_steps" not in st.session_state:
                st.session_state.cadp_completed_steps = set()
            st.session_state.cadp_completed_steps.add(2)
            st.divider()
            st.success("Semantic Model complete. Return to the CADP flow to continue.")
            if st.button("Back to CADP Flow", use_container_width=True, type="primary"):
                keep = BUNDLE_YAML_KEYS_PRESERVE
                for k in BUNDLE_KEYS_TO_CLEAR:
                    if k not in keep:
                        st.session_state.pop(k, None)
                st.switch_page("pages/cadp_flow.py")

section = st.session_state.get("semantic_section")
if not section or section == "sm_home":
    st.stop()

# Back button for individual section builders
if st.session_state.get("sm_mode") == "individual":
    if st.button("← Back to File List"):
        st.session_state.pop("semantic_section", None)
        st.session_state.home_screen = "specific"
        st.switch_page("app.py")
    st.divider()

# ─────────────────────────────────────────────────────────────────────────────
# SQL BUILDER
# ─────────────────────────────────────────────────────────────────────────────
if section == "sql":

    st.subheader("SQL Builder")

    # Init state
    for k, v in [
        ("ind_sql_mode",              "manual"),
        ("ind_sql_columns",           [""]),
        ("ind_sf_conn",               None),
        ("ind_sf_databases",          []),
        ("ind_sf_schemas",            []),
        ("ind_sf_tables",             []),
        ("ind_sf_alias_preview",      []),
        ("ind_sf_alias_confirmed",    False),
        ("ind_upload_alias_preview",  []),
        ("ind_upload_confirmed",      False),
        ("ind_preview_mode",          False),
    ]:
        if k not in st.session_state:
            st.session_state[k] = v

    DIM_TYPES = ["string", "number", "boolean", "time", "date"]

    import re as _re
    def _valid(n): return bool(_re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', n))

    if not st.session_state.ind_preview_mode:

        # ── 3-way toggle ──────────────────────────────────────────────────────
        tc1, tc2, tc3 = st.columns(3)
        with tc1:
            if st.button("Enter Manually", use_container_width=True,
                type="primary" if st.session_state.ind_sql_mode == "manual" else "secondary"):
                st.session_state.ind_sql_mode = "manual"
                st.session_state.ind_sf_alias_confirmed = False
                st.session_state.ind_upload_confirmed   = False
                st.rerun()
        with tc2:
            if st.button("Connect to Snowflake", use_container_width=True,
                type="primary" if st.session_state.ind_sql_mode == "snowflake" else "secondary"):
                st.session_state.ind_sql_mode = "snowflake"
                st.session_state.ind_upload_confirmed = False
                st.rerun()
        with tc3:
            if st.button("Paste DDL", use_container_width=True,
                type="primary" if st.session_state.ind_sql_mode == "upload" else "secondary"):
                st.session_state.ind_sql_mode = "upload"
                st.session_state.ind_sf_alias_confirmed = False
                st.rerun()

        st.markdown(" ")

        # ══════════════════════════════════════════════════════════════════════
        # MANUAL
        # ══════════════════════════════════════════════════════════════════════
        if st.session_state.ind_sql_mode == "manual":

            if st.button("➕ Add Column", key="ind_add_col"):
                st.session_state.ind_sql_columns.append(""); st.rerun()

            with st.form("sql_form"):
                sc1, sc2, sc3 = st.columns(3)
                with sc1: db_name     = st.text_input("Database Name", placeholder="e.g. icebase")
                with sc2: schema_name = st.text_input("Schema Name",   placeholder="e.g. retail")
                with sc3: table_name  = st.text_input("Table Name *",  placeholder="e.g. customer")
                st.markdown("### Columns")
                updated_columns = []
                for i, col in enumerate(st.session_state.ind_sql_columns):
                    c1, c2 = st.columns([5, 1])
                    with c1:
                        val = st.text_input(f"Column {i+1}", value=col, key=f"sql_col_{i}", placeholder="e.g. customer_id")
                        updated_columns.append(val)
                    with c2:
                        st.markdown("<br>", unsafe_allow_html=True)
                        if st.form_submit_button("❌", key=f"sql_rm_{i}"):
                            st.session_state.ind_sql_columns.pop(i); st.rerun()
                generate = st.form_submit_button("Preview SQL →", use_container_width=True)

            st.session_state.ind_sql_columns = updated_columns

            if generate:
                final_cols = [c.strip() for c in st.session_state.ind_sql_columns if c.strip()]
                if not db_name or not schema_name or not table_name:
                    st.error("Please fill Database, Schema, and Table name.")
                elif not final_cols:
                    st.error("Please add at least one column.")
                else:
                    col_str = ",\n    ".join(final_cols)
                    st.session_state.generated_sql = f"SELECT\n    {col_str}\nFROM {db_name}.{schema_name}.{table_name};"
                    st.session_state.ind_preview_mode = True
                    st.rerun()

        # ══════════════════════════════════════════════════════════════════════
        # SNOWFLAKE
        # ══════════════════════════════════════════════════════════════════════
        elif st.session_state.ind_sql_mode == "snowflake":

            if st.session_state.ind_sf_conn is None:
                st.markdown("#### Snowflake Credentials")

                # ── Pre-fill from Depot if available ─────────────────────────
                _depot_account   = st.session_state.get("depot_account", "")
                _depot_user      = st.session_state.get("depot_username", "")
                _depot_password  = st.session_state.get("depot_password", "")
                _depot_warehouse = st.session_state.get("depot_warehouse", "")

                if _depot_account or _depot_user:
                    st.info("✅ Credentials pre-filled from your Depot configuration. Click Connect to proceed.")
                else:
                    st.caption("Credentials held in memory only — never stored.")
                    _missing = []
                    if not _depot_account:   _missing.append("Account Identifier")
                    if not _depot_user:      _missing.append("Username")
                    if not _depot_password:  _missing.append("Password")
                    if not _depot_warehouse: _missing.append("Warehouse")
                    if _missing:
                        st.warning(
                            "The following fields were not filled in the Depot step and must be entered manually here: **"
                            + "**, **".join(_missing)
                            + "**. To avoid re-entering these, go back and complete the Depot first."
                        )

                with st.form("ind_sf_creds_form"):
                    cr1, cr2 = st.columns(2)
                    with cr1:
                        sf_account   = st.text_input("Account Identifier *", value=_depot_account, placeholder="e.g. abc12345.us-east-1.aws")
                        sf_user      = st.text_input("Username *", value=_depot_user)
                    with cr2:
                        sf_password  = st.text_input("Password *", value=_depot_password, type="password")
                        sf_role      = st.text_input("Role (optional)")
                        sf_warehouse = st.text_input("Warehouse (optional)", value=_depot_warehouse)
                    connect_btn = st.form_submit_button("Connect", use_container_width=True)

                if connect_btn:
                    if not sf_account or not sf_user or not sf_password:
                        st.error("Account, username and password are required.")
                    else:
                        with st.spinner("Connecting..."):
                            try:
                                conn = sf_connect(sf_account.strip(), sf_user.strip(), sf_password, sf_role, sf_warehouse)
                                st.session_state.ind_sf_conn = conn
                                st.session_state.ind_sf_databases = sf_fetch_databases(conn)
                                st.success("✅ Connected!")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Connection failed: {e}")

            elif not st.session_state.ind_sf_alias_confirmed:
                conn = st.session_state.ind_sf_conn
                st.success("✅ Connected to Snowflake")
                if st.button("Disconnect", key="ind_sf_disconnect"):
                    for k in ["ind_sf_conn","ind_sf_databases","ind_sf_schemas","ind_sf_tables","ind_sf_alias_preview"]:
                        st.session_state[k] = [] if k != "ind_sf_conn" else None
                    st.rerun()

                st.markdown("#### Select Database → Schema → Table")
                dd1, dd2, dd3 = st.columns(3)

                with dd1:
                    sel_db = st.selectbox("Database", ["— select —"] + st.session_state.ind_sf_databases, key="ind_sf_sel_db")
                    if sel_db != "— select —" and sel_db != st.session_state.get("ind_sf_last_db"):
                        st.session_state.ind_sf_last_db = sel_db
                        st.session_state.ind_sf_schemas = sf_fetch_schemas(conn, sel_db)
                        st.session_state.ind_sf_tables = []
                        st.session_state.ind_sf_alias_preview = []
                        st.rerun()

                with dd2:
                    sel_schema = st.selectbox("Schema", ["— select —"] + st.session_state.ind_sf_schemas,
                                              key="ind_sf_sel_schema", disabled=not st.session_state.ind_sf_schemas)
                    if sel_schema != "— select —" and sel_schema != st.session_state.get("ind_sf_last_schema"):
                        st.session_state.ind_sf_last_schema = sel_schema
                        st.session_state.ind_sf_tables = sf_fetch_tables(conn, st.session_state.get("ind_sf_last_db",""), sel_schema)
                        st.session_state.ind_sf_alias_preview = []
                        st.rerun()

                with dd3:
                    sel_table = st.selectbox("Table", ["— select —"] + st.session_state.ind_sf_tables,
                                             key="ind_sf_sel_table", disabled=not st.session_state.ind_sf_tables)
                    if sel_table != "— select —" and sel_table != st.session_state.get("ind_sf_last_table"):
                        st.session_state.ind_sf_last_table = sel_table
                        raw_cols = sf_fetch_columns(conn, st.session_state.get("ind_sf_last_db",""),
                                                    st.session_state.get("ind_sf_last_schema",""), sel_table)
                        st.session_state.ind_sf_alias_preview = [
                            {"original": c["original"], "snowflake_type": c["snowflake_type"],
                             "mapped_type": c["mapped_type"], "alias": c["original"].lower(), "include": True}
                            for c in raw_cols
                        ]
                        st.rerun()

                if st.session_state.ind_sf_alias_preview:
                    st.divider()
                    st.markdown("#### Preview & Configure Columns")
                    preview = st.session_state.ind_sf_alias_preview
                    h1,h2,h3,h4,h5 = st.columns([2.5,2,2,2,0.7])
                    h1.markdown("**Original**"); h2.markdown("**SF Type**")
                    h3.markdown("**Alias**");    h4.markdown("**YAML Type**"); h5.markdown("**Inc**")
                    st.markdown("---")
                    aliases_seen = {}; has_errors = False
                    for i, col in enumerate(preview):
                        c1,c2,c3,c4,c5 = st.columns([2.5,2,2,2,0.7])
                        with c1: st.code(col["original"], language=None)
                        with c2: st.caption(col["snowflake_type"])
                        with c3:
                            a = st.text_input("a", value=col["alias"], key=f"ind_sf_alias_{i}", label_visibility="collapsed")
                            preview[i]["alias"] = a
                            if a:
                                if not _valid(a): st.error("⚠ Invalid"); has_errors = True
                                elif a in aliases_seen: st.error("⚠ Duplicate"); has_errors = True
                                else: aliases_seen[a] = True
                        with c4:
                            t = st.selectbox("t", DIM_TYPES,
                                             index=DIM_TYPES.index(col["mapped_type"]) if col["mapped_type"] in DIM_TYPES else 0,
                                             key=f"ind_sf_type_{i}", label_visibility="collapsed")
                            preview[i]["mapped_type"] = t
                        with c5:
                            inc = st.checkbox("i", value=col["include"], key=f"ind_sf_inc_{i}", label_visibility="collapsed")
                            preview[i]["include"] = inc
                    st.session_state.ind_sf_alias_preview = preview
                    included = [c for c in preview if c["include"]]
                    st.markdown(f"**{len(included)} of {len(preview)} columns selected**")

                    if has_errors: st.warning("Fix errors before confirming.")
                    elif not included: st.warning("Select at least one column.")
                    else:
                        if st.button("✅ Confirm & Generate SQL →", use_container_width=True, type="primary"):
                            sf_db  = st.session_state.get("ind_sf_last_db","")
                            sf_sch = st.session_state.get("ind_sf_last_schema","")
                            sf_tbl = st.session_state.get("ind_sf_last_table","")
                            col_lines = [
                                f'{c["original"]} AS {c["alias"]}' if c["alias"].lower() != c["original"].lower() else c["original"]
                                for c in included
                            ]
                            col_str = ",\n    ".join(col_lines)
                            st.session_state.generated_sql = f"SELECT\n    {col_str}\nFROM {sf_db}.{sf_sch}.{sf_tbl};"
                            st.session_state.ind_sf_alias_confirmed = True
                            st.session_state.ind_preview_mode = True
                            st.rerun()

        # ══════════════════════════════════════════════════════════════════════
        # ══════════════════════════════════════════════════════════════════════
        # PASTE DDL
        # ══════════════════════════════════════════════════════════════════════
        elif st.session_state.ind_sql_mode == "upload":

            if not st.session_state.ind_upload_confirmed:
                st.markdown("#### Paste your CREATE TABLE DDL")
                st.caption("Paste a Snowflake `CREATE [OR REPLACE] TABLE` statement. We'll extract the table name, columns, and data types automatically.")

                ddl_input = st.text_area(
                    "DDL Statement",
                    height=220,
                    placeholder="CREATE OR REPLACE TABLE DB.SCHEMA.TABLE_NAME (\n\tCOLUMN_ONE VARCHAR(16777216),\n\tCOLUMN_TWO NUMBER(38,0),\n\t...\n);",
                    key="ind_ddl_input",
                    label_visibility="collapsed",
                )

                parse_btn = st.button("Parse DDL", use_container_width=True, type="primary", key="ind_parse_ddl")

                if parse_btn and ddl_input.strip():
                    parsed = parse_ddl(ddl_input)
                    if parsed["columns"]:
                        st.session_state.ind_upload_alias_preview = [
                            {
                                "original":      c["original"],
                                "alias":         c["alias"],
                                "snowflake_type": c["snowflake_type"],
                                "mapped_type":   c["mapped_type"],
                                "include":       True,
                            }
                            for c in parsed["columns"]
                        ]
                        st.session_state["ind_parsed_db"]    = parsed["db"]
                        st.session_state["ind_parsed_schema"] = parsed["schema"]
                        st.session_state["ind_parsed_table"]  = parsed["table"]
                        st.rerun()
                    else:
                        st.error("Could not parse columns. Make sure it's a valid CREATE TABLE statement.")

                if st.session_state.ind_upload_alias_preview:
                    parsed_db    = st.session_state.get("ind_parsed_db", "")
                    parsed_sch   = st.session_state.get("ind_parsed_schema", "")
                    parsed_table = st.session_state.get("ind_parsed_table", "")

                    up1, up2, up3 = st.columns(3)
                    with up1: up_db     = st.text_input("Database",   value=parsed_db,    key="ind_up_db",     placeholder="e.g. icebase")
                    with up2: up_schema = st.text_input("Schema",     value=parsed_sch,   key="ind_up_schema", placeholder="e.g. retail")
                    with up3: up_table  = st.text_input("Table Name", value=parsed_table, key="ind_up_table",  placeholder="e.g. customer")

                    st.divider()
                    st.markdown("#### Preview & Configure Columns")
                    st.caption("Column names and Snowflake types auto-filled from your DDL. Set aliases and override YAML types as needed.")

                    preview = st.session_state.ind_upload_alias_preview
                    h1, h2, h3, h4, h5 = st.columns([2.5, 2, 2, 2, 0.7])
                    h1.markdown("**Original**"); h2.markdown("**SF Type**")
                    h3.markdown("**Alias**");    h4.markdown("**YAML Type**"); h5.markdown("**Inc**")
                    st.markdown("---")
                    aliases_seen = {}; has_errors = False

                    for i, col in enumerate(preview):
                        c1, c2, c3, c4, c5 = st.columns([2.5, 2, 2, 2, 0.7])
                        with c1: st.code(col["original"], language=None)
                        with c2: st.caption(col["snowflake_type"])
                        with c3:
                            a = st.text_input("a", value=col["alias"], key=f"ind_up_alias_{i}", label_visibility="collapsed")
                            preview[i]["alias"] = a
                            if a:
                                if not _valid(a): st.error("⚠ Invalid"); has_errors = True
                                elif a in aliases_seen: st.error("⚠ Duplicate"); has_errors = True
                                else: aliases_seen[a] = True
                        with c4:
                            t = st.selectbox("t", DIM_TYPES,
                                             index=DIM_TYPES.index(col["mapped_type"]) if col["mapped_type"] in DIM_TYPES else 0,
                                             key=f"ind_up_type_{i}", label_visibility="collapsed")
                            preview[i]["mapped_type"] = t
                        with c5:
                            inc = st.checkbox("i", value=col["include"], key=f"ind_up_inc_{i}", label_visibility="collapsed")
                            preview[i]["include"] = inc

                    st.session_state.ind_upload_alias_preview = preview
                    included = [c for c in preview if c["include"]]
                    st.markdown(f"**{len(included)} of {len(preview)} columns selected**")

                    if has_errors: st.warning("Fix errors before confirming.")
                    elif not included: st.warning("Select at least one column.")
                    elif not up_table.strip(): st.warning("Table name is required.")
                    else:
                        if st.button("✅ Confirm & Generate SQL →", use_container_width=True, type="primary"):
                            col_lines = [
                                f'{c["original"]} AS {c["alias"]}' if c["alias"].lower() != c["original"].lower() else c["original"]
                                for c in included
                            ]
                            col_str  = ",\n    ".join(col_lines)
                            from_str = ".".join(filter(None, [up_db.strip(), up_schema.strip(), up_table.strip()]))
                            st.session_state.generated_sql    = f"SELECT\n    {col_str}\nFROM {from_str};"
                            st.session_state.ind_upload_confirmed = True
                            st.session_state.ind_preview_mode    = True
                            st.rerun()

    else:
        # ── PREVIEW ──────────────────────────────────────────────────────────
        st.markdown("### SQL Preview")
        st.code(st.session_state.generated_sql, language="sql")

        if st.session_state.ind_sql_mode == "snowflake":
            included = [c for c in st.session_state.ind_sf_alias_preview if c["include"]]
            with st.expander(f"{len(included)} columns from Snowflake"):
                h1,h2,h3,h4 = st.columns([2.5,2,2,2])
                h1.markdown("**Original**"); h2.markdown("**SF Type**"); h3.markdown("**Alias**"); h4.markdown("**YAML Type**")
                for c in included:
                    r1,r2,r3,r4 = st.columns([2.5,2,2,2])
                    r1.code(c["original"], language=None); r2.caption(c["snowflake_type"]); r3.text(c["alias"]); r4.text(c["mapped_type"])
        elif st.session_state.ind_sql_mode == "upload":
            included = [c for c in st.session_state.ind_upload_alias_preview if c["include"]]
            with st.expander(f"{len(included)} columns from uploaded SQL"):
                h1,h2,h3 = st.columns([2.5,2.5,2.5])
                h1.markdown("**Original**"); h2.markdown("**Alias**"); h3.markdown("**YAML Type**")
                for c in included:
                    r1,r2,r3 = st.columns([2.5,2.5,2.5])
                    r1.code(c["original"], language=None); r2.text(c["alias"]); r3.text(c["mapped_type"])

        ec1, ec2 = st.columns(2)
        with ec1:
            if st.button("← Edit SQL"):
                st.session_state.ind_preview_mode = False
                st.session_state.ind_sf_alias_confirmed = False
                st.session_state.ind_upload_confirmed   = False
                st.rerun()
        with ec2:
            st.download_button(
                label="⬇ Download SQL File",
                data=st.session_state.generated_sql,
                file_name="semantic_model.sql",
                mime="text/plain",
                use_container_width=True
            )


# ─────────────────────────────────────────────────────────────────────────────
# TABLE YAML BUILDER
# ─────────────────────────────────────────────────────────────────────────────
elif section == "table":

    st.subheader("Table YAML Builder")

    for key, default in [
        ("tbl_dimensions", []),
        ("tbl_measures",   []),
        ("tbl_joins",      []),
        ("tbl_segments",   []),
    ]:
        if key not in st.session_state:
            st.session_state[key] = default

    DIM_TYPES     = ["string", "number", "boolean", "time", "date"]
    MEASURE_TYPES = ["number", "count", "count_distinct", "sum", "avg", "min", "max", "string"]
    JOIN_RELS     = ["many_to_one", "one_to_many", "one_to_one"]

    btn_c1, btn_c2, btn_c3, btn_c4 = st.columns(4)
    with btn_c1:
        if st.button("➕ Add Dimension"):
            st.session_state.tbl_dimensions.append(
                {"name": "", "type": "string", "column": "", "description": "", "primary_key": False, "public": False})
            st.rerun()
    with btn_c2:
        if st.button("➕ Add Measure"):
            st.session_state.tbl_measures.append({"name": "", "sql": "", "type": "number", "description": ""})
            st.rerun()
    with btn_c3:
        if st.button("➕ Add Join"):
            st.session_state.tbl_joins.append({"name": "", "relationship": "many_to_one", "sql": ""})
            st.rerun()
    with btn_c4:
        if st.button("➕ Add Segment"):
            st.session_state.tbl_segments.append({"name": "", "sql": "", "description": "", "includes": "", "excludes": ""})
            st.rerun()

    st.markdown(" ")

    with st.form("table_yaml_form"):
        st.markdown("#### Table Metadata")
        mc1, mc2 = st.columns(2)
        with mc1:
            tbl_name   = st.text_input("Table Name *", placeholder="e.g. customer")
            tbl_public = st.checkbox("Public", value=True)
        with mc2:
            tbl_desc = st.text_area("Description", placeholder="e.g. Contains customer demographic and transaction data.", height=100)

        if st.session_state.tbl_joins:
            st.divider()
            st.markdown("#### Joins")
            for i, j in enumerate(st.session_state.tbl_joins):
                jc1, jc2, jc3, jc4 = st.columns([2.5, 2, 4, 0.8])
                with jc1: st.session_state.tbl_joins[i]["name"] = st.text_input("Join Name", value=j["name"], key=f"j_name_{i}", placeholder="e.g. branch")
                with jc2: st.session_state.tbl_joins[i]["relationship"] = st.selectbox("Relationship", JOIN_RELS, index=JOIN_RELS.index(j["relationship"]) if j["relationship"] in JOIN_RELS else 0, key=f"j_rel_{i}")
                with jc3: st.session_state.tbl_joins[i]["sql"] = st.text_input("SQL", value=j["sql"], key=f"j_sql_{i}", placeholder="{TABLE.BRANCH} = {branch.OFFICE_NAME}")
                with jc4:
                    st.markdown("<br><br>", unsafe_allow_html=True)
                    if st.form_submit_button("❌", key=f"rm_join_{i}"):
                        st.session_state.tbl_joins.pop(i); st.rerun()

        if st.session_state.tbl_dimensions:
            st.divider()
            st.markdown("#### Dimensions")
            for i, d in enumerate(st.session_state.tbl_dimensions):
                dc1, dc2, dc3, dc4 = st.columns([2.5, 2, 3.5, 0.8])
                with dc1:
                    st.session_state.tbl_dimensions[i]["name"]   = st.text_input("Name",   value=d["name"],   key=f"d_name_{i}", placeholder="e.g. customer_id")
                    st.session_state.tbl_dimensions[i]["column"] = st.text_input("Column", value=d["column"], key=f"d_col_{i}",  placeholder="e.g. customer_id")
                with dc2:
                    st.session_state.tbl_dimensions[i]["type"]        = st.selectbox("Type", DIM_TYPES, index=DIM_TYPES.index(d["type"]) if d["type"] in DIM_TYPES else 0, key=f"d_type_{i}")
                    st.session_state.tbl_dimensions[i]["primary_key"] = st.checkbox("Primary Key", value=d["primary_key"], key=f"d_pk_{i}")
                    st.session_state.tbl_dimensions[i]["public"]      = st.checkbox("Public",      value=d["public"],      key=f"d_pub_{i}")
                with dc3:
                    st.session_state.tbl_dimensions[i]["description"] = st.text_area("Description", value=d["description"], key=f"d_desc_{i}", height=120)
                with dc4:
                    st.markdown("<br><br>", unsafe_allow_html=True)
                    if st.form_submit_button("❌", key=f"rm_dim_{i}"):
                        st.session_state.tbl_dimensions.pop(i); st.rerun()
                st.markdown("---")

        if st.session_state.tbl_measures:
            st.divider()
            st.markdown("#### Measures")
            for i, m in enumerate(st.session_state.tbl_measures):
                ms1, ms2, ms3, ms4 = st.columns([2.5, 2, 3.5, 0.8])
                with ms1:
                    st.session_state.tbl_measures[i]["name"] = st.text_input("Name", value=m["name"], key=f"m_name_{i}", placeholder="e.g. total_customers")
                    st.session_state.tbl_measures[i]["sql"]  = st.text_input("SQL Expression", value=m["sql"], key=f"m_sql_{i}", placeholder="COUNT(DISTINCT {customer_id})")
                with ms2:
                    st.session_state.tbl_measures[i]["type"] = st.selectbox("Type", MEASURE_TYPES, index=MEASURE_TYPES.index(m["type"]) if m["type"] in MEASURE_TYPES else 0, key=f"m_type_{i}")
                with ms3:
                    st.session_state.tbl_measures[i]["description"] = st.text_area("Description", value=m["description"], key=f"m_desc_{i}", height=100)
                with ms4:
                    st.markdown("<br><br>", unsafe_allow_html=True)
                    if st.form_submit_button("❌", key=f"rm_meas_{i}"):
                        st.session_state.tbl_measures.pop(i); st.rerun()
                st.markdown("---")

        if st.session_state.tbl_segments:
            st.divider()
            st.markdown("#### Segments")
            for i, s in enumerate(st.session_state.tbl_segments):
                sc1, sc2, sc3 = st.columns([3, 3, 0.8])
                with sc1:
                    st.session_state.tbl_segments[i]["name"] = st.text_input("Segment Name", value=s["name"], key=f"s_name_{i}", placeholder="e.g. high_value_customers")
                    st.session_state.tbl_segments[i]["sql"]  = st.text_input("SQL Filter",   value=s["sql"],  key=f"s_sql_{i}",  placeholder="e.g. {customer.lifetime_value} > 1000")
                with sc2:
                    st.session_state.tbl_segments[i]["description"] = st.text_input("Description", value=s["description"], key=f"s_desc_{i}", placeholder="e.g. Filters customers with high lifetime value.")
                    st.markdown("**User Groups (meta > secure)**")
                    sg1, sg2 = st.columns(2)
                    with sg1: st.session_state.tbl_segments[i]["includes"] = st.text_input("Includes (comma-separated)", value=s.get("includes", ""), key=f"s_inc_{i}", placeholder="india, us")
                    with sg2: st.session_state.tbl_segments[i]["excludes"] = st.text_input("Excludes (comma-separated)", value=s.get("excludes", ""), key=f"s_exc_{i}", placeholder="default")
                with sc3:
                    st.markdown("<br><br>", unsafe_allow_html=True)
                    if st.form_submit_button("❌", key=f"rm_seg_{i}"):
                        st.session_state.tbl_segments.pop(i); st.rerun()
                st.markdown("---")

        st.markdown(" ")
        generate_yaml = st.form_submit_button("Generate Table YAML", use_container_width=True)

    if generate_yaml:
        if not tbl_name.strip():
            st.error("Table Name is required.")
        else:
            segments_data = []
            for s in st.session_state.tbl_segments:
                if not s.get("name", "").strip(): continue
                segments_data.append({
                    "name": s["name"], "sql": s["sql"], "description": s.get("description", ""),
                    "includes": [g.strip() for g in s.get("includes", "").split(",") if g.strip()],
                    "excludes": [g.strip() for g in s.get("excludes", "").split(",") if g.strip()],
                })
            table_data = {
                "name": tbl_name.strip(), "description": tbl_desc.strip(), "public": tbl_public,
                "joins": st.session_state.tbl_joins, "dimensions": st.session_state.tbl_dimensions,
                "measures": st.session_state.tbl_measures, "segments": segments_data,
            }
            st.session_state.generated_table_yaml = generate_table_yaml(table_data)
            st.session_state.tbl_name_for_file    = tbl_name.strip()

    if "generated_table_yaml" in st.session_state:
        st.markdown("### Table YAML Preview")
        st.code(st.session_state.generated_table_yaml, language="yaml")
        st.download_button(
            label="⬇ Download Table YAML",
            data=st.session_state.generated_table_yaml,
            file_name=f"{st.session_state.get('tbl_name_for_file', 'table')}.yml",
            mime="text/yaml",
            use_container_width=True
        )


# ─────────────────────────────────────────────────────────────────────────────
# VIEW YAML BUILDER
# ─────────────────────────────────────────────────────────────────────────────
elif section == "view":
    st.subheader("View YAML Builder")

    for key, default in [("view_tags",[""]), ("view_metric_excludes",[""]), ("view_tables",[])]:
        if key not in st.session_state:
            st.session_state[key] = default

    bc1, bc2, bc3 = st.columns(3)
    with bc1:
        if st.button("➕ Add Tag"): st.session_state.view_tags.append(""); st.rerun()
    with bc2:
        if st.button("➕ Add Metric Exclude"): st.session_state.view_metric_excludes.append(""); st.rerun()
    with bc3:
        if st.button("➕ Add Table (join path)"): st.session_state.view_tables.append({"join_path":"","prefix":True,"includes":""}); st.rerun()

    st.markdown(" ")

    with st.form("view_yaml_form"):
        st.markdown("#### View Metadata")
        vm1, vm2 = st.columns(2)
        with vm1:
            view_name   = st.text_input("View Name *", placeholder="e.g. customer_lifetime_value")
            view_public = st.checkbox("Public", value=True)
        with vm2:
            view_desc = st.text_area("Description", placeholder="e.g. Measures total revenue generated per customer over their lifetime.", height=100)

        st.divider()
        st.markdown("#### Meta")
        view_title = st.text_input("Title", placeholder="e.g. Customer Lifetime Value")

        st.markdown("**Tags**")
        st.caption("Format: DPDomain.Marketing  |  DPUsecase.Customer Segmentation  |  DPTier.Consumer Aligned")
        updated_tags = []
        for i, tag in enumerate(st.session_state.view_tags):
            tc1, tc2 = st.columns([5,1])
            with tc1:
                val = st.text_input(f"Tag {i+1}", value=tag, key=f"vtag_{i}", placeholder="e.g. DPDomain.Retail")
                updated_tags.append(val)
            with tc2:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.form_submit_button("❌", key=f"rm_tag_{i}"):
                    st.session_state.view_tags.pop(i); st.rerun()

        st.divider()
        st.markdown("#### Metric")
        met1, met2, met3 = st.columns(3)
        with met1: metric_expr = st.text_input("Cron Expression", value="*/45  * * * *")
        with met2: metric_tz   = st.text_input("Timezone", value="UTC")
        with met3: metric_win  = st.text_input("Window", value="day")

        st.markdown("**Metric Excludes**")
        updated_excludes = []
        for i, exc in enumerate(st.session_state.view_metric_excludes):
            ec1, ec2 = st.columns([5,1])
            with ec1:
                val = st.text_input(f"Exclude {i+1}", value=exc, key=f"vexc_{i}", placeholder="e.g. total_customers")
                updated_excludes.append(val)
            with ec2:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.form_submit_button("❌", key=f"rm_exc_{i}"):
                    st.session_state.view_metric_excludes.pop(i); st.rerun()

        if st.session_state.view_tables:
            st.divider()
            st.markdown("#### Tables (Join Paths)")
            for i, t in enumerate(st.session_state.view_tables):
                tc1, tc2, tc3, tc4 = st.columns([2, 1, 5, 0.8])
                with tc1: st.session_state.view_tables[i]["join_path"] = st.text_input("Join Path", value=t["join_path"], key=f"vt_jp_{i}", placeholder="e.g. purchase")
                with tc2: st.session_state.view_tables[i]["prefix"]    = st.checkbox("Prefix", value=t.get("prefix", True), key=f"vt_pre_{i}")
                with tc3: st.session_state.view_tables[i]["includes"]  = st.text_area("Includes (one per line)", value=t.get("includes",""), key=f"vt_inc_{i}", height=120, placeholder="customer_id\npurchase_date")
                with tc4:
                    st.markdown("<br><br>", unsafe_allow_html=True)
                    if st.form_submit_button("❌", key=f"rm_vt_{i}"):
                        st.session_state.view_tables.pop(i); st.rerun()
                st.markdown("---")

        st.markdown(" ")
        generate_view = st.form_submit_button("Generate View YAML", use_container_width=True)

    st.session_state.view_tags            = updated_tags
    st.session_state.view_metric_excludes = updated_excludes

    if generate_view:
        if not view_name.strip():
            st.error("View Name is required.")
        else:
            tables_data = []
            for t in st.session_state.view_tables:
                if not t.get("join_path","").strip(): continue
                inc_list = [ln.strip() for ln in t.get("includes","").splitlines() if ln.strip()]
                tables_data.append({"join_path": t["join_path"].strip(), "prefix": t.get("prefix", True), "includes": inc_list})
            view_data = {
                "name": view_name.strip(), "description": view_desc.strip(), "public": view_public,
                "meta": {
                    "title": view_title.strip(),
                    "tags":  [t.strip() for t in st.session_state.view_tags if t.strip()],
                    "metric": {
                        "expression": metric_expr.strip(), "timezone": metric_tz.strip(),
                        "window": metric_win.strip(),
                        "excludes": [e.strip() for e in st.session_state.view_metric_excludes if e.strip()],
                    }
                },
                "tables": tables_data,
            }
            st.session_state.generated_view_yaml = generate_view_yaml(view_data)
            st.session_state.view_name_for_file  = view_name.strip()

    if "generated_view_yaml" in st.session_state:
        st.markdown("### View YAML Preview")
        st.code(st.session_state.generated_view_yaml, language="yaml")
        st.download_button("⬇ Download View YAML", data=st.session_state.generated_view_yaml,
                           file_name=f"{st.session_state.get('view_name_for_file','view')}.yml",
                           mime="text/yaml", use_container_width=True)


# ─────────────────────────────────────────────────────────────────────────────
# LENS DEPLOYMENT BUILDER
# ─────────────────────────────────────────────────────────────────────────────
elif section == "lens":
    st.subheader("Lens Deployment Builder")

    for key, default in [
        ("lens_tags",       ["lens"]),
        ("lens_secrets",    [{"name": "", "allKeys": True}]),
        ("lens_sync_flags", ["--ref=main"]),
    ]:
        if key not in st.session_state:
            st.session_state[key] = default

    ab1, ab2, ab3 = st.columns(3)
    with ab1:
        if st.button("➕ Add Tag"):     st.session_state.lens_tags.append(""); st.rerun()
    with ab2:
        if st.button("➕ Add Secret"):  st.session_state.lens_secrets.append({"name": "", "allKeys": True}); st.rerun()
    with ab3:
        if st.button("➕ Add Sync Flag"): st.session_state.lens_sync_flags.append(""); st.rerun()

    st.markdown(" ")

    with st.form("lens_form"):
        st.markdown("#### Basic Info")
        bl1, bl2 = st.columns(2)
        with bl1:
            lens_name    = st.text_input("Name *", placeholder="e.g. customer-analytics-lens")
            lens_layer   = st.text_input("Layer", value="user")
            lens_compute = st.text_input("Compute", value="runnable-default")
        with bl2:
            lens_desc = st.text_area("Description", placeholder="e.g. Semantic model for customer analytics data product.", height=120)

        st.markdown("**Tags**")
        updated_lens_tags = []
        for i, tag in enumerate(st.session_state.lens_tags):
            tc1, tc2 = st.columns([5, 1])
            with tc1:
                val = st.text_input(f"Tag {i+1}", value=tag, key=f"ltag_{i}", placeholder="e.g. lens")
                updated_lens_tags.append(val)
            with tc2:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.form_submit_button("❌", key=f"rm_ltag_{i}"):
                    st.session_state.lens_tags.pop(i); st.rerun()

        st.divider()
        st.markdown("#### Secrets")
        for i, s in enumerate(st.session_state.lens_secrets):
            sc1, sc2, sc3 = st.columns([4, 2, 0.8])
            with sc1: st.session_state.lens_secrets[i]["name"]    = st.text_input("Secret Name", value=s["name"], key=f"sec_name_{i}", placeholder="e.g. customer-dp-github-cred")
            with sc2: st.session_state.lens_secrets[i]["allKeys"] = st.checkbox("allKeys", value=s.get("allKeys", True), key=f"sec_ak_{i}")
            with sc3:
                st.markdown("<br><br>", unsafe_allow_html=True)
                if st.form_submit_button("❌", key=f"rm_sec_{i}"):
                    st.session_state.lens_secrets.pop(i); st.rerun()

        st.divider()
        st.markdown("#### Source")
        src1, src2, src3 = st.columns(3)
        with src1: source_type    = st.text_input("Type",    value="minerva")
        with src2: source_name    = st.text_input("Name",    placeholder="e.g. miniature")
        with src3: source_catalog = st.text_input("Catalog", placeholder="e.g. icebase")

        st.divider()
        st.markdown("#### Repo")
        repo_url     = st.text_input("URL", placeholder="e.g. https://github.com/org/CustomerAnalyticsDP")
        repo_basedir = st.text_input("lensBaseDir", placeholder="e.g. CustomerAnalyticsDP/build/model")

        st.markdown("**Sync Flags**")
        updated_sync_flags = []
        for i, sf_flag in enumerate(st.session_state.lens_sync_flags):
            sfc1, sfc2 = st.columns([5, 1])
            with sfc1:
                val = st.text_input(f"Flag {i+1}", value=sf_flag, key=f"lsf_{i}", placeholder="e.g. --ref=main")
                updated_sync_flags.append(val)
            with sfc2:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.form_submit_button("❌", key=f"rm_lsf_{i}"):
                    st.session_state.lens_sync_flags.pop(i); st.rerun()

        st.divider()
        st.markdown("#### API, Worker, Router & Metric")
        st.caption("Comments for envs and iris are auto-included in output. Fill resources below.")

        LOG_LEVELS = ["info", "debug", "warn", "error"]

        st.markdown("**API**")
        a1, a2, a3, a4, a5, a6 = st.columns(6)
        with a1: api_replicas = st.number_input("Replicas", min_value=1, value=1, key="api_rep")
        with a2: api_loglevel = st.selectbox("Log Level", LOG_LEVELS, index=0, key="api_ll")
        with a3: api_req_cpu  = st.text_input("Req CPU",  value="100m",  key="api_rcpu")
        with a4: api_req_mem  = st.text_input("Req Mem",  value="256Mi", key="api_rmem")
        with a5: api_lim_cpu  = st.text_input("Lim CPU",  value="500m",  key="api_lcpu")
        with a6: api_lim_mem  = st.text_input("Lim Mem",  value="500Mi", key="api_lmem")

        st.markdown("**Worker**")
        w1, w2, w3, w4, w5, w6 = st.columns(6)
        with w1: wkr_replicas = st.number_input("Replicas", min_value=1, value=1, key="wkr_rep")
        with w2: wkr_loglevel = st.selectbox("Log Level", LOG_LEVELS, index=1, key="wkr_ll")
        with w3: wkr_req_cpu  = st.text_input("Req CPU",  value="100m",  key="wkr_rcpu")
        with w4: wkr_req_mem  = st.text_input("Req Mem",  value="256Mi", key="wkr_rmem")
        with w5: wkr_lim_cpu  = st.text_input("Lim CPU",  value="500m",  key="wkr_lcpu")
        with w6: wkr_lim_mem  = st.text_input("Lim Mem",  value="500Mi", key="wkr_lmem")

        st.markdown("**Router**")
        r1, r2, r3, r4, r5 = st.columns(5)
        with r1: rtr_loglevel = st.selectbox("Log Level", LOG_LEVELS, index=0, key="rtr_ll")
        with r2: rtr_req_cpu  = st.text_input("Req CPU",  value="100m",  key="rtr_rcpu")
        with r3: rtr_req_mem  = st.text_input("Req Mem",  value="256Mi", key="rtr_rmem")
        with r4: rtr_lim_cpu  = st.text_input("Lim CPU",  value="500m",  key="rtr_lcpu")
        with r5: rtr_lim_mem  = st.text_input("Lim Mem",  value="500Mi", key="rtr_lmem")

        st.markdown("**Metric**")
        met_loglevel = st.selectbox("Log Level", LOG_LEVELS, index=0, key="met_ll")

        st.markdown(" ")
        generate_lens = st.form_submit_button("Generate Lens Deployment YAML", use_container_width=True)

    st.session_state.lens_tags       = updated_lens_tags
    st.session_state.lens_sync_flags = updated_sync_flags

    if generate_lens:
        if not lens_name.strip():
            st.error("Name is required.")
        else:
            lens_data = {
                "name": lens_name.strip(), "layer": lens_layer.strip(),
                "description": lens_desc.strip(), "compute": lens_compute.strip(),
                "tags":    [t.strip() for t in st.session_state.lens_tags if t.strip()],
                "secrets": st.session_state.lens_secrets,
                "source":  {"type": source_type.strip(), "name": source_name.strip(), "catalog": source_catalog.strip()},
                "repo":    {"url": repo_url.strip(), "lensBaseDir": repo_basedir.strip(),
                            "syncFlags": [f.strip() for f in st.session_state.lens_sync_flags if f.strip()]},
                "api":    {"replicas": api_replicas, "logLevel": api_loglevel, "req_cpu": api_req_cpu, "req_mem": api_req_mem, "lim_cpu": api_lim_cpu, "lim_mem": api_lim_mem},
                "worker": {"replicas": wkr_replicas, "logLevel": wkr_loglevel, "req_cpu": wkr_req_cpu, "req_mem": wkr_req_mem, "lim_cpu": wkr_lim_cpu, "lim_mem": wkr_lim_mem},
                "router": {"logLevel": rtr_loglevel, "req_cpu": rtr_req_cpu, "req_mem": rtr_req_mem, "lim_cpu": rtr_lim_cpu, "lim_mem": rtr_lim_mem},
                "metric": {"logLevel": met_loglevel},
            }
            st.session_state.generated_lens_yaml = generate_lens_yaml(lens_data)
            st.session_state.lens_name_for_file  = lens_name.strip()

    if "generated_lens_yaml" in st.session_state:
        st.markdown("### Lens Deployment YAML Preview")
        st.code(st.session_state.generated_lens_yaml, language="yaml")
        st.download_button(
            "⬇ Download Lens Deployment YAML",
            data=st.session_state.generated_lens_yaml,
            file_name=f"{st.session_state.get('lens_name_for_file', 'lens')}.yml",
            mime="text/yaml",
            use_container_width=True,
        )