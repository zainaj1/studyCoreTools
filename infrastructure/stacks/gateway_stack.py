import json
from pathlib import Path

from aws_cdk import CfnOutput, Stack
from aws_cdk import aws_bedrockagentcore as agentcore
from aws_cdk import aws_iam as iam
from constructs import Construct


class GatewayStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        prefix: str,
        functions: dict,
        existing: dict | None = None,
        web_search_enabled: bool = False,
        **kwargs,
    ):
        super().__init__(scope, construct_id, **kwargs)
        if existing:
            if existing.get("authorizer_type") != "AWS_IAM":
                raise ValueError("Existing gateway must be verified as AWS_IAM")
            gateway_id = existing["id"]
            gateway_url = existing["url"]
            gateway_arn = self.format_arn(
                service="bedrock-agentcore", resource="gateway", resource_name=gateway_id
            )
            role = iam.Role.from_role_arn(self, "ExistingRole", existing["role_arn"], mutable=True)
        else:
            role = iam.Role(
                self,
                "GatewayRole",
                assumed_by=iam.ServicePrincipal(
                    "bedrock-agentcore.amazonaws.com",
                    conditions={
                        "StringEquals": {"aws:SourceAccount": self.account},
                        "ArnLike": {
                            "aws:SourceArn": self.format_arn(
                                service="bedrock-agentcore", resource="gateway", resource_name="*"
                            )
                        },
                    },
                ),
            )
            gateway = agentcore.CfnGateway(
                self,
                "Gateway",
                name=f"{prefix}-tools",
                authorizer_type="AWS_IAM",
                protocol_type="MCP",
                role_arn=role.role_arn,
                description="StudyCore tools with runtime-bound user and job context",
            )
            gateway_id, gateway_url, gateway_arn = (
                gateway.attr_gateway_identifier,
                gateway.attr_gateway_url,
                gateway.attr_gateway_arn,
            )
        invocation_policy = iam.Policy(
            self,
            "InvokeTools",
            statements=[
                iam.PolicyStatement(
                    actions=["lambda:InvokeFunction"],
                    resources=[function.function_arn for function in functions.values()],
                )
            ],
        )
        if web_search_enabled:
            invocation_policy.add_statements(
                iam.PolicyStatement(
                    actions=["bedrock-agentcore:InvokeWebSearch"],
                    resources=[
                        self.format_arn(
                            service="bedrock-agentcore",
                            account="aws",
                            resource="tool",
                            resource_name="web-search.v1",
                        )
                    ],
                )
            )
        invocation_policy.attach_to_role(role)
        # Existing gateways may already have a manually managed search target.
        search_name = (existing or {}).get("web_search_tool_name")
        if web_search_enabled and not search_name:
            search = agentcore.CfnGatewayTarget(
                self,
                "WebSearch",
                name="web-search",
                gateway_identifier=gateway_id,
                credential_provider_configurations=[
                    agentcore.CfnGatewayTarget.CredentialProviderConfigurationProperty(
                        credential_provider_type="GATEWAY_IAM_ROLE"
                    )
                ],
                target_configuration=agentcore.CfnGatewayTarget.TargetConfigurationProperty(
                    mcp=agentcore.CfnGatewayTarget.McpTargetConfigurationProperty(
                        connector=agentcore.CfnGatewayTarget.ConnectorTargetConfigurationProperty(
                            source=agentcore.CfnGatewayTarget.ConnectorSourceProperty(
                                connector_id="web-search"
                            ),
                            configurations=[
                                agentcore.CfnGatewayTarget.ConnectorConfigurationProperty(
                                    name="WebSearch", parameter_values={}
                                )
                            ],
                        )
                    )
                ),
            )
            search.node.add_dependency(invocation_policy)
            search_name = "web-search___WebSearch"
        if search_name:
            CfnOutput(self, "WebSearchToolName", value=search_name)
        root = Path(__file__).resolve().parents[2]
        for tool_name, function in functions.items():
            schema = json.loads((root / "tools" / tool_name / "schema.json").read_text())
            target_name = f"{prefix}-{tool_name.replace('_', '-')}"
            definition = agentcore.CfnGatewayTarget.ToolDefinitionProperty(
                name=schema["name"],
                description=schema["description"],
                input_schema=schema["inputSchema"],
                output_schema=schema["outputSchema"],
            )
            target = agentcore.CfnGatewayTarget(
                self,
                tool_name,
                name=target_name,
                gateway_identifier=gateway_id,
                credential_provider_configurations=[
                    agentcore.CfnGatewayTarget.CredentialProviderConfigurationProperty(
                        credential_provider_type="GATEWAY_IAM_ROLE"
                    )
                ],
                target_configuration=agentcore.CfnGatewayTarget.TargetConfigurationProperty(
                    mcp=agentcore.CfnGatewayTarget.McpTargetConfigurationProperty(
                        lambda_=agentcore.CfnGatewayTarget.McpLambdaTargetConfigurationProperty(
                            lambda_arn=function.function_arn,
                            tool_schema=agentcore.CfnGatewayTarget.ToolSchemaProperty(
                                inline_payload=[definition]
                            ),
                        )
                    )
                ),
            )
            target.node.add_dependency(invocation_policy)
            CfnOutput(self, f"{tool_name}ToolName", value=f"{target_name}___{tool_name}")
        CfnOutput(self, "GatewayId", value=gateway_id)
        CfnOutput(self, "GatewayUrl", value=gateway_url)
        CfnOutput(self, "GatewayArn", value=gateway_arn)
        CfnOutput(self, "GatewayRoleArn", value=role.role_arn)
