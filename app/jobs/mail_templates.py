"""The letters of the Arcana: the same words of the plain text, in the look of the house.

Who writes the message says which letter dresses it and what goes in it; nothing here is
recognized by reading the message. Values are escaped.
"""

import logging
import re
from html import escape
from typing import NamedTuple
from urllib.parse import urlsplit

BACKGROUND = "#14040a"
WINE = "#7c1226"
GOLD = "#e9bd72"
PAPER = "#f4e9d3"
INK = "#2b1a17"
MUTED = "#70534a"
SURFACE = "#2a0812"

_FIELD = re.compile(r"\{\{([a-z_]+)\}\}")


class Letter(NamedTuple):
    tag: str
    title: str
    body: str
    eyebrow: str
    big: str
    status: str
    note: str
    button: str | None = None  # leads to the "url" of the details


ORDER = "PEDIDO Nº {{number}}"
ACCOUNT = "SEGURANÇA DA CONTA"

LETTERS = {
    "order-new": Letter(
        "Pedido aberto", "Seu céu está tomando forma.",
        "Recebemos seu pedido do {{item}}. O próximo passo é fazer o Pix e avisar pelo endereço "
        "do pedido. Após a conferência, liberaremos os arquivos.",
        ORDER, "{{price}}", "Aguardando Pix",
        "Guarde este e-mail para acompanhar a compra. Se não foi você que fez este pedido, "
        "ignore esta mensagem.",
        "Acompanhar meu pedido",
    ),
    "order-held": Letter(
        "Pedido em análise", "Seu pedido está em análise.",
        "Recebemos seu pedido do {{item}}. Antes do pagamento, precisamos conferi-lo. Avisaremos "
        "por e-mail quando o Pix estiver disponível.",
        ORDER, "{{price}}", "Em análise",
        "Não faça nenhum pagamento antes do aviso. Se não foi você que fez este pedido, ignore "
        "esta mensagem.",
        "Acompanhar meu pedido",
    ),
    "order-approved": Letter(
        "Pix disponível", "Seu Pix está disponível.",
        "Conferimos seu pedido. Você já pode acessar o Pix, realizar o pagamento e avisar pelo "
        "site para que possamos liberar seu {{item}}.",
        ORDER, "{{price}}", "Pix disponível",
        "Confira o valor e o destinatário no aplicativo do banco antes de pagar.",
        "Ver meu Pix",
    ),
    "order-released": Letter(
        "Entrega", "Seu céu chegou.",
        "O pagamento foi confirmado e seu {{item}} está pronto para ser baixado. Escolha a versão "
        "que deseja guardar, imprimir ou compartilhar.",
        ORDER, "{{item}}", "Pagamento confirmado",
        "O link vale por {{validity}}. Se vencer, peça outro na própria página. Com uma conta no "
        "Arcana e este mesmo e-mail confirmado, o arquivo também fica guardado nela.",
        "Baixar meus arquivos",
    ),
    "order-link": Letter(
        "Novo link", "Uma nova passagem para seu céu.",
        "Aqui está o novo link do seu {{item}}, para você acessar seus arquivos novamente.",
        ORDER, "{{validity}}", "Validade do novo link",
        "Com uma conta no Arcana e este mesmo e-mail confirmado, suas compras ficam guardadas "
        "nela.",
        "Acessar meus arquivos",
    ),
    "order-refunded": Letter(
        "Devolução", "Seu pedido foi reembolsado.",
        "O valor foi devolvido para a conta que fez o Pix. Os arquivos deste pedido não estão "
        "mais disponíveis.",
        ORDER, "{{price}}", "Valor devolvido",
        "Se tiver dúvidas sobre esta devolução, responda a este e-mail.",
    ),
    "seller-new": Letter(
        "Novo pedido", "Um novo céu foi pedido.",
        "Um novo pedido de {{item}} foi aberto para {{buyer}}. Quando o valor aparecer no extrato "
        "do banco, confira o pedido e libere o arquivo.",
        ORDER, "{{price}}", "Aguardando Pix",
        "Identificador do Pix: {{pix_id}}. Não libere a arte antes de confirmar o recebimento no "
        "banco.",
        "Conferir pedido",
    ),
    "seller-held": Letter(
        "Revisão", "Pedido à espera de aprovação.",
        "Este e-mail já teve um pedido devolvido. O Pix do {{item}} só ficará disponível para a "
        "pessoa após sua aprovação.",
        ORDER, "{{price}}", "Revisão necessária",
        "Cliente: {{buyer}} · Identificador do Pix: {{pix_id}}. Aprovação não significa "
        "confirmação de pagamento.",
        "Revisar pedido",
    ),
    "seller-paid": Letter(
        "Aviso de Pix", "Um pagamento foi avisado.",
        "{{buyer}} informou que realizou o Pix do {{item}}. Confira o recebimento diretamente no "
        "seu extrato bancário antes de liberar os arquivos.",
        ORDER, "{{price}}", "Aguardando conferência",
        "Identificador do Pix: {{pix_id}}. O aviso não é uma confirmação automática de pagamento.",
        "Conferir pedido",
    ),
    "account-password": Letter(
        "Segurança", "Uma nova chave para sua conta.",
        "Recebemos uma solicitação para redefinir sua senha. Para continuar, use o botão abaixo e "
        "escolha uma nova senha.",
        ACCOUNT, "{{validity}}", "Validade do link",
        "Se você não solicitou a troca, ignore este e-mail. Sua senha continuará a mesma.",
        "Redefinir minha senha",
    ),
    "account-email": Letter(
        "Confirmação", "Seu espaço no Arcana.",
        "Confirme que este endereço é seu para acessar as compras vinculadas à sua conta. Entre "
        "com o mesmo e-mail, se a página pedir login.",
        ACCOUNT, "{{validity}}", "Validade do link",
        "Se você não solicitou a confirmação, ignore este e-mail.",
        "Confirmar meu e-mail",
    ),
    "admin-phone": Letter(
        "Administração", "Um celular guarda a porta.",
        "A administração do Arcana agora pede o código de um aplicativo autenticador.",
        ACCOUNT, "Celular ligado", "Verificação em duas etapas",
        "Se não foi você, troque a senha da conta agora.",
    ),
    "admin-recovery": Letter(
        "Administração", "Um código de reserva foi usado.",
        "A administração do Arcana foi aberta com um dos seus códigos de reserva.",
        ACCOUNT, "{{left}}", "Códigos de reserva restantes",
        "Se não foi você, troque a senha da conta agora.",
    ),
}


