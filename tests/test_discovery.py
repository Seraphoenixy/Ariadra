"""在临时项目中验证文档、编号和实现路径的关联。"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


CLI = Path(__file__).resolve().parents[1] / "skills/ariadra/scripts/ariadra.py"


OUTLINE = ("本项目有 1 个软件配置项，存储组件。\n## 存储组件\n"
           "### 功能需求\n#### 记录管理\n##### 读写\n")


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
        self.put("docs/SRS.md", OUTLINE + "REQ-012　默认值\n- **REQ-013**：边界值\n")
        self.put("docs/SAD.md", "# 架构\n### 存储\n关联需求：REQ-012、REQ-013\n"
                 "实现位置：[写入](../src/写入.py#encode)\n见 [ADR-002](decisions/ADR-002.md)。")
        self.put("docs/decisions/ADR-002.md", "# ADR-002 文件格式\n见[存储](../SAD.md#存储)")
        self.put("src/写入.py", "pass")

    # REQ-033
    def test_no_config_no_dependencies(self):
        self.notes()
        self.assertEqual(self.cli("check"), {"errors": [], "warnings": [], "requirements": 2,
                                             "with_design": 2,
                                             "items": ["存储组件"], "pending": [], "in_scope": 2})
        self.assertEqual(self.cli("next-id", "REQ")["id"], "REQ-014")
        self.assertEqual(self.cli("next-id", "ARCH")["id"], "ARCH-001")
        self.assertEqual(self.cli("next-id", "ADR")["id"], "ADR-003")
        data = self.cli("impact", "--id", "REQ-012")
        self.assertEqual(len({tuple(sorted(x.items())) for x in data["evidence"]}),
                         len(data["evidence"]))
        self.assertFalse((self.root / ".ariadra").exists())

    # REQ-033
    def test_default_design_paths_and_legacy_projects(self):
        self.put("requirements.md", OUTLINE + "REQ-001 存储组件应写入。")
        self.put("storage.py", "pass")
        table = ("| 模块 | 主要功能 | 对应需求 | 实现入口 |\n|---|---|---|---|\n"
                 "| 写入 | 保存 | REQ-001 | `storage.py` |")
        for path in ("design.md", "docs/design.md", "docs/design/02-总体设计.md",
                     "architecture.md", "docs/architecture/02-总体设计.md"):
            with self.subTest(path=path):
                source = self.put(path, table)
                hit = self.cli("impact", "--path", "storage.py")
                self.assertEqual(hit["direct"], [path + "#写入"])
                self.assertEqual(hit["related"], ["REQ-001"])
                source.unlink()

    # REQ-044、REQ-045
    def test_reverse_paths_and_unnumbered_design(self):
        self.notes()
        hit = self.cli("impact", "--path", "src/写入.py")
        self.assertEqual(hit["direct"], ["docs/SAD.md#存储"])
        self.assertEqual(hit["related"], ["ADR-002", "REQ-012", "REQ-013"])
        src = self.cli("impact", "--id", "REQ-012")
        self.assertEqual(src["related"], ["ADR-002", "docs/SAD.md#存储"])
        self.assertNotIn("REQ-013", str(src))
        self.assertEqual(src["locations"]["REQ-012"], "docs/SRS.md:6")
        self.assertIn("src/写入.py", str(src["evidence"]))

    # REQ-044
    def test_distinct_sections(self):
        self.put("docs/SRS.md", OUTLINE + "##### REQ-001 写入\n##### REQ-002 读取")
        self.put("docs/SAD.md", "## ARCH-001 写入\n关联需求 REQ-001\n实现位置：src/w.py\n"
                 "## ARCH-004 读取\n关联需求 REQ-002\n实现位置：src/r.py")
        for name in ("w", "r"):
            self.put("src/" + name + ".py", "pass")
        self.cli("check")
        self.assertEqual(self.cli("next-id", "ARCH")["id"], "ARCH-005")
        self.assertEqual(self.cli("impact", "--path", "src/r.py")["related"], ["REQ-002"])
        self.assertEqual(self.cli("impact", "--path", "src/w.py")["related"], ["REQ-001"])

    # REQ-088
    def test_module_rows_expand_only_the_linked_chapter(self):
        self.put("docs/SRS.md", OUTLINE + "REQ-001 存储组件应写入。\n"
                 "###### 写入边界\nREQ-002 存储组件应拒绝空值。\n"
                 "##### 查询\nREQ-003 存储组件应读取。\n"
                 "##### 查询\nREQ-004 存储组件应计数。\n")
        self.put("docs/design.md",
                 "# 存储设计\n| 模块 | 主要功能 | 实现入口 | 对应需求 |\n"
                 "| --- | --- | --- | --- |\n"
                 "| 写入 | 处理 REQ-003 的输入格式 | [写入](../w.py) | [读写](SRS.md#读写)、REQ-002 |\n"
                 "| ARCH-004 查询 | 检索 | `r.py` | [查询](SRS.md#查询)、[计数](SRS.md#查询-1) |\n"
                 "## ARCH-004 查询\n\n正文\n")
        self.put("w.py", "pass")
        self.put("r.py", "pass")
        left = self.cli("impact", "--path", "w.py")
        self.assertEqual(left["direct"], ["docs/design.md#写入"])
        self.assertEqual(left["related"], ["REQ-001", "REQ-002"])
        evidence = [e for e in left["evidence"] if e["field"] == "links"]
        self.assertEqual([e["location"] for e in evidence], ["docs/design.md:4"] * 2)
        right = self.cli("impact", "--path", "r.py")
        self.assertEqual(right["direct"], ["ARCH-004"])
        self.assertEqual(right["related"], ["REQ-003", "REQ-004"])
        self.assertEqual(self.cli("next-id", "ARCH"), {"id": "ARCH-005"})

    # REQ-073、REQ-088
    def test_module_chapter_includes_only_valid_applicable_requirements(self):
        self.put("docs/SRS.md", OUTLINE.replace("1 个软件配置项，存储组件", "2 个软件配置项，存储组件、移动端")
                 + "REQ-001 存储组件应写入。\nREQ-002 存储组件应读取。\n"
                 "## 移动端\n### 功能需求\n#### 移动操作\n##### 浏览\n适用条款 REQ-002。\n")
        self.put("docs/design.md", "| 模块 | 功能 | 对应需求 | 实现入口 |\n|---|---|---|---|\n"
                 "| 手机 | 读 | [浏览](SRS.md#移动操作) | mobile.py |\n"
                 "| 存储 | 读写 | [读写](SRS.md#读写) | store.py |\n")
        self.put("mobile.py", "pass")
        self.put("store.py", "pass")
        self.assertEqual(self.cli("impact", "--path", "mobile.py")["related"], ["REQ-002"])
        self.assertEqual(self.cli("check")["with_design"], 2)

    # REQ-088
    def test_module_invalid_chapter_does_not_fall_back_to_sole_requirement(self):
        self.put("docs/SRS.md", OUTLINE + "REQ-001 存储组件应写入。")
        header = "| 模块 | 主要功能 | 实现入口 | 对应需求 |\n|---|---|---|---|\n"
        self.put("docs/SAD.md", header + "| 写入 | 写入数据 | w.py | [读取](SRS.md#不存在) |\n")
        self.put("w.py", "pass")
        report = self.cli("check", code=1)
        self.assertIn("docs/SAD.md:3 未找到有效需求章节", str(report["errors"]))
        self.assertEqual(report["with_design"], 0)
        self.put("docs/SAD.md", header + "| 写入 | 写入数据 | w.py | [写入](../../outside.md#读写) |\n")
        self.assertIn("链接超出项目", self.cli("check", code=2))

    # REQ-038、REQ-088
    def test_module_examples_and_other_tables_are_not_definitions(self):
        table = "| 模块 | 功能 | 对应需求 |\n|---|---|---|\n| 示例 | 写入 | REQ-999 |"
        self.put("docs/SRS.md", OUTLINE + "REQ-001 存储组件应写入。\n" + table.replace("REQ-999", "REQ-001"))
        self.put("docs/SAD.md", "```markdown\n" + table + "\n```")
        report = self.cli("check")
        self.assertEqual(report["with_design"], 0)
        self.assertFalse(report["errors"])
        self.put("docs/SRS.md", OUTLINE + "REQ-001 存储组件应写入。\n" + table)
        errors = self.cli("check", code=1)["errors"]
        self.assertEqual(errors, ["docs/SRS.md:9 REQ-001 引用不存在 REQ-999"])

    # REQ-088
    def test_module_names_are_scoped_to_their_layer(self):
        self.put("docs/SRS.md", OUTLINE + "REQ-001 存储组件应写入。\nREQ-002 存储组件应读取。")
        header = "| 所属层 | 模块 | 主要功能 | 实现入口 | 对应需求 |\n|---|---|---|---|---|\n"
        rows = ("| 接入层 | 记录 | 写 | w.py | REQ-001 |\n"
                "| 存储层 | 记录 | 读 | r.py | REQ-002 |\n")
        self.put("w.py", "pass")
        self.put("r.py", "pass")
        self.put("docs/SAD.md", header + rows)
        for layer, path, req in (("接入层", "w.py", "REQ-001"), ("存储层", "r.py", "REQ-002")):
            hit = self.cli("impact", "--path", path)
            self.assertEqual(hit["direct"], [f"docs/SAD.md#{layer}/记录"])
            self.assertEqual(hit["related"], [req])
        for layer, error in (("", "缺少所属层"), ("接入层", "模块重复")):
            self.put("docs/SAD.md", header + rows.replace("存储层", layer))
            self.assertIn("docs/SAD.md:4 " + ("模块表" if not layer else "") + error,
                          self.cli("check", code=2))

    # REQ-096
    def test_logical_module_requires_no_source_mapping(self):
        self.put("docs/requirements.md", OUTLINE + "REQ-001 软件应返回记录。")
        modules = ("| 所属层 | 模块 | 主要职责 | 协作边界 | 对应需求 |\n|---|---|---|---|---|\n"
                   "| 应用层 | 读取 | 判断范围 | 向调用端返回记录 | REQ-001 |\n")
        path = "docs/design.md"
        self.put(path, modules)
        report = self.cli("check", "--consistency")
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["with_design"], 1)
        self.put("read.py", "pass")
        self.put(path, modules + "\n## 项目结构\n```text\nread.py 读取记录\n```\n")
        hit = self.cli("impact", "--path", "read.py")
        self.assertEqual(hit["unmapped"], ["read.py"])
        self.assertEqual(self.cli("impact", "--id", "REQ-001")["related"],
                         [path + "#应用层/读取"])
        self.put(path, modules.replace("向调用端返回记录", ""))
        self.assertIn("协作边界", self.cli("check", code=2))

    # REQ-088
    def test_module_table_requires_distinct_modules_and_complete_rows(self):
        header = "| 模块 | 功能 | 对应需求 |\n|---|---|---|\n"
        for rows, message in (("| 存储 | 查询 |", "列数"),
                              ("| 存储 | | REQ-001 |", "功能"),
                              ("| 存储 | 写 | REQ-001 |\n| 存储 | 读 | REQ-002 |", "模块重复")):
            with self.subTest(rows=rows):
                self.put("docs/design.md", header + rows)
                self.assertIn(message, self.cli("check", code=2))

    # REQ-098
    def test_dataflow_uses_module_identifiers_and_annotated_transfers(self):
        self.put("docs/requirements.md", OUTLINE + "REQ-001 存储组件应返回内容。")
        path = "docs/design.md"
        table = """| 所属层 | 模块 | 主要职责 | 对应需求 |
