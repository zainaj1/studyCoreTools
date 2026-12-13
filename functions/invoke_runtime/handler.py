from functions.invoke_runtime.service import execute
from shared.http import handle


def lambda_handler(event, context):
    return handle(event, context, "invoke_runtime", execute)
