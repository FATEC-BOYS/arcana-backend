from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.modules.sky import service
from app.modules.sky.schemas import Recipe

RECIPE = {
    "model": "watch", "palette": "wine", "date": "2019-07-13", "time": "20:30", "second": False,
    "place": {"label": "Santo André, SP", "latitude": -23.66, "longitude": -46.53,
              "timezone": "America/Sao_Paulo"},
    "title": "O céu do nosso sim", "names": "Marina e Tomás",
}


def moment(**changes):
    return Recipe.model_validate({**RECIPE, **changes}).moment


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
    assert webp_size(seen.content) == (900, 1200)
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
        service.draw_preview(Recipe.model_validate(RECIPE))
    assert "press_failed" in caplog.text and "Marina" not in caplog.text
