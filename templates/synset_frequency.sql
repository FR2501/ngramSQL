SELECT a.tokens, a.year, a.value
FROM (SELECT DISTINCT unnest(synset) AS member
      FROM wordnet_synsets
      WHERE list_contains(synset, ':word')) m
JOIN :corpus_abs a ON a.tokens = [m.member]
WHERE a.year BETWEEN :year_start AND :year_end
ORDER BY a.year