# HTTP API Lambda functions

The invocation and document Lambdas from the backend's generation guide now live
in this repository and deploy through CDK. They use the same handler/service,
ZIP packaging, logging and independent-stack conventions as the existing tools.
They are HTTP API functions, not MCP tools: they have no AgentCore Gateway target
or tool schema.

| Function | Source | Package | Stack (stage `dev`) |
| --- | --- | --- | --- |
| Documents | `functions/documents/handler.py` and `service.py` | `build/documents.zip` | `studycore-dev-documents` |
| Invoke runtime | `functions/invoke_runtime/handler.py` and `service.py` | `build/invoke_runtime.zip` | `studycore-dev-invoke-runtime` |

Both use Python 3.12, x86_64 and 256 MB. The documents timeout is 20 seconds;
the invocation timeout is 28 seconds. Each has its own role and log group.

```mermaid
flowchart LR
    Backend -->|IAM-signed requests| API[Existing HTTP API]
    API -->|POST /documents/upload-url and GET status| Documents[Documents Lambda]
    API -->|POST /jobs| Invoke[Invoke-runtime Lambda]
    Documents -->|Tickets, listing and status reads| S3[(Existing S3 bucket)]
    Invoke -->|Create STARTING once| S3
    Invoke -->|userId and jobId only| Runtime[Existing AgentCore Runtime]
    Runtime -->|Processing, completed or failed| S3
```

## Configure the existing deployment

Add the following `api_functions` block to **your existing deployment config**.
Keep its current stage, bucket, AgentCore Gateway and tool authorization settings.
Do not replace your working configuration with the fixture example.

```json
{
  "api_functions": {
    "http_api_id": "YOUR_EXISTING_HTTP_API_ID",
    "http_api_stage": "$default",
    "runtime_arn": "arn:aws:bedrock-agentcore:us-east-2:YOUR_ACCOUNT_ID:runtime/YOUR_RUNTIME_ID",
    "runtime_qualifier": "DEFAULT"
  }
}
```

Replace the placeholders with your actual values. `http_api_id` is the HTTP API's
ID, not route ID `7020r8l` and not the AgentCore tools Gateway ID. Use your named
stage instead of `$default` if applicable. `runtime_arn` is the runtime ARN without
`/runtime-endpoint/...`; `runtime_qualifier` selects that endpoint separately.

A complete shape is shown in
[deployment.api.example.json](../infrastructure/deployment.api.example.json).
It contains placeholders and is not deployable unchanged. When using your existing
bucket, keep:

```json
{"existing_bucket_name":"studycore-dev-storage-documents7e5b2978-vj9xxmdyvi4y"}
```

Omitting `api_functions` preserves the original tools-only CDK deployment. This
addition does not create, replace or deploy the AgentCore runtime. It also does
not change `AUTH_MODE` or the six tools' IAM policies; keep the runtime tool settings
from the [generation guide](../../studyCoreBackend/docs/agentcore-lambda-setup.md).

For this existing development deployment, `infrastructure/deployment.runtime.json`
sets `auth_mode` to `runtime`. It preserves the CDK-managed storage and tools Gateway
and replaces fixture-only tool grants with per-tool `users/*/jobs/*` grants. Keep
`enable_dev_auth` false. This config intentionally excludes the HTTP Lambda stacks;
deploy those separately with the API config so their settings remain independent.

```sh
AWS_PROFILE=studycore-admin AWS_REGION=us-east-2 \
CDK_DEFAULT_ACCOUNT=437616925098 CDK_DEFAULT_REGION=us-east-2 \
make deploy CONFIG=infrastructure/deployment.runtime.json
```

## Build and review

Use the existing SSO profile and the repository's installed dependencies:

```sh
export AWS_PROFILE=studycore-admin
export AWS_DEFAULT_REGION=us-east-2
export CDK_DEFAULT_REGION=us-east-2
export CDK_DEFAULT_ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"

make schemas
make package
make synth CONFIG=/absolute/path/to/your-deployment.json
npx --no-install cdk diff 'studycore-*-documents' 'studycore-*-invoke-runtime' \
  -c config=/absolute/path/to/your-deployment.json
```

`make package` builds all eight ZIPs using locked Linux dependencies. To build just
one API function, use `.venv/bin/python -m scripts.package_lambdas --function documents`
or `--function invoke_runtime`. The existing `--tool read_notes` argument still works.
All stack assets must exist before synthesis because the app constructs all stacks.

