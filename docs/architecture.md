# Architecture and trust boundaries

> Historical fixture design. The active generation runtime uses trusted IAM-bound
> UUID context, source discovery, version-pinned input reads and serialized stages.
> See [current deployment and trust boundaries](../../studyCoreBackend/docs/agentcore-lambda-setup.md).


## Why these components

The backend owns authentication, uploads, and job creation. Runtime owns agents and orchestration. These tools own deterministic reads, writes, and rendering. Keeping those responsibilities separate lets a tool be tested without a model and gives every operation a narrow IAM policy.

Handlers call a single shared boundary: validate the direct event, authorize the job, execute the injected service, validate response size, and return JSON. A service receives an `AuthorizedJob` and a `Storage` implementation. `JobKeys` is the sole application key builder. No tool accepts a bucket, key, user ID, URL, or local file path.

`FixtureAuthorizer` accepts a trusted user and a fixture mapping in code for tests. `SingleUserDevelopmentAuthorizer` uses deployment-owned environment values for one user and approved jobs. Unknown modes use `DenyAuthorizer`. The agent cannot modify either configuration through tool arguments. CDK scopes S3 object access to those same configured jobs, independently of application authorization.

Direct Lambda invocations require IAM permission. Gateway invocation requires IAM authentication and authorization, then the Gateway execution role invokes the named Lambda. Lambda routing metadata identifies a tool, **not an end user**. We never treat a caller-supplied `user_id`, arbitrary header, or `bedrockAgentCoreGatewayId` as proof of job ownership.

## Future production authorization

A backend must authenticate the user, check its trusted job registry, and create a short-lived execution grant binding user, job, allowed operations, audience, expiry, and nonce. Runtime should attach that grant through trusted client middleware, outside agent-generated arguments. Configure Gateway to propagate only the intended header, or use a request interceptor that validates the caller and binds a trusted job context.

Lambda must verify the grant signature, issuer, audience, expiry and requested job against the registry before constructing `AuthorizedJob`. It must also bind the grant to the authenticated workflow/session and support revocation/replay policy as required. Header propagation alone is not authentication. Replace the authorizer interface and update IAM scope to a deliberate multi-tenant design; do not broaden the current test-user policy and call it production-ready. No production registry, signing keys, interceptor, or tenant identity mechanism is implemented here.

## Gateway contracts

The [AWS Lambda target documentation](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-add-target-lambda.html) defines direct input arguments, Lambda client-context metadata, JSON return values, and the supported schema subset. Tool definitions are embedded inline in each target. Gateway names use `target-name___tool_name`; use discovery rather than guessing names.

The current CDK `SchemaDefinition` supports type, properties, required, items and description. It cannot encode all Pydantic constraints. The generator resolves references, includes allowed enum values in descriptions, and leaves patterns, enum enforcement, size checks, extra-field rejection and full JSON validation to Lambda. An output schema lists successful fields and the application error object; neither branch is declared universally required because this subset cannot express `oneOf`.

A Lambda returns a Python dictionary, not an API Gateway `statusCode`/`body` response. Gateway serializes it into an MCP result. Clients check MCP `isError`, then `structuredContent` or JSON text blocks, then the application's `error` field. `scripts/test_gateway.py` handles these forms. The deployed smoke test is the check for actual service serialization.

Gateway uses [AWS_IAM inbound authorization](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-inbound-auth.html) and [GATEWAY_IAM_ROLE outbound credentials](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-building-adding-targets-authorization.html). OAuth/CUSTOM_JWT is a supported alternative, but this project chooses IAM for internal AWS callers. No unauthenticated Gateway is provisioned. The endpoint is internet-routable but requires authorization; this is not private VPC networking.

## Connecting StudyCoreRuntime

Use the output URL and attach a narrowly scoped policy to its execution role:

```json
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"bedrock-agentcore:InvokeGateway","Resource":"YOUR_GATEWAY_ARN"}]}
```

AWS documents `mcp-proxy-for-aws` as a [SigV4 transport for Strands](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-gateway-target.html). In the Runtime repository, install that dependency and use:

```python
from mcp_proxy_for_aws.client import aws_iam_streamablehttp_client
from strands.tools.mcp import MCPClient

client = MCPClient(
    lambda: aws_iam_streamablehttp_client(
        endpoint=GATEWAY_URL,
        aws_region=AWS_REGION,
        aws_service="bedrock-agentcore",
    )
)
with client:
    tools = client.list_tools_sync()
    # Register these with the relevant Runtime agents; keep the client alive
    # for the duration of their calls. Runtime owns orchestration.
```

The repository's smoke client implements SigV4 via Boto3 credentials and HTTPX, refreshing credentials for each request. It supports normal commercial AWS Gateway URLs, not custom domains or China endpoints. Keep credentials in the AWS credential provider chain, never prompt text or Git.

### Resolving slide pixels

`read_slide` returns only `{job_id, source_id, content_type, size_bytes, artifact_key}`. An S3 key does not let an LLM see the slide. The Lambda target documentation verified here promises JSON returns; this implementation does not assume native MCP image-block passthrough for Lambda targets.

Runtime must obtain the backend's trusted job identity, independently resolve/validate the returned key against that job and the supported input extensions, and fetch the object using a job-scoped S3 role/session. Do not expose an unrestricted `GetObject(key)` tool. Recheck actual length, MIME type and decoded image format, normalize orientation/dimensions, and attach bytes in the model's image block. The existing Runtime image loader can handle normalized local bytes after a trusted fetch. For a model accepting Bedrock Converse-style blocks, the content is conceptually:

```python
content = [
    {"text": "Analyze this slide."},
    {"image": {"format": "png", "source": {"bytes": validated_image_bytes}}},
]
```

Use `jpeg` for JPEG bytes and the selected model's documented size constraints. Image fetching needs separate scoped `s3:GetObject` permission; `InvokeGateway` does not grant it. This repository does not modify Runtime, invent a production authorization token, or provide unrestricted presigned URLs.

## Storage, retries and rendering

S3 paths follow `users/{user}/jobs/{job}/`. No directory marker objects are created. The bucket is private, SSE-S3 encrypted, HTTPS-only, versioned and retained. Expiration applies only to objects explicitly tagged `studycore-temporary=true`; tools never apply that tag. Original/final content does not expire by default. Imported buckets are left unchanged and must already meet the required security posture.

Writes use canonical UTF-8 JSON and overwrite one fixed artifact key. Identical repeated requests yield identical current content. With versioning they may create additional versions and are not exactly-once writes. Conflicting writers are last-writer-wins; there is no cross-tool transaction or automatic merge. The workflow should serialize stages. For production, add conditional writes/expected version or distinct attempt keys and a backend-owned finalization step. PDF generation reads one guide snapshot but does not pin versions of referenced images.

PDF layout is deterministic for identical guide/image bytes and pinned library versions. ReportLab invariant metadata removes clock-based differences. Text is escaped before paragraph parsing. Images are loaded only by the injected authorized S3 resolver, decoded as PNG/JPEG, bounded by size and pixels, and re-encoded from memory. No external URL fetch, arbitrary file access or LLM call occurs. Paragraphs and tables flow across pages; page numbering and styles are consistent. Layouts that cannot fit return a structured failure.

A shared dependency Lambda layer would reduce duplicate libraries but couple tool deployments to layer versions. Separate ZIPs are simpler here. S3 versioning offers recovery without introducing a database; it is not concurrency control. A managed document conversion service or HTML browser renderer would add operational and security surface without helping this deterministic structured guide format.
