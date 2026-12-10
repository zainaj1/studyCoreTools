from shared.handler import handle
from shared.models import SlideRequest
from tools.read_slide.service import execute


def lambda_handler(event, context):
    return handle(event, context, "read_slide", SlideRequest, execute)
