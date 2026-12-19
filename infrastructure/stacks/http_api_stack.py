"""Private-to-IAM HTTP entrypoint used by the authenticated backend."""

from aws_cdk import CfnOutput, Stack
from aws_cdk import aws_apigatewayv2 as apigateway


class HttpApiStack(Stack):
    def __init__(self, scope, construct_id, *, prefix, **kwargs):
        super().__init__(scope, construct_id, **kwargs)
        api = apigateway.CfnApi(self, "Api", name=f"{prefix}-api", protocol_type="HTTP")
        apigateway.CfnStage(self, "Stage", api_id=api.ref, stage_name="$default", auto_deploy=True)
        self.api_id = api.ref
        CfnOutput(self, "ApiId", value=api.ref)
        CfnOutput(self, "ApiUrl", value=api.attr_api_endpoint)
