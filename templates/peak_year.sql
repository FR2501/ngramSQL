SELECT tokens, year, value AS freq
FROM :corpus_abs
WHERE tokens = :ngram_tokens
ORDER BY value DESC
LIMIT 1