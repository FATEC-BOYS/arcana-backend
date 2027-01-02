# Cartas do Arcana

Os e-mails levam o vinho, o marfim e o dourado da interface: HTML em tabelas, estilos inline, serifas
nativas, sem imagens nem recursos remotos. O texto puro vai sempre junto, pelo Resend e por SMTP.

Quem escreve a mensagem grava em `mail_outbox` qual carta a veste (`letter`) e o que vai nela
(`details`). `app/jobs/mail_templates.py` não lê o assunto nem o texto para descobrir. Os valores são
escapados, e o endereço do site vem de `PUBLIC_FRONTEND_URL`.

Para criar um e-mail novo, acrescente a carta em `LETTERS` e use o nome dela ao gravar a mensagem. Sem
carta, ou se faltar um dado, segue só o texto, e o segundo caso registra `mail_letter_failed`.

O rastreamento de cliques do Resend deve ficar desligado no domínio: ele reescreveria os links, que
levam a chave do pedido.
