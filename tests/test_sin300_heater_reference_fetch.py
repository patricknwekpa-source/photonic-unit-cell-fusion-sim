from __future__ import annotations

import base64
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import generate_sin300_heater_reference as heater_generator  # noqa: E402


def git_blob_sha(payload: bytes) -> str:
    header = f"blob {len(payload)}\0".encode("ascii")
    return hashlib.sha1(header + payload).hexdigest()


class PinnedHeaterReferenceFetchTests(unittest.TestCase):
    def test_raw_endpoint_503_falls_back_to_commit_pinned_contents_api(self) -> None:
        payload = b"fixture heater cell payload"
        blob_sha = git_blob_sha(payload)
        api_record = {
            "type": "file",
            "encoding": "base64",
            "size": len(payload),
            "content": base64.b64encode(payload).decode("ascii"),
        }

        def fake_urlopen(request: object, timeout: int = 0) -> io.BytesIO:
            url = request.full_url  # type: ignore[attr-defined]
            if "raw.githubusercontent.com/" in url:
                raise HTTPError(url, 503, "Service Unavailable", None, None)
            if "api.github.com/repos/cornerstone-uos/cornerstone-pdk/contents/" not in url:
                raise AssertionError(f"Unexpected upstream URL: {url}")
            self.assertIn(
                "ref=8ee990c9cfe779afababc51a16a87ba64b7daee1",
                url,
            )
            self.assertEqual(request.get_header("Accept"), "application/vnd.github+json")  # type: ignore[attr-defined]
            return io.BytesIO(json.dumps(api_record).encode("utf-8"))

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "Heater.gds"
            with patch.object(heater_generator.urllib.request, "urlopen", side_effect=fake_urlopen), patch.object(
                heater_generator.time, "sleep"
            ):
                record = heater_generator.fetch(
                    "https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/"
                    "8ee990c9cfe779afababc51a16a87ba64b7daee1/SiN300/components/Heater.gds",
                    destination,
                    blob_sha,
                    "SiN300/components/Heater.gds",
                )

            self.assertEqual(destination.read_bytes(), payload)
            self.assertEqual(record["fetch_method"], "github_contents_api")
            self.assertEqual(record["actual_git_blob_sha"], blob_sha)
            self.assertEqual(record["api_attempts"], 1)
            self.assertEqual(record["raw_attempts"], 3)

    def test_contents_api_rejects_invalid_base64(self) -> None:
        record = {
            "type": "file",
            "encoding": "base64",
            "size": 5,
            "content": "%%%not-base64%%%",
        }
        with self.assertRaisesRegex(RuntimeError, "invalid Base64"):
            heater_generator._decode_contents_api_response(
                json.dumps(record).encode("utf-8")
            )

    def test_contents_api_rejects_size_mismatch(self) -> None:
        payload = b"short"
        record = {
            "type": "file",
            "encoding": "base64",
            "size": len(payload) + 1,
            "content": base64.b64encode(payload).decode("ascii"),
        }
        with self.assertRaisesRegex(RuntimeError, "size mismatch"):
            heater_generator._decode_contents_api_response(
                json.dumps(record).encode("utf-8")
            )

    def test_raw_source_hash_mismatch_is_not_hidden_by_fallback(self) -> None:
        payload = b"tampered bytes"
        raw_response = io.BytesIO(payload)
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "Heater.gds"
            with patch.object(
                heater_generator.urllib.request,
                "urlopen",
                return_value=raw_response,
            ):
                with self.assertRaisesRegex(RuntimeError, "SHA mismatch"):
                    heater_generator.fetch(
                        "https://raw.githubusercontent.com/example/Heater.gds",
                        destination,
                        "0" * 40,
                        "SiN300/components/Heater.gds",
                    )
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
