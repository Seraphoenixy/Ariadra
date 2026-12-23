"""通过真实命令在独立的目标目录中验证读写、检查与差异定位。"""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills/ariadra"
CLI = SKILL / "scripts/ariadra.py"


class Project(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "测试 项目"
        self.root.mkdir()
        self.config = self.root / ".ariadra/config.json"

    def put(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def project(self):
        self.put("AGENTS.md", "运行存储测试。")
        self.put("README.md", "测试项目")
        self.put("storage.py", "def read(): return b''\n")
        self.put("tests/test_storage.py", "def test_read():\n    # REQ-001\n    pass\n")
        self.put("docs/requirements.md", "REQ-001 读取记录\n验证：tests/test_storage.py\n")
        self.put("docs/architecture.md", "## ARCH-001 存储\n关联需求 REQ-001\n实现位置：storage.py\n")
        self.put("docs/decisions/ADR-001.md", "# ADR-001 编码\n关联设计 ARCH-001\n")

    def snapshot(self):
        return {p.relative_to(self.root): p.read_bytes() if p.is_file() else None
                for p in self.root.rglob("*")}

    def run_cli(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", "-S", str(CLI), "--root", str(self.root), *args],
                                cwd=self.root, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr if code == 2 else json.loads(result.stdout)

    def test_commands_read_current_files_without_writes(self):
        # REQ-004、REQ-005、REQ-007、REQ-033
        self.project()
        before = self.snapshot()
        self.assertEqual(self.run_cli("check"), {"errors": [], "warnings": [],
                                                 "requirements": 1, "with_design": 1,
                                                 "with_verification_files": 1})
        self.assertEqual(self.run_cli("next-id", "REQ")["id"], "REQ-002")
        self.assertEqual(self.run_cli("impact", "--path", "storage.py")["direct"], ["ARCH-001"])
        self.assertEqual(self.snapshot(), before)
        self.put("docs/architecture.md", "## ARCH-002 查询\n关联需求 REQ-001\n实现位置：storage.py")
        self.assertEqual(self.run_cli("impact", "--path", "storage.py")["direct"], ["ARCH-002"])
        self.assertIn("ADR-001", str(self.run_cli("check", code=1)["errors"]))

    def test_only_read_commands(self):
        # REQ-063
        help_text = subprocess.run([sys.executable, "-B", "-S", str(CLI), "--help"],
                                   capture_output=True, encoding="utf-8", check=True).stdout
        commands = re.search(r"\{([a-z,-]+)\}", help_text)
        self.assertIsNotNone(commands, help_text)
        self.assertCountEqual(commands[1].split(","), ("next-id", "check", "impact"))
        for args in (("init",), ("change",), ("review",), ("init", "--scaffold"),
                     ("index",), ("check", "--draft")):
            with self.subTest(args=args):
                self.run_cli(*args, code=2)
        self.assertEqual(self.snapshot(), {})

    def test_partial_config_preserves_defaults(self):
        # REQ-034、REQ-055
        self.project()
        self.put("extra/test_unrelated.py", "# REQ-888")
        self.assertIn("REQ-888", str(self.run_cli("check", code=1)["errors"]))
        self.put(".ariadra/config.json", '{"tests":["tests"]}')
        before = self.snapshot()
        self.run_cli("check")
        report = self.run_cli("impact", "--path", "AGENTS.md", "--path", ".ariadra/config.json")
        self.assertEqual(report["project_rules"], [".ariadra/config.json", "AGENTS.md"])
        self.assertEqual(self.snapshot(), before)

    def test_ordinary_decision_links(self):
        # REQ-046
        self.project()
        self.put("docs/decisions/ADR-001.md", "# ADR-001 编码\n关联设计 ARCH-001\n"
                 "后续选择见[另一项决策](ADR-002.md)。")
        self.put("docs/decisions/ADR-002.md", "# ADR-002 数据格式\n关联设计 ARCH-001\n"
                 "本决策替代 [ADR-001](ADR-001.md)。")
        self.run_cli("check")
        hit = self.run_cli("impact", "--id", "ADR-002")
        self.assertEqual(hit["related"], ["ADR-001", "ARCH-001", "REQ-001"])

    def test_missing_verification(self):
        # REQ-053
        self.project()
        (self.root / "tests/test_storage.py").unlink()
        report = self.run_cli("check", code=1)
        self.assertEqual(report["with_verification_files"], 0)
        self.assertEqual(report["requirements"], 1)
        self.assertIn("tests/test_storage.py", str(report["errors"]))

    def test_dangling_link(self):
        # REQ-041、REQ-051、REQ-052
        self.project()
        (self.root / "docs/architecture.md").unlink()
        report = self.run_cli("check", code=1)
        self.assertTrue(any("ADR-001" in e and "ARCH-001" in e for e in report["errors"]))
        self.assertIn("REQ-001 缺少架构关联", report["warnings"])

    def test_next_id_is_read_only_and_can_be_reassigned(self):
        # REQ-007、REQ-040、REQ-042
        self.project()
        self.put("docs/extra.md", "REQ-999 其他要求\n")
        before = self.snapshot()
        for _ in range(2):
            self.assertEqual(self.run_cli("next-id", "REQ")["id"], "REQ-1000")
        self.assertEqual(self.run_cli("next-id", "ARCH")["id"], "ARCH-002")
        self.assertEqual(self.run_cli("next-id", "ADR")["id"], "ADR-002")
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.config.parent.exists())

        folder = self.root / "docs"
        original, added = folder / "first.md", folder / "second.md"
        original.write_text("REQ-1000 既有条款", encoding="utf-8")
        added.write_text("REQ-1000 新增条款", encoding="utf-8")
        old_test = self.root / "tests/test_first.py"
        new_test = self.root / "tests/test_second.py"
        for file in (old_test, new_test):
            file.write_text("def test_case():\n    # REQ-1000\n    pass\n", encoding="utf-8")
        error = self.run_cli("next-id", "REQ", code=2)
        self.assertIn("first.md:1", error)
        self.assertIn("second.md:1", error)
        added.write_text("新增条款", encoding="utf-8")
        new_id = self.run_cli("next-id", "REQ")["id"]
        self.assertEqual(new_id, "REQ-1001")
        added.write_text(f"{new_id} 新增条款", encoding="utf-8")
        new_test.write_text(new_test.read_text(encoding="utf-8").replace("REQ-1000", new_id),
                            encoding="utf-8")
        hit = self.run_cli("impact", "--id", new_id, "--id", "REQ-1000")
        self.assertEqual(hit["locations"][new_id], "docs/second.md:1")
        self.assertEqual(hit["files"][new_id]["verification"], ["tests/test_second.py"])
        self.assertEqual(hit["files"]["REQ-1000"]["verification"], ["tests/test_first.py"])
        self.assertEqual(original.read_text(encoding="utf-8"), "REQ-1000 既有条款")

    def test_identifiers_follow_existing_definitions(self):
        # REQ-007、REQ-042
        self.project()
        extra = self.put("docs/extra.md", "REQ-999999999 录入\n")
        self.assertEqual(self.run_cli("next-id", "REQ")["id"], "REQ-1000000000")
        self.put("docs/extra.md", "REQ-1000000000 录入\n另见 REQ-9000000000")
        self.assertEqual(self.run_cli("next-id", "REQ")["id"], "REQ-1000000001")
        extra.unlink()
        self.assertEqual(self.run_cli("next-id", "REQ")["id"], "REQ-002")
        for key in ("REQ-000", "REQ-01", "REQ-0001"):
            with self.subTest(key=key):
                self.put("docs/extra.md", f"{key} 条款")
                self.assertIn(key, self.run_cli("next-id", "REQ", code=2))

    def test_invalid_config(self):
        # REQ-036、REQ-063、REQ-065
        self.project()
        for value in ('[', 'null', '[]', '{"other":[]}', '{"tests":"tests"}',
                      '{"documents":[2]}', '{"instructions":["a","a"]}', '{"tests":[],"tests":[]}'):
            with self.subTest(value=value):
                self.put(".ariadra/config.json", value)
                self.assertIn("config.json", self.run_cli("check", code=2))
                self.assertEqual(self.config.read_text(encoding="utf-8"), value)

    def test_fences(self):
        # REQ-038
        self.project()
        doc = self.root / "docs/documentation.md"
        doc.write_text("~~~~markdown\nREQ-001 示例\n~~~~\n", encoding="utf-8")
        self.run_cli("check")
        doc.write_text("~~~text\nREQ-002 示例\n~~~\n", encoding="utf-8")
        self.assertEqual(self.run_cli("next-id", "REQ")["id"], "REQ-002")

    def test_paths_must_be_local(self):
        # REQ-036
        self.project()
        for bad in ("../other", "/tmp", "C:/file", "docs/../secret", "."):
            with self.subTest(path=bad):
                for key in ("documents", "instructions", "tests"):
                    self.put(".ariadra/config.json", json.dumps({key: [bad]}))
                    self.run_cli("check", code=2)

    def test_explicit_impact(self):
        # REQ-004、REQ-055
        self.project()
        result = self.run_cli("impact", "--path", "storage.py", "--path", "AGENTS.md",
                              "--path", "unknown.py")
        self.assertEqual(result["direct"], ["ARCH-001"])
        self.assertEqual(result["related"], ["ADR-001", "REQ-001"])
        self.assertEqual(result["project_rules"], ["AGENTS.md"])
        self.assertEqual(result["unmapped"], ["unknown.py"])
        self.assertEqual(self.run_cli("impact", "--id", "ADR-001")["related"],
                         ["ARCH-001", "REQ-001"])
        self.run_cli("impact", "--id", "ADR-002", code=2)
        self.assertFalse(self.config.parent.exists())

    def test_impact_stops_at_shared_design_and_decision(self):
        # REQ-004、REQ-045、REQ-046、REQ-047
        self.project()
        self.put("docs/requirements.md", "REQ-001 读取\nREQ-002 写入\nREQ-003 发送")
        self.put("docs/architecture.md",
                 "## ARCH-001 存储\n关联需求 REQ-001、REQ-002\n实现位置：storage.py\n"
                 "## ARCH-002 发送\n关联需求 REQ-003\n实现位置：send.py")
        self.put("docs/decisions/ADR-001.md", "# ADR-001 格式\n关联设计 ARCH-001、ARCH-002")
        self.put("send.py", "")
        self.put("tests/test_write.py", "# REQ-002")
        self.put("tests/test_send.py", "# REQ-003")
        # REQ-067
        result = self.run_cli("impact", "--id", "REQ-001")
        self.assertEqual(result["direct"], ["REQ-001"])
        self.assertEqual(result["related"], ["ADR-001", "ARCH-001"])
        self.assertEqual(result["files"]["ARCH-001"]["source"], ["storage.py"])
        self.assertEqual(result["files"]["REQ-001"]["verification"], ["tests/test_storage.py"])
        for unrelated in ("REQ-002", "REQ-003", "ARCH-002", "test_write.py", "send.py"):
            self.assertNotIn(unrelated, str(result))
        self.assertNotIn("truncated", result)
        self.run_cli("impact", "--id", "REQ-001", "--depth", "1", code=2)
        # REQ-068
        source = self.run_cli("impact", "--path", "storage.py")
        self.assertEqual(source["related"], ["ADR-001", "REQ-001", "REQ-002"])
        self.assertEqual(source["files"]["REQ-002"]["verification"], ["tests/test_write.py"])
        # REQ-069
        tests = self.run_cli("impact", "--path", "tests/test_write.py")
        self.assertEqual(tests["direct"], ["REQ-002"])
        self.assertEqual(tests["related"], ["ARCH-001"])
        combined = self.run_cli("impact", "--path", "tests/test_write.py", "--id", "REQ-003")
        self.assertEqual(combined["direct"], ["REQ-002", "REQ-003"])
        self.assertEqual(combined["related"], ["ADR-001", "ARCH-001", "ARCH-002"])

    def test_gaps_are_advisory(self):
        # REQ-051、REQ-052、REQ-063
        self.assertTrue(self.run_cli("check")["warnings"])
        self.put("docs/requirements.md", "REQ-001 读取")
        self.put("docs/architecture.md", "## ARCH-001 存储")
        self.put("docs/decisions/ADR-001.md", "# ADR-001 编码")
        report = self.run_cli("check")
        self.assertEqual(report["errors"], [])
        self.assertCountEqual(report["warnings"], ["REQ-001 未登记验证资料", "REQ-001 缺少架构关联",
                                                   "ARCH-001 缺少需求关联", "ARCH-001 未登记实现文件"])
        self.assertEqual(report["with_design"], 0)
        self.assertEqual(report["with_verification_files"], 0)
        self.put("docs/architecture.md", "## ARCH-001 存储\n关联需求 REQ-001\n实现位置：missing.py")
        broken = self.run_cli("check", code=1)
        self.assertEqual(broken["errors"], ["ARCH-001 文件缺失 missing.py"])
        self.assertEqual(broken["warnings"], ["REQ-001 未登记验证资料"])

    @unittest.skipUnless(shutil.which("git"), "缺少 Git")
    def test_git_diff_in_subdirectory(self):
        # REQ-056、REQ-057、REQ-063
        self.project()

        def git(*args):
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                            "-c", "commit.gpgsign=false", *args],
                           cwd=self.root.parent, capture_output=True, check=True)

        git("init")
        git("add", ".")
        self.assertIn("storage.py", self.run_cli("impact")["paths"])
        git("commit", "-m", "建立初始资料")
        (self.root / "storage.py").rename(self.root / "改名.py")
        git("add", ".")
        (self.root / "README.md").write_bytes(b"changed")
        (self.root / "新增.txt").touch()
        (self.root.parent / "outside.txt").touch()
        report = self.run_cli("check", code=1)
        self.assertIn("storage.py", str(report["errors"]))
        result = self.run_cli("impact", "--base", "HEAD")
        self.assertEqual(set(result["paths"]), {"storage.py", "改名.py", "README.md", "新增.txt"})
        self.assertEqual(result["direct"], ["ARCH-001"])
        self.assertIn("改名.py", result["unmapped"])
        self.run_cli("impact", "--base", "unknown-revision", code=2)
