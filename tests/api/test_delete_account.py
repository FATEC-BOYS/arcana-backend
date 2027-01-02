from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import get_engine

REGISTER = {"email": "apagar@example.com", "name": "Apagar", "password": "long-test-password"}


def test_account_erasure_asks_the_password_again(client):
    token = client.post("/api/v1/auth/register", json=REGISTER).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    refused = client.post(
        "/api/v1/auth/delete-account", json={"password": "wrong-password"}, headers=headers
    )
    assert (refused.status_code, refused.json()["detail"]) == (403, "wrong_password")
    # Nor is there a way around the password.
    assert client.delete("/api/v1/me", headers=headers).status_code == 405
    with Session(get_engine()) as db:
        assert db.scalar(select(User)) is not None

    erased = client.post(
        "/api/v1/auth/delete-account", json={"password": REGISTER["password"]}, headers=headers
    )
    assert erased.status_code == 204
    with Session(get_engine()) as db:
        assert db.scalar(select(User)) is None
    # The old session is gone with the account.
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 401
    # And the email is free to register again.
    assert client.post("/api/v1/auth/register", json=REGISTER).status_code == 201
