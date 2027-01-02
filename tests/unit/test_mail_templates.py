from html import escape

import pytest

from app.jobs.mail_templates import render_transactional_html

BASE = "https://arcana.example.com"
BUYER = BASE + "/ceu/pedido#order-id.synthetic_key"
SELLER = BASE + "/ceu/liberar#order-id.synthetic_seller_key"
RESET = BASE + "/redefinir-senha#token=reset_token"
CONFIRM = BASE + "/app/compras#token=confirm_token"
ORDER = "Pedido 17 aberto: R$ 14,90, para buyer@example.com.\nIdentificador do Pix: ARCANA17\n\n"
BU = "Este é o endereço do seu pedido 17, de R$ 14,90:\n" + BUYER
CASES = [
    ("Seu quadro do céu, pedido 17", BU + "\n\nNele você encontra o Pix.", "Acompanhar meu pedido", BUYER),
    ("Seu quadro do céu, pedido 17", BU + "\n\nAntes do pagamento, vamos conferir o pedido.", "Seu pedido está em análise.", BUYER),
    ("Pedido 17, R$ 14,90", ORDER + "Quando o valor aparecer no extrato do banco, libere aqui:\n" + SELLER, "Um novo céu foi pedido.", SELLER),
    ("Pedido 17, R$ 14,90: espera sua aprovação", ORDER + "se você aprovar aqui:\n" + SELLER, "Revisar pedido", SELLER),
    ("Pedido 17: Pix avisado", "buyer@example.com avisou que pagou R$ 14,90 (identificador ARCANA17).\n\nConfira no extrato do banco, não em comprovante, e libere aqui:\n" + SELLER, "Um pagamento foi avisado.", SELLER),
    ("Pedido 17: o Pix está pronto", "Conferimos o seu pedido. O Pix de R$ 14,90 está aqui:\n" + BUYER, "Seu Pix está disponível.", BUYER),
    ("Seu céu chegou, pedido 17", "O pagamento foi confirmado. Baixe o arquivo do seu quadro aqui:\n" + BUYER + "\n\nO link vale por 57 dias.", "Seu céu chegou.", BUYER),
    ("Novo link do pedido 17", "Aqui está o novo link do seu quadro:\n" + BUYER + "\n\nEle vale por 57 dias.", "Uma nova passagem para seu céu.", BUYER),
    ("Pedido 17: valor devolvido", "Devolvemos R$ 14,90 para a conta que fez o Pix.", "Seu pedido foi reembolsado.", None),
    ("Redefinir senha — Arcana", "Redefina sua senha Arcana (válido por 30 minutos): " + RESET, "Redefinir minha senha", RESET),
    ("Confirme seu e-mail — Arcana", "Confirme que este e-mail é seu: " + CONFIRM, "Confirmar meu e-mail", CONFIRM),
]


@pytest.mark.parametrize("subject,body,expected,link", CASES)
def test_transactional_templates_preserve_link_and_render(subject, body, expected, link):
    html = render_transactional_html(subject, body, BASE)
    assert html is not None
    assert expected in html
    assert "ARCANA" in html
    assert "{{" not in html
    assert "<script" not in html
    assert html == render_transactional_html(subject, body, BASE)
    if link:
        assert f'href="{escape(link, quote=True)}"' in html
        assert escape(link) in html
    if "57 dias" in body:
        assert "57 dias" in html


def test_unknown_or_malformed_email_keeps_plain_text():
    assert render_transactional_html("Unknown", "No template.", BASE) is None
    assert render_transactional_html("Pedido 17: Pix avisado", "bad", BASE) is None
    assert render_transactional_html(
        "Seu céu chegou, pedido 17", "O link vale por 30 dias. " + SELLER, BASE
    ) is None


@pytest.mark.parametrize("url", [
    "https://evil.example/ceu/pedido#token",
    "https://arcana.example.com.evil.example/ceu/pedido#token",
    "https://evil.example@arcana.example.com/ceu/pedido#token",
    BASE + "/ceu/pedido?key=logged",
    BASE + "/ceu/pedido",
])
def test_wrong_origin_or_token_path_never_gets_cta(url):
    assert render_transactional_html(
        "Seu quadro do céu, pedido 17", "Pedido 17 de R$ 14,90:\n" + url, BASE
    ) is None


def test_dynamic_fields_escaped():
    html = render_transactional_html(
        "Pedido 17, R$ 14,90",
        ORDER.replace("buyer@example.com", 'buyer"&@example.com') + SELLER,
        BASE,
    )
    assert html and "buyer&quot;&amp;@example.com" in html
    assert 'buyer"&@example.com' not in html
