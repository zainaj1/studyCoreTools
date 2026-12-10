import json
import logging

logger = logging.getLogger("studycore.tools")
logger.setLevel(logging.INFO)


def log_result(tool_name: str, request_id: str, outcome: str) -> None:
    # Never log study content, credentials, full events, or exception payloads.
    logger.info(json.dumps({"tool": tool_name, "request_id": request_id, "outcome": outcome}))
