"""Image validation and pluggable storage."""
import io
import uuid
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from .core import AppError, get_settings, new_session
from .models import StoredFile

Image.MAX_IMAGE_PIXELS = 40_000_000
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, key: str, data: bytes) -> None:
        (self.root / key).write_bytes(data)

    def load(self, key: str) -> bytes:
        path = self.root / Path(key).name
        if not path.is_file():
            raise AppError(404, "File not found", "not_found")
        return path.read_bytes()

    def delete(self, key: str) -> None:
        (self.root / Path(key).name).unlink(missing_ok=True)


class DatabaseStorage:
    """Keeps photos in PostgreSQL. Simple to host; move to object storage if the volume grows."""

    def save(self, key: str, data: bytes) -> None:
        with new_session() as db:
            db.merge(StoredFile(key=key, data=data))
            db.commit()

    def load(self, key: str) -> bytes:
        with new_session() as db:
            row = db.get(StoredFile, key)
            if not row:
                raise AppError(404, "File not found", "not_found")
            return row.data

    def delete(self, key: str) -> None:
        with new_session() as db:
            row = db.get(StoredFile, key)
            if row:
                db.delete(row)
                db.commit()


class S3Storage:
    """Works with AWS S3 or compatible services. Keys come from AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY."""

    def __init__(self, bucket: str, endpoint_url: str, region: str):
        import boto3

        self.bucket = bucket
        self.client = boto3.client("s3", endpoint_url=endpoint_url or None, region_name=region or None)

    def save(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType="image/jpeg")

    def load(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


def get_storage():
    s = get_settings()
    if s.storage_backend == "s3":
        return S3Storage(s.s3_bucket, s.s3_endpoint_url, s.s3_region)
    if s.storage_backend == "database":
        return DatabaseStorage()
    return LocalStorage(s.upload_dir)


def read_limited(file: UploadFile, max_mb: int) -> bytes:
    limit = max_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, f"{file.filename} is larger than {max_mb} MB", "file_too_large")
    if not data:
        raise AppError(422, "The file is empty", "empty_file")
    return data


def sanitize_image(data: bytes) -> bytes:
    """Verify real image content, then re-encode. This drops EXIF (including GPS) and any trailing payload."""
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in ALLOWED_FORMATS:
            raise AppError(415, "Only JPEG, PNG and WebP images are allowed", "bad_file_type")
        img = ImageOps.exif_transpose(img).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise AppError(415, "That file is not a readable image", "bad_file_type") from exc
    img.thumbnail((2000, 2000))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    return out.getvalue()


def new_key() -> str:
    return f"{uuid.uuid4().hex}.jpg"
