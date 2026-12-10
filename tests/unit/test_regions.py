import asyncio

import boto3
import pytest
from botocore.exceptions import NoRegionError

from infrastructure.app import deployment_environment
from scripts.test_gateway import workflow


def test_cdk_environment_uses_cli_values(monkeypatch):
    monkeypatch.setenv("CDK_DEFAULT_ACCOUNT", "111122223333")
    monkeypatch.setenv("CDK_DEFAULT_REGION", "eu-west-1")
    env = deployment_environment()
    assert (env.account, env.region) == ("111122223333", "eu-west-1")


def test_cdk_requires_explicit_environment(monkeypatch):
    monkeypatch.delenv("CDK_DEFAULT_REGION", raising=False)
    with pytest.raises(ValueError, match="CDK_DEFAULT_REGION"):
        deployment_environment()


def test_sdk_resolves_profile_region(tmp_path, monkeypatch):
    config = tmp_path / "config"
    config.write_text("[profile region-test]\nregion = us-east-2\n")
    monkeypatch.setenv("AWS_CONFIG_FILE", str(config))
    monkeypatch.setenv("AWS_PROFILE", "region-test")
    monkeypatch.delenv("AWS_DEFAULT_REGION", raising=False)
    assert boto3.Session().region_name == "us-east-2"


def test_gateway_rejects_endpoint_in_another_region(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-2")
    with pytest.raises(ValueError, match="region must match"):
        asyncio.run(
            workflow(
                "https://example.gateway.bedrock-agentcore.eu-west-1.amazonaws.com/mcp",
                None,
                "test-job",
                discover_only=True,
            )
        )


def test_gateway_requires_region(monkeypatch):
    monkeypatch.setattr(
        "scripts.test_gateway.boto3.Session",
        lambda **kwargs: type("Session", (), {"region_name": None})(),
    )
    with pytest.raises(NoRegionError):
        asyncio.run(
            workflow(
                "https://example.gateway.bedrock-agentcore.us-east-2.amazonaws.com/mcp",
                None,
                "test-job",
                discover_only=True,
            )
        )
