# Deploy StudyCore tools to AWS Lambda

For the document and invocation HTTP functions, follow [API function deployment](api-functions.md).
Packaging now builds eight ZIPs: six MCP tools and two HTTP API functions.


> This is the isolated fixture/CDK workflow. For the existing StudyCore runtime,
> use the [manual runtime deployment guide](../../studyCoreBackend/docs/agentcore-lambda-setup.md),
> including `AUTH_MODE=runtime` and its role policies.


This guide walks through a first development deployment, testing it, and updating it later. CDK deploys six Python Lambda functions (`list_inputs`, `read_notes`, `read_slide`, `read_artifact`, `save_artifact`, and `generate_pdf`), their permissions and logs, a private S3 bucket, and an IAM-authenticated AgentCore Gateway.

**The example configuration is for synthetic test data only.** It authorizes `test-user` / `test-job`; all allowed callers share that test identity. Production multi-tenant authorization is not implemented.

## Before you start

You need Python 3.12, uv, Node.js supported by CDK, npm, and the AWS CLI. You also need an AWS account/profile with permission to deploy the resources. Docker is not required.

Run every command below from **`StudyCore/studyCoreTools`**, not the parent `StudyCore` directory:

```sh
cd /path/to/StudyCore/studyCoreTools
```

Replace uppercase placeholders such as `YOUR_PROFILE`, `YOUR_ACCOUNT_ID`, and `YOUR_BUCKET` with your own values. Keep the same terminal open so the exported AWS settings apply to later commands.

## 1. Sign in and choose your AWS account

Use your organization's existing temporary-credential or SSO setup. For an existing SSO profile:

```sh
aws sso login --profile YOUR_PROFILE
export AWS_PROFILE=YOUR_PROFILE
export AWS_REGION=us-east-2
export AWS_DEFAULT_REGION=us-east-2
aws sts get-caller-identity
export CDK_DEFAULT_ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
export CDK_DEFAULT_REGION="$AWS_DEFAULT_REGION"
```

Keep your existing SSO profile and `sso_region` unchanged: the SSO region identifies the sign-in service, not where StudyCore infrastructure is deployed. If you use another temporary-credential provider, authenticate through that provider instead.

Check the `Account` and `Arn` in the output before continuing. StudyCore infrastructure belongs in `us-east-2`; organization SCPs restrict infrastructure operations in `us-east-1` and `us-west-2`. Do not put AWS access keys in this repository.

## 2. Install dependencies and build the Lambda packages

```sh
uv sync --all-extras
npm ci
make test
make lint
make schemas
make package
```

Stop and fix any failing command before continuing. These commands do not deploy resources. Dependency installation and packaging download packages.

When packaging succeeds, `build/` contains eight ZIP files: one per MCP tool plus documents and invoke_runtime. The script downloads Linux x86_64/Python 3.12 dependencies so the packages work on Lambda even when built on macOS. The PDF package also includes Pillow and ReportLab. A missing compatible wheel fails the build rather than using a host-specific dependency.

Optional: run `make sample` to render a local example PDF at `build/sample-study-guide.pdf`.

## 3. Use the development configuration

The walkthrough uses the existing `infrastructure/deployment.example.json`:

```json
{
  "stage": "dev",
  "enable_dev_auth": true,
  "dev_user_id": "test-user",
  "dev_job_ids": ["test-job"]
}
```

This creates dedicated storage and a Gateway, and enables the test identity. Keep `-c config=infrastructure/deployment.example.json` on every CDK command shown below so synthesis and deployment use the same settings. Without a config, authorization defaults to deny.

