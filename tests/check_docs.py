"""独立检查仓库工程资料的追溯关系和本地链接。"""

import re
import unittest

from test_project import OPERATIONS, ROOT, SKILL, links, run, workflow_links


class RepositoryDocs(unittest.TestCase):
    def test_documented_operations(self):
        # REQ-009 公开操作名与流程文件的对应关系。
        self.assertCountEqual(workflow_links(ROOT / "README.md"),
                              [(name, f"{name}.md") for name in OPERATIONS])
        srs = (ROOT / "docs/requirements.md").read_text(encoding="utf-8")
        table = re.search(r"^REQ-009\s.*?(?=^REQ-|\Z)", srs, re.M | re.S)
        self.assertIsNotNone(table)
        self.assertCountEqual(re.findall(r"^\|\s*`([\w-]+)`\s*\|", table[0], re.M), OPERATIONS)

    def test_repository_references(self):
        report = run(SKILL, ROOT, "check")
        self.assertEqual(report["errors"], [])
        self.assertGreater(report["requirements"], 0)
        self.assertEqual(report["requirements"], report["with_design"])

    def test_repository_links(self):
        for path in [ROOT / "README.md", ROOT / "AGENTS.md", *(ROOT / "docs").rglob("*.md")]:
            for target in links(path):
                with self.subTest(source=path, target=target):
                    self.assertTrue(target.is_relative_to(ROOT) and target.exists())
