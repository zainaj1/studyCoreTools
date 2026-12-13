# Current tool contracts

The generated `tools/<name>/schema.json` files are authoritative. The runtime
wrapper injects `user_id` and `job_id`; models never receive these raw Gateway tools.
`AUTH_MODE=runtime` requires canonical UUIDs and a Gateway restricted to trusted
runtime callers. The default authorizer still denies access.

| Tool | Additional input | Result |
| --- | --- | --- |
| `list_inputs` | None | Bounded source list: ID, filename, MIME, size, ETag, version |
| `read_notes` | `source_id`, `etag`, `version_id` | Conditional UTF-8 read of `inputs/{source_id}.txt` |
| `read_slide` | `source_id`, `etag`, `version_id` | Validated PNG/JPEG/PDF metadata and conditional GET ticket |
| `read_artifact` | `artifact_type` | Intermediate JSON |
| `save_artifact` | `artifact_type`, `content` | Validated saved-artifact metadata |
| `generate_pdf` | `sources` snapshot | PDF metadata; rendered input images use snapshot versions |

Artifact types are `extracted`, `research`, `study_guide`; stored filenames are
`extracted.json`, `research.json`, `study-guide.json`. The final output is always
`outputs/study-guide.pdf`. Study-guide JSON must match
[the renderer schema](study_guide.schema.json).

Read-slide tickets remain private to the runtime transfer helper and expire in
300 seconds. They require `If-Match`; the runtime validates destination, exact key,
size and headers, disallows redirects, and uses a temporary local file for intake.

The `single_user_dev` fixture workflow still permits legacy `notes.txt` and
metadata-only slide reads. It is not the hosted multi-user configuration.
See [manual generation deployment](../../studyCoreBackend/docs/agentcore-lambda-setup.md)
for all environment settings, target names, IAM policies and limits.
