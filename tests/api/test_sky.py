from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.modules.sky import service
from app.modules.sky.natal import natal_art
from app.modules.sky.schemas import Natal, Sky

RECIPE = {
    "model": "watch", "palette": "wine", "date": "2019-07-13", "time": "20:30", "second": False,
    "place": {"label": "Santo André, SP", "latitude": -23.66, "longitude": -46.53,
              "timezone": "America/Sao_Paulo"},
    "title": "O céu do nosso sim", "names": "Marina e Tomás",
}

NATAL = {
    "model": "natal", "palette": "wine", "date": "1994-06-12", "time": "14:30", "second": False,
    "place": {"label": "São Paulo, SP", "latitude": -23.55, "longitude": -46.63,
              "timezone": "America/Sao_Paulo"},
    "title": "O céu em que você chegou", "names": "Marina",
}


def moment(**changes):
    return Sky.model_validate({**RECIPE, **changes}).moment


def webp_size(data: bytes) -> tuple[int, int]:
    assert data[:4] == b"RIFF" and data[8:16] == b"WEBPVP8X"
    return tuple(int.from_bytes(data[i:i + 3], "little") + 1 for i in (24, 27))


def test_finds_the_moment_of_a_local_hour():
    assert moment() == datetime(2019, 7, 13, 23, 30, tzinfo=UTC)
    assert moment(time=None) == datetime(2019, 7, 14, 0, 0, tzinfo=UTC)
    twice = {"date": "2018-02-17", "time": "23:30"}
    assert moment(**twice) == datetime(2018, 2, 18, 1, 30, tzinfo=UTC)
    assert moment(**twice, second=True) == datetime(2018, 2, 18, 2, 30, tzinfo=UTC)
    with pytest.raises(ValidationError, match="did not exist"):
        moment(date="2018-11-04", time="00:30")


def test_preview_is_small_whatever_is_asked(client):
    seen = client.post("/api/v1/sky/preview", json=RECIPE)
    assert seen.status_code == 200, seen.text
    assert seen.headers["content-type"] == "image/webp"
    assert webp_size(seen.content) == (848, 1200)
    for extra in ({"side": 4000}, {"kind": "print"}, {"palette": "night"}, {"model": "../watch"}):
        assert client.post("/api/v1/sky/preview", json={**RECIPE, **extra}).status_code == 422
    with pytest.raises(ValidationError):
        Settings(preview_max_side=4000)


def test_preview_has_a_limit_and_says_when_the_press_stops(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "press_node", "no-such-program")
    refused = client.post("/api/v1/sky/preview", json=RECIPE)
    assert (refused.status_code, refused.json()["detail"]) == (503, "press_unavailable")
    monkeypatch.setattr(settings, "preview_attempt_limit", 1)
    assert client.post("/api/v1/sky/preview", json=RECIPE).status_code == 429


def test_a_failure_does_not_write_the_order_in_the_log(monkeypatch, caplog):
    monkeypatch.setattr(get_settings(), "press_dir", "no-such-folder")
    with pytest.raises(service.PressFailure):
        service.draw_preview(Sky.model_validate(RECIPE))
    assert "press_failed" in caplog.text and "Marina" not in caplog.text


def natal(**changes):
    return natal_art(Natal.model_validate({**NATAL, **changes}).birth)


def test_natal_art_draws_the_chart_of_the_account(client, auth):
    place = {k: v for k, v in NATAL["place"].items() if k != "label"}
    chart = client.post("/api/v1/astrology/charts", headers=auth, json={
        "birth_date": NATAL["date"], "birth_time": NATAL["time"], **place,
    }).json()["data"]
    art = natal()
    assert {b["key"]: b["longitude"] for b in art["bodies"]} == {
        key: planet["abs_pos"] for key, planet in chart["planets"].items()
    }
    assert art["cusps"][0] == chart["ascendant"]["abs_pos"] and len(art["cusps"]) == 12
    assert art["threads"] and not any(b["drift"] for b in art["bodies"])


def test_natal_art_knows_what_it_cannot_know_without_the_hour():
    art = natal(time=None)
    assert art["cusps"] == art["threads"] == []
    drift = {b["key"]: b["drift"] for b in art["bodies"]}
    assert 6 < drift["moon"] < 9 and 0 < drift["sun"] < 1


def test_natal_preview_follows_the_rules_of_the_charts(client):
    seen = client.post("/api/v1/sky/preview", json=NATAL)
    assert seen.status_code == 200, seen.text
    assert webp_size(seen.content) == (848, 1200)
    polar = {**NATAL["place"], "latitude": 70}
    for wrong in ({"place": polar}, {"date": "2099-01-01"}, {"model": "chart"}, {"side": 4000},
                  {"date": "2018-11-04", "time": "00:30"}):
        assert client.post("/api/v1/sky/preview", json={**NATAL, **wrong}).status_code == 422
