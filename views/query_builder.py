import streamlit as st

import db
import result_chart
import state
import template_engine as te

st.title("Query Builder")

template_files = te.list_templates()

store = st.session_state.setdefault("qb_store", {"template": None, "params": {}})

if not template_files:
    st.info(f"No templates found in {te.TEMPLATES_DIR}. Add a .sql file with :param placeholders.")
    st.stop()

names = [p.stem for p in template_files]
if "qb_template" not in st.session_state and store["template"] in names:
    st.session_state["qb_template"] = store["template"]
selected_name = st.selectbox("Template", names, key="qb_template")
store["template"] = selected_name
selected_path = template_files[names.index(selected_name)]
sql_text = selected_path.read_text()

all_params = te.extract_params(sql_text)
params = [p for p in all_params if p not in te.RESERVED_PARAMS]  # reserved ones get no input field

corpus = state.get_selected_corpus()
if corpus is None and len(params) < len(all_params):
    st.error("This template needs a corpus, but none is available. Add a corpus parquet file to data.")
    st.stop()


left, right = st.columns(2)

values = {}
with left:
    st.subheader("Parameters")
    if not params:
        st.caption("This template has no :param placeholders.")
    for p in params:
        help_text = (
            "Space-separated words, e.g. `the cat`, no brackets or quotes needed"
            if p == te.NGRAM_TOKENS_PARAM
            else None
        )
        key = f"qb_param_{selected_name}_{p}"

        if key not in st.session_state:
            st.session_state[key] = store["params"].get(p, "")
            
        values[p] = st.text_input(p, key=key, help=help_text)
        store["params"][p] = values[p]

rendered_sql = te.render(sql_text, values, corpus)

with right:
    st.subheader("SQL")
    st.code(rendered_sql, language="sql")

if st.button("Run"):
    with st.spinner("Running..."):
        df, truncated, error, timing = state.run_query(rendered_sql, row_cap=db.DEFAULT_ROW_CAP)

    if error:
        st.error(f"Query failed: {error}")
    else:
        if truncated:
            st.warning(f"Showing first {db.DEFAULT_ROW_CAP} rows only.")
        st.dataframe(df, use_container_width=True)
        
        if timing is not None:
            st.caption(timing.describe())

        if df is not None:
            chart_df, note = result_chart.build_chart_dataframe(df)
            if chart_df is not None:
                st.line_chart(chart_df)
            elif note:
                st.caption(note)