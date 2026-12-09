"""
Resume file storage abstraction (Phase 19B).

Uses Azure Blob Storage when AZURE_STORAGE_CONNECTION_STRING is configured,
and falls back to local filesystem storage (uploads/resumes) in development and CI.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from typing import Optional

from app.config import settings
from app.services.auth_service import is_production

UPLOAD_DIR = os.path.join("uploads", "resumes")
BLOB_PREFIX = "blob://"


class StorageConfigurationError(RuntimeError):
    """Raised when required production storage configuration is missing."""


class ResumeStorage(ABC):
    @abstractmethod
    def save(self, filename: str, content: bytes, content_type: str) -> str:
        """Persist resume bytes and return an opaque storage path/URI."""

    @abstractmethod
    def read(self, storage_path: str) -> bytes:
        """Read resume bytes from storage. Raises FileNotFoundError if missing."""

    @abstractmethod
    def delete(self, storage_path: str) -> None:
        """Delete resume bytes from storage (best-effort if already absent)."""


class LocalResumeStorage(ResumeStorage):
    def __init__(self, upload_dir: str = UPLOAD_DIR):
        self.upload_dir = upload_dir
        os.makedirs(self.upload_dir, exist_ok=True)

    def save(self, filename: str, content: bytes, content_type: str) -> str:
        os.makedirs(self.upload_dir, exist_ok=True)
        file_path = os.path.join(self.upload_dir, filename)
        with open(file_path, "wb") as f:
            f.write(content)
        return file_path

    def read(self, storage_path: str) -> bytes:
        if not os.path.exists(storage_path):
            raise FileNotFoundError(f"Resume file not found: {storage_path}")
        with open(storage_path, "rb") as f:
            return f.read()

    def delete(self, storage_path: str) -> None:
        if os.path.exists(storage_path):
            try:
                os.remove(storage_path)
            except OSError:
                pass


class AzureBlobResumeStorage(ResumeStorage):
    def __init__(self, connection_string: str, container_name: str):
        from azure.storage.blob import BlobServiceClient

        self.container_name = container_name
        self._client = BlobServiceClient.from_connection_string(connection_string)
        self._container_client = self._client.get_container_client(container_name)
        try:
            self._container_client.create_container()
        except Exception:
            # Container already exists or creation not permitted with scoped SAS
            pass

    def _blob_name(self, storage_path: str) -> str:
        prefix = f"{BLOB_PREFIX}{self.container_name}/"
        if storage_path.startswith(prefix):
            return storage_path[len(prefix):]
        if storage_path.startswith(BLOB_PREFIX):
            rest = storage_path[len(BLOB_PREFIX):]
            _, _, name = rest.partition("/")
            return name or rest
        return os.path.basename(storage_path)

    def save(self, filename: str, content: bytes, content_type: str) -> str:
        from azure.storage.blob import ContentSettings

        blob_client = self._container_client.get_blob_client(filename)
        blob_client.upload_blob(
            content,
            overwrite=True,
            content_settings=ContentSettings(content_type=content_type),
        )
        return f"{BLOB_PREFIX}{self.container_name}/{filename}"

    def read(self, storage_path: str) -> bytes:
        from azure.core.exceptions import ResourceNotFoundError

        blob_name = self._blob_name(storage_path)
        blob_client = self._container_client.get_blob_client(blob_name)
        try:
            return blob_client.download_blob().readall()
        except ResourceNotFoundError as exc:
            raise FileNotFoundError(f"Resume blob not found: {blob_name}") from exc

    def delete(self, storage_path: str) -> None:
        blob_name = self._blob_name(storage_path)
        blob_client = self._container_client.get_blob_client(blob_name)
        try:
            blob_client.delete_blob()
        except Exception:
            pass


def get_resume_storage() -> ResumeStorage:
    conn_str: Optional[str] = (settings.AZURE_STORAGE_CONNECTION_STRING or "").strip() or None
    if conn_str:
        return AzureBlobResumeStorage(
            connection_string=conn_str,
            container_name=settings.AZURE_STORAGE_CONTAINER_NAME or "resumes",
        )
    if is_production() and not settings.ALLOW_LOCAL_STORAGE_IN_PRODUCTION:
        raise StorageConfigurationError(
            "AZURE_STORAGE_CONNECTION_STRING must be configured when ENVIRONMENT=production."
        )
    return LocalResumeStorage()
