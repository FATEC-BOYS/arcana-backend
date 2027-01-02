"""Arcana HTML correspondence; preserves the immutable plain-text outbox.

Unknown or malformed messages retain their original plain-only delivery. Values
are escaped, and CTA URLs must match the configured frontend and exact route.
"""

import re
from html import escape
from urllib.parse import urlsplit

BACKGROUND = "#14040a"
WINE = "#7c1226"
GOLD = "#e9bd72"
PAPER = "#f4e9d3"
INK = "#2b1a17"
MUTED = "#70534a"
SURFACE = "#2a0812"

_SUBSTITUTION = re.compile(r"\{\{([a-z_]+)\}\}")
_AMOUNT = re.compile(r"R\$ \d+,\d{2}")
_NUMBER = re.compile(r"[Pp]edido (\d+)")
_URL = re.compile(r"https?://[^\s<>\"']+")
_PIX = re.compile(r"\bARCANA\d+\b")
_DAYS = re.compile(r"vale por (\d+) dias", re.IGNORECASE)
_EMAIL_NEW = re.compile(r"para ([^\s<>]+)\.\nIdentificador do Pix:")
_EMAIL_PAID = re.compile(r"^([^\s<>]+) avisou que pagou ")

VARIANTS = {'pedido-criado': ('pedido-criado',
                   'Compradora · Pedido aberto',
                   'Seu quadro do céu, pedido {{number}}',
                   'Seu céu está tomando forma.',
                   'Recebemos seu pedido do quadro do céu. O próximo passo é fazer o Pix e avisar '
                   'pelo endereço do pedido. Após a conferência, liberaremos os arquivos.',
                   'PEDIDO Nº {{number}}',
                   '{{price}}',
                   'Aguardando Pix',
                   'Acompanhar meu pedido',
                   '{{buyer_url}}',
                   'Guarde este e-mail para acompanhar a compra. Se não foi você que fez este '
                   'pedido, ignore esta mensagem.'),
 'pedido-retido': ('pedido-retido',
                   'Compradora · Pedido em análise',
                   'Seu quadro do céu, pedido {{number}}',
                   'Seu pedido está em análise.',
                   'Recebemos seu pedido. Antes do pagamento, precisamos conferi-lo. Avisaremos '
                   'por e-mail quando o Pix estiver disponível.',
                   'PEDIDO Nº {{number}}',
                   '{{price}}',
                   'Em análise',
                   'Acompanhar meu pedido',
                   '{{buyer_url}}',
                   'Não faça nenhum pagamento antes do aviso. Se não foi você que fez este pedido, '
                   'ignore esta mensagem.'),
 'vendedor-novo': ('vendedor-novo',
                   'Vendedora · Novo pedido',
                   'Pedido {{number}}, {{price}}',
                   'Um novo céu foi pedido.',
                   'Um novo pedido foi aberto para {{buyer_email}}. Quando o valor aparecer no '
                   'extrato do banco, confira o pedido e libere o arquivo.',
                   'PEDIDO Nº {{number}}',
                   '{{price}}',
                   'Aguardando Pix',
                   'Conferir pedido',
                   '{{seller_url}}',
                   'Identificador do Pix: {{pix_id}}. Não libere a arte antes de confirmar o '
                   'recebimento no banco.'),
 'vendedor-retido': ('vendedor-retido',
                     'Vendedora · Revisão',
                     'Pedido {{number}}: espera sua aprovação',
                     'Pedido à espera de aprovação.',
                     'Este e-mail já teve um pedido devolvido. O Pix só ficará disponível para a '
                     'pessoa após sua aprovação.',
                     'PEDIDO Nº {{number}}',
                     '{{price}}',
                     'Revisão necessária',
                     'Revisar pedido',
                     '{{seller_url}}',
                     'Cliente: {{buyer_email}} · Identificador do Pix: {{pix_id}}. Aprovação não '
                     'significa confirmação de pagamento.'),
 'vendedor-pix': ('vendedor-pix',
                  'Vendedora · Aviso de Pix',
                  'Pedido {{number}}: Pix avisado',
                  'Um pagamento foi avisado.',
                  'A compradora {{buyer_email}} informou que realizou o Pix. Confira o recebimento '
                  'diretamente no seu extrato bancário antes de liberar os arquivos.',
                  'PEDIDO Nº {{number}}',
                  '{{price}}',
                  'Aguardando conferência',
                  'Conferir pedido',
                  '{{seller_url}}',
                  'Identificador do Pix: {{pix_id}}. O aviso não é uma confirmação automática de '
                  'pagamento.'),
 'pix-pronto': ('pix-pronto',
                'Compradora · Pix disponível',
                'Pedido {{number}}: o Pix está pronto',
                'Seu Pix está disponível.',
                'Conferimos seu pedido. Você já pode acessar o Pix, realizar o pagamento e avisar '
                'pelo site para que possamos liberar seu quadro.',
                'PEDIDO Nº {{number}}',
                '{{price}}',
                'Pix disponível',
                'Ver meu Pix',
                '{{buyer_url}}',
                'Confira o valor e o destinatário no aplicativo do banco antes de pagar.'),
 'quadro-liberado': ('quadro-liberado',
                     'Compradora · Entrega',
                     'Seu céu chegou, pedido {{number}}',
                     'Seu céu chegou.',
                     'O pagamento foi confirmado e seu quadro está pronto para ser baixado. '
                     'Escolha a versão que deseja guardar, imprimir ou compartilhar.',
                     'PEDIDO Nº {{number}}',
                     'Quadro do céu',
                     'Pagamento confirmado',
                     'Baixar meu quadro',
                     '{{buyer_url}}',
                     'O link vale por {{link_days}} dias. Se vencer, solicite outro na própria '
                     'página. Você também pode acessar suas compras ao entrar no Arcana com o '
                     'mesmo e-mail confirmado. O link pode abrir em uma nova sessão.'),
 'novo-link': ('novo-link',
               'Compradora · Renovação',
               'Novo link do pedido {{number}}',
               'Uma nova passagem para seu céu.',
               'Aqui está o novo link do seu quadro. Ele foi renovado para que você possa acessar '
               'seus arquivos novamente.',
               'PEDIDO Nº {{number}}',
               '{{link_days}} dias',
               'Validade do novo link',
               'Acessar meu quadro',
               '{{buyer_url}}',
               'Com uma conta no Arcana e o mesmo e-mail confirmado, suas compras ficam guardadas '
               'no perfil.'),
 'reembolso': ('reembolso',
               'Compradora · Devolução',
               'Pedido {{number}}: valor devolvido',
               'Seu pedido foi reembolsado.',
               'O valor foi devolvido para a conta que fez o Pix. Os arquivos deste pedido não '
               'estão mais disponíveis.',
               'PEDIDO Nº {{number}}',
               '{{price}}',
               'Valor devolvido',
               None,
               None,
               'Se tiver dúvidas sobre esta devolução, responda a este e-mail.'),
 'redefinir-senha': ('redefinir-senha',
                     'Conta · Segurança',
                     'Redefinir senha — Arcana',
                     'Uma nova chave para sua conta.',
                     'Recebemos uma solicitação para redefinir sua senha. Para continuar, use o '
                     'botão abaixo e escolha uma nova senha.',
                     'SEGURANÇA DA CONTA',
                     '30 minutos',
                     'Validade do link',
                     'Redefinir minha senha',
                     '{{reset_url}}',
                     'Se você não solicitou a troca, ignore este e-mail. Sua senha continuará a '
                     'mesma.'),
 'confirmar-email': ('confirmar-email',
                     'Conta · Confirmação',
                     'Confirme seu e-mail — Arcana',
                     'Seu espaço no Arcana.',
                     'Confirme que este endereço é seu para acessar as compras vinculadas à sua '
                     'conta. Entre com o mesmo e-mail, se a página pedir login.',
                     'SEGURANÇA DA CONTA',
                     '24 horas',
                     'Validade do link',
                     'Confirmar meu e-mail',
                     '{{confirm_url}}',
                     'Se você não solicitou a confirmação, ignore este e-mail.')}

