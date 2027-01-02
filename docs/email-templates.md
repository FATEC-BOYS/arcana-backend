# Cartas do Arcana

A identidade visual de onze fluxos transacionais usa o vinho, marfim e dourado da
interface, com HTML em tabelas, estilos inline, serifas nativas e sem imagens ou
recursos remotos. O worker mantém o texto puro original; envia as alternativas
HTML e texto pelo Resend e SMTP multipart/alternative. Não modifica pedidos,
autenticação, tokens, vencimentos, dados no banco ou remetentes.

O renderizador aceita somente os assuntos conhecidos e preserva o link original
do backend, verificando origem, caminho e fragmento. Valores dados pelo usuário
são escapados. Caso não reconheça um formato de mensagem, entrega o texto
original. O link da compra pode abrir outra aba: a sessão do frontend fica em
sessionStorage por aba. A pessoa também pode entrar com o e-mail confirmado e
consultar suas compras. Não é necessário persistir tokens entre abas.

Antes de publicar, confira que o rastreamento de cliques da origem transacional
está desativado no Resend, para não reescrever os links com chaves. A mudança não
ativa rastreamento nem altera variáveis, não requer migração de banco e não
ativa a interpretação por IA. Teste o envio real com um destinatário de teste
aprovado. O Resend mantém a mesma chave de idempotência: no conflito específico
de migração a versão em texto puro é tentada com a mesma chave, sem presumir
que o primeiro envio foi bem-sucedido. Outros erros preservam o retry existente.
Em futuras mudanças de layout, considere mensagens pendentes com HTML anterior.
