import logging
from html import escape

import pytest

from app.jobs.mail_templates import LETTERS, render_letter

HOME = "https://arcana.example.com"
DETAILS = {
    "number": "17", "item": "mapa natal", "price": "R$ 14,90", "pix_id": "ARCANA17",
    "buyer": "buyer@example.com", "validity": "57 dias", "left": "7",
    "url": HOME + "/ceu/pedido#order-id.synthetic_key",
}


@pytest.mark.parametrize("name", LETTERS)
def test_letter_is_complete(name):
    html = render_letter(name, DETAILS, HOME)
    assert html and "{{" not in html and "<script" not in html
    assert escape(LETTERS[name].title) in html
    assert f'href="{HOME}">arcana.example.com</a>' in html
    assert (f'href="{DETAILS["url"]}"' in html) == bool(LETTERS[name].button)


def test_message_without_letter_goes_as_text():
    assert render_letter(None, None, HOME) is None


def test_letter_with_a_hole_warns_and_leaves_the_text(caplog):
    with caplog.at_level(logging.WARNING):
        assert render_letter("order-new", {"number": "17"}, HOME) is None
        assert render_letter("unknown", DETAILS, HOME) is None
    assert caplog.text.count("mail_letter_failed") == 2


def test_values_are_escaped():
    html = render_letter("seller-new", {**DETAILS, "buyer": 'a"&<b>@example.com'}, HOME)
    assert html and "a&quot;&amp;&lt;b&gt;@example.com" in html and "<b>" not in html