|---|---|---|---|
| 应用层 | 查询模块 | 选择 | REQ-001 |
| 存储层 | 读取模块 | 读取 | REQ-001 |
"""
        tree = """```mermaid
flowchart LR
%% ariadra:decomposition
App["应用层"] --> Query["查询模块"]
Data["存储层"] --> Read["读取模块"]
```
"""
        flow = """```mermaid
flowchart TB
%% ariadra:dataflow
Client("外部客户端") -->|条件| Query["查询模块"]
Query -->|笔记 ID| Read["读取模块"]
Database[("数据库")] -->|原始记录| Read
Read -->|正文| Query
```
"""
        args = ("check", "--consistency")
        for prefix in (table, table + tree):
            self.put(path, prefix + flow)
            self.assertEqual(self.cli(*args)["consistency"]["diagrams"]["dataflow"], 1)
        for old, new, issue in [
            ('Read["读取模块"]', 'Read["读取"]', '末级模块全称'),
            ('Read["读取模块"]', 'Read["查询模块"]', '标识或名称不一致'),
            ('|笔记 ID|', '| |', '标注数据内容'),
            ('|正文| Query', '|正文| Unknown', '未定义节点'),
            ('Client("外部客户端")', 'Client("查询模块")', '必须使用矩形'),
            ('|正文| Query', '|正文| Query["读取模块"]', '声明不一致'),
        ]:
            with self.subTest(issue=issue):
                self.put(path, table + tree + flow.replace(old, new))
                self.assertIn(issue, str(self.cli(*args, code=1)["errors"]))

    # REQ-098
    def test_module_graphs_compare_paths_and_collaboration(self):
        self.put("docs/requirements.md", OUTLINE + "REQ-001 存储组件应返回内容。")
        path = "docs/design/02-总体设计.md"
        doc = """| 所属层 | 一级模块 | 二级模块 | 主要职责 | 对应需求 |
