# storage/vault.py
import hashlib
from pathlib import Path
from typing import Tuple

from config.settings import VAULT_DIR, ALLOWED_ARTIFACT_EXTENSIONS, MAX_UPLOAD_SIZE_MB


class VaultError(Exception):
    """Raised when a file fails validation or storage rules."""
    pass


def compute_sha256(data: bytes) -> str:
    """Return the hex SHA-256 digest for the given raw bytes."""
    return hashlib.sha256(data).hexdigest()


def validate_upload(filename: str, size_bytes: int) -> str:
    """
    Check file extension and size.
    Returns the logical artifact_type string (e.g., 'cad_step', 'sketch_dxf').
    """
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_ARTIFACT_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_ARTIFACT_EXTENSIONS.keys()))
        raise VaultError(f"Unsupported file type '{ext}'. Allowed: {allowed}")

    max_bytes = MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if size_bytes == 0:
        raise VaultError("Uploaded file is empty.")
    if size_bytes > max_bytes:
        raise VaultError(f"File exceeds maximum allowed size of {MAX_UPLOAD_SIZE_MB} MB.")

    return ALLOWED_ARTIFACT_EXTENSIONS[ext]


def store_file(filename: str, data: bytes) -> Tuple[str, str, str, int]:
    """
    Save raw file bytes into the immutable content-addressable vault.

    Returns:
        (artifact_type, storage_rel_path, sha256_hash, file_size_bytes)
    """
    size_bytes = len(data)
    artifact_type = validate_upload(filename, size_bytes)
    sha256_hash = compute_sha256(data)
    ext = Path(filename).suffix.lower()

    # Shard by artifact type and first 2 chars of hash (keeps folders fast)
    rel_path = Path(artifact_type) / sha256_hash[:2] / f"{sha256_hash}{ext}"
    full_path = VAULT_DIR / rel_path
    full_path.parent.mkdir(parents=True, exist_ok=True)

    # Never overwrite an existing identical file
    if not full_path.exists():
        full_path.write_bytes(data)

    # Store forward-slash path for OS portability (Windows/Mac/Linux)
    return artifact_type, rel_path.as_posix(), sha256_hash, size_bytes


def get_full_path(storage_rel_path: str) -> Path:
    """Resolve a stored relative path back to an absolute Path."""
    return VAULT_DIR / Path(storage_rel_path)


def verify_file_integrity(storage_rel_path: str, expected_sha256: str) -> bool:
    """Return True if the file exists and its SHA-256 hash matches the DB record."""
    full_path = get_full_path(storage_rel_path)
    if not full_path.exists():
        return False
    return compute_sha256(full_path.read_bytes()) == expected_sha256