def _layout(letter: Letter, details: dict[str, str], frontend_url: str) -> str:
    def e(value: str | None) -> str:
        return escape(_FIELD.sub(lambda match: details[match[1]], value or ""), quote=True)

    big = e(letter.big)
    url = escape(details["url"], quote=True) if letter.button else ""
    home, host = escape(frontend_url, quote=True), escape(urlsplit(frontend_url).netloc)
    button = (f'''<table role="presentation" cellspacing="0" cellpadding="0" style="margin:24px auto 0"><tr><td bgcolor="{WINE}" style="background-color:{WINE};border:1px solid #b48543;padding:4px;"><a href="{url}" style="display:block;border:1px solid #d6ad67;color:#ffe6b0;padding:13px 26px;text-decoration:none;font-family:Georgia,'Times New Roman',serif;font-size:16px;font-weight:bold;letter-spacing:.035em;line-height:1.3;">{e(letter.button)} &nbsp;›</a></td></tr></table>''' if letter.button else '')
    fallback = (f'<p style="margin:18px 0 0;font-size:12px;color:{MUTED};overflow-wrap:anywhere;line-height:1.45;">Se o botão não abrir, copie este endereço no navegador:<br><a style="color:{WINE};word-break:break-all;" href="{url}">{url}</a></p>' if letter.button else '')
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
  <p style="margin:0 0 12px;font-size:10px;line-height:1.5;letter-spacing:.19em;text-transform:uppercase;color:{WINE};font-weight:bold;">{e(letter.tag)}</p>
  <h1 style="margin:0 0 11px;font:normal 30px/1.13 Georgia,'Times New Roman',serif;color:{WINE};">{e(letter.title)}</h1>
  <p style="margin:0 0 15px;font-size:15px;line-height:1;color:#a47a35;letter-spacing:4px;">──── ✦ ────</p>
  <p style="margin:0 0 22px;font-size:16px;line-height:1.6;color:{INK};">{e(letter.body)}</p>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="width:100%;background:#efe0c4;border-top:1px solid #d5b77c;border-bottom:1px solid #d5b77c"><tr><td style="padding:15px 10px 17px;text-align:center;">
   <p style="margin:0;font-size:10px;font-weight:bold;letter-spacing:.17em;color:{MUTED};">{e(letter.eyebrow)}</p>
   <p style="margin:7px 0 3px;font-size:26px;color:{WINE};line-height:1.15;">{big[:1].upper() + big[1:]}</p>
   <p style="margin:0;font-size:13px;color:{MUTED};">{e(letter.status)}</p>
  </td></tr></table>
  {button}
  <p style="margin:23px 0 0;font-size:13px;color:{MUTED};line-height:1.55;">{e(letter.note)}</p>{fallback}
 </td></tr></table>
 </td></tr>
 <tr><td align="center" bgcolor="{SURFACE}" style="background-color:{SURFACE};text-align:center;padding:17px 19px 18px;color:#e0c3b2;font-size:11px;line-height:1.5;">
   <p style="margin:0;color:{GOLD};letter-spacing:.12em">✦ &nbsp; ARCANA &nbsp; ✦</p>
   <p style="margin:6px 0 0;">Mensagem automática do Arcana · <a style="color:#ffe6b0;" href="{home}">{host}</a></p>
 </td></tr></table></td></tr></table>'''


def render_letter(name: str | None, details: dict[str, str] | None, frontend_url: str) -> str | None:
    """The HTML of a message, or None when only its text should go."""
    if name is None:
        return None
    try:
        letter = _layout(LETTERS[name], details or {}, frontend_url)
    except KeyError:
        # The text still goes: a letter with a hole must never hold a delivery.
        logging.warning("mail_letter_failed name=%s", name)
        return None
    return (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
        f'<body style="margin:0;background-color:{BACKGROUND}">{letter}</body></html>'
    )
