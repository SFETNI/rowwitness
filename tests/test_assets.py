"""The README animations must match a real run, and the README must stay truthful."""
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ElementTree
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import make_assets  # noqa: E402


class AssetTests(unittest.TestCase):
    def test_files_match_a_fresh_run(self):
        files = make_assets.render()
        self.assertEqual({p.name for p in (ROOT / "assets").iterdir()}, set(files))
        for name, svg in files.items():
            with self.subTest(name):
                saved = (ROOT / "assets" / name).read_text(encoding="utf-8")
                self.assertTrue(saved == svg, "run python -B tools/make_assets.py")
                ElementTree.fromstring(svg)
                self.assertEqual("animation" in svg, "prefers-reduced-motion" in svg)
                self.assertNotRegex(svg, r"<script|href=|url\(|@import")


class ReadmeTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_local_links_exist(self):
        links = re.findall(r'(?:\]\(|src="|srcset="|href=")([^)"#][^)"]*)', self.text)
        self.assertIn("assets/story-light.svg", links)
        for link in (x for x in links if not x.startswith("https://")):
            self.assertTrue((ROOT / link).exists(), link)
        headings = {re.sub(r"[^a-z0-9 -]", "", h.lower()).replace(" ", "-")
                    for h in re.findall(r"^## (.+)$", self.text, re.M)}
        self.assertLessEqual(set(re.findall(r'href="#([^"]+)"', self.text)), headings)

    def test_python_example_runs(self):
        example = "\n".join(re.findall(r"```python\n(.*?)```", self.text, re.S))
        done = subprocess.run([sys.executable, "-B", "-c", example], cwd=ROOT,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith("order-dropped"))
        self.assertTrue(done.stdout.rstrip().endswith("{'status': ['PREPAID']}"))


if __name__ == "__main__":
    unittest.main()
