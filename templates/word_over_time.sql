SELECT tokens, year, value
FROM :corpus_abs
WHERE tokens = :ngram_tokens AND year BETWEEN :year_start AND :year_end
ORDER BY year;