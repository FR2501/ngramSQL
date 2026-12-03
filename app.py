import streamlit as st

import state

st.set_page_config(page_title="ngramSQL", layout="wide")

corpora = state.get_database().corpora
if st.session_state.get("corpus") not in corpora:
    st.session_state.pop("corpus", None)  # stale selection (corpus no longer exists)

if corpora:
    st.sidebar.selectbox("Corpus", corpora, key="corpus")
else:
    st.sidebar.warning("No corpus found. Add a two-column (tokens, frequency) parquet file to data.")

pg = st.navigation([
    st.Page("views/ngram_viewer.py", title="Ngram Viewer"),
    st.Page("views/query_builder.py", title="Query Builder"),
    st.Page("views/free_sql.py", title="Free SQL")
])
pg.run()

