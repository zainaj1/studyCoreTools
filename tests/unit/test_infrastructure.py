import json
from pathlib import Path

import pytest
from aws_cdk import App, Environment
from aws_cdk import aws_lambda as lambda_
from aws_cdk.assertions import Template

from infrastructure.stacks.gateway_stack import GatewayStack
from infrastructure.stacks.storage_stack import StorageStack
from infrastructure.stacks.tools_stack import ToolStack
from scripts.generate_schemas import CONTRACTS, tool_schema


@pytest.mark.parametrize("tool_name", CONTRACTS)
def test_runtime_tools_have_only_their_job_file_permissions(tmp_path, tool_name):
    app = App(outdir=str(tmp_path / "cdk"))
    stack = ToolStack(
        app,
        "runtime-tool",
        tool_name=tool_name,
        prefix="studycore-test",
        bucket="studycore-documents",
        dev_user="test-user",
        dev_jobs=["test-job"],
        enable_dev_auth=False,
        auth_mode="runtime",
        env=Environment(account="111122223333", region="us-east-2"),
        code=lambda_.Code.from_inline("def handler(event, context): pass"),
    )
    template = Template.from_stack(stack)
    function = next(iter(template.find_resources("AWS::Lambda::Function").values()))
    env = function["Properties"]["Environment"]["Variables"]
    assert env["AUTH_MODE"] == "runtime"
    assert "DEV_USER_ID" not in env and "DEV_JOB_IDS" not in env
    policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
    assert "users/*/jobs/*/" in policies
    assert "test-user" not in policies and "test-job" not in policies
    assert "status.json" not in policies and "s3:DeleteObject" not in policies
    assert '"s3:*"' not in policies
    if tool_name in {"list_inputs", "read_notes", "read_slide", "read_artifact"}:
        assert "s3:PutObject" not in policies
    if tool_name == "save_artifact":
        assert "s3:GetObject" not in policies and "inputs/" not in policies
    if tool_name == "generate_pdf":
        assert "outputs/study-guide.pdf" in policies
    if tool_name == "read_notes":
        assert "inputs/*.TXT" in policies and "inputs/*.TxT" in policies
    if tool_name == "read_slide":
        assert "inputs/*.PNG" in policies and "inputs/*.PdF" in policies


def test_runtime_auth_rejects_enabled_fixture_auth(tmp_path):
    with pytest.raises(ValueError, match="development fixtures"):
        ToolStack(
            App(outdir=str(tmp_path)),
            "invalid",
            tool_name="read_notes",
            prefix="test",
            bucket="studycore-documents",
            dev_user="test-user",
            dev_jobs=["test-job"],
            enable_dev_auth=True,
            auth_mode="runtime",
        )


def test_generated_schemas_are_current():
    for name in CONTRACTS:
        assert json.loads(Path(f"tools/{name}/schema.json").read_text()) == tool_schema(name)


def test_synthesize_security_and_gateway(tmp_path):
    app = App(outdir=str(tmp_path / "cdk"))
    env = Environment(account="111122223333", region="us-east-2")
    storage = StorageStack(app, "storage", env=env)
    functions = {}
    stacks = {}
    for name in CONTRACTS:
        stack = ToolStack(
            app,
            name.replace("_", "-"),
            prefix="studycore-test",
            tool_name=name,
            bucket=storage.bucket,
            dev_user="test-user",
            dev_jobs=["test-job"],
            enable_dev_auth=False,
            env=env,
            code=lambda_.Code.from_inline("def handler(event, context): pass"),
        )
        functions[name] = stack.function
        stacks[name] = stack
    gateway = GatewayStack(
        app,
        "gateway",
        prefix="studycore-test",
        functions=functions,
        env=env,
        web_search_enabled=True,
    )
    for name, stack in stacks.items():
        template = Template.from_stack(stack)
        template.has_resource_properties(
            "AWS::Lambda::Function",
            {"Runtime": "python3.12", "Environment": {"Variables": {"AUTH_MODE": "deny"}}},
        )
        policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
        assert "s3:*" not in policies
        if name.startswith("read_"):
            assert "s3:PutObject" not in policies
        if name == "save_artifact":
            assert "s3:GetObject" not in policies and "inputs/" not in policies
        assert "users/test-user/jobs/test-job/" in policies
    template = Template.from_stack(gateway)
    template.has_resource_properties(
        "AWS::BedrockAgentCore::Gateway", {"AuthorizerType": "AWS_IAM", "ProtocolType": "MCP"}
    )
    policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
    assert "bedrock-agentcore:InvokeWebSearch" in policies
    assert ":bedrock-agentcore:us-east-2:aws:tool/web-search.v1" in policies
    template.resource_count_is("AWS::BedrockAgentCore::GatewayTarget", 6)
    targets = template.find_resources("AWS::BedrockAgentCore::GatewayTarget")
    for resource in targets.values():
        definition = resource["Properties"]["TargetConfiguration"]["Mcp"]["Lambda"]["ToolSchema"][
            "InlinePayload"
        ][0]
        assert "OutputSchema" in definition and "InputSchema" in definition
    bucket_template = Template.from_stack(storage)
    bucket_template.has_resource(
        "AWS::S3::Bucket", {"DeletionPolicy": "Retain", "UpdateReplacePolicy": "Retain"}
    )
    bucket_template.has_resource_properties(
        "AWS::S3::Bucket", {"VersioningConfiguration": {"Status": "Enabled"}}
    )
    assembly = app.synth()
    assert len(assembly.stacks) == 8


def test_existing_storage_and_gateway_are_not_recreated(tmp_path):
    app = App(outdir=str(tmp_path / "cdk"))
    env = Environment(account="111122223333", region="us-east-2")
    stack = ToolStack(
        app,
        "reader",
        tool_name="read_notes",
        prefix="studycore-test",
        bucket="existing-test-documents",
        dev_user="test-user",
        dev_jobs=["test-job"],
        enable_dev_auth=False,
        env=env,
        code=lambda_.Code.from_inline("def handler(event, context): pass"),
    )
    gateway = GatewayStack(
        app,
        "gateway",
        prefix="studycore-test",
        functions={"read_notes": stack.function},
        env=env,
        existing={
            "id": "test-gateway",
            "url": "https://test.gateway.example/mcp",
            "authorizer_type": "AWS_IAM",
            "role_arn": "arn:aws:iam::111122223333:role/existing-gateway",
        },
    )
    Template.from_stack(stack).resource_count_is("AWS::S3::Bucket", 0)
    Template.from_stack(gateway).resource_count_is("AWS::BedrockAgentCore::Gateway", 0)
