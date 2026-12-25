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


INTERFACES = """### 接口需求
#### 外部软件接口
##### 写入
REQ-002 软件应返回保存结果。
#### 通信接口
不适用。组件无通信通道。
#### 服务接口
##### 查询
REQ-003 软件应返回查询结果。
"""
OUTLINE = ("本项目有 1 个软件配置项，存储组件。\n## 存储组件\n"
           "### 功能需求\n#### 记录管理\n##### 读写\n")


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
        self.put("docs/requirements.md", OUTLINE + "REQ-001 读取记录\n")
        self.put("docs/design.md", "## ARCH-001 存储\n关联需求 REQ-001\n实现位置：storage.py\n")
        self.put("docs/decisions/ADR-001.md", "# ADR-001 编码\n关联设计 ARCH-001\n")

    def snapshot(self):
        return {p.relative_to(self.root): p.read_bytes() if p.is_file() else None
                for p in self.root.rglob("*")}

    def run_cli(self, *args, code=0, stdin=None):
        result = subprocess.run([sys.executable, "-B", "-S", str(CLI), "--root", str(self.root), *args],
                                cwd=self.root, encoding="utf-8", capture_output=True, input=stdin)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr if code == 2 else json.loads(result.stdout)

    # REQ-005
    def test_commands_read_current_files_without_writes(self):
        self.project()
        before = self.snapshot()
        self.assertEqual(self.run_cli("check"), {"errors": [], "warnings": [],
                                                 "requirements": 1, "with_design": 1,
                                                 "items": ["存储组件"], "pending": [], "in_scope": 1})
        self.assertEqual(self.run_cli("next-id", "REQ")["id"], "REQ-002")
        self.assertEqual(self.run_cli("impact", "--path", "storage.py")["direct"], ["ARCH-001"])
        self.assertEqual(self.snapshot(), before)
        self.put("docs/design.md", "## ARCH-002 查询\n关联需求 REQ-001\n实现位置：storage.py")
        self.assertEqual(self.run_cli("impact", "--path", "storage.py")["direct"], ["ARCH-002"])
        self.assertIn("ADR-001", str(self.run_cli("check", code=1)["errors"]))

    # REQ-096
    def test_consistency_is_read_only_and_enforces_active_paths(self):
        self.project()
        put = self.put
        entry = put("docs/design.md", "## ARCH-001 存储\n关联需求 REQ-001\n")
        self.assertTrue(self.run_cli("check")["warnings"])
        result = self.run_cli("check", "--consistency", code=1)
        self.assertIn("缺少实现入口", str(result["errors"]))
        entry.write_text("## ARCH-001 存储\n实现位置：storage.py\n", encoding="utf-8")
        result = self.run_cli("check", "--consistency", code=1)
        self.assertIn("REQ-001 未关联设计", str(result["errors"]))
        self.project()
        put("docs/requirements.md", OUTLINE + "REQ-001 读取记录\n## 附录 待评估\nREQ-002 待定")
        before = self.snapshot()
        self.assertEqual(self.run_cli("check", "--consistency")["consistency"]["active"], 1)
        self.assertEqual(before, self.snapshot())

    # REQ-096
    def test_consistency_checks_internal_module_and_links(self):
        self.project()
        table = ("\n| 模块 | 功能 | 实现入口 | 对应需求 |\n| --- | --- | --- | --- |\n"
                 "| 诊断 | 比对记录 | [诊断](../storage.py) | %s |\n")
        path = self.root / "docs/design.md"
        source = path.read_text(encoding="utf-8")
        path.write_text(source + table % "", encoding="utf-8")
        self.assertIn("未关联交付需求", str(self.run_cli("check", "--consistency", code=1)))
        path.write_text(source + table % "内部用途，开发时比对记录", encoding="utf-8")
        args = ("check", "--consistency", "--links", "README.md")
        self.put("README.md", "[读写](docs/requirements.md#读写)\n`[示例](bad.md)`\n"
                 "```text\n[示例](absent.md)\n```\n[外部](https://example.com)\n")
        result = self.run_cli(*args)
        self.assertEqual(result["consistency"]["modules"], 1)
        self.assertEqual(result["warnings"], [])
        self.put("README.md", "[读写](docs/requirements.md#错误)\n![图片](missing.png)")
        report = self.run_cli(*args, code=1)
        self.assertIn("README.md:1 章节链接失效", str(report["errors"]))
        self.assertIn("README.md:2 本地链接缺失", str(report["errors"]))
        self.put("README.md", "[越界](../other.md)")
        self.assertIn("链接超出项目", self.run_cli(*args, code=2))

    # REQ-073
    def test_consistency_checks_clause_in_linked_section(self):
        self.project()
        self.put("docs/requirements.md", OUTLINE + "REQ-001 读取记录\n"
                 "##### 删除\nREQ-002 删除记录\n")
        self.put("docs/design.md", "## ARCH-001 存储\n关联需求 REQ-001、REQ-002\n"
                 "实现位置：storage.py\n")
        mobile = OUTLINE.replace("存储组件", "移动端")
        self.put("docs/mobile.md", mobile + "适用条款 [读写](requirements.md#读写)（REQ-002）。")
        report = self.run_cli("check", "--consistency", code=1)
        self.assertIn("REQ-002 未在所链接的章节中定义", str(report["errors"]))
        self.put("docs/mobile.md", mobile + "适用条款 [删除](requirements.md#删除)（REQ-002）。")
        self.run_cli("check", "--consistency")

    # REQ-071
    def test_requirement_outline(self):
        path = "docs/requirements.md"
        text = OUTLINE + "REQ-001 备份程序写入记录。\n"
        self.put(path, text)
        before = self.snapshot()
        self.run_cli("check", "--item", "存储组件")
        self.assertEqual(self.snapshot(), before)
        wrong = self.run_cli("check", "--item", "客户端", code=1)
        self.assertIn("确认清单", str(wrong["errors"]))
        self.run_cli("check", "--item", "a", "--item", "a", code=2)
        self.run_cli("check", "--item", " 存储组件", code=2)
        for old, new, error in (
            ("1 个", "2 个", "数量"), ("存储组件。", "工具。", "开篇未列出"),
            ("##### 读写", "", "子功能"),
            ("##### 读写", "###### 读写", "层级"), ("备份程序", "调用方", "外部角色"),
            ("##### 读写", "##### 空节\n##### 读写", "缺少下级"),
        ):
            with self.subTest(condition=old):
                self.put(path, text.replace(old, new))
                self.assertIn(error, str(self.run_cli("check", code=1)["errors"]))
        self.put(path, "REQ-001 读取")
        self.assertIn("配置项", str(self.run_cli("check", code=1)["errors"]))

    # REQ-071
    def test_software_responsibility_and_dependency_direction(self):
        path = "docs/requirements.md"
        for bad, message in (("用户应看到结果", "责任主体"), ("用户操作后，应收到结果", "责任主体"),
                             ("详见设计第 7 节", "反向引用"), ("[设计](design.md)", "反向引用"),
                             ("人工验收步骤", "不得安排")):
            with self.subTest(text=bad):
                self.put(path, OUTLINE + "REQ-001 " + bad)
                self.assertIn(message, str(self.run_cli("check", code=1)["errors"]))
        self.put(path, OUTLINE + "REQ-001 用户打开记录时，存储组件应返回原始内容。")
        self.run_cli("check")
        self.put(path, OUTLINE + "REQ-001 软件不得生成设计引用或安排人工验收。")
        self.run_cli("check")

    # REQ-071
    def test_interfaces_and_modality(self):
        path = "docs/requirements.md"
        text = (OUTLINE + "REQ-001 软件应显示结果。\n" + INTERFACES
                + "### 非功能需求\n#### 软件质量属性\nREQ-004 软件必须限制每批最多 10 条。")
        self.put(path, "软件将提供记录恢复功能。\n" + text)
        self.run_cli("check")
        self.put(path, text.replace("### 功能需求", "### 自定义需求"))
        self.assertIn("需求类别无效", str(self.run_cli("check", code=1)["errors"]))
        self.put(path, text.replace("#### 外部软件接口", "#### 服务接口"))
        self.assertIn("接口类别重复", str(self.run_cli("check", code=1)["errors"]))
        for invalid in ("软件将显示结果。", "软件应不超过 10 条。", "软件应读取并应显示结果。"):
            self.put(path, OUTLINE + "REQ-001 " + invalid)
            self.run_cli("check", code=1)
        self.put(path, text.replace("不适用。组件无通信通道。", "不适用。"))
        self.run_cli("check", code=1)

    # REQ-071
    def test_interface_repetition_and_references(self):
        path = "docs/requirements.md"
        text = OUTLINE + "REQ-001 软件应保存记录。\n" + INTERFACES
        self.put(path, text)
        self.run_cli("check")
        duplicate = text.replace("软件应返回查询结果。", "软件必须校验权限。软件应返回 保存结果。")
        self.put(path, duplicate)
        errors = self.run_cli("check", code=1)["errors"]
        self.assertTrue(any("服务接口" in e and "外部软件接口" in e and "重复要求句" in e
                            and e.count("docs/requirements.md:") == 2 for e in errors))
        self.put(path, text + "适用条款 REQ-002\n")
        self.assertIn("本配置项", str(self.run_cli("check", code=1)["errors"]))
        self.put(path, text + "保存结果见 REQ-002。\n")
        self.run_cli("check")

    # REQ-072
    def test_configured_items(self):
        self.project()
        for bad in ([], "存储组件", [None], [" "], ["A", "A"]):
            self.put(".ariadra/config.json", json.dumps({"items": bad}))
            self.run_cli("check", code=2)
        self.put(".ariadra/config.json", '{"items":["存储组件"]}')
        self.run_cli("check")
        self.put(".ariadra/config.json", '{"items":["桌面端"]}')
        for options in ((), ("--item", "存储组件")):
            self.assertIn("项目确认清单", str(self.run_cli("check", *options, code=1)["errors"]))

    # REQ-037、REQ-071
    def test_clause_formats_and_continuation(self):
        path = "docs/requirements.md"
        valid = ("REQ-001 软件应将响应交给对应应用。软件必须将结果保留 1 天。\n"
                 "REQ-002 软件应显示供应商提供的结果，响应应答消息。")
        self.put(path, OUTLINE + valid)
        self.run_cli("check")
        for clause in ("- **REQ-001**　软件应保存并应显示。",
                       "1. REQ-001 软件应保存。\n软件应显示。",
                       "###### REQ-001 结果\n软件应保存。\n软件应显示。"):
            with self.subTest(clause=clause):
                self.put(path, OUTLINE + clause)
                self.assertIn("只允许一个", str(self.run_cli("check", code=1)["errors"]))

    # REQ-074
    def test_interface_channels_and_table_rows(self):
        path = "docs/requirements.md"
        base = ("1 个软件配置项，服务端。\n## 服务端\n### 功能需求\n#### 记录\n"
                "##### 读取\nREQ-001 软件应返回记录。\n### 接口需求\n#### 通信接口\n")
        self.put(path, base + "REQ-002 软件应返回数据。")
        self.assertIn("接口", str(self.run_cli("check", code=1)["errors"]))
        table = ("##### HTTP\nREQ-002 软件应提供下表所列接口。\n"
                 "| 方法与路径 | 用途 |\n| --- | --- |\n")
        self.put(path, base + table + "| \x60GET /a\x60、\x60POST /a\x60 | 读写 |\n| \x60GET /b\x60 |\n")
        errors = self.run_cli("check", code=1)["errors"]
        self.assertIn("多个端点", str(errors))
        self.assertIn("列数", str(errors))
        self.put(path, base + table + "| \x60GET /a\x60 | 读取 A \\| B |\n| \x60POST /a\x60 | 写入 |\n")
        self.run_cli("check")
        self.put(path, base + "##### HTTP\nREQ-002 服务端应返回结果。\n"
                 "##### RPC\nREQ-003 服务端应返回结果。")
        self.assertIn("重复要求句", str(self.run_cli("check", code=1)["errors"]))

    # REQ-073
    def test_shared_and_pending(self):
        text = (OUTLINE.replace("1 个", "2 个").replace("存储组件。", "存储组件、恢复端。")
                + "REQ-001 备份程序写入。\n## 恢复端\n"
                + "### 功能需求\n#### 恢复\n"
                  "##### 读取备份\n适用条款 REQ-001\n## 附录 A 待评估\nREQ-002 旧入口\n")
        self.put("docs/requirements.md", text)
        report = self.run_cli("check", "--item", "恢复端", "--item", "存储组件")
        self.assertEqual(report["items"], ["存储组件", "恢复端"])
        self.assertEqual(report["pending"], ["REQ-002"])
        self.assertEqual(report["in_scope"], 1)
        for key in ("REQ-002", "REQ-003"):
            self.put("docs/requirements.md", text.replace("适用条款 REQ-001", "适用条款 " + key))
            self.assertIn(key, str(self.run_cli("check", code=1)["errors"]))

    # REQ-076
    def test_only_read_commands(self):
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

    # REQ-063、REQ-077
    def test_utf8_output_separates_errors(self):
        self.project()
        for args, status in ((["check"], 0), (["impact", "--id", "REQ-999"], 2)):
            result = subprocess.run([sys.executable, "-B", "-S", str(CLI), "--root",
                                     str(self.root), *args], capture_output=True)
            self.assertEqual(result.returncode, status)
            if status:
                self.assertEqual(result.stdout, b"")
                self.assertIn("编号不存在", result.stderr.decode("utf-8"))
            else:
                self.assertEqual(result.stderr, b"")
                self.assertEqual(json.loads(result.stdout.decode("utf-8"))["items"], ["存储组件"])

    # REQ-034
    def test_partial_config_preserves_defaults(self):
        self.project()
        self.put(".ariadra/config.json", '{"items":["存储组件"]}')
        before = self.snapshot()
        self.run_cli("check")
        report = self.run_cli("impact", "--path", "AGENTS.md", "--path", ".ariadra/config.json")
        self.assertEqual(report["project_rules"], [".ariadra/config.json", "AGENTS.md"])
        self.assertEqual(self.snapshot(), before)

    # REQ-046
    def test_ordinary_decision_links(self):
        self.project()
        self.put("docs/decisions/ADR-001.md", "# ADR-001 编码\n关联设计 ARCH-001\n"
                 "后续选择见[另一项决策](ADR-002.md)。")
        self.put("docs/decisions/ADR-002.md", "# ADR-002 数据格式\n关联设计 ARCH-001\n"
                 "本决策替代 [ADR-001](ADR-001.md)。")
        self.run_cli("check")
        hit = self.run_cli("impact", "--id", "ADR-002")
        self.assertEqual(hit["related"], ["ADR-001", "ARCH-001", "REQ-001"])

    # REQ-041、REQ-051
    def test_dangling_link(self):
        self.project()
        (self.root / "docs/design.md").unlink()
        report = self.run_cli("check", code=1)
        self.assertTrue(any("ADR-001" in e and "ARCH-001" in e for e in report["errors"]))
        self.assertIn("REQ-001 缺少设计关联", report["warnings"])

    # REQ-007
    def test_next_id_is_read_only_and_can_be_reassigned(self):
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
        error = self.run_cli("next-id", "REQ", code=2)
        self.assertIn("first.md:1", error)
        self.assertIn("second.md:1", error)
        added.write_text("新增条款", encoding="utf-8")
        new_id = self.run_cli("next-id", "REQ")["id"]
        self.assertEqual(new_id, "REQ-1001")
        added.write_text(f"{new_id} 新增条款", encoding="utf-8")
        hit = self.run_cli("impact", "--id", new_id, "--id", "REQ-1000")
        self.assertEqual(hit["locations"][new_id], "docs/second.md:1")
        self.assertEqual(hit["locations"]["REQ-1000"], "docs/first.md:1")
        self.assertEqual(original.read_text(encoding="utf-8"), "REQ-1000 既有条款")

    # REQ-042
    def test_identifiers_follow_existing_definitions(self):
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

    # REQ-035、REQ-100
    def test_source_coverage_rechecks_new_files_and_excludes_nested_projects(self):
        self.project()
        self.put("src/cache.py", "raise RuntimeError('must not execute')")
        self.put("src/nested/sub.py", "")
        self.put("src/skip.test.py", "")
        self.put("src/docs.md", "")
        self.put("src/child/.ariadra/config.json", "{}")
        self.put("src/child/own.py", "")
        self.put("docs/design.md", "## ARCH-001 存储\n关联需求 REQ-001\n"
                 "实现位置 src/cache.py、src/nested/sub.py\n")
        rule = dict(root="src", include=["*.py"], exclude=["*.test.py"], document="docs/design.md")
        self.put(".ariadra/config.json", json.dumps({"coverage": {"sources": [rule]}}))
        args = ("check", "--consistency")
        before = self.snapshot()
        self.assertEqual(self.run_cli(*args)["consistency"]["coverage"]["files"], 2)
        self.assertEqual(self.snapshot(), before)
        self.put("src/add.py", "")
        self.assertEqual(self.run_cli("check")["errors"], [])
        self.assertIn("src/add.py 未在 docs/design.md", str(self.run_cli(*args, code=1)))
        self.assertEqual(self.run_cli("impact", "--path", "src/add.py")["unmapped"], ["src/add.py"])
        rule["root"] = "missing"
        self.put(".ariadra/config.json", json.dumps({"coverage": {"sources": [rule]}}))
        self.assertIn("覆盖目录缺失", str(self.run_cli(*args, code=1)))

    # REQ-101
    def test_binding_requires_the_same_entry_and_active_requirement(self):
        self.project()
        self.put("docs/requirements.md", OUTLINE + "REQ-001 读取记录\nREQ-002 写入记录\n")
        self.put("write.py", "")
        self.put("docs/design.md", "## ARCH-001 读取\n关联需求 REQ-001\n实现位置 storage.py\n"
                 "## 写入\n关联需求 REQ-002\n实现位置 write.py\n")
        binding = dict(path="storage.py", document="docs/design.md", requirement="REQ-002")
        self.put(".ariadra/config.json", json.dumps({"coverage": {"bindings": [binding]}}))
        args = ("check", "--consistency")
        self.assertIn("REQ-002 与 storage.py", str(self.run_cli(*args, code=1)))
        binding["requirement"] = "REQ-001"
        self.put(".ariadra/config.json", json.dumps({"coverage": {"bindings": [binding]}}))
        self.assertEqual(self.run_cli(*args)["consistency"]["coverage"]["bindings"], 1)
        self.assertIn("ARCH-001", self.run_cli("impact", "--id", "REQ-001")["related"])
        self.assertIn("REQ-001", self.run_cli("impact", "--path", "storage.py")["related"])

    # REQ-102
    def test_settings_use_complete_table_rows_in_the_selected_section(self):
        self.project()
        self.put("src/store.py", "")
        rules = {"settings": dict(document="docs/design.md", columns=3, sections={"src": "本机"})}
        self.put(".ariadra/config.json", json.dumps({"coverage": rules}))
        table = "| 名称 | 内容 | 结果 |\n| --- | --- | --- |\n"
        row = "| `profile/state.txt` | 目录 | 恢复 |\n"
        base = ("## ARCH-001 存储\n关联需求 REQ-001\n实现位置 src/store.py、storage.py\n"
                + table + row + "## 本机\n### 文件\n")
        fact = dict(path="src/store.py", line=17, key="state.txt")
        payload = json.dumps({"settings": [fact]})
        args = ("check", "--consistency", "--facts")
        self.put("facts.json", payload)
        for bad in ("说明 `state.txt`\n", "~~~\n" + table + row + "~~~\n",
                    "<!--\n" + table + row + "-->\n", table + row.replace("state", "old-state"),
                    table + row.replace("目录", ""), table + row.replace(" | 恢复", "")):
            with self.subTest(bad=bad):
                self.put("docs/design.md", base + bad)
                result = self.run_cli(*args, "facts.json", code=1)
                self.assertIn("src/store.py:17 缺少配置说明 state.txt", str(result["errors"]))
        self.put("docs/design.md", base + table + row)
        before = self.snapshot()
        report = self.run_cli(*args, "-", stdin=payload)
        self.assertEqual(report, self.run_cli(*args, "facts.json"))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(report["consistency"]["coverage"]["settings"], 1)
        self.put("docs/design.md", (base + table + row).replace("src/store.py、", ""))
        self.assertIn("src/store.py 未在 docs/design.md", str(self.run_cli(*args, "-", stdin=payload, code=1)))

    # REQ-065、REQ-102
    def test_rejects_invalid_coverage_and_missing_or_invalid_facts(self):
        self.project()
        args = ("check", "--consistency", "--facts")
        self.run_cli(*args, "-", stdin="{}", code=2)
        self.run_cli("check", "--facts", "-", stdin="{}", code=2)
        for bad in (None, {"other": {}}, {"sources": [dict(root="../x", document="docs/design.md")]},
                    {"sources": [dict(root="src", include=[], document="docs/design.md")]},
                    {"settings": dict(document="docs/design.md", columns=True)},
                    {"settings": dict(document="docs/design.md", command="run")},
                    {"bindings": [dict(document="docs/design.md", requirement="REQ-001")]}):
            with self.subTest(bad=bad):
                self.put(".ariadra/config.json", json.dumps({"coverage": bad}))
                self.run_cli("check", code=2)
        self.put(".ariadra/config.json", '{"coverage":{"settings":{"document":"docs/design.md"}}}')
        self.run_cli("check", "--consistency", code=2)
        self.run_cli(*args, "../outside.json", code=2)
        for payload in ("", "{}", '{"settings":[]}', '{"settings":[],"settings":[]}',
                        '{"settings":[{"path":"../outside","key":"k","line":1}]}',
                        '{"settings":[{"path":"storage.py","key":"k","line":false}]}'):
            with self.subTest(payload=payload):
                self.run_cli(*args, "-", stdin=payload, code=2)

    # REQ-065
    def test_invalid_config(self):
        self.project()
        for value in ('[', 'null', '[]', '{"other":[]}', '{"documents":"docs"}',
                      '{"documents":[2]}', '{"instructions":["a","a"]}', '{"documents":[],"documents":[]}'):
            with self.subTest(value=value):
                self.put(".ariadra/config.json", value)
                self.assertIn("config.json", self.run_cli("check", code=2))
                self.assertEqual(self.config.read_text(encoding="utf-8"), value)

    # REQ-038
    def test_fences(self):
        self.project()
        doc = self.root / "docs/documentation.md"
        doc.write_text("~~~~markdown\nREQ-001 示例\n~~~~\n", encoding="utf-8")
        self.run_cli("check")
        doc.write_text("~~~text\nREQ-002 示例\n~~~\n", encoding="utf-8")
        self.assertEqual(self.run_cli("next-id", "REQ")["id"], "REQ-002")

    # REQ-036
    def test_paths_must_be_local(self):
        self.project()
        for bad in ("../other", "/tmp", "C:/file", "docs/../secret", "."):
            with self.subTest(path=bad):
                for key in ("documents", "instructions"):
                    self.put(".ariadra/config.json", json.dumps({key: [bad]}))
                    self.run_cli("check", code=2)

    # REQ-004、REQ-055
    def test_explicit_impact(self):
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

    # REQ-067、REQ-068
    def test_impact_stops_at_shared_design_and_decision(self):
        self.project()
        self.put("docs/requirements.md", "REQ-001 读取\nREQ-002 写入\nREQ-003 发送")
        self.put("docs/design.md",
                 "## ARCH-001 存储\n关联需求 REQ-001、REQ-002\n实现位置：storage.py\n"
                 "## ARCH-002 发送\n关联需求 REQ-003\n实现位置：send.py")
        self.put("docs/decisions/ADR-001.md", "# ADR-001 格式\n关联设计 ARCH-001、ARCH-002")
        self.put("send.py", "")
        result = self.run_cli("impact", "--id", "REQ-001")
        self.assertEqual(result["direct"], ["REQ-001"])
        self.assertEqual(result["related"], ["ADR-001", "ARCH-001"])
        self.assertEqual(result["files"]["ARCH-001"]["source"], ["storage.py"])
        for unrelated in ("REQ-002", "REQ-003", "ARCH-002", "send.py"):
            self.assertNotIn(unrelated, str(result))
        self.assertNotIn("truncated", result)
        self.run_cli("impact", "--id", "REQ-001", "--depth", "1", code=2)
        source = self.run_cli("impact", "--path", "storage.py")
        self.assertEqual(source["related"], ["ADR-001", "REQ-001", "REQ-002"])
        combined = self.run_cli("impact", "--id", "REQ-002", "--id", "REQ-003")
        self.assertEqual(combined["direct"], ["REQ-002", "REQ-003"])
        self.assertEqual(combined["related"], ["ADR-001", "ARCH-001", "ARCH-002"])

    # REQ-051、REQ-052、REQ-053
    def test_gaps_are_advisory(self):
        self.assertTrue(self.run_cli("check")["warnings"])
        self.put("docs/requirements.md", OUTLINE + "REQ-001 读取")
        self.put("docs/design.md", "## ARCH-001 存储")
        self.put("docs/decisions/ADR-001.md", "# ADR-001 编码")
        report = self.run_cli("check")
        self.assertEqual(report["errors"], [])
        self.assertCountEqual(report["warnings"], ["REQ-001 缺少设计关联",
                                                   "ARCH-001 缺少需求关联", "ARCH-001 未登记实现文件"])
        self.assertEqual(report["with_design"], 0)
        self.put("docs/design.md", "## ARCH-001 存储\n关联需求 REQ-001\n实现位置：missing.py")
        broken = self.run_cli("check", code=1)
        self.assertEqual(broken["errors"], ["ARCH-001 文件缺失 missing.py"])
        self.assertEqual(broken["warnings"], [])

    # REQ-113、REQ-114
    def test_cases_follow_declarations_and_leave_untested_requirements_valid(self):
        self.project()
        self.put("docs/requirements.md", OUTLINE + "REQ-001 读取\nREQ-002 写入\nREQ-003 关闭\n")
        self.put("docs/design.md", "## ARCH-001 存储\n关联需求 REQ-001、REQ-002、REQ-003\n"
                 "实现位置 storage.py\n")
        path = "tests/test_io.py"
        self.put(path, "raise RuntimeError('不得执行')\n"
                 "# REQ-001\n@parameterized([1, 2])\ndef test_read(): pass\n"
                 "# REQ-002\nasync def test_write(): pass\n"
                 "# 工程检查 模块加载\ndef test_import(): pass\n")
        before = self.snapshot()
        report = self.run_cli("check", "--consistency", "--cases", "tests")
        self.assertEqual(report["warnings"], [])
        self.assertEqual([case["line"] for case in report["cases"][path]], [4, 6, 8])
        by_id = self.run_cli("impact", "--id", "REQ-001", "--cases", path)
        self.assertEqual([c["title"] for c in by_id["cases"][path]], ["test_read"])
        self.assertNotIn("REQ-002", by_id["related"])
        self.assertEqual(by_id["files"]["ARCH-001"]["source"], ["storage.py"])
        by_path = self.run_cli("impact", "--path", path, "--cases", "tests")
        self.assertEqual(by_path["direct"], ["REQ-001", "REQ-002"])
        self.assertEqual(by_path["unmapped"], [])
        self.assertEqual(self.run_cli("impact", "--id", "REQ-003", "--cases", path)["cases"], {})
        self.assertEqual(self.snapshot(), before)

    # REQ-113
    def test_case_diagnostics_are_per_declaration(self):
        self.project()
        path = "tests/test_io.py"
        self.put(path, "# REQ-001\ndef test_ok(): pass\ndef test_missing(): pass\n"
                 "# REQ-999\ndef test_unknown(): pass\n# 工程检查\ndef test_empty(): pass\n")
        self.assertNotIn("cases", self.run_cli("check"))
        errors = self.run_cli("check", "--cases", path, code=1)["errors"]
        self.assertEqual(len(errors), 3)
        for line, name in [(3, "missing"), (5, "unknown"), (7, "empty")]:
            self.assertTrue(any(f"{path}#L{line}" in e and f"test_{name}" in e for e in errors))
        self.assertIn("REQ-999", str(errors))
        self.put(path, "# REQ-001\ndef test_ok(): pass\n")
        self.assertFalse(self.run_cli("check", "--cases", path)["errors"])

    # REQ-113、REQ-115、REQ-036
    def test_adapter_cases(self):
        self.project()
        path = "suite.ts"
        self.put(path, '// REQ-001\nit("read", run);\n')
        case = dict(title="read", line=2, tag="// REQ-001")
        data = json.dumps({path: [case]})
        result = self.run_cli("check", "--cases", "-", stdin=data)
        self.assertEqual(result["cases"][path][0]["requirements"], ["REQ-001"])
        self.put("cases.json", data)
        self.assertEqual(self.run_cli("check", "--cases", "cases.json"), result)
        for bad in [{}, {"../escape.ts": [case]}, {path: [case, case]},
                    {path: [{**case, "line": 3}]}, {path: [{**case, "tag": 3}]}]:
            self.run_cli("check", "--cases", "-", stdin=json.dumps(bad), code=2)
        self.run_cli("check", "--cases", "-", "--facts", "-", "--consistency", code=2)

    # REQ-056、REQ-057
    @unittest.skipUnless(shutil.which("git"), "缺少 Git")
    def test_git_diff_in_subdirectory(self):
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
        for invalid in ("", " ", "unknown-revision"):
            self.run_cli("impact", "--base", invalid, code=2)
