import streamlit as st
from streamlit_ace import st_ace

import db
import result_chart
import timeout_exec

st.title("Free SQL")

sql = st_ace(
    placeholder = "SELECT * FROM gbnc_english LIMIT 10",
    language = "sql",
    theme = "twilight",
    keybinding = "vscode",
    min_lines = 8,
    auto_update = False,
    key = "free_sql_editor"
)

sql_changed = (sql != st.session_state.get("free_sql_last_seen"))
st.session_state["free_sql_last_seen"] = sql

if sql_changed and sql.strip():
    with st.spinner("Executing query ..."):
        df, truncated, error, timing = timeout_exec.run_with_timeout(sql, row_cap=db.DEFAULT_ROW_CAP)

        if error:
            st.error(f"Query failed: {error}")
        else:
            if truncated:
                st.warning(f"Showing first {db.DEFAULT_ROW_CAP} rows only.")

            st.dataframe(df, width='stretch')
            if timing is not None:
                st.caption(timing.describe())

            if df is not None:
                chart_df, note = result_chart.build_chart_dataframe(df)

                if chart_df is not None:
                    st.line_chart(chart_df)
                elif note is not None:
                    st.caption(note)