SELECT a.year, a.value AS freq, r.value AS rel_freq
FROM :corpus_abs a
JOIN :corpus_rel r ON a.tokens = r.tokens AND a.year = r.year
WHERE a.tokens = :ngram_tokens
  AND a.year IN (:year_a, :year_b)
ORDER BY a.year