"""Run the local apps or deploy their AWS dependencies from the sibling repositories."""

import argparse
import json
import os
import re
import signal
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "studyCoreTools"
RUNTIME = ROOT / "studyCoreRuntime"
STATE = TOOLS / ".workspace"


def command(args, cwd=TOOLS, *, env=None, capture=False):
    return subprocess.run(
        args,
        cwd=cwd,
        env=env,
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


def install(directory, *args):
    command(["uv", "sync", "--frozen", *args], directory)


def cdk(directory, action, *args, env=None):
    return command(["node", "node_modules/aws-cdk/bin/cdk", action, *args], directory, env=env)


def deploy(config_path, stage):
    config = json.loads(config_path.read_text())
    stage = stage or config.get("stage", "dev")
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", stage):
        raise ValueError("Stage must be lowercase letters, digits and hyphens")
    if not config.get("web_search_enabled", True):
        raise ValueError("The Runtime requires web search; remove web_search_enabled=false")
    if subprocess.run(["docker", "info"], capture_output=True).returncode:
        raise ValueError("Start Docker: the PDF and figure tools are built as a container image")
    config["stage"] = stage
    config["auth_mode"] = "runtime"
    prefix = f"studycore-{stage}"
    install(TOOLS, "--all-extras")
    command(["npm", "ci"], TOOLS)
    runtime_cdk = RUNTIME / "agentcore/cdk"
    command(["npm", "ci"], runtime_cdk)
    command(["npm", "run", "build"], runtime_cdk)
    account = command(
        ["aws", "sts", "get-caller-identity", "--query", "Account", "--output", "text"],
        capture=True,
    ).strip()
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
    if not region:
        region = command(["aws", "configure", "get", "region"], capture=True).strip()
    if not region:
        raise ValueError("Set AWS_REGION or configure a region in your AWS profile")
    env = {
        **os.environ,
        "CDK_DEFAULT_ACCOUNT": account,
        "CDK_DEFAULT_REGION": region,
        "AWS_REGION": region,
        "AWS_DEFAULT_REGION": region,
    }
    STATE.mkdir(exist_ok=True)
    config_file = STATE / f"{stage}-config.json"
    outputs = STATE / f"{stage}-tools.json"
    api_config = config.pop("api_functions", {})
    config_file.write_text(json.dumps(config, indent=2) + "\n")
    context = ["-c", f"config={config_file}"]
    command(["make", "schemas", "package"], env=env)
    cdk(TOOLS, "bootstrap", f"aws://{account}/{region}", env=env)
    cdk(TOOLS, "synth", "--all", "--quiet", *context, env=env)
    cdk(TOOLS, "diff", "--all", *context, env=env)
    cdk(
        TOOLS,
        "deploy",
        "--all",
        "--require-approval",
        "never",
        "--outputs-file",
        str(outputs),
        *context,
        env=env,
    )
    deployed = json.loads(outputs.read_text())
    gateway = deployed[f"{prefix}-gateway"]
    bucket = deployed[f"{prefix}-read-notes"]["BucketName"]
    env.update(
        DOCUMENTS_BUCKET=bucket,
        GATEWAY_URL=gateway["GatewayUrl"],
        TOOL_TARGET_PREFIX=prefix,
        WEB_SEARCH_TOOL_NAME=gateway["WebSearchToolName"],
    )
    target = "default" if stage == "dev" else stage
    targets = RUNTIME / "agentcore/aws-targets.json"
    previous_targets = targets.read_bytes() if targets.exists() else None
    runtime_outputs = STATE / f"{stage}-runtime.json"
    try:
        targets.write_text(json.dumps([{"name": target, "account": account, "region": region}]))
        cdk(runtime_cdk, "synth", "--all", "--quiet", env=env)
        cdk(runtime_cdk, "diff", "--all", env=env)
        cdk(
            runtime_cdk,
            "deploy",
            "--all",
            "--require-approval",
            "never",
            "--outputs-file",
            str(runtime_outputs),
            env=env,
        )
    finally:
        if previous_targets is not None:
            targets.write_bytes(previous_targets)
    runtime = next(iter(json.loads(runtime_outputs.read_text()).values()))["RuntimeArn"]
    config["api_functions"] = {**api_config, "runtime_arn": runtime}
    config_file.write_text(json.dumps(config, indent=2) + "\n")
    cdk(TOOLS, "synth", "--all", "--quiet", *context, env=env)
    cdk(TOOLS, "diff", "--all", *context, env=env)
    cdk(
        TOOLS,
        "deploy",
        "--all",
        "--require-approval",
        "never",
        "--outputs-file",
        str(outputs),
        *context,
        env=env,
    )
    deployed = json.loads(outputs.read_text())
    api_url = deployed.get(f"{prefix}-api", {}).get("ApiUrl")
    if not api_url:
        api_id = api_config["http_api_id"]
        api_stage = api_config.get("http_api_stage", "$default")
        api_url = f"https://{api_id}.execute-api.{region}.amazonaws.com"
        if api_stage != "$default":
            api_url += f"/{api_stage}"
    state = {"AWS_REGION": region, "AWS_API_GATEWAY_URL": api_url, "S3_BUCKET_NAME": bucket}
    (STATE / "deployment.json").write_text(json.dumps(state, indent=2) + "\n")
    print(f"Deployed {prefix}. Local apps will use {api_url}")


def run():
    backend, frontend = ROOT / "studyCoreBackend", ROOT / "studyCoreFrontend"
    install(backend)
    if not (frontend / "node_modules").is_dir():
        command(["npm", "ci"], frontend)
    deployment = STATE / "deployment.json"
    settings = json.loads(deployment.read_text()) if deployment.exists() else {}
    env = {**settings, **os.environ}
    env.update(
        APP_ENV="local",
        AUTH_PROVIDER="local",
        DEV_AUTH_ENABLED="true",
        EXPO_PUBLIC_API_URL="http://localhost:8000",
        EXPO_PUBLIC_AUTH_MODE="local",
        EXPO_PUBLIC_DEV_AUTH_ENABLED="true",
    )
    children = []
    try:
        for args, directory in [
            (
                [
                    str(backend / ".venv/bin/uvicorn"),
                    "app.main:app",
                    "--reload",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8000",
                    "--no-access-log",
                ],
                backend,
            ),
            (["npm", "run", "web"], frontend),
        ]:
            children.append(subprocess.Popen(args, cwd=directory, env=env, start_new_session=True))
        while all(child.poll() is None for child in children):
            try:
                children[0].wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        raise SystemExit(next(child.returncode for child in children if child.poll() is not None))
    except KeyboardInterrupt:
        pass
    finally:
        for child in children:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "deploy"))
    parser.add_argument(
        "--config", type=Path, default=TOOLS / "infrastructure/deployment.example.json"
    )
    parser.add_argument("--stage", help="Override the deployment stage")
    args = parser.parse_args()
    if args.action == "run":
        run()
    else:
        deploy(args.config, args.stage)
