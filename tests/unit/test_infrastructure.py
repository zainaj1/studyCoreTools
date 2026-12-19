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
from scripts.package_lambdas import IMAGE_TOOL_NAMES


@pytest.fixture
def image_folder(tmp_path):
    folder = tmp_path / "image"
    folder.mkdir()
    (folder / "Dockerfile").write_text("FROM scratch")
    return folder


@pytest.mark.parametrize("tool_name", CONTRACTS)
def test_runtime_tools_have_only_their_job_file_permissions(tmp_path, image_folder, tool_name):
    app = App(outdir=str(tmp_path / "cdk"))
    stack = ToolStack(
        app,
        "runtime-tool",
        tool_name=tool_name,
        prefix="studycore-test",
        bucket="studycore-documents",
        auth_mode="runtime",
        env=Environment(account="111122223333", region="us-east-2"),
        code=lambda_.Code.from_inline("def handler(event, context): pass"),
        image_folder=image_folder,
    )
    template = Template.from_stack(stack)
    function = next(iter(template.find_resources("AWS::Lambda::Function").values()))
    env = function["Properties"]["Environment"]["Variables"]
    assert env["AUTH_MODE"] == "runtime"
    assert "DEV_USER_ID" not in env and "DEV_JOB_IDS" not in env
    policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
    assert "users/*/jobs/*/" in policies
    assert "status.json" not in policies and "s3:DeleteObject" not in policies
    assert '"s3:*"' not in policies
    if tool_name in {"list_inputs", "read_notes", "read_slide", "read_artifact"}:
        assert "s3:PutObject" not in policies
    if tool_name == "save_artifact":
        assert "s3:GetObject" not in policies and "inputs/" not in policies
        assert "intermediate/extractions/*.json" in policies
    if tool_name == "clean_figures":
        assert "inputs/*.JpG" in policies and "outputs/" not in policies
    # Only the cleanup tool can create a figure, and only the renderer can read it.
    assert ("intermediate/figures/*" in policies) == (tool_name in IMAGE_TOOL_NAMES)
    if tool_name == "generate_pdf":
        assert "outputs/study-guide.pdf" in policies and "inputs/" not in policies
        assert function["Properties"]["FunctionName"] == "studycore-test-render-pdf"
        statements = next(iter(template.find_resources("AWS::IAM::Policy").values()))
        for statement in statements["Properties"]["PolicyDocument"]["Statement"]:
            if statement["Action"] == "s3:PutObject":
                assert "figures" not in json.dumps(statement["Resource"])
    if tool_name == "read_notes":
        assert "inputs/*.TXT" in policies and "inputs/*.TxT" in policies
    if tool_name == "read_slide":
        assert "inputs/*.PNG" in policies and "inputs/*.PdF" in policies


def test_generated_schemas_are_current():
    for name in CONTRACTS:
        assert json.loads(Path(f"tools/{name}/schema.json").read_text()) == tool_schema(name)


def test_synthesize_security_and_gateway(tmp_path, image_folder):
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
            env=env,
            code=lambda_.Code.from_inline("def handler(event, context): pass"),
            image_folder=image_folder,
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
            {"Environment": {"Variables": {"AUTH_MODE": "runtime"}}},
        )
        function = next(iter(template.find_resources("AWS::Lambda::Function").values()))
        if name in IMAGE_TOOL_NAMES:
            properties = function["Properties"]
            assert properties["PackageType"] == "Image" and properties["Architectures"] == ["arm64"]
            assert properties["ImageConfig"]["Command"] == [f"tools.{name}.handler.lambda_handler"]
        else:
            assert function["Properties"]["Runtime"] == "python3.12"
        policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
        assert "s3:*" not in policies
        if name.startswith("read_"):
            assert "s3:PutObject" not in policies
        if name == "save_artifact":
            assert "s3:GetObject" not in policies and "inputs/" not in policies
        assert "users/*/jobs/*/" in policies
    template = Template.from_stack(gateway)
    template.has_resource_properties(
        "AWS::BedrockAgentCore::Gateway", {"AuthorizerType": "AWS_IAM", "ProtocolType": "MCP"}
    )
    policies = json.dumps(template.find_resources("AWS::IAM::Policy"))
    assert "bedrock-agentcore:InvokeWebSearch" in policies
    assert ":bedrock-agentcore:us-east-2:aws:tool/web-search.v1" in policies
    template.resource_count_is("AWS::BedrockAgentCore::GatewayTarget", 8)
    targets = template.find_resources("AWS::BedrockAgentCore::GatewayTarget")
    search = next(item for item in targets.values() if item["Properties"]["Name"] == "web-search")
    connector = search["Properties"]["TargetConfiguration"]["Mcp"]["Connector"]
    assert connector["Source"] == {"ConnectorId": "web-search"}
    for resource in targets.values():
        if "Connector" in resource["Properties"]["TargetConfiguration"]["Mcp"]:
            continue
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
    assert len(assembly.stacks) == 9


def test_existing_storage_and_gateway_are_not_recreated(tmp_path):
    app = App(outdir=str(tmp_path / "cdk"))
    env = Environment(account="111122223333", region="us-east-2")
    stack = ToolStack(
        app,
        "reader",
        tool_name="read_notes",
        prefix="studycore-test",
        bucket="existing-test-documents",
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
