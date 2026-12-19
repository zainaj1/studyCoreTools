from urllib.parse import urlsplit

from shared.s3 import signing_s3_client


def test_presigned_urls_use_the_regional_bucket_host(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-2")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.delenv("AWS_PROFILE", raising=False)

    url = signing_s3_client(read_timeout=5, max_attempts=2).generate_presigned_url(
        "get_object", Params={"Bucket": "new-bucket", "Key": "users/u/file.txt"}
    )

    assert urlsplit(url).hostname == "new-bucket.s3.us-east-2.amazonaws.com"
    assert urlsplit(url).path == "/users/u/file.txt"