def _layout(template, values: dict[str, str]) -> str:
    _, tag, _, title, body, eyebrow, big, status, btn, url, note = template

    def e(value: str | None) -> str:
        return escape(_SUBSTITUTION.sub(lambda match: values[match[1]], value or ""), quote=True)

    link = url
    button = (f'''<table role="presentation" cellspacing="0" cellpadding="0" style="margin:24px auto 0"><tr><td bgcolor="{WINE}" style="background-color:{WINE};border:1px solid #b48543;padding:4px;"><a href="{e(link)}" style="display:block;border:1px solid #d6ad67;color:#ffe6b0;padding:13px 26px;text-decoration:none;font-family:Georgia,'Times New Roman',serif;font-size:16px;font-weight:bold;letter-spacing:.035em;line-height:1.3;">{e(btn)} &nbsp;›</a></td></tr></table>''' if btn else '')
    fallback = (f'<p style="margin:18px 0 0;font-size:12px;color:{MUTED};overflow-wrap:anywhere;line-height:1.45;">Se o botão não abrir, copie este endereço no navegador:<br><a style="color:{WINE};word-break:break-all;" href="{e(link)}">{e(url)}</a></p>' if btn else '')
    return f'''<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" bgcolor="{BACKGROUND}" style="font-family:Georgia,'Times New Roman',serif;background-color:{BACKGROUND};color:{INK};"><tr><td align="center" style="padding:24px 12px;">
 <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:560px;margin:0 auto;border:1px solid #b1864e;">
 <tr><td align="center" bgcolor="{SURFACE}" style="background-color:{SURFACE};text-align:center;padding:25px 16px 22px;color:{GOLD};border-bottom:1px solid #b1864e;">
  <p style="margin:0;font-size:22px;letter-spacing:8px;color:{GOLD};">✧ &nbsp; ☾ &nbsp; ✧</p>
  <p style="margin:6px 0 4px;font-size:29px;letter-spacing:.24em;color:#ffe6b0;font-weight:bold;">ARCANA</p>
  <p style="margin:0;font-size:10px;letter-spacing:.23em;color:#e0c3b2;text-transform:uppercase;">Um espaço para olhar para dentro</p>
 </td></tr>
 <tr><td bgcolor="{PAPER}" style="padding:7px;background-color:{PAPER}">
 <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border:1px solid #c29a5a;background-color:{PAPER}">
 <tr><td align="center" style="padding:29px 25px 24px;text-align:center;">
  <p style="margin:0 0 12px;font-size:10px;line-height:1.5;letter-spacing:.19em;text-transform:uppercase;color:{WINE};font-weight:bold;">{e(tag)}</p>
  <h1 style="margin:0 0 11px;font:normal 30px/1.13 Georgia,'Times New Roman',serif;color:{WINE};">{e(title)}</h1>
  <p style="margin:0 0 15px;font-size:15px;line-height:1;color:#a47a35;letter-spacing:4px;">──── ✦ ────</p>
  <p style="margin:0 0 22px;font-size:16px;line-height:1.6;color:{INK};">{e(body)}</p>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="width:100%;background:#efe0c4;border-top:1px solid #d5b77c;border-bottom:1px solid #d5b77c"><tr><td style="padding:15px 10px 17px;text-align:center;">
   <p style="margin:0;font-size:10px;font-weight:bold;letter-spacing:.17em;color:{MUTED};">{e(eyebrow)}</p>
   <p style="margin:7px 0 3px;font-size:26px;color:{WINE};line-height:1.15;">{e(big)}</p>
   <p style="margin:0;font-size:13px;color:{MUTED};">{e(status)}</p>
  </td></tr></table>
  {button}
  <p style="margin:23px 0 0;font-size:13px;color:{MUTED};line-height:1.55;">{e(note)}</p>{fallback}
 </td></tr></table>
 </td></tr>
 <tr><td align="center" bgcolor="{SURFACE}" style="background-color:{SURFACE};text-align:center;padding:17px 19px 18px;color:#e0c3b2;font-size:11px;line-height:1.5;">
   <p style="margin:0;color:{GOLD};letter-spacing:.12em">✦ &nbsp; ARCANA &nbsp; ✦</p>
   <p style="margin:6px 0 0;">Mensagem automática do Arcana · <a style="color:#ffe6b0;" href="https://arcana.sansadigital.com.br/">arcana.sansadigital.com.br</a></p>
 </td></tr></table></td></tr></table>'''


