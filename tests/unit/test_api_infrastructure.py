import json

import pytest
from aws_cdk import App, Environment
from aws_cdk import aws_lambda as lambda_
from aws_cdk.assertions import Template

from infrastructure.stacks.api_function_stack import APIFunctionStack
from infrastructure.stacks.http_api_stack import HttpApiStack
from scripts.generate_schemas import CONTRACTS
from scripts.package_lambdas import API_FUNCTION_NAMES, FUNCTION_NAMES, IMAGE_TOOL_NAMES, TOOL_NAMES

RUNTIME = "arn:aws:bedrock-agentcore:us-east-2:111122223333:runtime/studycore-abc123"


def stack(tmp_path, name, **overrides):
    settings = dict(
        function_name=name,
        prefix="studycore-test",
        bucket="existing-documents",
        http_api_id="abc123",
        http_api_stage="$default",
        runtime_arn=RUNTIME,
        env=Environment(account="111122223333", region="us-east-2"),
        code=lambda_.Code.from_inline("def handler(event, context): pass"),
    )
    settings.update(overrides)
    return APIFunctionStack(App(outdir=str(tmp_path / name)), name.replace("_", "-"), **settings)


def test_document_function_preserves_existing_http_api(tmp_path):
    template = Template.from_stack(stack(tmp_path, "documents"))
    template.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "Handler": "functions.documents.handler.lambda_handler",
            "Runtime": "python3.12",
            "Timeout": 20,
            "Environment": {"Variables": {"BUCKET_NAME": "existing-documents"}},
        },
    )
    template.resource_count_is("AWS::Lambda::Permission", 2)
    permissions = template.find_resources("AWS::Lambda::Permission")
    assert all(
        item["Properties"]["Principal"] == "apigateway.amazonaws.com"
        for item in permissions.values()
    )
    assert all(
        item["Properties"]["SourceAccount"] == "111122223333" for item in permissions.values()
    )
    assert "abc123/$default/POST/documents/upload-url" in json.dumps(permissions)
    assert "abc123/$default/GET/users/*/jobs/*/status" in json.dumps(permissions)
    for resource in (
        "AWS::ApiGatewayV2::Api",
        "AWS::ApiGatewayV2::Route",
        "AWS::S3::Bucket",
        "AWS::BedrockAgentCore::GatewayTarget",
    ):
        template.resource_count_is(resource, 0)
    policy = json.dumps(template.find_resources("AWS::IAM::Policy"))
    assert "s3:DeleteObject" in policy
    assert "bedrock-agentcore:InvokeAgentRuntime" not in policy
    assert "s3:*" not in policy
    statements = next(iter(template.find_resources("AWS::IAM::Policy").values()))["Properties"][
        "PolicyDocument"
    ]["Statement"]
    writes = [item for item in statements if item["Action"] == "s3:PutObject"]
    listing = next(item for item in statements if item["Action"] == "s3:ListBucket")
    assert "users/*/jobs/*/inputs/*" in listing["Condition"]["StringLike"]["s3:prefix"]
    assert "status.json" not in json.dumps(writes)
    assert "outputs/*" not in json.dumps(writes)


def test_invocation_policy_and_configuration_are_scoped(tmp_path):
    template = Template.from_stack(
        stack(tmp_path, "invoke_runtime", runtime_qualifier="preview", http_api_stage="v1")
    )
    template.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "Handler": "functions.invoke_runtime.handler.lambda_handler",
            "Timeout": 28,
            "Environment": {
                "Variables": {"AGENT_RUNTIME_ARN": RUNTIME, "AGENT_RUNTIME_QUALIFIER": "preview"}
            },
        },
    )
    permissions = template.find_resources("AWS::Lambda::Permission")
    assert len(permissions) == 1
    assert "abc123/v1/POST/jobs" in json.dumps(permissions)
    policy = json.dumps(template.find_resources("AWS::IAM::Policy"))
    assert RUNTIME + "/runtime-endpoint/preview" in policy
    assert "s3:DeleteObject" not in policy
    statements = next(iter(template.find_resources("AWS::IAM::Policy").values()))["Properties"][
        "PolicyDocument"
    ]["Statement"]
    invoke = [
        item for item in statements if item["Action"] == "bedrock-agentcore:InvokeAgentRuntime"
    ]
    assert invoke[0]["Resource"] == [RUNTIME, RUNTIME + "/runtime-endpoint/preview"]
    writes = [item for item in statements if item["Action"] == "s3:PutObject"]
    assert "status.json" in json.dumps(writes)
    assert "inputs/" not in json.dumps(writes)


@pytest.mark.parametrize(
    "settings",
    [
        {"http_api_id": "*"},
        {"http_api_stage": "*"},
        {"runtime_arn": "arn:*"},
        {"runtime_qualifier": "*"},
    ],
)
def test_invalid_configuration_cannot_broaden_permissions(tmp_path, settings):
    with pytest.raises(ValueError):
        stack(tmp_path, "invoke_runtime", **settings)


def test_api_functions_are_packaged_without_becoming_mcp_tools():
    assert {*TOOL_NAMES, *IMAGE_TOOL_NAMES} == set(CONTRACTS)
    assert set(API_FUNCTION_NAMES) == {"documents", "invoke_runtime"}
    assert len(TOOL_NAMES) + len(IMAGE_TOOL_NAMES) == len(CONTRACTS)
    assert len(FUNCTION_NAMES) == len(set(FUNCTION_NAMES)) == 8
    assert not set(API_FUNCTION_NAMES) & set(CONTRACTS)


def test_fresh_api_creates_only_iam_authenticated_routes(tmp_path):
    app = App(outdir=str(tmp_path))
    env = Environment(account="111122223333", region="us-east-2")
    api = HttpApiStack(app, "api", prefix="studycore-fresh", env=env)
    functions = []
    routes = []
    for name in API_FUNCTION_NAMES:
        function = APIFunctionStack(
            app,
            name.replace("_", "-"),
            function_name=name,
            prefix="studycore-fresh",
            bucket="fresh-documents",
            http_api_id=api.api_id,
            http_api_stage="$default",
            runtime_arn=RUNTIME,
            manage_routes=True,
            env=env,
            code=lambda_.Code.from_inline("def handler(event, context): pass"),
        )
        functions.append(function)
    for function in functions:
        template = Template.from_stack(function)
        routes.extend(template.find_resources("AWS::ApiGatewayV2::Route").values())
    assert {route["Properties"]["RouteKey"] for route in routes} == {
        "POST /jobs",
        "POST /documents/upload-url",
        "GET /users/{userId}/jobs/{jobId}/status",
    }
    assert all(route["Properties"]["AuthorizationType"] == "AWS_IAM" for route in routes)
    Template.from_stack(api).resource_count_is("AWS::ApiGatewayV2::Api", 1)
    app.synth()  # Also detects cross-stack dependency cycles.
