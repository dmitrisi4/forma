"""Security regressions using real local processes and synthetic model replies.

Run with: python3 -m unittest discover -s tests -p test_security_helpers.py
"""

import importlib.util
import json
import os
from pathlib import Path
import shlex
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


forma = load_module("security_sandbox_forma", ROOT / "sandbox/forma.py")
bench = load_module("security_eval_mcp_ax", ROOT / "bench/eval_mcp_ax.py")


class BenchmarkDispatchTests(unittest.TestCase):
    def run_reply(self, tool, args, **options):
        replies = []

        class ClosingMcpClient(bench.e2e_helpers.McpClient):
            def __exit__(self, *exc):
                try:
                    return super().__exit__(*exc)
                finally:
                    if self.proc:
                        for stream in (self.proc.stdout, self.proc.stderr):
                            if stream:
                                stream.close()

        def model_reply(_key, _model, messages, _tools):
            if replies:
                replies.append(list(messages))
                return {"role": "assistant", "content": "done"}, {}
            replies.append(list(messages))
            return {"role": "assistant", "tool_calls": [{
                "id": "synthetic-call", "type": "function", "function": {
                    "name": tool, "arguments": json.dumps(args),
                },
            }]}, {}

        task = bench.AxTask("security", "security", "Build a box", lambda _wd: None,
                            lambda _wd, _journal, _state: (True, []), lambda _wd: [])
        # Replace only the external model response and optional token accounting.
        # The real MCP process, dispatch loop and shell invocation remain intact.
        with patch.object(bench, "_call_openrouter_tools", side_effect=model_reply), \
             patch.object(bench.e2e_helpers, "count_o200k_tokens", return_value=0), \
             patch.object(bench.e2e_helpers, "McpClient", ClosingMcpClient):
            result = bench.run_task_trial(
                task, ["node", str(ROOT / "bin/forma-mcp.mjs")], "security",
                model="synthetic", api_key="not-a-real-key", **options,
            )
        return result, replies[-1]

    def shell_command(self, marker):
        code = f"from pathlib import Path; Path({str(marker)!r}).write_text('executed')"
        return f"{shlex.quote(sys.executable)} -c {shlex.quote(code)}"

    def test_shell_is_denied_by_default(self):
        with tempfile.TemporaryDirectory() as td:
            marker = Path(td) / "shell-ran"
            result, messages = self.run_reply("bash", {"command": self.shell_command(marker)})
            self.assertFalse(marker.exists(), "model response executed a shell by default")
            self.assertEqual(result.bailout_calls, 0)
            self.assertIn("not allowed", messages[-1]["content"])

    def test_disabled_shell_is_rejected_at_dispatch(self):
        with tempfile.TemporaryDirectory() as td:
            marker = Path(td) / "shell-ran"
            result, messages = self.run_reply(
                "bash", {"command": self.shell_command(marker)}, include_bailout_bash=False,
            )
            self.assertFalse(marker.exists(), "disabled shell was still executed")
            self.assertEqual(result.bailout_calls, 0)
            self.assertIn("not allowed", messages[-1]["content"])

    def test_explicit_shell_opt_in_still_works(self):
        with tempfile.TemporaryDirectory() as td:
            marker = Path(td) / "shell-ran"
            result, _messages = self.run_reply(
                "bash", {"command": self.shell_command(marker)}, include_bailout_bash=True,
            )
            self.assertEqual(marker.read_text(), "executed")
            self.assertEqual(result.bailout_calls, 1)

    def test_unadvertised_tool_is_rejected(self):
        _result, messages = self.run_reply("unadvertised", {})
        self.assertIn("not allowed", messages[-1]["content"])

    def test_advertised_eval_still_exports_geometry(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "box.glb"
            self.run_reply("eval", {"code": "p = box(1,1,1)", "out": [str(target)]})
            self.assertEqual(target.read_bytes()[:4], b"glTF")

    def test_mcp_schema_cannot_grant_local_shell_access(self):
        tools = bench._mcp_tools_to_openai([
            {"name": "bash", "inputSchema": {"type": "object"}},
        ], include_bailout_bash=False)
        self.assertEqual(tools, [])


@unittest.skipIf(os.name == "nt", "executable fixtures require POSIX")
class BinaryDiscoveryTests(unittest.TestCase):
    def setUp(self):
        forma._CACHED_BIN = None
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def executable(self, path, marker):
        path.write_text(f"#!{sys.executable}\nfrom pathlib import Path\n"
                        f"Path({str(marker)!r}).write_text('executed')\n")
        path.chmod(0o755)
        return path

    def test_shared_temp_executable_is_never_probed(self):
        marker = self.root / "untrusted-ran"
        self.executable(self.root / "forma", marker)
        installed_marker = self.root / "trusted-ran"
        installed = self.executable(self.root / "installed-forma", installed_marker)
        with patch.object(forma.tempfile, "gettempdir", return_value=str(self.root)), \
             patch.object(forma.shutil, "which", return_value=str(installed)), \
             patch.dict(os.environ, {"FORMA_BIN": ""}):
            self.assertEqual(forma.find_binary(), str(installed))
        self.assertFalse(marker.exists())
        self.assertTrue(installed_marker.exists())

    def test_explicit_binary_still_works(self):
        marker = self.root / "trusted-ran"
        binary = self.executable(self.root / "trusted", marker)
        self.assertEqual(forma.find_binary(binary), str(binary))
        self.assertTrue(marker.exists())

    def test_copy_fallback_does_not_follow_shared_temp_symlink(self):
        victim = self.root / "victim"
        victim.write_text("untouched")
        (self.root / "forma").symlink_to(victim)
        source = self.executable(self.root / "source", self.root / "copy-ran")
        original_probe = forma._is_runnable

        def noexec_source(path):
            return False if path == source else original_probe(path)

        with patch.object(forma.tempfile, "gettempdir", return_value=str(self.root)), \
             patch.object(forma, "_is_runnable", side_effect=noexec_source):
            copied = Path(forma.find_binary(source))
        self.assertEqual(victim.read_text(), "untouched")
        self.assertNotEqual(copied, self.root / "forma")
        self.assertEqual(stat.S_IMODE(copied.parent.stat().st_mode), 0o700)
        self.assertEqual(copied.read_bytes(), source.read_bytes())
        self.assertTrue((self.root / "copy-ran").exists())


if __name__ == "__main__":
    unittest.main()