def _select(subject: str, body: str) -> str | None:
    if re.fullmatch(r"Seu quadro do céu, pedido \d+", subject):
        return "pedido-retido" if "Antes do pagamento, vamos conferir" in body else "pedido-criado"
    if re.fullmatch(r"Pedido \d+, R\$ \d+,\d{2}: espera sua aprovação", subject):
        return "vendedor-retido"
    if re.fullmatch(r"Pedido \d+, R\$ \d+,\d{2}", subject):
        return "vendedor-novo"
    if re.fullmatch(r"Pedido \d+: Pix avisado", subject):
        return "vendedor-pix"
    if re.fullmatch(r"Pedido \d+: o Pix está pronto", subject):
        return "pix-pronto"
    if re.fullmatch(r"Seu céu chegou, pedido \d+", subject):
        return "quadro-liberado"
    if re.fullmatch(r"Novo link do pedido \d+", subject):
        return "novo-link"
    if re.fullmatch(r"Pedido \d+: valor devolvido", subject):
        return "reembolso"
    if subject == "Redefinir senha — Arcana":
        return "redefinir-senha"
    if subject == "Confirme seu e-mail — Arcana":
        return "confirmar-email"
    return None


_ROUTES = {
    "buyer_url": "/ceu/pedido",
    "seller_url": "/ceu/liberar",
    "reset_url": "/redefinir-senha",
    "confirm_url": "/app/compras",
}


