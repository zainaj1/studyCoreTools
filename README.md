# StudyCore Tools

AWS infrastructure (Python CDK), the Lambdas it deploys, and the script behind the root `make run` and `make deploy`.

To run or deploy the whole project, use the [root README](../README.md).

## Develop

```sh
make install
make lint test
make sample    # offline PDF: build/sample-study-guide.pdf
make schemas   # regenerate schemas after changing models
```

None of these change AWS resources.

## Layout

| Path | Contents |
| --- | --- |
| `functions/` | HTTP API Lambdas: `documents` (file links, listing, status) and `invoke_runtime` (starts a job) |
| `tools/` | Lambdas the agents call through the AgentCore Gateway |
| `shared/` | Models, S3 keys, authorization, diagrams |
| `infrastructure/` | CDK stacks and deployment config |
| `scripts/workspace.py` | Run and deploy for all four repositories |

## Agent tools

| Tool | Purpose |
| --- | --- |
| `list_inputs` | List a job's uploads |
| `read_notes` | Read a TXT file |
| `read_slide` | Get a short-lived link to an image or PDF |
| `read_artifact`, `save_artifact` | Read or save `extracted`, `research` or `study_guide` JSON |
| `generate_pdf` | Render the approved guide to `outputs/study-guide.pdf` |

- Request schemas are in `tools/<name>/schema.json`. The guide format is in [study_guide.schema.json](docs/study_guide.schema.json).
- The Runtime adds the user and job IDs; models never supply them.
- `AUTH_MODE` is `runtime` when deployed. Without it, the tools refuse every request.

## Deployment config

The default is `infrastructure/deployment.example.json`. All keys are optional.

| Key | Purpose |
| --- | --- |
| `stage` | Name used in every resource (`dev`) |
| `existing_bucket_name` | Use this bucket instead of creating one |
| `existing_gateway` | Use this gateway: `id`, `url`, `role_arn`, `authorizer_type: "AWS_IAM"`, and `web_search_tool_name` if it already has web search |
| `api_functions.http_api_id` | Use this HTTP API instead of creating one |
| `api_functions.http_api_stage` | Stage of that API (`$default`) |
| `api_functions.manage_routes` | Also create routes on that API (`false`) |

Generated settings and stack outputs are saved in `.workspace/`, which Git ignores.
