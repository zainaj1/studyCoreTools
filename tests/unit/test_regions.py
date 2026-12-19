import boto3
import pytest

from infrastructure.app import deployment_environment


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