def _trusted_link(body: str, frontend_url: str, route: str) -> str | None:
    links = _URL.findall(body)
    if len(links) != 1:
        return None
    try:
        link = urlsplit(links[0])
        allowed = urlsplit(frontend_url.rstrip("/") + route)
        if (
            allowed.scheme not in {"http", "https"}
            or not allowed.netloc
            or link.scheme != allowed.scheme
            or link.netloc != allowed.netloc
            or link.path != allowed.path
            or link.username is not None
            or link.password is not None
            or link.query
            or not link.fragment
        ):
            return None
        if route in {"/redefinir-senha", "/app/compras"} and not link.fragment.startswith("token="):
            return None
    except ValueError:
        return None
    return links[0]


def render_transactional_html(subject: str, body: str, frontend_url: str) -> str | None:
    """Render correspondence, falling back to original plaintext when unrecognized."""
    slug = _select(subject, body)
    if slug is None:
        return None
    template = VARIANTS[slug]
    values: dict[str, str] = {}
    for name, match in (
        ("number", _NUMBER.search(subject)),
        ("price", _AMOUNT.search(subject) or _AMOUNT.search(body)),
        ("pix_id", _PIX.search(body)),
        ("link_days", _DAYS.search(body)),
        ("buyer_email", _EMAIL_NEW.search(body) or _EMAIL_PAID.search(body)),
    ):
        if match:
            values[name] = (
                match.group(1) if name in {"number", "link_days", "buyer_email"} else match.group(0)
            )
    required = set(_SUBSTITUTION.findall(" ".join(value or "" for value in template)))
    for key, route in _ROUTES.items():
        if key in required:
            url = _trusted_link(body, frontend_url, route)
            if url is None:
                return None
            values[key] = url
    if not required <= values.keys():
        return None
    return (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
        '<body style="margin:0;background-color:#14040a">'
        + _layout(template, values) + "</body></html>"
    )
