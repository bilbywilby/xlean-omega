#!/usr/bin/env python3
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path


def _find_symbols(*names):
    repo_root = Path(__file__).resolve().parent.parent
    found = {}
    for py_file in sorted(repo_root.rglob("*.py")):
        if "tests" in py_file.parts or ".venv" in py_file.parts or "venv" in py_file.parts:
            continue
        spec = importlib.util.spec_from_file_location(f"tmu_mod_{py_file.stem}", str(py_file))
        if spec is None or spec.loader is None:
            continue
        try:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception:
            continue
        for name in names:
            if name not in found and hasattr(mod, name) and callable(getattr(mod, name)):
                found[name] = getattr(mod, name)
    return found


class TestHelpersAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fns = _find_symbols("safe_listdir", "read_log", "human_uptime")

    def setUp(self) -> None:
        self.scratch = Path(tempfile.mkdtemp(prefix="tmu_helpers_"))
        (self.scratch / "alpha.txt").write_text("alpha\n", encoding="utf-8")
        (self.scratch / "beta.log").write_text("line1\nline2\nline3\n", encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.scratch, ignore_errors=True)

    def test_safe_listdir(self) -> None:
        fn = self.fns.get("safe_listdir")
        if fn is None:
            self.skipTest("safe_listdir not yet defined in repo modules")
        entries = fn(str(self.scratch))
        names = {e.name if hasattr(e, "name") else str(e) for e in entries}
        self.assertIn("alpha.txt", names)
        self.assertIn("beta.log", names)

    def test_read_log(self) -> None:
        fn = self.fns.get("read_log")
        if fn is None:
            self.skipTest("read_log not yet defined in repo modules")
        content = fn(str(self.scratch / "beta.log"))
        text = "\n".join(content) if isinstance(content, (list, tuple)) else str(content)
        self.assertIn("line1", text)
        self.assertIn("line3", text)

    def test_human_uptime(self) -> None:
        fn = self.fns.get("human_uptime")
        if fn is None:
            self.skipTest("human_uptime not yet defined in repo modules")
        out = fn(3661)
        self.assertIsInstance(out, str)
        self.assertTrue(len(out.strip()) > 0)


if __name__ == "__main__":
    unittest.main()
