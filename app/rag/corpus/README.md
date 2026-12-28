# Acervo autoral

`tarot.json`: por carta, texto de pé, invertida, amor, trabalho e uma pergunta para refletir.
`astrology.json`: planetas, signos, casas e aspectos; `seed.py` combina planeta e signo.

Textos próprios do Arcana (AGPL-3.0-or-later). Ao mudar o conteúdo, aumente `SEED_VERSION` em
`app/rag/seed.py` e rode `python -m scripts.manage seed` (e `embed`, se usar embeddings).