To use an existing bucket or Gateway, see [Reusing existing resources](#reusing-existing-resources) before deploying.

## 4. Prepare CDK and preview the deployment

**Bootstrap once per AWS account and region.** Skip this command if that account/region is already bootstrapped. The command uses the account and region exported in step 1:

```sh
npx --no-install cdk bootstrap "aws://${CDK_DEFAULT_ACCOUNT}/${CDK_DEFAULT_REGION}"
```

Bootstrapping creates shared CDK deployment resources in AWS.

Next, generate the CloudFormation templates and review what will change:

```sh
npx --no-install cdk synth '*' --strict \
  -c config=infrastructure/deployment.example.json

npx --no-install cdk diff --all \
  -c config=infrastructure/deployment.example.json
```

Synthesis requires all six ZIPs from step 2. Review the diff, especially IAM permissions, new resources, and any replacements. CDK diff contacts AWS and may create a temporary change set.

## 5. Deploy

The following command creates or updates billable AWS resources:

```sh
npx --no-install cdk deploy --all \
  -c config=infrastructure/deployment.example.json \
  --outputs-file cdk-outputs.json
```

Review any CDK approval prompt before accepting it. After a successful deployment, open `cdk-outputs.json`. It contains the values you need next:

| Output | Used for |
| --- | --- |
| Bucket name | Uploading synthetic test documents |
| Lambda names and ARNs | Invoking individual tools |
| Gateway URL | Connecting the MCP client |
| Gateway ARN | Granting the Runtime or test caller access |
| Prefixed tool names | Identifying tools exposed by the Gateway |

The bucket name is generated automatically and is already configured in the Lambda functions.

## 6. Upload test data and invoke a tool

Your test caller needs S3 Get/Put permissions on the dedicated test prefix and permission to list the bucket. Direct Lambda tests also require `lambda:InvokeFunction` on the functions. The deployment does not grant permissions to your existing caller role.

Replace `YOUR_BUCKET` with the bucket name from `cdk-outputs.json`:

```sh
.venv/bin/python -m scripts.seed_test_job \
  --bucket YOUR_BUCKET --confirm-test-data

.venv/bin/python -m scripts.invoke_tool \
  --function studycore-dev-read-notes
```

The seeder uploads synthetic notes, two PNG slides, and three JSON intermediates for `test-job`. It skips existing objects rather than overwriting them. The invocation should print a JSON result containing the notes; a tool error raises an exception.

See the [README](../README.md#deploying-and-manually-testing) for individual commands for the other four tools.

## 7. Test the Gateway and connect your agent

Grant the Runtime or test caller `bedrock-agentcore:InvokeGateway` on the Gateway ARN from `cdk-outputs.json`. This is a separate caller permission; the Gateway's own role already has permission to invoke the tools.

Replace `YOUR_GATEWAY_URL` with the output URL. First, check that the MCP client can connect and discover tools:

```sh
.venv/bin/python -m scripts.test_gateway \
  --url YOUR_GATEWAY_URL --discover-only
```

Then run the complete synthetic read/save/render workflow:

```sh
.venv/bin/python -m scripts.test_gateway \
  --url YOUR_GATEWAY_URL
```

Both commands resolve their region from the AWS profile/environment. The full workflow writes test artifacts and a PDF, overwriting existing test intermediates and the test PDF. It does not invoke an LLM.

To connect StudyCoreRuntime, use an IAM-authenticated MCP client with the Gateway URL, discover its tools, and register them with the agent. The Runtime needs Gateway invocation permission, but does not need direct Lambda invocation permission. See [architecture.md](architecture.md) for the Strands integration example.

## Updating tools after the first deployment

To rebuild and deploy all tools, repeat the checks and deployment:

```sh
make test
make lint
make schemas
make package
npx --no-install cdk diff --all \
  -c config=infrastructure/existing.deployment.json
npx --no-install cdk deploy --all \
  -c config=infrastructure/existing.deployment.json \
  --outputs-file cdk-outputs.json
```

For a code-only change to one tool, such as `read_notes`:

```sh
.venv/bin/python -m scripts.package_lambdas --tool read_notes
npx --no-install cdk diff studycore-dev-read-notes \
  -c config=infrastructure/existing.deployment.json
npx --no-install cdk deploy studycore-dev-read-notes --exclusively \
  -c config=infrastructure/existing.deployment.json
```

Deploy the full set of stacks once before using individual updates. All six ZIPs must still exist locally because the CDK app constructs every stack during synthesis. If shared code changes, rebuild and deploy every affected tool. If a tool schema changes, regenerate schemas and deploy the Gateway stack too; the all-tools sequence above covers this. Keep construct IDs stable to avoid replacements. The maintained
`infrastructure/existing.deployment.json` retains the CDK-managed storage and Gateway,
uses `AUTH_MODE=runtime`, and includes the existing HTTP Lambdas. Do not turn these
managed resources into imports or enable fixture authentication when updating this
runtime. The existing Web Search connector target is left in place; the Gateway
stack manages only its required `InvokeWebSearch` permission when enabled.

The December 13, 2026 deployment corrected all six tool Lambdas from fixture
authorization to runtime authorization, including their job-scoped S3 permissions.
Reader permissions include uppercase and mixed-case extensions because original
upload filenames are retained. The document Lambda also lists exact input keys to
reject duplicate filenames. Use the existing-runtime configuration for subsequent
updates; the fixture example would restrict real jobs to `test-user` / `test-job`.

## Reusing existing resources

Skip this section for a fresh deployment. To reuse resources, copy the example config to a separate JSON file and add either or both optional fields:

```json
{
  "stage": "dev",
  "enable_dev_auth": true,
  "dev_user_id": "test-user",
  "dev_job_ids": ["test-job"],
  "existing_bucket_name": "YOUR_EXISTING_BUCKET",
  "existing_gateway": {
    "id": "YOUR_GATEWAY_ID",
    "url": "https://YOUR_GATEWAY_ID.gateway.bedrock-agentcore.REGION.amazonaws.com/mcp",
    "role_arn": "arn:aws:iam::YOUR_ACCOUNT_ID:role/YOUR_GATEWAY_ROLE",
    "authorizer_type": "AWS_IAM"
  }
}
```

Use the new file path in every `-c config=...` argument. Omit optional fields for resources you want CDK to create.

For an existing bucket, use one in the same account and region with SSE-S3 encryption. The app imports it without creating a storage stack or changing the bucket's configuration. SSE-KMS buckets need additional key permissions and policy review.

Before attaching an existing Gateway, inspect it:

```sh
aws bedrock-agentcore-control get-gateway \
  --gateway-identifier YOUR_GATEWAY_ID
```

Verify its ID, URL, role, account, region, and `authorizerType=AWS_IAM`. The config declaration alone does not verify the live Gateway. The deployment adds tool targets and a narrow Lambda invocation policy to its role; it does not change the authorizer or trust policy. Only use a shared Gateway you are authorized to modify.

## Optional integration test

After seeding data and granting the test caller permissions, export the settings below using your deployed outputs:

```sh
export TEST_BUCKET=YOUR_BUCKET
export TEST_JOB_ID=test-job
export TEST_READ_NOTES_FUNCTION=studycore-dev-read-notes
export TEST_GATEWAY_URL=YOUR_GATEWAY_URL
export AWS_REGION=us-east-2
RUN_AWS_INTEGRATION=1 .venv/bin/pytest tests/integration -q
```

These tests call AWS, persist test artifacts, and check the generated PDF in S3. They incur usage charges and do not clean up data automatically. `.env.example` is a reference; its values are not automatically loaded.

## Removing the development deployment

Run these commands only when you intend to remove the deployed tools. Remove Gateway targets first, then the six tool stacks:

```sh
npx --no-install cdk destroy studycore-dev-gateway \
  -c config=infrastructure/deployment.example.json

npx --no-install cdk destroy \
  studycore-dev-read-notes \
  studycore-dev-read-slide \
  studycore-dev-read-artifact \
  studycore-dev-save-artifact \
  studycore-dev-generate-pdf \
  -c config=infrastructure/deployment.example.json
```

**These commands retain the storage stack and bucket.** Storage has termination protection and a Retain policy. Even removing protection and deleting the storage stack retains the bucket. Retained objects and versions continue to incur storage costs; inspect and back up data before manually deleting it.

Imported buckets and Gateways are not deleted. For imported Gateways, teardown removes only this deployment's targets and policy. CDK bootstrap resources are shared account infrastructure and should not be deleted as part of routine tool cleanup.

## Implementation notes and references

Each Lambda role has log permissions and only the required S3 actions for approved job objects. The Gateway role can invoke these functions; no broad public Lambda resource policy is added. Its service-role trust is scoped to this account/region's Gateway ARNs, and target creation depends on the invocation policy.

Exact dependency versions are in `uv.lock` and `package-lock.json`; `cdk.json` defines the CDK app. Package builds and strict synthesis with actual ZIPs have passed locally. Unit tests use test-only inline Lambda code and do not prove native dependencies or live Gateway behavior work on AWS. Complete the deployed smoke checks above; see [verification.md](verification.md) for the recorded validation status.

The implementation's interface review was recorded on 2026-12-09. Relevant documentation:

- [Lambda runtime support](https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtimes.html)
- [Python ZIP packaging and native dependencies](https://docs.aws.amazon.com/lambda/latest/dg/python-package.html)
- [CDK GatewayTarget reference](https://docs.aws.amazon.com/cdk/api/v2/python/aws_cdk.aws_bedrockagentcore/CfnGatewayTarget.html)
- [Lambda target schemas and responses](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-add-target-lambda.html)
- [Gateway IAM authentication](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-inbound-auth.html)
- [ReportLab flowable layout](https://docs.reportlab.com/reportlab/userguide/ch5_platypus/)
- [Pydantic JSON schema generation](https://docs.pydantic.dev/latest/concepts/json_schema/)

## Region and endpoint checks

Both CDK apps require `CDK_DEFAULT_ACCOUNT` and `CDK_DEFAULT_REGION`; the AWS CLI resolves credentials through your existing profile. Boto3 resolves its region from `AWS_DEFAULT_REGION` or the selected profile. Set `AWS_REGION` to the same value for other AWS tooling. Lambda supplies its region automatically at runtime. `.env.example` is not loaded automatically.

Generated resource ARNs use the stack account, region, and partition. IAM and S3 ARNs have no region segment. Existing Gateway URLs, role ARNs, bucket locations, and deployed resource IDs must be verified against the target account/region; do not turn an existing resource into an Ohio resource by editing its ARN or URL. The Gateway smoke-test script rejects a URL whose region differs from its signing region. Historical deployment state and generated caches are not configuration and should not be edited by search-and-replace.

For the Runtime model and cross-region inference review, see [Runtime region notes](../../studyCoreRuntime/app/agent/README.md#aws-region-and-bedrock-model). Synthesis does not verify live model availability or SCP permissions.
