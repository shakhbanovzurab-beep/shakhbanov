"""Выпуск: пустой репозиторий с каталогом материалов на каждый тест."""

from pathlib import Path

import pytest

from tests.news_publish.publish_fakes import _git


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Пустой репозиторий с каталогом материалов."""
    _git("init", "-q", "-b", "main", cwd=tmp_path)
    (tmp_path / "content" / "posts").mkdir(parents=True)
    (tmp_path / "README.md").write_text("x")
    _git("add", "-A", cwd=tmp_path)
    _git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "init", cwd=tmp_path)
    return tmp_path
