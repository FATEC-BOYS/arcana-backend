def test_cards_show_the_texts_that_sustain_the_readings(client):
    cards = client.get("/api/v1/cards").json()
    assert len(cards) == 78
    texts = [card[key] for card in cards for key in ("meaning", "reversed", "love", "work", "question")]
    assert all(texts) and len(set(texts)) == len(texts)
    assert not any("previsão factual" in text or "Leitura simbólica" in text for text in texts)
    tower = client.get("/api/v1/cards/major-16").json()
    assert tower["name"] == "A Torre" and tower["meaning"].startswith("O raio que derruba")
