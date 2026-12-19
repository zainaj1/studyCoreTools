import json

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
