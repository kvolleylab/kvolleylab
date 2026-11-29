"""Historical tests must not alter active-season configuration or inherit auth."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from kvl_season_regression import (ACTIVE_POINTER, copy_regression_tree,
                                   isolated_environment, run_regression)


class HistoricalRegressionTests(unittest.TestCase):
    def tree(self, root):
        for relative, value in {
            ACTIVE_POINTER: '{"status":"ACTIVE"}',
            "config/automation/vleague-active-public.json": '{"active":true}',
            "config/automation/vleague-2026-27_v1.json": '{"season":"2026-27"}',
            "data/competitions/v-league-men-2026-27/data.json": '{"preserved":true}',
            ".git/config": "PRIVATE_GIT_CONFIG",
            ".env": "PRIVATE_ENV_FILE",
            ".github/workflows/validation.yml": "name: validation",
            "node_modules/private/package.json": "OMIT",
            "scripts/check.py": "print('test')",
        }.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value)

    def test_temporary_pointer_removal_does_not_modify_original_and_failure_propagates(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary) / "source"
            self.tree(root)
            original = (root / ACTIVE_POINTER).read_bytes()
            destinations = []

            def inspect(command, *, cwd, env, check):
                destinations.append(cwd)
                self.assertFalse((cwd / ACTIVE_POINTER).exists())
                self.assertFalse((cwd / "config/automation/vleague-active-public.json").exists())
                self.assertTrue((cwd / "config/automation/vleague-2026-27_v1.json").exists())
                self.assertEqual((cwd / "data/competitions/v-league-men-2026-27/data.json").read_text(),
                                 '{"preserved":true}')
                self.assertFalse((cwd / ".git").exists())
                self.assertFalse((cwd / ".env").exists())
                self.assertFalse((cwd / "node_modules").exists())
                self.assertTrue((cwd / ".github/workflows/validation.yml").exists())
                self.assertNotIn("GH_TOKEN", env)
                self.assertFalse(check)
                return subprocess.CompletedProcess(command, 7)

            self.assertEqual(run_regression(["python", "-m", "unittest"], root=root,
                                            environment={"GH_TOKEN": "DUMMY", "PATH": "/bin"},
                                            runner=inspect), 7)
            self.assertEqual((root / ACTIVE_POINTER).read_bytes(), original)
            self.assertFalse(destinations[0].exists())

    def test_authentication_and_publisher_environment_are_not_inherited(self):
        result = isolated_environment({"PATH": "/bin", "KVL_JSDOM_PATH": "/deps/jsdom",
                                       "GOOGLE_APPLICATION_CREDENTIALS": "/private/google.json",
                                       "KVL_GOOGLE_ACCESS_TOKEN": "DUMMY", "GH_TOKEN": "DUMMY",
                                       "GITHUB_TOKEN": "DUMMY", "GITHUB_REF": "refs/heads/main",
                                       "KVL_VLEAGUE_PUBLISH_APPROVED": "true",
                                       "NODE_OPTIONS": "--require /private.js"})
        self.assertEqual(result, {"PATH": "/bin", "KVL_JSDOM_PATH": "/deps/jsdom",
                                  "PYTHONDONTWRITEBYTECODE": "1"})

    def test_actual_subprocess_sees_the_copy_without_the_active_pointer_or_auth(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary) / "source"
            self.tree(root)
            command = [sys.executable, "-c", "\n".join([
                "import os",
                "from pathlib import Path",
                "assert not Path('config/automation/vleague-active.json').exists()",
                "assert Path('config/automation/vleague-2026-27_v1.json').exists()",
                "assert 'GITHUB_TOKEN' not in os.environ",
                "assert 'KVL_VLEAGUE_PUBLISH_APPROVED' not in os.environ",
                "assert not Path('.git').exists()",
            ])]
            self.assertEqual(run_regression(command, root=root, environment={
                "GITHUB_TOKEN": "DUMMY", "KVL_VLEAGUE_PUBLISH_APPROVED": "true"}), 0)
            self.assertTrue((root / ACTIVE_POINTER).exists())

    def test_copy_cannot_target_the_operating_checkout(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaisesRegex(ValueError, "OUTSIDE_REPOSITORY"):
                copy_regression_tree(root, root / "temp")

    def test_symlinks_cannot_import_external_files(self):
        with TemporaryDirectory() as temporary:
            root, target = Path(temporary) / "source", Path(temporary) / "copy"
            (root / "scripts").mkdir(parents=True)
            (root / "scripts/secret").symlink_to(Path(temporary) / "private")
            with self.assertRaisesRegex(ValueError, "SYMLINK"):
                copy_regression_tree(root, target)


if __name__ == "__main__":
    unittest.main()
