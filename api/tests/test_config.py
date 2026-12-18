from __future__ import annotations

import pytest

from app.config import database_url

URL = "postgresql://user:secret@host/db?sslmode=require"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.delenv("DATABASE_URL_UNPOOLED", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return monkeypatch


def test_the_direct_url_wins(env):
    env.setenv("DATABASE_URL", URL.replace("host", "pooler"))
    env.setenv("DATABASE_URL_UNPOOLED", URL)
    assert database_url() == URL


def test_spaces_around_the_url_are_ignored(env):
    env.setenv("DATABASE_URL", f"  {URL}\n")
    assert database_url() == URL


@pytest.mark.parametrize("quoted", [f'"{URL}"', f"'{URL}'", f'"{URL}'])
def test_a_quoted_url_is_refused_without_showing_it(env, quoted):
    env.setenv("DATABASE_URL", quoted)
    with pytest.raises(RuntimeError, match="quote mark") as error:
        database_url()
    assert "secret" not in str(error.value)


def test_no_url_is_explained(env):
    with pytest.raises(RuntimeError, match="No database URL"):
        database_url()
