# Arcana Backend 🔮

API Python para tarot e astrologia natal com persistência, RAG e agentes.
Frontend: https://github.com/FATEC-BOYS/arcana-frontend
Licença: AGPL-3.0-or-later; consulte LICENSE e NOTICE.md.

Versão 0.3.0 — escopo V1 implementado; homologação externa depende da configuração abaixo.

## Implementado

- Cadastro/login, tokens opacos, refresh rotativo, logout global, perfil e exclusão em cascata.
- Recuperação de senha por token de uso único + outbox SMTP (opcional).
- Catálogo autoral de 78 cartas e sorteio sem repetição com inversões opcionais.
- Tiragens persistidas e idempotentes: carta diária ou três cartas.
- Mapas natais calculados offline com Kerykeion 6.0.4 + Swiss Ephemeris.
- Validação de fuso IANA, horários inexistentes/ambíguos e coordenadas; SVG e horário desconhecido.
- Interpretação e revisão com LangGraph, até uma correção, JSON estruturado e citações verificadas.
- Fila durável em PostgreSQL com lease, retomada e bloqueio de resultados de workers antigos.
- Chat contextual, fontes, diário/favoritos, SSE retomável, limites por usuário.
- Documentos versionados e trechos de RAG com FK, licença e versão ativa única.
- Acervo introdutório original, ingestão CLI e embeddings opcionais em pgvector.
- Histórico técnico de modelo/prompt, tokens, chamadas e duração, sem conteúdo nos logs.
- Telemetria LangGraph por etapa (tempo/status/revisões) e relatório operacional agregado, sem dados pessoais.
- Testes offline de revisão/correção, benchmark de 57 casos sintéticos (tarot + astrologia), juiz LLM opcional, regressões e orçamento de API explícito.

## Executar com Docker

```bash
cp .env.example .env
docker compose up --build -d
```

O serviço init executa migrações e seed; depois API e worker iniciam.
API: http://localhost:8000/docs. Sem OPENAI_API_KEY, cálculos e sorteios funcionam,
mas a interpretação assíncrona termina com `llm_not_configured`. Nenhuma leitura fictícia
é apresentada como real. Após configurar a chave/reiniciar worker, use o endpoint retry.

## Sem Docker (Python 3.12+)

