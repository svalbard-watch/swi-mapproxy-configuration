"""validate_config.py: a configuration MapProxy can load and serve passes; one it cannot
load, or whose capabilities fail, does not. Small configurations with a debug source, so
no upstream service is needed."""

import contextlib
import io
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_config  # noqa: E402
from mapproxy.config.configuration.base import ConfigurationError  # noqa: E402

SERVICES = """\
services:
  wms:
    md:
      title: Test
  wmts:
"""
LAYERS = """\
layers:
  - name: debug
    title: Debug
    sources: [debug_cache]
caches:
  debug_cache:
    grids: [GLOBAL_WEBMERCATOR]
    sources: [debug_source]
    cache:
      type: file
      directory: {cache_dir}
sources:
  debug_source:
    type: debug
"""


class ValidateConfigTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def config(self, text):
        path = self.dir / "mapproxy.yaml"
        path.write_text(
            textwrap.dedent(text).replace("{cache_dir}", str(self.dir / "cache")), encoding="utf-8"
        )
        return str(path)

    def run_main(self, path):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = validate_config.main(path)
        return code, out.getvalue().splitlines()

    def test_a_working_configuration_passes(self):
        code, lines = self.run_main(self.config(SERVICES + LAYERS))
        self.assertEqual(code, 0)
        self.assertEqual(
            [line.split(" (")[0] for line in lines],
            ["OK   WMS capabilities", "OK   WMTS capabilities", "OK   Demo service off"],
        )
        self.assertRegex(lines[0], r"\(200, \d+ bytes\)$")

    def test_a_missing_service_fails_its_check(self):
        code, lines = self.run_main(self.config("services:\n  wms:\n" + LAYERS))
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("OK   WMS capabilities"))
        self.assertTrue(lines[1].startswith("FAIL WMTS capabilities (404,"))

    def test_the_demo_service_fails_its_check(self):
        code, lines = self.run_main(self.config(SERVICES + "  demo:\n" + LAYERS))
        self.assertEqual(code, 1)
        self.assertEqual(lines[2], "FAIL Demo service off (200)")

    def test_the_repository_configuration_has_no_demo_service(self):
        text = (ROOT / "mapproxy.yaml").read_text(encoding="utf-8")
        services = text.split("\nservices:\n", 1)[1].split("\n\n", 1)[0]
        self.assertNotRegex(services, r"(?m)^  demo:")

    def test_an_unknown_cache_stops_the_load(self):
        broken = SERVICES + LAYERS.replace("sources: [debug_cache]", "sources: [no_such_cache]")
        with self.assertRaisesRegex(ConfigurationError, 'source/cache "no_such_cache" not found'):
            self.run_main(self.config(broken))

    def test_configuration_warnings_are_errors(self):
        # ignore_config_warnings=False: an unknown key fails like production's strict load
        with self.assertRaisesRegex(ConfigurationError, "invalid configuration"):
            self.run_main(self.config(SERVICES + LAYERS + "unknown_section: {}\n"))

    def test_the_script_prints_its_usage_without_one_argument(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_config.py")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Usage: validate_config.py RENDERED_MAPPROXY_YAML", result.stderr)


if __name__ == "__main__":
    unittest.main()
