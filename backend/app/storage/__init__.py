from app.core.config import settings
from app.storage.local_store import LocalStore


def uses_signed_storage() -> bool:
    return settings.storage_backend in {"gcs", "s3"}


def get_object_store():
    if settings.storage_backend == "s3":
        from app.storage.s3_store import S3Store

        return S3Store.from_settings()

    if settings.storage_backend == 'gcs':
        from app.storage.gcs_store import GCSStore

        return GCSStore(bucket_name=settings.gcs_bucket_name or '', project=settings.gcp_project_id)
    return LocalStore()