Swiss Ephemeris pode exigir compilador C/C++ no sistema para instalar pyswisseph.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock
pip install --no-deps -e .
cp .env.example .env
python -m scripts.bootstrap
uvicorn app.main:app --reload --no-access-log
```

Em outro terminal, com o mesmo ambiente: `python -m app.jobs.worker`.
PostgreSQL + extensão pgvector são necessários para o uso normal. SQLite é usado somente
nos testes rápidos; locks e busca vetorial de produção são exercitados no CI PostgreSQL.

## RAG

`python -m scripts.manage seed` adiciona acervo curto, original e introdutório.
Por padrão a recuperação usa tags das cartas/planetas, sem chamadas de embeddings.
`python -m scripts.manage embed` usa a chave OpenAI para gerar embeddings de 1536 dimensões
para o acervo; PostgreSQL passa a usar similaridade cosseno. Há custo de API.
O modelo de embeddings deve permanecer o mesmo entre ingestão e consulta.

A leitura só recebe trechos sobre os próprios fatos: a etiqueta nomeia o fato inteiro
(`major-00:reversed`, `sun:Can`), e cada fato tem sua vez até `RETRIEVAL_LIMIT` (36). Com
embeddings, a proximidade com a pergunta decide quais trechos de cada fato vêm primeiro.
O acervo autoral fica em `app/rag/corpus`.

Importação: `python -m scripts.manage ingest caminho/documento.json`.
Schema: source, version, license, topic (`tarot`/`astrology`) e `sections`, cada uma com
heading, tags e text. Um texto curto sobre um só assunto pode usar `tags` e `text` direto.
Etiquetas: carta `major-00`, carta e posição `major-00:upright`/`:reversed`, posicionamento
`sun:Can`, `ascendant:Can`, `house-4`, `aspect-square` e `general` (vale para qualquer leitura).
O texto é dividido entre frases, em até 1200 caracteres, repetindo o título da seção.

## Proteção das perguntas e respostas

Antes da interpretação, o texto perde caracteres invisíveis, passa pela moderação da OpenAI
(gratuita, `MODERATION_MODEL`) e por um classificador (uma chamada de chat). Perguntas barradas
terminam com `error_code` `guard_crisis`, `guard_violence_victim`, `guard_harm`,
`guard_offensive`, `guard_sexual` ou `guard_injection`, sem interpretação e sem nova tentativa.
A resposta passa pelo revisor, pela moderação e por uma busca de trechos das instruções
(`unsafe_answer`). Se a proteção estiver indisponível, a leitura não é gerada.
`python -m scripts.evaluate_guard --max-calls 40` mede acertos com casos sintéticos (pago).
Não importe material sem direito de uso. Não há upload público para o acervo global.

## Autenticação / frontend

Bearer token no header Authorization; access expira em 15 min, refresh em 30 dias.
O refresh rotaciona ambos. Logout revoga todas as sessões. Não colocar tokens em URLs.
SSE usa fetch streaming com Authorization e Last-Event-ID, não EventSource nativo.
Cada conexão dura no máximo 120s; reconectar e buscar o recurso para obter o resultado.
Cadastrar SMTP e executar `docker compose --profile mail up -d` para recuperação de senha.
O frontend ainda precisa implementar consumo do token do fragmento /redefinir-senha#token=...

## Verificação

```bash
python -m ruff check .
python -m pytest -q
```

Testes de modelo usam doubles explícitos, sem gasto e sem testar a qualidade de um modelo real.
Os testes astrológicos calculam posições reais. CI também aplica migrações e testa PostgreSQL.
Leia docs/architecture.md, docs/api-contract.md e docs/roadmap.md antes de publicar.

## Evolução do banco

A migração 0003 liga leituras aos mapas do mesmo usuário e normaliza documentos do RAG.
A 0004 acrescenta cotas persistentes, sequência de mensagens, retomada de jobs e proveniência dos vetores.
A 0005 acrescenta uma coluna JSON de telemetria na tabela generation_runs (dados legados recebem {}).
Em instalações existentes: `python -m scripts.bootstrap` aplica migrações e seed idempotente.
Preserva snapshots, IDs de trechos e embeddings. Faça backup antes de atualizar um banco com dados.
O backfill exige conexão online; fontes com versões precisam seguir a política em docs/architecture.md.

## Operação da V1

Consulte [deploy.md](docs/deploy.md) para configurar API, worker, banco e SMTP.
`GET /capabilities` informa recursos configurados, sem expor segredos; `GET /me/usage`
informa cotas por dia UTC. Excluir uma leitura não devolve cota. Retentativas manuais
consomem cota; retentativas automáticas respeitam MAX_JOB_ATTEMPTS e usam backoff.

```bash
python -m scripts.doctor
python -m scripts.evaluate --output /tmp/arcana-offline.json
python -m scripts.observability --days 7
python -m scripts.maintenance
# Aplica a limpeza, após revisar o dry run:
python -m scripts.maintenance --apply
python -m scripts.openapi
```

Doctor não chama o provedor: configuração presente não comprova credencial válida.
Evaluate padrão verifica 57 casos sintéticos, gratuitos; `--live` exige limites explícitos
`--max-cases N --max-calls 4*N`. `--judge` é opcional, exige 5 chamadas por caso e
não substitui revisão humana. Observability resume duração p50/p95/p99, taxas de sucesso,
tokens por agente, erros e SLOs sem conteúdo dos usuários;
consulte [evaluations](evaluations/README.md). Contratos HTTP do SDK usam transporte mockado nos testes.
Embeddings antigos sem identificação do modelo são preservados e ignorados na similaridade;
execute `scripts.manage embed` para reindexar com o modelo configurado. O seed v2 contém
215 trechos introdutórios autorais, mantendo referências das versões anteriores.
