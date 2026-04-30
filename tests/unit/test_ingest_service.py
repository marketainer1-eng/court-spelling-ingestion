# tests/unit/test_ingest_service.py
"""
IngestService 단위 테스트.
"""
from __future__ import annotations

import hashlib
import tempfile
import uuid
from pathlib import Path

import pytest

from app.services.ingest_service import compute_sha256


class TestComputeSha256:
    def test_known_hash(self, tmp_path):
        """알려진 내용의 파일 sha256이 정확하다."""
        content = b"hello court spelling"
        f = tmp_path / "test.pdf"
        f.write_bytes(content)
        expected = hashlib.sha256(content).hexdigest()
        assert compute_sha256(f) == expected

    def test_file_not_found_raises(self, tmp_path):
        """존재하지 않는 파일은 예외를 발생시킨다."""
        with pytest.raises(FileNotFoundError):
            compute_sha256(tmp_path / "nonexistent.pdf")

    def test_different_files_different_hash(self, tmp_path):
        """내용이 다른 파일은 sha256이 다르다."""
        f1 = tmp_path / "a.pdf"
        f2 = tmp_path / "b.pdf"
        f1.write_bytes(b"content_a")
        f2.write_bytes(b"content_b")
        assert compute_sha256(f1) != compute_sha256(f2)

    def test_same_content_same_hash(self, tmp_path):
        """내용이 같은 파일은 sha256이 같다."""
        content = b"same content"
        f1 = tmp_path / "a.pdf"
        f2 = tmp_path / "b.pdf"
        f1.write_bytes(content)
        f2.write_bytes(content)
        assert compute_sha256(f1) == compute_sha256(f2)
