SELECT tokens, SUM(value) AS total_freq
FROM :corpus_abs
WHERE year BETWEEN :year_start AND :year_end
GROUP BY tokens
ORDER BY total_freq DESC
LIMIT :n