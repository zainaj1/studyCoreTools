from shared.handler import handle
from shared.models import JobRequest
from tools.list_inputs.service import execute


def lambda_handler(event, context):
    return handle(event, context, "list_inputs", JobRequest, execute)
