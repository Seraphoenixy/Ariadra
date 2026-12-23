"""在临时项目中验证普通文本与测试代码的关联。"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


CLI = Path(__file__).resolve().parents[1] / "skills/ariadra/scripts/ariadra.py"


class Discovery(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "笔记 项目"
        self.root.mkdir()

    def put(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", "-S", str(CLI),
                                 "--root", str(self.root), *args],
                                cwd=self.root, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr if code == 2 else json.loads(result.stdout)

    def notes(self):
        self.put("docs/SRS.md", "# 存储\nREQ-012　默认值\n- **REQ-013**：边界值\n")
        self.put("docs/SAD.md", "# 架构\n### 存储\n关联需求：REQ-012、REQ-013\n"
                 "实现位置：[写入](../src/写入.py#encode)\n见 [ADR-002](decisions/ADR-002.md)。")
        self.put("docs/decisions/ADR-002.md", "# ADR-002 文件格式\n见[存储](../SAD.md#存储)")
        self.put("src/写入.py", "pass")
        self.put("tests/test_store.py",
                 'raise RuntimeError("测试文件不可执行")\n'
                 'def test_default():\n    """REQ-012 默认值"""\n'
                 '    expected = "REQ-999"\n'
                 'async def test_req_013_limit(): pass\n')

    def test_no_config_no_dependencies(self):
        # REQ-007、REQ-033、REQ-037、REQ-044、REQ-047、REQ-048
        self.notes()
        self.assertEqual(self.cli("check"), {"errors": [], "warnings": [], "requirements": 2,
                                             "with_design": 2, "with_verification_files": 2})
        self.assertEqual(self.cli("next-id", "REQ")["id"], "REQ-014")
        self.assertEqual(self.cli("next-id", "ARCH")["id"], "ARCH-001")
        self.assertEqual(self.cli("next-id", "ADR")["id"], "ADR-003")
        data = self.cli("impact", "--id", "REQ-012")
        self.assertEqual(data["files"]["REQ-012"]["verification"], ["tests/test_store.py"])
        evidence = [e for e in data["evidence"] if e.get("symbol") == "test_default"]
        self.assertEqual(evidence[0]["location"], "tests/test_store.py:3")
        self.assertEqual(len({tuple(sorted(x.items())) for x in data["evidence"]}),
                         len(data["evidence"]))
        self.assertFalse((self.root / ".ariadra").exists())

    def test_reverse_paths_and_unnumbered_design(self):
        # REQ-004、REQ-044、REQ-045、REQ-046
        self.notes()
        hit = self.cli("impact", "--path", "src/写入.py")
        self.assertEqual(hit["direct"], ["docs/SAD.md#存储"])
        self.assertEqual(hit["related"], ["ADR-002", "REQ-012", "REQ-013"])
        tests = self.cli("impact", "--path", "tests/test_store.py")
        self.assertEqual(tests["direct"], ["REQ-012", "REQ-013"])
        self.assertNotIn("ADR-002", str(tests))
        self.assertEqual(tests["related"], ["docs/SAD.md#存储"])
        src = self.cli("impact", "--id", "REQ-012")
        self.assertEqual(src["related"], ["ADR-002", "docs/SAD.md#存储"])
        self.assertNotIn("REQ-013", str(src))
        self.assertEqual(src["locations"]["REQ-012"], "docs/SRS.md:2")
        self.assertIn("src/写入.py", str(src["evidence"]))

    def test_distinct_sections_and_test_comments(self):
        # REQ-037、REQ-045、REQ-047
        self.put("docs/SRS.md", "## REQ-001 写入\n## REQ-002 读取")
        self.put("docs/SAD.md", "## ARCH-001 写入\n关联需求 REQ-001\n实现位置：src/w.py\n"
                 "## ARCH-004 读取\n关联需求 REQ-002\n实现位置：src/r.py")
        for name in ("w", "r"):
            self.put("src/" + name + ".py", "pass")
        self.put("tests/test_write.py", "# REQ-001\ndef test_write(): pass\n")
        self.put("src/read.test.ts", "// REQ-002\nit('read', () => {});")
        self.cli("check")
        self.assertEqual(self.cli("next-id", "ARCH")["id"], "ARCH-005")
        self.assertEqual(self.cli("impact", "--path", "src/read.test.ts")["related"], ["ARCH-004"])
        self.assertEqual(self.cli("impact", "--path", "src/w.py")["related"], ["REQ-001"])

    def test_non_python_only_explicit_comments(self):
        # REQ-047
        self.put("docs/SRS.md", "REQ-001 读取\nREQ-002 写入")
        self.put("tests/case.ts", 'it("REQ-099", () => {});\n'
                 'const s = "text // REQ-098";\n  // REQ-001、REQ-002\n')
        self.put("tests/query.go", "func test_req_097() {}\n// REQ-001\n")
        self.put("tests/other.rb", "# REQ-002\ndef test_req_096\nend")
        self.put("tests/check.c", "/*\n * REQ-002\n */ const char *s = \"REQ-095\";")
        self.put("tests/title.test.js", 'describe("REQ-001", () => {});')
        report = self.cli("check")
        self.assertEqual(report["with_verification_files"], 2)
        self.assertEqual(report["errors"], [])
        hit = self.cli("impact", "--path", "tests/case.ts")
        self.assertEqual(hit["direct"], ["REQ-001", "REQ-002"])
        self.assertEqual(hit["files"]["REQ-001"]["verification"], ["tests/case.ts", "tests/query.go"])
        self.assertEqual(hit["files"]["REQ-002"]["verification"],
                         ["tests/case.ts", "tests/check.c", "tests/other.rb"])
        self.assertIn("tests/case.ts:3", str(hit["evidence"]))

    def test_explicit_verification_links(self):
        # REQ-045、REQ-053
        self.put("docs/SRS.md", "REQ-001 读取\n测试：[读取](../qa/read.ts)")
        path = self.put("qa/read.ts", 'test("read", () => {});')
        report = self.cli("check")
        self.assertEqual(report["with_verification_files"], 1)
        hit = self.cli("impact", "--id", "REQ-001")
        self.assertEqual(hit["files"]["REQ-001"], {"source": [], "verification": ["qa/read.ts"]})
        path.unlink()
        self.assertIn("qa/read.ts", str(self.cli("check", code=1)["errors"]))
        self.assertIn("qa/read.ts", str(self.cli("impact", "--id", "REQ-001")["missing_inputs"]))

    def test_impact_scopes_diagnostics_but_check_reports_all(self):
        # REQ-004、REQ-041
        self.notes()
        self.put("docs/other.md", "REQ-015 保存\n参见[说明](missing.md)和 ARCH-999")
        self.put("tests/test_extra.py", "# REQ-998")
        self.assertEqual(self.cli("impact", "--id", "REQ-012")["missing_inputs"], [])
        other = self.cli("impact", "--id", "REQ-015")["missing_inputs"]
        self.assertIn("missing.md", str(other))
        self.assertIn("ARCH-999", str(other))
        self.assertNotIn("REQ-998", str(other))
        invalid = self.cli("impact", "--path", "tests/test_extra.py")["missing_inputs"]
        self.assertIn("REQ-998", str(invalid))
        self.assertCountEqual(self.cli("check", code=1)["errors"], other + invalid)

    def test_no_sample_or_nested_project(self):
        # REQ-035、REQ-038
        self.notes()
        self.put("docs/sample.md", "~~~~markdown\nREQ-900 示例\n~~~text\n~~~\n~~~~\n"
                 "<!--\nREQ-901 注释\n-->\n> REQ-902 引用\n    REQ-903 缩进\n")
        self.put("examples/app/.ariadra/config.json", "{}")
        self.put("examples/app/tests/test_nested.py", "# REQ-999")
        self.put("node_modules/lib/lib.test.ts", "// REQ-999")
        self.put("src/regular.py", "# REQ-999")
        self.assertEqual(self.cli("next-id", "REQ")["id"], "REQ-014")
        self.cli("check")

    def test_duplicate_reports_both_locations(self):
        # REQ-040、REQ-063
        self.notes()
        self.put("docs/other.md", "REQ-012 冲突")
        error = self.cli("check", code=2)
        self.assertIn("docs/SRS.md:2", error)
        self.assertIn("docs/other.md:1", error)

    def test_refs_do_not_create_records(self):
        # REQ-041
        self.notes()
        self.put("tests/test_bad.py", "# REQ-998")
        self.put("docs/extra.md", "## ARCH-020 其他\n关联需求 REQ-999\n实现位置：src/missing.py")
        report = self.cli("check", code=1)
        self.assertIn("tests/test_bad.py:1", str(report["errors"]))
        self.assertIn("docs/extra.md:2", str(report["errors"]))
        self.assertIn("src/missing.py", str(report["errors"]))
        self.assertEqual(self.cli("next-id", "REQ")["id"], "REQ-014")

    def test_custom_scope(self):
        # REQ-007、REQ-034、REQ-047
        self.put(".ariadra/config.json", json.dumps({
            "documents": ["spec"], "instructions": ["rules.md"], "tests": ["qa"]}))
        self.put("rules.md", "# 项目约束")
        self.put("docs/ignored.md", "REQ-040 不在扫描范围内")
        self.put("spec/s.md", "REQ-002 导出\n验证：manual.md\nREQ-003 新增条款")
        self.put("manual.md", "人工复核")
        self.put("spec/mod.md", "## ARCH-003 存储\n关联需求 REQ-002、REQ-003\n实现位置：codec.py")
        self.put("codec.py", "")
        self.put("tests/test_unrelated.py", "# REQ-401")
        self.put("qa/check.py", "def test_both():\n    # REQ-003, REQ-002\n    pass\n")
        self.cli("check")
        hit = self.cli("impact", "--id", "REQ-002", "--path", "rules.md")
        self.assertEqual(hit["files"]["REQ-002"]["verification"], ["manual.md", "qa/check.py"])
        self.assertEqual(hit["project_rules"], ["rules.md"])
        self.assertEqual(self.cli("next-id", "REQ")["id"], "REQ-004")

    def test_empty_test_scope(self):
        # REQ-034、REQ-053
        self.notes()
        self.put(".ariadra/config.json", '{"tests":[]}')
        report = self.cli("check")
        self.assertEqual(len(report["warnings"]), 2)
        self.assertEqual(report["requirements"], 2)
        self.assertEqual(report["with_verification_files"], 0)

    def test_missing_scopes_cannot_reissue_ids(self):
        # REQ-043
        self.put(".ariadra/config.json", '{"documents":["docs/requirements"]}')
        self.put("docs/requirements/core.md", "REQ-005 功能")
        self.assertEqual(self.cli("next-id", "REQ")["id"], "REQ-006")
        (self.root / "docs/requirements").rename(self.root / "docs/moved")
        self.assertIn("docs/requirements", self.cli("next-id", "REQ", code=2))

    def test_bad_link_and_bad_test_diagnostics(self):
        # REQ-036、REQ-063
        self.notes()
        self.put("docs/bad.md", "## ARCH-005 越界\n[文件](../../outside.py)")
        self.cli("check", code=2)
        self.assertFalse((self.root / ".ariadra").exists())
        self.put("docs/bad.md", "")
        self.put("tests/test_invalid.py", "def test_broken(:\n")
        report = self.cli("check", code=1)
        self.assertIn("tests/test_invalid.py", str(report["errors"]))
