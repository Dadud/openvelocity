"""Archive path resolution."""

from openvelocity import config


def test_config_file_used(tmp_path, monkeypatch):
    if config.tomllib is None:  # pragma: no cover - py<3.11
        return
    monkeypatch.delenv("OPENVELOCITY_ARCHIVE", raising=False)
    (tmp_path / config.CONFIG_FILENAME).write_text('archive_path = "/tmp/x-archive"\n')
    assert config.resolve_archive(cwd=str(tmp_path)) == "/tmp/x-archive"


def test_config_file_without_tomllib_warns(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("OPENVELOCITY_ARCHIVE", raising=False)
    monkeypatch.setattr(config, "tomllib", None)
    (tmp_path / config.CONFIG_FILENAME).write_text('archive_path = "/tmp/x-archive"\n')
    config.resolve_archive(cwd=str(tmp_path))
    assert "needs Python 3.11" in capsys.readouterr().err


def test_flag_wins_over_env(monkeypatch):
    monkeypatch.setenv("OPENVELOCITY_ARCHIVE", "/env/archive")
    assert config.resolve_archive("/flag/archive") == "/flag/archive"
