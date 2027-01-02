# API v1

OpenAPI autoritativo: /openapi.json; documentação interativa: /docs.
Todos os recursos pessoais exigem Authorization: Bearer ACCESS_TOKEN.

| Rota | Operações |
|---|---|
| /health, /health/ready, /capabilities | GET liveness e banco |
| /cards, /cards/{id} | GET catálogo e detalhes: keywords (três palavras), meaning (posição normal), reversed, love, work e question |
| /spreads | GET tipos de tiragem |
| /auth/register, /auth/login | POST email/password (mín. 10), register também name |
| /auth/refresh | POST refresh_token |
| /auth/logout | POST revoga todas as sessões; com `{"everywhere": false}`, só a deste aparelho |
| /auth/forgot-password | POST email; SMTP necessário |
| /auth/reset-password | POST token/password, revoga sessões e confirma o e-mail |
| /auth/delete-account | POST (204, conta) password; apaga a conta e o que é dela, 403 `wrong_password`. Os pedidos ficam |
| /auth/email-link | POST (202, conta) manda o link que confirma o e-mail |
| /auth/confirm-email | POST (204, conta) token; 403 `other_account` se o link é de outra conta |
| /me/usage | GET cotas e próximo reset UTC |
| /me | GET, PATCH name |
| /astrology/charts | POST nascimento, GET histórico |
| /astrology/charts/{id} | GET mapa do proprietário, DELETE se não vinculado |
| /astrology/charts/{id}/svg | GET imagem SVG (horário conhecido) |
| /readings | POST (202), GET histórico |
| /readings/{id} | GET snapshot/estado/resultado, DELETE |
| /readings/{id}/retry | POST falha sem novo sorteio |
| /readings/{id}/messages | POST (202), GET mensagens |
| /readings/{id}/messages/{message_id} | GET estado/resultado da mensagem |
| /readings/{id}/messages/{message_id}/retry | POST retoma falha |
| /readings/{id}/events | GET SSE com Last-Event-ID |
| /journal | GET notas; favorites_only opcional |
| /journal/{reading_id} | GET, PUT note/favorite, DELETE |
| /encounters | GET arcanos encontrados, carta da noite e retrato; POST vira a carta da noite |
| /encounters/visitor | POST carta real para quem não tem conta (público, nada é gravado) |
| /encounters/{card_id} | PUT words, o que a pessoa escreveu sobre a carta (até 280) |
| /encounters/portrait | POST (202) retrato depois de todos os arcanos maiores |
| /sky/preview | POST (público) a receita do quadro; devolve a prévia (WebP) com marca d'água |
| /visits | POST (204, público) conta uma visita; o navegador chama uma vez por dia, sem dizer quem é |
| /care | POST (público) `question`: devolve `code` com o mesmo `guard_*` de uma leitura não interpretada, ou null. A pergunta não é guardada. 503 `care_unavailable` sem IA |
| /admin/access | GET (ADMIN_EMAIL; 404 para as outras contas, 403 `email_not_confirmed`) status `setup`, `code` ou `open` |
| /admin/factor, .../confirm | POST com a senha devolve o convite do autenticador; com o primeiro código, liga o segundo fator e mostra uma vez os códigos de reserva |
| /admin/enter, /admin/leave | POST código do aplicativo ou de reserva abre esta sessão por ADMIN_MINUTES; leave fecha |
| /admin/orders | GET totais por estado e os 50 últimos pedidos; 403 `admin_closed` sem o segundo fator |
| /orders/offer | GET (público) available, price_cents e hours da venda do quadro do céu |
| /orders | POST (público) email e recipe; devolve o pedido, o Pix e `key` |
| /orders/open, /orders/paid | POST id e key de quem comprou: consulta e aviso de pagamento |
| /orders/file | POST id e key de quem comprou e `file` (a4-pdf, a4-png, a3-pdf, a3-png ou story): o arquivo limpo, só depois da liberação |
| /orders/renew | POST (202) o id e a key vencida: manda um link novo para o e-mail do pedido |
| /orders/mine | GET (conta) email_confirmed e os pedidos feitos com o e-mail da conta |
| /orders/mine/{id}, .../paid, .../file | GET, POST, POST (conta) o mesmo de open, paid e file, sem key |
| /orders/review, /orders/release | POST id e a chave de quem vende: consulta e liberação |
| /orders/approve, /orders/refund | POST id e a chave de quem vende: aprova um pedido em held; registra a devolução |

