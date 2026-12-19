import importlib
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from scripts.generate_schemas import CONTRACTS
from shared.authorization import DenyAuthorizer
from shared.config import Settings


@pytest.mark.parametrize("name", CONTRACTS)
def test_real_handler_fails_closed_without_authorization(name, deps):
    deps.authorizer = DenyAuthorizer()
    arguments = {"job_id": "test-job"}
    if name == "read_slide":
        arguments["source_id"] = "slide-01"
    if name in {"read_artifact", "save_artifact"}:
        arguments["artifact_type"] = "extracted"
    if name == "save_artifact":
        arguments["content"] = {}
    if name == "clean_figures":
        box = {"left": 0, "top": 0, "right": 1, "bottom": 1}
        arguments["figures"] = [
            {"figure_id": "S1.1", "source_id": "a", "file_name": "a.png", "box": box}
        ]
    module = importlib.import_module(f"tools.{name}.handler")
    with patch("shared.handler.get_dependencies", return_value=deps):
        result = module.lambda_handler(arguments, SimpleNamespace(aws_request_id="test-request"))
    assert result["error"]["code"] == "unauthorized"
    assert not deps.storage.objects


def test_settings_read_environment(monkeypatch):
    monkeypatch.setenv("BUCKET_NAME", "test-bucket")
    monkeypatch.setenv("MAX_RESPONSE_BYTES", "3000")
    settings = Settings.from_env()
    assert settings.max_response_bytes == 3000
    assert settings.auth_mode == "deny"
