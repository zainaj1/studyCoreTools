import argparse
import json

import boto3

from shared.storage import json_bytes


def invoke(function_name: str, arguments: dict) -> dict:
    response = boto3.client("lambda").invoke(
        FunctionName=function_name, Payload=json_bytes(arguments)
    )
    with response["Payload"] as stream:
        result = json.loads(stream.read())
    if response.get("FunctionError") or "error" in result:
        raise RuntimeError(f"Tool failed: {result}")
    return result


def main():
    parser = argparse.ArgumentParser(description="Invoke a test Lambda with direct tool arguments")
    parser.add_argument("--function", required=True)
    parser.add_argument("--arguments", default='{"job_id":"test-job"}')
    args = parser.parse_args()
    arguments = json.loads(args.arguments)
    if not str(arguments.get("job_id", "")).startswith("test-"):
        parser.error("This helper only invokes dedicated test- jobs")
    print(json.dumps(invoke(args.function, arguments), indent=2))


if __name__ == "__main__":
    main()