A prévia tem no máximo PREVIEW_MAX_SIDE (até 1200) pixels no maior lado e a marca d'água nos pixels; a
receita não é guardada. Com a prensa ocupada ou fora do ar, as duas rotas de imagem respondem 503
`press_unavailable`.

Pedidos não exigem conta. Sem PIX_KEY, PIX_NAME, PIX_CITY, ORDER_PRICE_CENTS, SELLER_EMAIL e e-mail
configurado, `available` é falso e o POST responde 503 `sales_closed`. Estados: waiting, checking
(a pessoa avisou que pagou, sem efeito na entrega), released (quem vende conferiu o extrato) e refunded
(o valor foi devolvido no banco; /orders/file volta a responder 409). Um e-mail com pedido em refunded
abre o próximo em held: o Pix só aparece depois de /orders/approve.
Na liberação o link de quem comprou passa a valer por ORDER_LINK_DAYS (`link_expires`); depois as rotas
com key respondem 410 `order_link_expired`, e /orders/renew troca a key. A chave de quem vende não vence.
Na conta, os pedidos só aparecem com o e-mail confirmado (403 `email_not_confirmed`), e não vencem.
As duas chaves são diferentes e só circulam por e-mail e no fragmento do link.

A carta sem nome: uma carta por noite, sem repetir. `timezone` (IANA) é obrigatório; a noite vira em
NIGHT_ENDS_HOUR no horário local, e repetir o POST na mesma noite devolve a mesma carta. O visitante
recebe `claim`, assinado e válido por 24 horas: enviado no POST /encounters depois do cadastro, guarda
aquela carta. O retrato é uma leitura comum (fila, proteção, revisão, conversa e cota); se for barrado
por `guard_*`, a pessoa pode reescrever suas palavras e pedir de novo.

POST /readings: Idempotency-Key header obrigatório (8–128 caracteres).
Tarot: {"kind":"tarot","question":"Como refletir sobre trabalho?","spread":"three_cards",
"allow_reversed":true}. Astrology: {"kind":"astrology","question":"Como explorar meu mapa?",
"chart_id":"UUID"}. Mapas são calculados por POST /astrology/charts com birth_date,
birth_time (opcional/nulo para horário desconhecido), latitude, longitude, timezone (IANA) e fold opcional.

POST messages exige Idempotency-Key próprio e {"question":"..."}. Uma geração ativa por leitura.
GET/POST de leitura também retornam chart_id (nulo para tarot).
Estados: pending, processing, completed, failed. Resultado inclui summary, reflections,
source_ids, fact_ids, sources, prompt_version, retrieval_mode e reviewed.

401: sessão ausente/expirada; 404: inexistente ou não pertence ao usuário;
409: conflito de idempotência/estado; 422: entrada inválida; 429: limite; 503: dependência ausente.
Falha de job é consultada no recurso e eventos. Eventos não contêm o resultado integral.

Mensagens retornam sequence e error_code; retry mantém a pergunta e o sorteio originais.
Códigos `guard_*` indicam pergunta barrada pela proteção: o cliente mostra acolhimento ou
recusa e o retry responde 409.
O limite total de tentativas inclui recuperação automática e tentativas manuais.
Consulte docs/openapi.json para schemas exportados da versão atual; regenerar com
`python -m scripts.openapi`. SVG indisponível (legado/horário desconhecido) retorna 409.
