# Tool contracts

All requests are direct JSON objects, with unknown fields rejected. Identifiers use `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`; no slashes, dots, encoded separators, whitespace, or absolute paths. `job_id` is checked against trusted authorization before storage access. Source IDs omit the extension.

| Tool | Example arguments | Successful result |
| --- | --- | --- |
| read_notes | `{"job_id":"test-job"}` | job_id, source_id=`notes`, content, content_type=`text/plain`, artifact_key |
| read_slide | `{"job_id":"test-job","source_id":"slide-01"}` | job_id, source_id, content_type, size_bytes, artifact_key |
| read_artifact | `{"job_id":"test-job","artifact_type":"extracted"}` | job_id, artifact_type, content object, artifact_key |
| save_artifact | `{"job_id":"test-job","artifact_type":"research","content":{"findings":[],"sources":[]}}` | job_id, artifact_type, status=`saved`, artifact_key, size_bytes |
| generate_pdf | `{"job_id":"test-job"}` | job_id, status=`generated`, artifact_key, content_type=`application/pdf`, size_bytes |

Artifact mapping:

| Enum | Relative key |
| --- | --- |
| extracted | intermediate/extracted.json |
| research | intermediate/research.json |
| study_guide | intermediate/study-guide.json |

Extracted and research artifacts accept JSON objects; their domain schemas can evolve in Runtime. The existing Runtime `ExtractedContent.model_dump(mode="json")` fits the extracted artifact. A study_guide must match `StudyGuide` on both save and render. Input objects are read-only. All write locations are fixed by these enums or the PDF output key.

Slide lookup checks a bounded listing for the exact `.png`, `.jpg`, or `.jpeg` filenames, then validates metadata. Multiple matching extensions are an error instead of choosing silently. Upload with correct Content-Type and unique source IDs. `read_slide` verifies metadata, not image pixels; Runtime and the PDF renderer must decode pixels before use.

## Error contract

```json
{"error":{"code":"unauthorized","message":"This job is not authorized","retryable":false}}
```

Codes include `invalid_request`, `unauthorized`, `not_found`, `invalid_content`, `size_limit`, `ambiguous_source`, `storage_error`, and `internal_error`. No sensitive input or SDK message is returned. Validation errors omit raw values. Logs include only tool name, request ID and outcome. Clients must check the application error field even when the MCP transport itself succeeds.

S3 sometimes returns AccessDenied rather than NotFound for a missing object when ListBucket is not granted. This becomes `storage_error`, not a false claim that the object exists. Only slide lookup needs scoped ListBucket permission; other readers do not receive extra listing rights merely to distinguish these cases. Transient storage/network errors are retryable. Never retry authorization or validation errors unchanged. SDK retries are bounded.

## Limits

Defaults: 200,000 encoded bytes per JSON response, 150,000 per JSON artifact, 5,000,000 per image, and 10,000,000 per PDF. Settings use `MAX_RESPONSE_BYTES`, `MAX_ARTIFACT_BYTES`, `MAX_IMAGE_BYTES`, `MAX_PDF_BYTES`. Environment configuration is deployment-owned. Full serialized JSON response size is checked, including escaping and metadata; content is never truncated. A bounded reader checks declared S3 size and at most limit+1 actual bytes and always closes the body. Large guides must be split upstream.

## Study-guide input

See the generated [full schema](study_guide.schema.json). Minimal example:

```json
{"title":"Cell biology","sections":[{"heading":"Cells","paragraphs":["Cells are the basic units of life."]}]}
```

Full example:

```json
{
  "title":"Cell biology",
  "introduction":"Review cell structures.",
  "sections":[{
    "heading":"Cell structures",
    "paragraphs":["Cells contain specialized components."],
    "bullet_points":["Membranes control transport."],
    "key_concepts":[{"term":"Nucleus","explanation":"Stores genetic information."}],
    "examples":["Compare plant and animal cells."],
    "tables":[{"headers":["Part","Function"],"rows":[["Membrane","Transport"]]}],
    "summary":"Structure supports function.",
    "visuals":[{"location":"input","source_id":"slide-01","extension":"png","caption":"Cell diagram"}]
  }],
  "summary":"Review the key concepts.",
  "references":["Your lecture notes"]
}
```

A visual with `location=input` resolves to `inputs/{source_id}.{extension}`; `location=output` resolves to `outputs/visuals/{source_id}.{extension}` in the same authorized job. No URLs or raw keys are accepted. Each section has bounded fields, up to eight table columns, and matching row lengths. A complete guide can contain at most 20 visual references. Generated visuals must be written by a separate trusted component; these tools do not generate images or upload arbitrary assets.

Run `make schemas` after model changes. Tests compare committed Gateway schemas against current models, preventing silent drift. The standard JSON schema retains constraints omitted by Gateway's smaller SchemaDefinition format.
