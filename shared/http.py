"""API Gateway proxy parsing and safe responses for the HTTP Lambda functions."""

import base64
import json
from collections.abc import Callable

from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError

from shared.logging import log_result


class APIError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def parse_body(event: dict) -> dict:
    raw = event.get("body") or "{}"
    try:
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw, validate=True).decode("utf-8")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("Expected an object")
        return value
    except (ValueError, TypeError, UnicodeError) as exc:
        raise APIError(400, "Request body must be a JSON object") from exc


def request_method(event: dict) -> str:
    return event.get("requestContext", {}).get("http", {}).get("method") or event.get(
        "httpMethod", "POST"
    )


def handle(event: dict, context, name: str, operation: Callable) -> dict:
    request_id = getattr(context, "aws_request_id", "local")
    try:
        status, payload = operation(event)
    except APIError as exc:
        status, payload = exc.status, {"error": str(exc)}
    except ValidationError:
        status, payload = 400, {"error": "Invalid request"}
    except (BotoCoreError, ClientError):
        status, payload = 502, {"error": "AWS operation failed; query job status before retrying"}
    except Exception:
        # The HTTP boundary must not expose source content, SDK details or signed URLs.
        status, payload = 500, {"error": "Request failed unexpectedly"}
    log_result(name, request_id, str(status))
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
        "body": json.dumps(payload),
    }
