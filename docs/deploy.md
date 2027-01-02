# Publicar o backend

Requisitos: Python 3.12+, PostgreSQL com pgvector e processos persistentes para workers.
A API e os workers usam o mesmo DATABASE_URL. O worker de geração não roda como função
serverless por requisição. Docker Compose fornece uma instalação de referência.

1. Configure ARCANA_ENV=production, DATABASE_URL, RATE_LIMIT_SECRET aleatório com pelo menos
   32 caracteres, CORS_ORIGINS com o domínio real do frontend e PUBLIC_FRONTEND_URL HTTPS.
2. Configure OPENAI_API_KEY no gerenciador de segredos do host, mantendo AI_RELEASE_APPROVED=false até homologação. LLM_MODEL precisa oferecer
   saída estruturada; o modelo de embeddings precisa gerar 1536 dimensões. Nunca envie chaves ao Git.
3. Execute `python -m scripts.bootstrap` uma vez por atualização, após backup do banco existente.
4. Inicie API com `uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log --no-proxy-headers` e worker
   com `python -m app.jobs.worker`. Configure reinício automático e encerramento gracioso.
5. Para recuperar senha no Railway, prefira HTTPS: MAIL_TRANSPORT=resend, MAIL_FROM em
   domínio verificado, RESEND_API_KEY exclusivamente no worker, e RESEND_DELIVERY_READY=true
   na API e no worker somente após envio de teste confirmado. O worker principal processa
   a fila de e-mails. Para SMTP, use SMTP_HOST/PORT/USERNAME/PASSWORD/FROM.
6. Verifique `/health/ready`, `python -m scripts.doctor` e login. Homologue o guardrail com
   `python -m scripts.evaluate_guard --max-calls 40` usando chave e orçamento aprovados.
   Depois de validar o relatório e testar uma leitura em homologação, libere AI_RELEASE_APPROVED
   em API e worker. Doctor não autentica no provedor. O limite DAILY_PROVIDER_CALL_LIMIT (300
   chamadas/dia UTC por padrão) é compartilhado no banco; não equivale a um teto em dinheiro.
7. Opcional: `python -m scripts.manage embed` para indexação paga. Reexecute ao trocar o modelo.
8. Para vender o quadro do céu, configure PIX_KEY, PIX_NAME, PIX_CITY, ORDER_PRICE_CENTS e SELLER_EMAIL
   na API e no worker. O Pix é estático: quem vende confere o extrato e libera pelo link do e-mail.
9. O quadro do céu é desenhado pela prensa (`press/`, Node 22.18+), já incluída na imagem Docker. Fora dela,
   rode `npm ci --omit=dev` em press/. PRESS_SLOTS limita os desenhos simultâneos: cada prévia usa cerca de
   180 MB por meio segundo, e o A3 em PNG, o maior arquivo, 300 MB por uns seis segundos.
10. Para abrir a administração, configure ADMIN_EMAIL na API com o e-mail de uma conta que já o confirmou (em
   Minhas compras). Na primeira entrada, em /app/administracao, a pessoa liga um aplicativo autenticador e guarda
   os códigos de reserva. Se perder os dois, rode `python -m scripts.manage forget-phone EMAIL`. Trocar
   RATE_LIMIT_SECRET também desfaz o segundo fator.
11. Agende `python -m scripts.maintenance --apply` diariamente, após conferir o dry run inicial.

Configure TLS no proxy, backups/restauração, orçamento no provedor e monitoramento de
falhas/latência da API e fila. Não grave tokens, perguntas, diário ou respostas em logs.
Preserve Authorization no streaming e permita conexões SSE de até 120 segundos.
Cotas viram à meia-noite de REPORT_TIMEZONE, independentemente do fuso do usuário. Retenção operacional está em architecture.md.

Este repositório entrega código e infraestrutura; não provisiona host, domínio, credenciais,
banco gerenciado ou SMTP. A validação com modelos reais e a curadoria aprofundada continuam
etapas de homologação antes de disponibilizar o serviço publicamente.


## Controles e recuperação

- Não configure TRUSTED_PROXY_CIDRS sem confirmar redes de origem exatas e que o edge sobrescreve
  X-Real-IP. Por padrão o endereço imediato do peer é usado; atrás de proxy compartilhado pode
  haver limitação coletiva. Não confie em X-Forwarded-For arbitrário.
- Backup: antes de qualquer mudança de dados, faça um snapshot ou um dump consistente em
  formato custom (`pg_dump --format=custom --no-owner --no-acl`), de versão compatível com o servidor.
  Use uma conexão autorizada com TLS; forneça credenciais por gerenciador de segredos ou arquivo
  .pgpass com permissão 0600, nunca na linha de comando, Git ou logs. Criptografe antes de enviar
  a armazenamento privado fora da instância (chave de recuperação guardada separadamente).
- Valide integridade com `pg_restore --list` e restaure periodicamente em banco isolado com
  pgvector instalado, nunca diretamente na produção. Verifique contagens, migrações e /health/ready.
  Registre datas, retenção, frequência e responsável. Um volume persistente não é um backup.
- Monitore HTTP 5xx/429, disponibilidade de /health/ready, erros de envio (mail_delivery_failed),
  fila e erros do provedor; não colete documentos pessoais, tokens ou conteúdo das leituras.


### Alternativa ao backup automático pago

Em máquina confiável com cliente PostgreSQL da mesma versão principal do servidor e `age`,
gere um par de chaves com `age-keygen`. Guarde a identidade privada offline, separada do
backup; use somente a chave **pública** age1... no comando. Configure a conexão em um
serviço libpq privado (`PGSERVICE`/arquivo de serviço, `PGPASSFILE` 0600 ou credenciais
injetadas pelo gerenciador de segredos). Não exponha a porta pública do banco só para backup;
use conexão autorizada, por exemplo um túnel, com TLS validado sempre que suportado.

```bash
mkdir -p -m 700 ~/arcana-backups
PGSERVICE=arcana-backup bash scripts/backup_postgres.sh "$AGE_RECIPIENT" \
  "$HOME/arcana-backups/arcana-$(date -u +%Y%m%dT%H%M%SZ).dump.age"
```

Agende em um runner privado ou máquina existente apenas após confirmar um primeiro backup.
Mantenha cópia criptografada fora da máquina e política de retenção; monitore falha e idade
do último backup. Não envie dump a GitHub, chat ou storage público. Para ensaiar restauração,
use a identidade privada em máquina confiável, pipe de `age --decrypt -i ...` para
`pg_restore --list` e depois para `pg_restore --exit-on-error --no-owner --no-acl`
conectado exclusivamente ao banco de teste vazio. Verifique migrações, integridade e acesso.
A rotina não provisiona armazenamento nem agenda e não inclui backup dos objetos R2 do VIU.
