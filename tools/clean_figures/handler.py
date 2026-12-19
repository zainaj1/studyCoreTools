from shared.handler import handle
from shared.models import FiguresRequest
from tools.clean_figures.service import execute


def lambda_handler(event, context):
    return handle(event, context, "clean_figures", FiguresRequest, execute)
