import duckdb
import streamlit as st
import pandas as pd

import queries
import state
from sync import GateTimeout


corpus = state.get_selected_corpus()

st.title("Ngram Viewer")

if corpus is None:
    st.error("No corpus availabe: add a two-column (tokens, frequency) parquet file to the data directory.")
    st.stop()

st.caption(f"Corpus: {corpus}")

ngram_input = st.text_input(
    "n-grams (comma-separated)",
    value="",
    help="matched exactly as typed (case-sensitive, no normalization)",
)

ngram_texts = [t.strip() for t in ngram_input.split(",") if t.strip()]

if ngram_texts:
    try:
        with state.get_database().reading() as read:
            series_list, not_found = queries.get_ngram_series(read.cursor(), corpus, ngram_texts)
    except GateTimeout:
        st.info(state.UPDATING_MESSAGE)
        st.stop()
    except duckdb.CatalogException:
        st.error(f"Table for corpus {corpus} not found in the database.")
        st.stop()

    if not_found:
        st.warning(f"Not found in corpus: {', '.join(not_found)}")

    if series_list:
        min_year, max_year = queries.get_series_year_bounds(series_list)

        if min_year == max_year:
            year_start, year_end = min_year, max_year
            st.caption(f"Only one year of data found ({min_year}).")
        else:
            year_start, year_end = st.slider("Year range", min_year, max_year, (min_year, max_year))

        show_raw = st.checkbox("Show raw counts instead of relative frequency", value=False)

        frames = []
        for s in series_list:
            clipped = s.clip(year_start, year_end)
            values = clipped.freq if show_raw else clipped.rel_freq
            frames.append(pd.DataFrame({"year": clipped.years, clipped.ngram_text: values}))

        merged = frames[0]
        for f in frames[1:]:
            merged = merged.merge(f, on="year", how="outer")
        merged = merged.sort_values("year").set_index("year")

        st.line_chart(merged)
    else:
        st.info("Nothing to display, none of the n-grams were found.")
else:
    st.info("Enter one or more n-grams above, separated by commas.")