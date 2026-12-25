"""独立检查仓库工程资料的追溯关系和本地链接。"""

import ast
import re
import unittest

from test_project import OPERATIONS, ROOT, SKILL, links, run, workflow_links


class RepositoryDocs(unittest.TestCase):
    # REQ-112、REQ-113
    def test_repository_and_example_case_links(self):
        for root, paths in [(ROOT, ["tests", "tests/check_docs.py"]),
                            (ROOT / "examples/storage", ["tests"])]:
            with self.subTest(root=root):
                result = run(SKILL, root, "check", *(a for p in paths for a in ("--cases", p)))
                self.assertFalse(result["errors"])
                self.assertTrue(result["cases"])
                for path, cases in result["cases"].items():
                    tree = ast.parse((root / path).read_text(encoding="utf-8"))
                    expected = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                                and n.name.startswith("test_")]
                    self.assertCountEqual(expected, [case["title"] for case in cases])

    # REQ-009
    def test_documented_operations(self):
        self.assertCountEqual(workflow_links(ROOT / "README.md"),
                              [(name, f"{name}.md") for name in OPERATIONS])
        srs = (ROOT / "docs/requirements.md").read_text(encoding="utf-8")
        table = re.search(r"^REQ-009\s.*?(?=^REQ-|\Z)", srs, re.M | re.S)
        self.assertIsNotNone(table)
        self.assertCountEqual(re.findall(r"^\|\s*`([\w-]+)`\s*\|", table[0], re.M), OPERATIONS)

    # REQ-096
    def test_repository_references(self):
        documents = [ROOT / "README.md", ROOT / "AGENTS.md", *sorted(SKILL.rglob("*.md"))]
        extra = [arg for path in documents for arg in ("--links", path.relative_to(ROOT).as_posix())]
        report = run(SKILL, ROOT, "check", "--consistency", *extra)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        self.assertGreater(report["requirements"], 0)
        self.assertEqual(report["requirements"], report["with_design"])
        text = (ROOT / "docs/design.md").read_text(encoding="utf-8")
        titles = re.findall(r"^#{3,6} .+数据流图$", text, re.M)
        self.assertEqual(report["consistency"]["diagrams"]["dataflow"], len(titles))

    # 工程检查 架构依赖图与模块导入
    def test_import_diagram_matches_local_scripts(self):
        text = (ROOT / "docs/design.md").read_text(encoding="utf-8")
        section = text.split("### 架构分层\n")[1].split("\n### ")[0]
        graph = section.split("```mermaid\n")[1].split("```")[0]
        scripts = {path.stem: path for path in (SKILL / "scripts").glob("*.py")}
        names = dict(re.findall(r"\b(\w+)\[(?:命令入口层 )?([a-z_][a-z_0-9]*)\]", graph))
        self.assertCountEqual(names.values(), scripts.keys())
        expected = set()
        for source, path in scripts.items():
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and node.module in scripts:
                    expected.add((source, node.module))
                if isinstance(node, ast.Import):
                    expected.update((source, item.name) for item in node.names if item.name in scripts)
        actual = [(names[a], names[b]) for a, b in
                  re.findall(r"\b(\w+)(?:\[[^\]\n]+\])? --> (\w+)", graph)]
        self.assertCountEqual(actual, expected)

    # REQ-100
    def test_script_modules_have_design_entries(self):
        paths = sorted(path.relative_to(ROOT).as_posix()
                       for path in (SKILL / "scripts").glob("*.py"))
        self.assertTrue(paths)
        result = run(SKILL, ROOT, "impact", *(arg for path in paths for arg in ("--path", path)))
        self.assertEqual(result["unmapped"], [])
        self.assertEqual(result["missing_inputs"], [])
        sources = {path for key in result["direct"] if key.startswith("ARCH-")
                   for path in result["files"][key]["source"]}
        self.assertFalse(set(paths) - sources)

    # 工程检查 仓库本地链接
    def test_repository_links(self):
        for path in [ROOT / "README.md", ROOT / "AGENTS.md", *(ROOT / "docs").rglob("*.md")]:
            for target in links(path):
                with self.subTest(source=path, target=target):
                    self.assertTrue(target.is_relative_to(ROOT) and target.exists())
