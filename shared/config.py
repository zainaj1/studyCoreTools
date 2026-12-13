import os
from typing import Literal

from pydantic import BaseModel, Field


class Settings(BaseModel):
    bucket_name: str = Field(min_length=3)
    auth_mode: Literal["deny", "single_user_dev", "runtime"] = "deny"
    dev_user_id: str = ""
    dev_job_ids: tuple[str, ...] = ()
    max_response_bytes: int = Field(default=200_000, ge=1024, le=1_000_000)
    max_artifact_bytes: int = Field(default=150_000, ge=1024, le=500_000)
    max_image_bytes: int = Field(default=5_000_000, ge=1024, le=10_000_000)
    max_pdf_bytes: int = Field(default=10_000_000, ge=1024, le=20_000_000)

    @classmethod
    def from_env(cls) -> "Settings":
        values = {
            name: os.environ[name.upper()]
            for name in cls.model_fields
            if name.upper() in os.environ
        }
        values["dev_job_ids"] = tuple(filter(None, os.environ.get("DEV_JOB_IDS", "").split(",")))
        return cls.model_validate(values)
