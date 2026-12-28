"""从独立发行目录和框架原件验证自身接入。"""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/ariadra"
OPERATIONS = {"init", "change", "review"}


def run(skill, root, *args):
    result = subprocess.run(
        [sys.executable, "-B", "-S", str(skill / "scripts/ariadra.py"), "--root", str(root), *args],
        cwd=root, capture_output=True, encoding="utf-8",
    )
    if result.returncode:
        raise AssertionError(result.stderr + result.stdout)
    return json.loads(result.stdout)


def links(path):
    # 指南中围栏内的相对链接属于示例项目，由提取样例的集成测试核对。
    text = path.read_text(encoding="utf-8")
    prose = re.sub(r"^(```+|~~~+)[^\n]*\n.*?^\1[ \t]*$", "", text, flags=re.M | re.S)
    for target in re.findall(r"\]\(([^)]+)\)", prose):
        if not target.startswith(("https://", "http://", "#")):
            yield (path.parent / target.split("#")[0]).resolve()


def workflow_links(path):
    return re.findall(r"\[`([a-z]+)`\]\((?:skills/ariadra/)?workflows/([^)]+)\)",
                      path.read_text(encoding="utf-8"))


class ProjectIntegration(unittest.TestCase):
    # REQ-001
    def test_portable_skill(self):
        with TemporaryDirectory() as folder:
            installed = Path(folder).resolve() / "installed" / "ariadra"
            shutil.copytree(SKILL, installed, ignore=shutil.ignore_patterns("__pycache__"))
            routes = set(links(installed / "SKILL.md"))
            self.assertSetEqual({p.name for p in (installed / "workflows").glob("*.md")},
                                {f"{name}.md" for name in OPERATIONS})
            self.assertCountEqual(workflow_links(installed / "SKILL.md"),
                                  [(name, f"{name}.md") for name in OPERATIONS])
            for name in ("requirements", "design", "decisions", "verification",
                         "agent-instructions", "tools", "project-checks"):
                self.assertIn(installed / "references" / f"{name}.md", routes)
            for source in installed.rglob("*.md"):
                for target in links(source):
                    self.assertTrue(target.is_relative_to(installed) and target.exists(),
                                    (source, target))
            project = Path(folder) / "app"
            project.mkdir()
            self.assertEqual(run(installed, project, "next-id", "REQ"), {"id": "REQ-001"})
            self.assertEqual(list(project.iterdir()), [])
            self.assertFalse((installed / ".ariadra").exists())

    # REQ-009、REQ-116
    def test_natural_document_requests(self):
        entry = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        description = re.search(r"^description: (.+)$", entry, re.M).group(1)
        for phrase in ("重写需求", "编写设计", "整理项目文档", "无需点名"):
            self.assertIn(phrase, description)
        routes = dict(re.findall(r"^\| (.+?) \| `(init|change|review|skip)` \|", entry, re.M))
        for request, expected in [
            ("为本项目重写需求和设计文档", "init"),
            ("编写设计说明，只有文档可以改", "init"),
            ("按已确认变更同步设计", "change"),
            ("比较已有需求与设计的差异", "review"),
            ("整理项目文档的标点", "skip"),
        ]:
            with self.subTest(request=request):
                self.assertEqual(routes.get(request), expected)

    # REQ-117、REQ-118
    def test_delivery_and_local_contract(self):
        for op in OPERATIONS:
            refs = set(links(SKILL / "workflows" / (op + ".md")))
            self.assertIn(SKILL / "references/agent-instructions.md", refs)
        policy = (SKILL / "references/agent-instructions.md").read_text(encoding="utf-8")
        for term in ("交付核对", "分册", "数据流图", "控制流图", "反例",
                     "未接入", "不得报告完整交付", "只读"):
            self.assertIn(term, policy)
        for req in ("REQ-116", "REQ-117", "REQ-118"):
            self.assertIn("ARCH-001", run(SKILL, ROOT, "impact", "--id", req)["related"])

    # REQ-111
    def test_practice_feedback_requires_user_confirmation(self):
        entry = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        rule = entry.split("## 实践经验的确认\n", 1)[1].split("\n## ", 1)[0]
        for operation in OPERATIONS:
            self.assertIn(f"`{operation}`", rule)
        self.assertIn("必须在本次任务结束前向用户询问是否将其沉淀为 Ariadra 通用能力", rule)
        self.assertIn("只有用户明确同意后", rule)
        self.assertIn("未获同意或尚未回复时，继续完成已授权的项目工作", rule)
        self.assertIn("ARCH-001", run(SKILL, ROOT, "impact", "--id", "REQ-111")["related"])

    # REQ-011、REQ-105、REQ-107、REQ-108、REQ-112
    def test_default_workflow_obligations_and_scope(self):
        entry = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("单独指定 `$ariadra init` 即包含建立和验证检查", entry)
        cases = {
            "init": ("ARCH-010", ("REQ-105", "REQ-106"),
                     ("默认建立一致性检查", "重复初始化", "尚无实现", "只写文档", "已有 CI")),
            "change": ("ARCH-007", ("REQ-107",),
                       ("自动维护一致性检查", "首批实现", "改名和删除", "保留原判据")),
            "review": ("ARCH-011", ("REQ-108",),
                       ("只读检查覆盖情况", "排除项", "未覆盖", "未执行", "不创建脚本")),
        }
        for operation, (design, requirements, phrases) in cases.items():
            with self.subTest(operation=operation):
                path = SKILL / "workflows" / f"{operation}.md"
                workflow = path.read_text(encoding="utf-8")
                self.assertIn(SKILL / "references/project-checks.md", links(path))
                self.assertIn("verification.md#用例追溯", workflow)
                self.assertIn("project-checks.md#持久化配置的实际读写路径", workflow)
                for phrase in phrases:
                    self.assertIn(phrase, workflow)
                for key in requirements:
                    self.assertIn(design, run(SKILL, ROOT, "impact", "--id", key)["related"])
        for key in ("REQ-109", "REQ-110", "REQ-112"):
            related = run(SKILL, ROOT, "impact", "--id", key)["related"]
            self.assertTrue({case[0] for case in cases.values()}.issubset(related), related)

    # REQ-103、REQ-104、REQ-106
    def test_check_lifecycle_in_an_isolated_project(self):
        with TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            installed = base / "installed skill"
            shutil.copytree(SKILL, installed, ignore=shutil.ignore_patterns("__pycache__"))
            root = base / "project"
            docs = root / "docs"
            docs.mkdir(parents=True)
            req = docs / "requirements.md"
            design = docs / "design.md"
            req.write_text("本项目有 1 个软件配置项，即存储组件。\n## 存储组件\n"
                           "### 功能需求\n#### 存储\n##### 读取\nREQ-001 存储组件应读取文件。\n",
                           encoding="utf-8")

            def snapshot():
                return {p.relative_to(root): p.read_bytes() if p.is_file() else None
                        for p in root.rglob("*")}

            # init 初期只有需求，普通检查保留未覆盖提示。
            basic = run(installed, root, "check")
            self.assertEqual(basic["errors"], [])
            self.assertEqual(basic["with_design"], 0)
            self.assertIn("REQ-001", str(basic["warnings"]))

            # 首批实现到位后建立必查范围，重复执行保留原件。
            (root / "src").mkdir()
            (root / "src/read.py").write_text("def read(path): return path.read_bytes()\n",
                                              encoding="utf-8")
            design.write_text("## 读取\n关联需求 REQ-001\n实现位置 src/read.py\n", encoding="utf-8")
            config = root / ".ariadra/config.json"
            config.parent.mkdir()
            rules = {"items": ["存储组件"], "coverage": {"sources": [
                {"root": "src", "include": ["*.py"], "document": "docs/design.md"}]}}
            config.write_text(json.dumps(rules), encoding="utf-8")
            before = snapshot()
            for _ in range(2):
                checked = run(installed, root, "check", "--consistency")
                self.assertEqual(checked["consistency"]["coverage"]["files"], 1)
            self.assertEqual(before, snapshot())

            # review 从实际入口识别未纳入扫描的文件，即使原有命令仍然通过。
            (root / "plugins").mkdir()
            added = "plugins/write.py"
            (root / added).write_text("def write(path, data): return path.write_bytes(data)\n",
                                      encoding="utf-8")
            before = snapshot()
            self.assertEqual(run(installed, root, "check", "--consistency")["errors"], [])
            paths = [p.relative_to(root).as_posix() for p in root.rglob("*.py")]
            report = run(installed, root, "impact", *(a for p in paths for a in ("--path", p)))
            self.assertEqual(report["unmapped"], [added])
            self.assertEqual(before, snapshot())

            # change 先扩大检查范围，确认漏项失败，再同步需求与设计。
            rules["coverage"]["sources"].append(
                {"root": "plugins", "include": ["*.py"], "document": "docs/design.md"})
            config.write_text(json.dumps(rules), encoding="utf-8")
            before = snapshot()
            failed = subprocess.run([sys.executable, "-B", str(installed / "scripts/ariadra.py"),
                                     "--root", str(root), "check", "--consistency"],
                                    cwd=root, encoding="utf-8", capture_output=True)
            self.assertEqual(failed.returncode, 1, failed.stderr)
            self.assertIn(added, str(json.loads(failed.stdout)["errors"]))
            self.assertEqual(before, snapshot())
            with req.open("a", encoding="utf-8") as stream:
                stream.write("\n##### 写入\nREQ-002 存储组件应写入文件。\n")
            with design.open("a", encoding="utf-8") as stream:
                stream.write("\n## 写入\n关联需求 REQ-002\n实现位置 plugins/write.py\n")
            before = snapshot()
            report = run(installed, root, "check", "--consistency")
            self.assertEqual(report["consistency"]["coverage"]["files"], 2)
            self.assertEqual(report["with_design"], 2)
            self.assertIn("REQ-002", run(installed, root, "impact", "--path", added)["related"])
            self.assertIn(added, run(installed, root, "impact", "--id", "REQ-002")
                          ["files"]["docs/design.md#写入"]["source"])
            self.assertEqual(before, snapshot())

    # REQ-103、REQ-109、REQ-110
    def test_installed_skill_creates_and_verifies_project_checks(self):
        with TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            installed = base / "installed skill"
            shutil.copytree(SKILL, installed, ignore=shutil.ignore_patterns("__pycache__"))
            guide = installed / "references/project-checks.md"
            for name in OPERATIONS:
                self.assertIn(guide, links(installed / "workflows" / f"{name}.md"))
            text = guide.read_text(encoding="utf-8")
            tools = (installed / "references/tools.md").read_text(encoding="utf-8")
            rules = tools.split("## 覆盖规则与配置事实\n")[1].split("\n## 模块图检查\n")[0]

            def blocks(source, language):
                return re.findall(rf"^```{language}\n(.*?)^```$", source, re.M | re.S)

            extract, contract, source, storage_tests, verify = blocks(text, "python")
            columns, requirements = blocks(text, "markdown")
            schema, = blocks(text, "sql")
            project = base / "独立项目"
            source += '# UNUSED_FILE = "ignored.txt"\n'
            for name, content in {
                ".ariadra/config.json": blocks(rules, "json")[0],
                "docs/design.md": blocks(rules, "markdown")[0],
                "docs/requirements.md": requirements,
                "src/store.py": source,
                "checks/settings.py": extract,
                "docs/columns.md": columns,
                "schema.sql": schema,
                "tests/test_columns.py": contract,
                "tests/test_storage.py": storage_tests,
                "checks/verify.py": verify,
            }.items():
                path = project / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")

            def check(code, *messages):
                result = subprocess.run(
                    [sys.executable, "checks/verify.py", str(installed)], cwd=project,
                    env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
                    capture_output=True, encoding="utf-8")
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, code, output)
                for message in messages:
                    self.assertIn(message, output)
                self.assertNotIn("ImportError", output)

            check(0, "Ran 3 tests")
            store = project / "src/store.py"
            location = 'Path(root) / "profile" / STATE_FILE'
            wrong_file = 'Path(root) / "profile" / "other.txt"'
            wrong_dir = 'Path(root) / "other" / STATE_FILE'
            before, between, after = source.split(location)
            for read, write, diagnostics in [
                (wrong_file, location, ("FAIL: test_read_location", "FAILED (failures=1)")),
                (location, wrong_file, ("FAIL: test_write_location", "profile/other.txt",
                                        "FAILED (failures=1)")),
                (wrong_dir, wrong_dir, ("FAIL: test_read_location", "FAIL: test_write_location",
                                        "other/state.txt", "FAILED (failures=2)")),
            ]:
                with self.subTest(read=read, write=write):
                    try:
                        store.write_text(before + read + between + write + after, encoding="utf-8")
                        if read == write:
                            # 错误位置一致时，单独的保存读回仍然通过。
                            subprocess.run(
                                [sys.executable, "-B", "-c",
                                 "from src.store import load, save\n"
                                 "from tempfile import TemporaryDirectory\n"
                                 "with TemporaryDirectory() as root:\n"
                                 "    save(root, 'updated')\n"
                                 "    assert load(root) == 'updated'"],
                                cwd=project, check=True)
                        check(1, *diagnostics)
                    finally:
                        store.write_text(source, encoding="utf-8")
            check(0, "Ran 3 tests")
            for name, change, message in [
                ("src/store.py", 'OTHER_FILE = "other.txt"\n' + source,
                 "src/store.py:1 缺少配置说明 other.txt"),
                ("src/store.py", "STATE_FILE = lookup()\n", "无法提取 STATE_FILE"),
                ("schema.sql", schema.replace("title TEXT", "title INTEGER"),
                 "('notes', 'title'): ('TEXT', 'INTEGER')"),
                ("docs/columns.md", columns.replace("| notes | title | TEXT |", ""),
                 "多出 [('notes', 'title')]"),
                ("docs/columns.md", columns + "| notes | unknown | TEXT |\n",
                 "缺少 [('notes', 'unknown')]"),
                ("docs/columns.md", columns + "| notes | id | INTEGER |\n", "重复列 notes.id"),
                ("docs/columns.md", "\n".join(columns.splitlines()[:2]), "缺少数据行"),
            ]:
                with self.subTest(file=name, problem=message):
                    path = project / name
                    original = path.read_text(encoding="utf-8")
                    try:
                        path.write_text(change, encoding="utf-8")
                        check(1, message)
                    finally:
                        path.write_text(original, encoding="utf-8")
            check(0, "Ran 3 tests")
            installed.rename(base / "unavailable")
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
                                    cwd=project, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    # REQ-005
    def test_installed_cli_does_not_create_bytecode_in_project(self):
        with TemporaryDirectory() as folder:
            project = Path(folder)
            installed = project / "skills/ariadra"
            shutil.copytree(SKILL, installed, ignore=shutil.ignore_patterns("__pycache__"))
            before = set(project.rglob("*"))
            subprocess.run([sys.executable, "-E", "-S", str(installed / "scripts/ariadra.py"),
                            "--root", str(project), "check"], check=True, capture_output=True)
            self.assertEqual(set(project.rglob("*")), before)

    # REQ-012
    def test_requirement_guidance(self):
        for name in OPERATIONS:
            self.assertIn(SKILL / "references/requirements.md",
                          list(links(SKILL / "workflows" / f"{name}.md")))
        for path in (SKILL / "references/requirements.md",
                     ROOT / "examples/storage/docs/requirements.md"):
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertNotRegex(text, r"(?m)^REQ-\d+.*调用方")
                self.assertIn("备份程序", text)
                self.assertIn("恢复程序", text)

    # REQ-091、REQ-097
    def test_design_guidance(self):
        guide = SKILL / "references/design.md"
        headings = set(re.findall(r"^## (.+)$", guide.read_text(encoding="utf-8"), re.M))
        for name in OPERATIONS:
            with self.subTest(operation=name):
                workflow = SKILL / "workflows" / f"{name}.md"
                self.assertIn(guide, links(workflow))
                anchors = re.findall(r"\]\(\.\./references/design\.md#([^)]+)\)",
                                     workflow.read_text(encoding="utf-8"))
                required = {"架构分层", "项目模块划分表", "项目结构与软件配置项的使用",
                            "项目结构树与分支说明", "数据流与控制流图", "完整性复核"}
                self.assertTrue(required <= set(anchors))
                self.assertTrue(set(anchors) <= headings)

        result = run(SKILL, ROOT, "impact", "--path", "skills/ariadra/references/design.md")
        self.assertEqual(result["direct"], ["ARCH-012"])
        self.assertFalse(result["missing_inputs"])
        for number in (13, 79, 80, 81, 82, 83, 84, 85, 86):
            self.assertIn(f"REQ-{number:03d}", result["related"])

    def assert_project_tree(self, root, text):
        parts = re.split(r"^## (?:\d+ )?(架构设计|详细设计)$", text, flags=re.M)
        self.assertEqual(parts[1::2], ["架构设计", "详细设计"])
        architecture = parts[2]
        section = re.split(r"^### 项目结构.*$", architecture, flags=re.M)
        self.assertEqual(len(section), 2)
        trees = re.findall(r"^(```|~~~)text\n(.*?)^\1$", section[1], re.M | re.S)
        self.assertEqual(len(trees), 1)
        title, *rows = trees[0][1].splitlines()
        self.assertRegex(title, r"^[^/\s]+/ +\S")
        parents, entries, branches = [Path()], set(), []
        for row in rows:
            match = re.fullmatch(r"((?:│  |   )*)(?:├─ |└─ )([^/、\s]+/?) +(.+)", row)
            self.assertIsNotNone(match, row)
            indent, name, description = match.groups()
            self.assertTrue(description.strip(), row)
            depth = len(indent) // 3 + 1
            self.assertLessEqual(depth, len(parents), row)
            del parents[depth:]
            path = parents[-1] / name
            self.assertNotIn(path, entries)
            entries.add(path)
            if name.endswith("/"):
                self.assertTrue((root / path).is_dir(), path)
                parents.append(path)
            else:
                self.assertTrue((root / path).is_file(), path)
            self.assertNotIn("/、", description)
            if description.startswith("["):
                number = f"{len(branches) + 1:02d}"
                self.assertRegex(description, rf"^\[{number}\] +\S")
                branches.append((number, path.as_posix() + ("/" if name.endswith("/") else "")))
        notes = re.findall(r"^\*\*\[(\d+)\] `([^`\n]+)`\*\* +\S",
                           section[1].replace("　", " "), re.M)
        self.assertTrue(branches)
        self.assertEqual(branches, notes)
        return entries

    # REQ-079
    def test_repository_tree_covers_the_distribution(self):
        text = (ROOT / "docs/design.md").read_text(encoding="utf-8")
        entries = self.assert_project_tree(ROOT, text)
        for source in SKILL.rglob("*"):
            if "__pycache__" not in source.parts and source.suffix in {".py", ".md", ".yaml"}:
                self.assertIn(source.relative_to(ROOT), entries)

    # REQ-079
    def test_tree_rejects_collapsed_levels_and_mismatched_notes(self):
        text = (ROOT / "docs/design.md").read_text(encoding="utf-8")
        for old, new in [
            ("├─ skills/", "├─ skills/ariadra/"),
            ("**[01] `skills/ariadra/`**", "**[01] `skills/`**"),
            ("**[01] `skills/ariadra/`**", ""),
            ("[02] 向客户端", "[01] 向客户端"),
        ]:
            with self.subTest(replacement=new):
                self.assertIn(old, text)
                with self.assertRaises(AssertionError):
                    self.assert_project_tree(ROOT, text.replace(old, new, 1))

    # REQ-086
    def test_separate_flow_diagrams(self):
        for path in (SKILL / "references/design.md", ROOT / "docs/design.md",
                     ROOT / "examples/storage/docs/design.md"):
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                charts = re.findall(
                    r"^#{3,5} ([^\n]+?)(数据流图|控制流图)\n\n([^\n]+)\n\n(```|~~~)mermaid\n(.*?)^\4$",
                    text, re.M | re.S,
                )
                self.assertTrue(charts)
                self.assertEqual(len(charts), len(re.findall(r"^#{3,5} .+流图$", text, re.M)))
                modules = re.findall(r"^\| [^|]+ \| ARCH-\d+ ([^|]+) \|", text, re.M)
                self.assertTrue(modules)
                modules.extend(re.findall(r"^\| [^|\n]+ \| ([^|\n]+模块) \| [^|\n]+ \|$", text, re.M))
                for module in modules:
                    self.assertTrue(module.endswith("模块"), module)
                self.assertEqual(len(charts) % 2, 0)
                for data, control in zip(charts[::2], charts[1::2]):
                    self.assertEqual((data[1], control[1]), ("数据流图", "控制流图"))
                    self.assertEqual(data[0], control[0])
                for name, kind, explanation, _, code in charts:
                    self.assertTrue(explanation.strip(), name)
                    if kind == "控制流图":
                        self.assertRegex(code, r"^(flowchart |sequenceDiagram|stateDiagram-v2)")
                        continue
                    self.assertRegex(explanation, r"\*\*[^*]+模块\*\*")
                    self.assertTrue(code.startswith("flowchart "))
                    self.assertIn("%% ariadra:dataflow", code)
                    participants = set(re.findall(r'\["([^"]+)"\]', code))
                    self.assertTrue(set(re.findall(r"\*\*([^*]+模块)\*\*", explanation)) <= participants)
                    self.assertTrue(participants <= set(modules))
                    self.assertNotRegex(code, r"[{}]")
                    self.assertIn("-->", code)
                    for line in code.splitlines():
                        if "-->" in line:
                            self.assertRegex(line, r"-->\|[^|]+\|")

    # REQ-009
    def test_operation_trace(self):
        for name, design in (("init", "ARCH-010"), ("change", "ARCH-007"), ("review", "ARCH-011")):
            with self.subTest(operation=name):
                path = f"skills/ariadra/workflows/{name}.md"
                result = run(SKILL, ROOT, "impact", "--path", path)
                self.assertEqual(result["direct"], [design])
                self.assertFalse(result["missing_inputs"])
        entry = run(SKILL, ROOT, "impact", "--id", "REQ-075")
        self.assertIn("skills/ariadra/SKILL.md", str(entry["files"]))

    # REQ-001、REQ-015、REQ-113
    def test_reference_examples_form_one_project(self):
        with TemporaryDirectory() as folder:
            project = Path(folder)
            shutil.copyfile(ROOT / "examples/storage/storage.py", project / "storage.py")
            for guide, name in (("requirements", "docs/requirements.md"),
                                ("design", "docs/design.md"),
                                ("decisions", "docs/decisions/ADR-001.md"),
                                ("agent-instructions", "AGENTS.md"),
                                ("verification", "tests/test_storage.py")):
                path = project / name
                guide_path = SKILL / "references" / f"{guide}.md"
                language = "python" if path.suffix == ".py" else "markdown"
                block = re.search(rf"^```{language}\n(.*?)^```$",
                                  guide_path.read_text(encoding="utf-8"), re.M | re.S)
                self.assertIsNotNone(block, guide_path)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(block[1], encoding="utf-8")
            self.assert_project_tree(project, (project / "docs/design.md").read_text(encoding="utf-8"))
            report = run(SKILL, project, "check", "--consistency", "--cases", "tests")
            self.assertEqual([c["requirements"] for c in report["cases"]["tests/test_storage.py"]],
                             [["REQ-001"], ["REQ-004"], ["REQ-005"]])
            self.assertEqual(report["warnings"], [])
            self.assertEqual(report["consistency"]["diagrams"]["dataflow"], 1)
            for source in project.rglob("*.md"):
                for target in links(source):
                    self.assertTrue(target.is_relative_to(project) and target.exists(), (source, target))
            hit = run(SKILL, project, "impact", "--id", "REQ-001")
            self.assertEqual(hit["related"], ["ADR-001", "ARCH-001"])
            self.assertEqual(hit["files"]["ARCH-001"]["source"], ["storage.py"])
            # 在临时项目独立执行指南中的样例，确认测试能被发现并通过。
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
                                    cwd=project, capture_output=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Ran 3 tests", result.stderr)

    # REQ-001、REQ-015
    def test_markdown_example(self):
        with TemporaryDirectory() as folder:
            project = Path(folder).resolve() / "storage"
            shutil.copytree(ROOT / "examples/storage", project,
                            ignore=shutil.ignore_patterns("__pycache__"))
            for path in project.rglob("*.md"):
                for target in links(path):
                    self.assertTrue(target.is_relative_to(project) and target.exists(),
                                    (path, target))
            self.assert_project_tree(project, (project / "docs/design.md").read_text(encoding="utf-8"))
            report = run(SKILL, project, "check", "--consistency")
            self.assertEqual(report["warnings"], [])
            self.assertEqual(report["consistency"]["diagrams"]["dataflow"], 3)
            count = report["requirements"]
            self.assertGreater(count, 0)
            self.assertEqual(report["with_design"], count)
            default = run(SKILL, project, "impact", "--id", "REQ-001")
            self.assertEqual(default["related"], ["ADR-001", "ARCH-001"])
            source = run(SKILL, project, "impact", "--path", "storage.py")
            self.assertEqual(source["direct"], ["ARCH-001", "ARCH-002"])
            for design in source["direct"]:
                self.assertEqual(source["files"][design]["source"], ["storage.py"])
            self.assertIn("ADR-001", source["related"])
            requirements = {key for key in source["related"] if key.startswith("REQ-")}
            self.assertEqual(len(requirements), count)
            self.assertFalse((project / ".ariadra").exists())

    # REQ-035
    def test_repository_scope(self):
        result = run(SKILL, ROOT, "impact", "--path", "examples/storage/storage.py",
                     "--path", "examples/storage/tests/test_storage.py")
        self.assertEqual(result["direct"], [])
        rules = run(SKILL, ROOT, "impact", "--path", "AGENTS.md", "--path", ".ariadra/config.json")
        self.assertEqual(rules["project_rules"], [".ariadra/config.json", "AGENTS.md"])

    # REQ-007、REQ-067
    def test_feature_trace(self):
        graph = run(SKILL, ROOT, "impact", "--id", "REQ-007")
        self.assertIn("ARCH-003", graph["related"])
        self.assertIn("ADR-002", graph["related"])
        self.assertFalse(any(key.startswith("REQ-") for key in graph["related"]))
        code = run(SKILL, ROOT, "impact", "--path", "skills/ariadra/scripts/catalog.py")
        self.assertIn("ARCH-003", code["direct"])
        self.assertIn("REQ-007", code["related"])
        self.assertIn("ADR-002", code["related"])
