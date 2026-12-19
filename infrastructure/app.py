import json
import os
from pathlib import Path

from aws_cdk import App, Environment, Tags

from infrastructure.stacks.api_function_stack import APIFunctionStack
from infrastructure.stacks.gateway_stack import GatewayStack
from infrastructure.stacks.http_api_stack import HttpApiStack
from infrastructure.stacks.storage_stack import StorageStack
from infrastructure.stacks.tools_stack import ToolStack, function_suffix
from shared.authorization import AuthorizedJob


def deployment_environment():
    account = os.environ.get("CDK_DEFAULT_ACCOUNT")
    region = os.environ.get("CDK_DEFAULT_REGION")
    if not account or not region:
        raise ValueError("Set CDK_DEFAULT_ACCOUNT and CDK_DEFAULT_REGION before synthesis")
    return Environment(account=account, region=region)


def main():
    app = App()
    env = deployment_environment()
    config_path = app.node.try_get_context("config")
    config = json.loads(Path(config_path).read_text()) if config_path else {}
    stage = config.get("stage", "dev")
    AuthorizedJob(stage, "config")  # Reject path/glob characters in infrastructure names.
    prefix = f"studycore-{stage}"
    bucket = config.get("existing_bucket_name")
    if not bucket:
        bucket = StorageStack(app, f"{prefix}-storage", termination_protection=True, env=env).bucket
    functions = {}
    for name in (
        "list_inputs",
        "read_notes",
        "read_slide",
        "read_artifact",
        "save_artifact",
        "clean_figures",
        "generate_pdf",
    ):
        stack = ToolStack(
            app,
            f"{prefix}-{function_suffix(name)}",
            env=env,
            tool_name=name,
            prefix=prefix,
            bucket=bucket,
            auth_mode=config.get("auth_mode", "runtime"),
        )
        functions[name] = stack.function
    GatewayStack(
        app,
        f"{prefix}-gateway",
        prefix=prefix,
        env=env,
        functions=functions,
        existing=config.get("existing_gateway"),
        web_search_enabled=config.get("web_search_enabled", True),
    )
    api_config = config.get("api_functions")
    if api_config:
        http_api_id = api_config.get("http_api_id")
        if not http_api_id:
            http_api_id = HttpApiStack(app, f"{prefix}-api", prefix=prefix, env=env).api_id
        for name in ("documents", "invoke_runtime"):
            APIFunctionStack(
                app,
                f"{prefix}-{name.replace('_', '-')}",
                env=env,
                function_name=name,
                prefix=prefix,
                bucket=bucket,
                http_api_id=http_api_id,
                http_api_stage=api_config.get("http_api_stage", "$default"),
                runtime_arn=api_config["runtime_arn"],
                runtime_qualifier=api_config.get("runtime_qualifier", "DEFAULT"),
                manage_routes=api_config.get("manage_routes", "http_api_id" not in api_config),
            )
    Tags.of(app).add("Project", "StudyCore")
    Tags.of(app).add("Environment", stage)
    app.synth()


if __name__ == "__main__":
    main()
