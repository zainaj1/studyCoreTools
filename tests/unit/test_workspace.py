import json
from types import SimpleNamespace

import pytest

from scripts import workspace


@pytest.mark.parametrize(
    ("config", "stage"),
    [({"web_search_enabled": False}, None), ({}, "Bad/Stage")],
)
def test_deploy_rejects_bad_config_before_running_commands(tmp_path, monkeypatch, config, stage):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    commands = []
    monkeypatch.setattr(workspace, "command", lambda *args, **kwargs: commands.append(args))

    with pytest.raises(ValueError):
        workspace.deploy(path, stage)

    assert commands == []


def test_deploy_needs_docker(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text("{}")
    commands = []
    monkeypatch.setattr(workspace, "command", lambda *args, **kwargs: commands.append(args))
    monkeypatch.setattr(workspace.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1))

    with pytest.raises(ValueError, match="Start Docker"):
        workspace.deploy(path, None)

    assert commands == []
