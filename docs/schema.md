# Modelo de dados — Arcana

17 entidades. Esquema definido em app/db/models.py, aplicado pelas migrações Alembic.

```mermaid
erDiagram
    USER ||--o{ BIRTH_CHART : possui
    USER ||--o{ READING : consulta
    USER ||--o{ USAGE_BUCKET : contabiliza
    USER ||--o{ ENCOUNTER : encontra
    BIRTH_CHART o|--o{ READING : fundamenta
    READING ||--o{ MESSAGE : conversa
    READING ||--o| JOURNAL_ENTRY : registra
    READING ||--o{ JOB : processa
    READING ||--o{ EVENT : publica
    READING ||--o{ GENERATION_RUN : acompanha
    MESSAGE o|--o{ GENERATION_RUN : detalha
    KNOWLEDGE_DOCUMENT ||--o{ CHUNK : contem
```

Reading.chart_id/user_id referencia BirthChart.id/user_id: não admite mapa de outro usuário.
Snapshots ficam em Reading.facts. Chart_id pode ser nulo em tarot ou em registros legados
cujo mapa já não exista; novos pedidos astrológicos exigem mapa válido.

KnowledgeDocument identifica uma versão de fonte/tópico, com licença e hash do conteúdo.
Chunk tem documento obrigatório e posição única. Versões antigas mantêm seus trechos e
vetores; apenas a versão ativa participa da busca. A ingestão rejeita mudanças na mesma
versão. Citações históricas continuam armazenadas com seu texto na interpretação.

AuthSession, ResetToken, Mail e RateBucket completam as entidades de infraestrutura.
Mail guarda o texto da mensagem, a carta que a veste (`letter`) e os dados dela (`details`) até o envio.
Tally (daily_tallies) guarda quantas vezes algo aconteceu em cada dia de REPORT_TIMEZONE, sem conta,
e-mail, IP nem texto, e por isso não é apagado com a conta. Nomes: `visit`; `new:user`, `new:order`,
`new:encounter`; `use:reading`, `use:chart`, `use:message` (com as novas tentativas); `back:reading` e `back:message` (devolvidos por falha nossa); `preview:sky` e `preview:natal`;
`file:<arquivo>`; `limit:<limite>` a cada recusa 429; `press:busy` e `press:failed`; `mail:sent`,
`mail:failed` (cada tentativa) e `mail:expired`; `ai:calls|input|output|embedding:<modelo>` e
`ai:error:<código>`. O passado que ainda existia no banco foi contado na migração 0010.
SecondFactor é o celular de quem administra. O segredo do TOTP é derivado de RATE_LIMIT_SECRET e nunca é
gravado; os códigos de reserva ficam só como HMAC. `auth_sessions.admin_until` diz até quando aquela sessão
vê a administração. AdminEntry registra entradas, recusas e o que foi visto, e fica quando a conta é apagada.
`care:guard_<categoria>` e `care:error:<código>` contam o cuidado com perguntas de quem não tem conta.
Order é a venda de um quadro do céu, sem vínculo com conta: e-mail, receita do quadro, preço da hora
da compra e duas chaves. Pedidos em held e waiting são apagados depois de ORDER_ABANDONED_DAYS;
os devolvidos ficam, para reconhecer o e-mail em um próximo pedido.
Cartas permanecem no catálogo em código e são copiadas no snapshot da tiragem.

Encounter tem chave usuário/carta e uma linha por noite (única): a carta sem nome. `words` é o que
a pessoa escreveu sobre a carta e entra no retrato final, uma Reading com `facts.spread`
`portrait`.

UsageBucket tem chave usuário/dia UTC/tipo; excluir leitura não apaga consumo.
Message possui sequência única por leitura. GenerationRun inclui erro, tokens de chat e
embeddings, modelo e modo de recuperação; Chunk registra o modelo do vetor quando conhecido.
