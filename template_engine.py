from __future__ import annotations
import re
from pathlib import Path
from typing import Dict, List, Optional

import db

TEMPLATES_DIR = Path("templates")

# A single colon, not adjacent to another colon, followed by an identifier
PARAM_PATTERN = re.compile(r"(?<!:):([A-Za-z_]\w*)")

# --- Special-case hacks ---------------------------------------------------
# Every param is normally substituted completely literally.
# The following are deliberate exceptions: 
# 
## ngram_tokens
# A param called exactly "ngram_tokens" gets its raw text ("the cat") 
# split on whitespace and turned into a DuckDB list literal (['the', 'cat']) 
# before substitution. 
# 
# This exception exists because :ngram_tokens shows up in most templates 
# and typing the full list literal by hand every time is annoying. 
# 
## corpus, corpus_abs, corpus_rel
# These are filled in automatically from the corpus selection dropdown menu.
NGRAM_TOKENS_PARAM = "ngram_tokens"

CORPUS_PARAM = "corpus"
CORPUS_ABS_PARAM = "corpus_abs"
CORPUS_REL_PARAM = "corpus_rel"
RESERVED_PARAMS = (CORPUS_PARAM, CORPUS_ABS_PARAM, CORPUS_REL_PARAM)


def _ngram_tokens_literal(text: str) -> str:
    words = text.split()
    quoted = ["'" + w.replace("'", "''") + "'" for w in words]
    return "[" + ", ".join(quoted) + "]"


def _corpus_identifier(param: str, corpus: str) -> str:
    if param == CORPUS_PARAM:
        return db.quote_identifier(corpus)
    if param == CORPUS_ABS_PARAM:
        return db.quote_identifier(corpus + "_abs")
    return db.quote_identifier(corpus + "_rel")


# --- Back to the regularly scheduled programming ----------------------

def list_templates(templates_dir: Path = TEMPLATES_DIR) -> List[Path]:
    if not templates_dir.exists():
        return []
    return sorted(templates_dir.glob("*.sql"))


def extract_params(sql_text: str) -> List[str]:
    seen: List[str] = []

    for m in PARAM_PATTERN.finditer(sql_text):
        name = m.group(1)
        if name not in seen:
            seen.append(name)

    return seen


def render(sql_text: str, values: Dict[str, str], corpus: Optional[str] = None) -> str:

    def _sub(m: re.Match) -> str:
        name = m.group(1)
        if name in RESERVED_PARAMS:
            if corpus is None:
                return m.group(0)
            return _corpus_identifier(name, corpus)
        if name not in values:
            return m.group(0)
        if name == NGRAM_TOKENS_PARAM:
            return _ngram_tokens_literal(values[name])
        return values[name]

    return PARAM_PATTERN.sub(_sub, sql_text)


