from __future__ import annotations

import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
FETCH_SCRIPT = REPOSITORY_ROOT / "tools" / "fetch_and_audit_sin300_pdk.sh"


class PinnedPdkFetchFallbackTests(unittest.TestCase):
    def test_raw_503_falls_back_to_commit_pinned_contents_api(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            tools_dir = root / "tools"
            bin_dir = root / "bin"
            tools_dir.mkdir()
            bin_dir.mkdir()

            script = tools_dir / "fetch_and_audit_sin300_pdk.sh"
            script.write_text(FETCH_SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
            (tools_dir / "audit_sin300_pdk_layer_contract.py").write_text(
                textwrap.dedent("""\
                    import sys
                    from pathlib import Path

                    args = sys.argv[1:]
                    expected = {
                        "--process-overview": "process_overview.yaml",
                        "--layer-properties": "layers.lyp",
                        "--drc-rules": "drc_rules.lydrc",
                        "--cross-sections": "cross_sections.yaml",
                    }
                    for option, name in expected.items():
                        path = Path(args[args.index(option) + 1])
                        assert path.name == name
                        assert path.read_text(encoding="utf-8") == f"fixture:{name}\\n"
                    assert "--require-pass" in args
                """),
                encoding="utf-8",
            )

            curl_stub = bin_dir / "curl"
            curl_stub.write_text(
                textwrap.dedent("""\
                    #!/usr/bin/env python3
                    import base64
                    import json
                    import os
                    import sys
                    from pathlib import Path

                    args = sys.argv[1:]
                    url = next(value for value in args if value.startswith("https://"))
                    output = Path(args[args.index("-o") + 1])
                    log_path = Path(os.environ["CURL_TEST_LOG"])

                    with log_path.open("a", encoding="utf-8") as log:
                        log.write(url + "\\n")

                    if "raw.githubusercontent.com/" in url:
                        print("simulated HTTP 503", file=sys.stderr)
                        raise SystemExit(22)

                    if "api.github.com/repos/cornerstone-uos/cornerstone-pdk/contents/SiN300/" not in url:
                        print(f"unexpected URL: {url}", file=sys.stderr)
                        raise SystemExit(2)

                    relative = url.split("/contents/SiN300/", 1)[1].split("?", 1)[0]
                    filename = (
                        "cross_sections.yaml"
                        if relative.endswith("cross_sections.yaml")
                        else relative.rsplit("/", 1)[-1]
                    )
                    payload = f"fixture:{filename}\\n".encode("utf-8")
                    response = {
                        "type": "file",
                        "encoding": "base64",
                        "size": len(payload),
                        "content": base64.b64encode(payload).decode("ascii"),
                    }
                    output.write_text(json.dumps(response), encoding="utf-8")
                """),
                encoding="utf-8",
            )
            curl_stub.chmod(0o755)

            log_path = root / "curl.log"
            env = os.environ.copy()
            env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
            env["CURL_TEST_LOG"] = str(log_path)

            result = subprocess.run(
                ["bash", str(script)],
                cwd=root,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            requests = log_path.read_text(encoding="utf-8").splitlines()
            raw_requests = [url for url in requests if "raw.githubusercontent.com/" in url]
            api_requests = [
                url for url in requests
                if "api.github.com/repos/cornerstone-uos/cornerstone-pdk/contents/" in url
            ]
            self.assertEqual(len(raw_requests), 4)
            self.assertEqual(len(api_requests), 4)
            self.assertTrue(
                all("ref=8ee990c9cfe779afababc51a16a87ba64b7daee1" in url for url in api_requests)
            )

            output_dir = root / ".cache" / "cornerstone-sin300-pdk"
            expected_files = {
                "process_overview.yaml": "fixture:process_overview.yaml\n",
                "layers.lyp": "fixture:layers.lyp\n",
                "drc_rules.lydrc": "fixture:drc_rules.lydrc\n",
                "cross_sections.yaml": "fixture:cross_sections.yaml\n",
            }
            for filename, contents in expected_files.items():
                self.assertEqual(
                    (output_dir / filename).read_text(encoding="utf-8"),
                    contents,
                )


if __name__ == "__main__":
    unittest.main()
