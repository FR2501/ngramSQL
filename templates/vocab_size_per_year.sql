SELECT year, COUNT(DISTINCT tokens) AS vocab_size
FROM :corpus_abs
WHERE year BETWEEN :year_start AND :year_end
  AND value > 0
GROUP BY year
ORDER BY year