Review the diff before deploying. A manually created Lambda with the exact target
name must be imported into CloudFormation ownership or migrated deliberately first;
CDK cannot silently adopt an existing function/log group with the same name. Keep
existing functions until the new integrations have been tested.

## Deploy only these two functions

```sh
make deploy-api CONFIG=/absolute/path/to/your-deployment.json
```

This rebuilds schemas and packages before deploying just the two HTTP function
stacks. It does not update the existing tool or Gateway stacks when they use an
imported bucket. A newly created bucket is a CDK dependency and would also need
deployment; use `existing_bucket_name` for the current StudyCore bucket.

`make deploy CONFIG=...` is also available for an intentional deployment of all
stacks. It builds first as well. These commands change AWS resources; local
verification of this change ran packaging and synthesis only.

## Update the existing routes manually

CDK creates Lambda invocation permissions scoped to the configured API ID, stage,
method and path. It **does not create or modify HTTP API routes, integrations,
authorizers or stages**.

After deployment, use each stack's `FunctionArn` output for the corresponding
Lambda proxy integration:

| Existing HTTP API route | Function |
| --- | --- |
| `POST /documents/upload-url` (route `7020r8l`) | `studycore-dev-documents` |
| `GET /users/{userId}/jobs/{jobId}/status` | `studycore-dev-documents` |
| `POST /jobs` | `studycore-dev-invoke-runtime` |

Create a missing route or edit its existing integration in the API Gateway console.
Use Lambda proxy payload format 2.0 and `AWS_IAM` authorization. Deploy the stage
if auto-deploy is disabled. The document function also accepts REST-style proxy
method fields, but the permission/configuration example targets your HTTP API.

Keep `AWS_DOCUMENTS_PATH=/documents/upload-url` on the backend and keep its existing
API base URL. If you choose another API ID or stage, update the backend URL and
reconfigure the CDK permissions to match.

## Permissions and environment supplied by CDK

| Function | Environment | Application permissions |
| --- | --- | --- |
| Documents | `BUCKET_NAME` | Read inputs, outputs and status; write inputs and directory markers; delete inputs; list inputs and the exact status prefix |
| Invoke runtime | `BUCKET_NAME`, `AGENT_RUNTIME_ARN`, `AGENT_RUNTIME_QUALIFIER` | Read directory markers and status; list inputs/status; write only status; invoke the configured runtime and endpoint |

Both roles can write their own CloudWatch log streams. API Gateway's resource
permissions include `SourceAccount` and exact route-scoped `SourceArn` restrictions.
The document role cannot write status or PDF content; the invocation role cannot
delete inputs or write outputs. No wildcard AgentCore invocation permission is granted.

The backend caller still needs `execute-api:Invoke` on these routes. Runtime model,
Gateway and status permissions remain on the existing runtime role. A bucket with a
customer-managed KMS key also requires key-scoped decrypt/data-key permissions and
an appropriate key policy; importing a bucket by name does not add those grants.

## Behavior and verification

- Initialization returns three signed marker PUT tickets without creating status.
- The invocation body is exactly `{userId,jobId}`. Conditional creation of STARTING
  prevents concurrent starts. PROCESSING/COMPLETED duplicates return ACCEPTED;
  STARTING/FAILED duplicates return 409.
- Invocation has no automatic retry. An uncertain acknowledgement leaves status
  intact; callers query status before taking further action.
- Document upload/delete tickets are blocked once status exists. Already-issued
  tickets remain usable until expiry; runtime input version checks still apply.
- Status reads return 404 before generation. Only artifacts listed in a completed
  status can receive output download tickets.
- There is no queue, automatic stale-job recovery or in-place failed-job retry.

Run `make lint` and `make test`. Tests cover HTTP proxy bodies, identity validation,
conditional-start races, timeout ambiguity, status corruption, artifact scoping and
CDK permissions. The [backend generation guide](../../studyCoreBackend/docs/agentcore-lambda-setup.md#8-end-to-end-smoke-test)
has the upload/generate/poll/download smoke test to run after deployment and manual
route updates.

Uploads now require `fileName` and preserve it exactly. The extension must match
`contentType`; `.jpg` and `.jpeg` are both preserved. Duplicate names return 409,
and upload tickets sign `IfNoneMatch: *`; callers must send `If-None-Match: *` on
PUT. Update the backend and any manually maintained Lambda examples together.

The documents role also permits exact-prefix input lookups (`users/*/jobs/*/inputs/*`)
for duplicate-name detection. The invocation role retains its narrower list scope.