|---|---|---|---|---|
| 应用层 | 读写 | 查询 | 选择 | REQ-001 |
| 存储层 | 数据 | 查询 | 读取 | REQ-001 |

```mermaid
flowchart LR
%% ariadra:overview
A["应用层"] --> B["读写"]
C["存储层"] --> D["数据"]
```
```mermaid
flowchart LR
%% ariadra:decomposition
A["应用层"] --> B["读写"]
B --> X["查询"]
C["存储层"] --> D["数据"]
D --> Y["查询"]
```
```mermaid
flowchart TD
%% ariadra:collaboration
X["查询"] -->|条件| Y["查询"]
```
"""
        self.put(path, doc)
        args = ("check", "--consistency", "--module-graphs")
        result = self.cli(*args)
        self.assertEqual(result["consistency"]["diagrams"],
                         {"overview": 1, "decomposition": 1, "collaboration": 1})
        self.assertIn(path+"#应用层/读写/查询",self.cli("impact","--id","REQ-001")["related"])
        for old, new, issue in [
            ('D --> Y["查询"]', '', '遗漏'),
            ('D --> Y', 'B --> Y', '重复分解'),
            ('D --> Y', 'A --> Y', '没有此归属'),
            ('B --> X', 'Z --> X', '未定义节点'),
            ('|条件| Y', '|条件| Z', '未定义模块'),
            ('|条件| Y["查询"]', '|条件| Y["读取"]', '名称不一致'),
            ('|条件|', '', '缺少交接内容'),
            ('ariadra:overview', 'other', '缺少模块图'),
            ('B --> X["查询"]', 'B --> X["查询"]\nX --> B', '重复归属'),
            ('B --> X["查询"]', 'B --> X["查询"]\nX --> A', '成环'),
        ]:
            with self.subTest(issue=issue):
                self.put(path, doc.replace(old, new))
                errors = self.cli(*args, code=1)["errors"]
                self.assertIn(issue, str(errors))
                self.assertIn(path, str(errors))

    # REQ-098
    def test_overview_groups_define_layer_membership(self):
        self.put("docs/requirements.md", OUTLINE + "REQ-001 存储组件应返回内容。")
        path = "docs/design.md"
        doc = """| 所属层 | 模块 | 主要职责 | 对应需求 |
