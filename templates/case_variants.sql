SELECT DISTINCT g.tokens
FROM :corpus g
WHERE list_transform(g.tokens, lambda x: lower(x)) = list_transform(:ngram_tokens, lambda x: lower(x))