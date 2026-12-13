"""The shared Lambda boundary. Gateway events are direct tool arguments, not HTTP."""

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ValidationError

from shared.dependencies import Dependencies, get_dependencies
from shared.exceptions import ToolError, too_large
from shared.logging import log_result
from shared.storage import json_bytes


def handle(
    event: Any,
    context: Any,
    tool_name: str,
    request_model: type[BaseModel],
    service: Callable,
    dependencies: Dependencies | None = None,
) -> dict:
    request_id = getattr(context, "aws_request_id", "local")
    try:
        request = request_model.model_validate(event)
        # Routing metadata is useful for mismatch detection, never user authorization.
        custom = getattr(getattr(context, "client_context", None), "custom", {}) or {}
        gateway_tool = custom.get("bedrockAgentCoreToolName")
        if gateway_tool and gateway_tool.rsplit("___", 1)[-1] != tool_name:
            raise ToolError("invalid_request", "Tool routing mismatch")
        deps = dependencies or get_dependencies()
        job = deps.authorizer.authorize(request.job_id, request.user_id)
        response = service(request, job, deps).model_dump(mode="json")
        if len(json_bytes(response)) > deps.settings.max_response_bytes:
            raise too_large()
        log_result(tool_name, request_id, "success")
        return response
    except ValidationError:
        error = ToolError("invalid_request", "Input does not match the tool contract")
    except ToolError as exc:
        error = exc
    except Exception:
        # Last-resort boundary: do not leak S3 keys, source documents, or SDK details.
        error = ToolError("internal_error", "Tool failed unexpectedly")
    log_result(tool_name, request_id, error.code)
    return {"error": {"code": error.code, "message": str(error), "retryable": error.retryable}}