|---|---|---|---|
| 应用层 | 读写 | 保存 | REQ-001 |
| 应用层 | 查询 | 检索 | REQ-001 |
| 存储层 | 数据 | 读取 | REQ-001 |

```mermaid
flowchart TB
%% ariadra:overview
subgraph App["应用层"]
  direction TB
  Write["读写"]
  Query["查询"]
  Write ~~~ Query
end
subgraph Storage["存储层"]
  Data["数据"]
end
App ~~~ Storage
```
```mermaid
flowchart LR
%% ariadra:decomposition
App["应用层"] --> Write["读写"]
App --> Query["查询"]
Storage["存储层"] --> Data["数据"]
```
"""
        self.put(path, doc)
        args = ("check", "--consistency")
        self.assertEqual(self.cli(*args)["consistency"]["diagrams"],
                         {"overview": 1, "decomposition": 1})
        for old, new, issue in [
            ('  Query["查询"]\n  Write ~~~ Query', '', '遗漏'),
            ('Data["数据"]', 'Data["读写"]', '没有此归属'),
            ('Data["数据"]', 'Write["读写"]', '节点重复'),
            ('Data["数据"]', '', '空分组'),
            ('Write ~~~ Query', 'Write ~~~ Data', '排版连线'),
            ('App ~~~ Storage', 'App --> Storage', '逐行声明'),
            ('end\nApp ~~~ Storage', '', '未关闭'),
            ('end\nsubgraph Storage', 'subgraph Storage', '不能嵌套'),
        ]:
            with self.subTest(issue=issue):
                self.put(path, doc.replace(old, new, 1))
                errors = str(self.cli(*args, code=1)["errors"])
                self.assertIn(issue, errors)
                self.assertIn(path, errors)

    # REQ-098
    def test_small_project_can_use_only_decomposition(self):
        self.put("docs/requirements.md", OUTLINE + "REQ-001 软件应返回结果。")
        self.put("docs/design.md",
                 "| 所属层 | 模块 | 主要职责 | 对应需求 |\n|---|---|---|---|\n"
                 "| 应用层 | 查询 | 读 | REQ-001 |\n"
                 '```mermaid\nflowchart LR\n%% ariadra:decomposition\nA["应用层"] --> B["查询"]\n```\n'
                 "```mermaid\nsequenceDiagram\nA->>B: 消息\n```\n"
                 "```markdown\n~~~mermaid\n%% ariadra:overview\n~~~\n```")
        self.assertEqual(self.cli("check", "--consistency")["consistency"]["diagrams"],
                         {"decomposition": 1})
        self.assertIn("缺少模块图", str(self.cli("check", "--consistency", "--module-graphs", code=1)))

    # REQ-033
    def test_only_documents_define_relationships(self):
        self.notes()
        before = self.cli("check")
        self.put("src/unrelated.py", "# REQ-999\ndef invalid(:\n")
        self.assertEqual(self.cli("check"), before)
        result = self.cli("impact", "--path", "src/unrelated.py")
        self.assertEqual(result["direct"], [])
        self.assertEqual(result["unmapped"], ["src/unrelated.py"])

    # REQ-004
    def test_impact_scopes_diagnostics_but_check_reports_all(self):
        self.notes()
        self.put("docs/other.md", OUTLINE.replace("存储组件", "附加组件") + "REQ-015 保存\n参见[说明](missing.md)和 ARCH-999")
        self.assertEqual(self.cli("impact", "--id", "REQ-012")["missing_inputs"], [])
        other = self.cli("impact", "--id", "REQ-015")["missing_inputs"]
        self.assertIn("missing.md", str(other))
        self.assertIn("ARCH-999", str(other))
        report = self.cli("check", code=1)["errors"]
        self.assertTrue(any("反向引用" in error for error in report))
        self.assertCountEqual([error for error in report if "反向引用" not in error], other)

    # REQ-035
    def test_no_sample_or_nested_project(self):
        self.notes()
        self.put("docs/sample.md", "~~~~markdown\nREQ-900 示例\n~~~text\n~~~\n~~~~\n"
                 "<!--\nREQ-901 注释\n-->\n> REQ-902 引用\n    REQ-903 缩进\n")
        self.put("docs/other/.ariadra/config.json", "{}")
        self.put("docs/other/requirements.md", "REQ-999 子项目")
        self.put("docs/vendor/requirements.md", "REQ-999 依赖")
        self.put("docs/nested/.git/HEAD", "ref: refs/heads/main")
        self.put("docs/nested/requirements.md", "REQ-999 嵌套仓库")
        self.assertEqual(self.cli("next-id", "REQ")["id"], "REQ-014")
        self.cli("check")

    # REQ-040
    def test_duplicate_reports_both_locations(self):
        self.notes()
        self.put("docs/other.md", "REQ-012 冲突")
        error = self.cli("check", code=2)
        self.assertIn("docs/SRS.md:6", error)
        self.assertIn("docs/other.md:1", error)

    # REQ-041
    def test_refs_do_not_create_records(self):
        self.notes()
        self.put("docs/extra.md", "## ARCH-020 其他\n关联需求 REQ-999\n实现位置：src/missing.py")
        report = self.cli("check", code=1)
        self.assertIn("docs/extra.md:2", str(report["errors"]))
        self.assertIn("src/missing.py", str(report["errors"]))
        self.assertEqual(self.cli("next-id", "REQ")["id"], "REQ-014")

    # REQ-034
    def test_custom_scope(self):
        self.put(".ariadra/config.json", json.dumps({
            "documents": ["spec"], "instructions": ["rules.md"]}))
        self.put("rules.md", "# 项目约束")
        self.put("docs/ignored.md", "REQ-040 不在扫描范围内")
        self.put("spec/s.md", OUTLINE + "REQ-002 导出\nREQ-003 新增条款")
        self.put("spec/mod.md", "## ARCH-003 存储\n关联需求 REQ-002、REQ-003\n实现位置：codec.py")
        self.put("codec.py", "")
        self.cli("check")
        hit = self.cli("impact", "--id", "REQ-002", "--path", "rules.md")
        self.assertEqual(hit["files"]["ARCH-003"]["source"], ["codec.py"])
        self.assertEqual(hit["project_rules"], ["rules.md"])
        self.assertEqual(self.cli("next-id", "REQ")["id"], "REQ-004")

    # REQ-094
    def test_requirements_index_and_item_chapters(self):
        self.put(".ariadra/config.json", json.dumps({"documents": ["docs/requirements",
                                                                  "docs/design"]}))
        self.put("docs/requirements/requirements.md",
                 "2 个软件配置项\n[存储组件](01.md) · [移动端](02.md)\n[读写](01.md#读写)")
        self.put("docs/requirements/01.md",
                 "# [需求](requirements.md)\n" + OUTLINE.split("\n", 1)[1] + "REQ-001 软件应返回记录。")
        mobile = "docs/requirements/02.md"
        self.put(mobile, "# [需求](requirements.md)\n## 2 移动端\n### 功能需求\n"
                 "#### 记录\n##### 查询\n适用条款 [读写](01.md#读写)（REQ-001）。")
        self.put("docs/design/02-总体设计.md",
                 "| 模块 | 功能 | 实现入口 | 对应需求 |\n| --- | --- | --- | --- |\n"
                 "| 查询 | 取记录 | `query.py` | [移动查询](../requirements/02.md#查询) |")
        self.put("query.py", "")
        report = self.cli("check", "--item", "存储组件", "--item", "移动端")
        self.assertEqual(report["items"], ["存储组件", "移动端"])
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["with_design"], 1)
        self.assertEqual(self.cli("impact", "--path", mobile)["direct"], ["REQ-001"])
        self.assertEqual(self.cli("next-id", "REQ")["id"], "REQ-002")

    # REQ-094
    def test_requirements_index_checks_members_and_scope(self):
        index = "docs/requirements/requirements.md"
        item = "docs/requirements/01.md"
        entry = "1 个软件配置项\n[存储组件](01.md)"
        self.put(index, entry)
        self.assertIn(item, str(self.cli("check", code=1)["errors"]))
        self.assertIn(item, self.cli("next-id", "REQ", code=2))
        body = OUTLINE.split("\n", 1)[1] + "REQ-001 软件应返回记录。"
        self.put(item, body)
        self.assertIn("返回需求总入口", str(self.cli("check", code=1)["errors"]))
        self.put(item, "[需求](requirements.md)\n" + body)
        for changed, diagnostic in ((entry.replace("1 个", "2 个"), "数量"),
                                    (entry.replace("存储组件", "读写器"), "存储组件"),
                                    ("1 个软件配置项 存储组件", "链接到分册"),
                                    (entry + "\nREQ-002 软件应导出。", "总入口中的条款")):
            with self.subTest(changed=changed):
                self.put(index, changed)
                self.assertIn(diagnostic, str(self.cli("check", code=1)["errors"]))
        self.put(index, entry)
        self.put(item, "[需求](requirements.md)\n" + body + "\n## 移动端\n### 功能需求\n"
                 "#### 记录\n##### 查询\n适用条款 REQ-001")
        self.assertIn("一个配置项", str(self.cli("check", code=1)["errors"]))
        self.put(".ariadra/config.json", json.dumps({"documents": [index]}))
        self.assertIn("未纳入扫描", str(self.cli("check", code=1)["errors"]))

    # REQ-043
    def test_missing_scopes_cannot_reissue_ids(self):
        self.put(".ariadra/config.json", '{"documents":["docs/requirements"]}')
        self.put("docs/requirements/core.md", "REQ-005 功能")
        self.assertEqual(self.cli("next-id", "REQ")["id"], "REQ-006")
        (self.root / "docs/requirements").rename(self.root / "docs/moved")
        self.assertIn("docs/requirements", self.cli("next-id", "REQ", code=2))

    # REQ-036
    def test_bad_link_diagnostics(self):
        self.notes()
        self.put("docs/bad.md", "## ARCH-005 越界\n[文件](../../outside.py)")
        self.cli("check", code=2)
        self.assertFalse((self.root / ".ariadra").exists())

    # REQ-045
    def test_explicit_paths_and_links_with_spaces(self):
        self.put("docs/requirements.md", OUTLINE + "REQ-001 读取\n")
        self.put("docs/design.md", "## ARCH-001 读取\n关联需求 REQ-001\n"
                 "实现位置：`src/read data.py`、[结果](<../src/read result.py>)")
        for name in ("src/read data.py", "src/read result.py"):
            self.put(name, "")
        self.cli("check")
        files = self.cli("impact", "--id", "REQ-001")["files"]["ARCH-001"]
        self.assertCountEqual(files["source"], ["src/read data.py", "src/read result.py"])

    # REQ-088、REQ-045
    def test_module_key_and_extensionless_source(self):
        self.put("docs/requirements.md", OUTLINE + "REQ-001 读取\n")
        self.put("docs/design.md", "## `reader` 模块\n关联需求 REQ-001\n"
                 "实现位置：`Makefile`\n")
        self.put("Makefile", "")
        self.cli("check")
        hit = self.cli("impact", "--path", "Makefile")
        self.assertEqual(hit["direct"], ["docs/design.md#reader 模块"])
        self.assertEqual(hit["related"], ["REQ-001"])

    # REQ-073
    def test_cross_item_reference_is_not_a_dependency_of_previous_clause(self):
        self.put("docs/base.md", "1 个软件配置项，服务端。\n## 服务端\n### 功能需求\n"
                 "#### 记录\n##### 获取\nREQ-001 软件应返回记录。")
        prefix = "1 个软件配置项，移动端。\n## 移动端\n### 功能需求\n#### 记录\n##### 获取\n"
        self.put("docs/mobile.md", prefix + "适用条款 REQ-001\n")
        report = self.cli("check", "--item", "服务端", "--item", "移动端")
        self.assertEqual(report["requirements"], 1)
        hit = self.cli("impact", "--path", "docs/mobile.md")
        self.assertEqual(hit["direct"], ["REQ-001"])
        self.assertIn("docs/mobile.md:6", str(hit["evidence"]))
        self.put("docs/mobile.md", prefix + "REQ-002 软件应显示菜单。\n"
                 "适用条款 [数据](base.md#记录)（REQ-001）。菜单见 REQ-002。\n")
        self.cli("check")
        self.assertEqual(self.cli("impact", "--id", "REQ-002")["related"], [])
        self.assertFalse(any(e["field"] == "applicability"
                             for e in self.cli("impact", "--id", "REQ-002")["evidence"]))
        self.put("docs/mobile.md", prefix + "适用条款 REQ-999\n")
        self.assertIn("REQ-999", str(self.cli("check", code=1)["errors"]))
        self.assertIn("REQ-999", str(self.cli("impact", "--path", "docs/mobile.md")["missing_inputs"]))

    # REQ-073
    def test_partial_clauses_do_not_create_cross_item_links(self):
        self.put("docs/base.md", OUTLINE + "REQ-001 软件应显示设置页。\n")
        prefix = OUTLINE.replace("存储组件", "移动端") + "REQ-002 移动端应显示站点地址。\n"
        for scope in ("REQ-001 中的共用行和移动端行", "REQ-001，仅适用站点地址",
                      "REQ-001 的第 2 行", "REQ-001，除迁移外", "REQ-001。仅适用第 1 行"):
            with self.subTest(scope=scope):
                self.put("docs/mobile.md", prefix + "适用条款 [设置页](base.md)（" + scope + "）。")
                errors = self.cli("check", code=1)["errors"]
                self.assertTrue(any("本端独立编写" in e for e in errors), errors)
                hit = self.cli("impact", "--id", "REQ-001")
                self.assertFalse(any(e["field"] == "applicability" for e in hit["evidence"]))

    # REQ-036
    def test_windows_absolute_links_are_not_external_urls(self):
        for target in ("C:/outside/file.py", "C:\\outside\\file.py", "/outside/file.py"):
            with self.subTest(target=target):
                self.put("docs/SAD.md", "## ARCH-001 编码\n实现位置：[文件](" + target + ")")
                self.assertIn(target, self.cli("check", code=2))
        self.put("docs/SAD.md", "## ARCH-001 编码\n[外部说明](https://example.org/a.py)")
        self.cli("check")
