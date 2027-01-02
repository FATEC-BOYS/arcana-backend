# Céu

Desenho do quadro do céu. Quem desenha é a prensa (`press/`, em Node), chamada uma vez por imagem.
A prévia sai sempre com a marca d'água nos pixels e no máximo PREVIEW_MAX_SIDE no maior lado.
O arquivo limpo só é desenhado para um pedido liberado, em app/modules/orders.
