import argparse

import boto3

from scripts.sample_data import EXTRACTED, NOTES, RESEARCH, STUDY_GUIDE, slide_image
from shared.authorization import AuthorizedJob
from shared.key_resolver import JobKeys
from shared.models import ArtifactType
from shared.storage import S3Storage, json_bytes


def main():
    parser = argparse.ArgumentParser(
        description="Seed synthetic data only; never overwrites existing objects"
    )
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--user-id", default="test-user")
    parser.add_argument("--job-id", default="test-job")
    parser.add_argument("--confirm-test-data", action="store_true", required=True)
    args = parser.parse_args()
    if not args.job_id.startswith("test-"):
        parser.error("job-id must start with test-")
    keys = JobKeys(AuthorizedJob(args.user_id, args.job_id))
    objects = [(keys.notes(), NOTES.encode(), "text/plain")]
    for index in (1, 2):
        objects.append(
            (keys.slide_candidates(f"slide-{index:02}")[0], slide_image(index), "image/png")
        )
    for kind, content in (
        (ArtifactType.EXTRACTED, EXTRACTED),
        (ArtifactType.RESEARCH, RESEARCH),
        (ArtifactType.STUDY_GUIDE, STUDY_GUIDE),
    ):
        objects.append((keys.artifact(kind), json_bytes(content), "application/json"))
    storage = S3Storage(boto3.client("s3"), args.bucket)
    for key, data, content_type in objects:
        if storage.exists(key):
            print(f"Skipped existing {key}")
            continue
        storage.write_binary(key, data, content_type, 5_000_000)
        print(f"Seeded {key}")


if __name__ == "__main__":
    main()
