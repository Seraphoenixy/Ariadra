"""从独立发行目录和框架原件验证自身接入。"""

import json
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
    for target in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
        if not target.startswith(("https://", "http://", "#")):
            yield (path.parent / target.split("#")[0]).resolve()


def workflow_links(path):
    return re.findall(r"\[`([a-z]+)`\]\((?:skills/ariadra/)?workflows/([^)]+)\)",
                      path.read_text(encoding="utf-8"))


class ProjectIntegration(unittest.TestCase):
    def test_portable_skill(self):
        # REQ-001、REQ-007
        with TemporaryDirectory() as folder:
            installed = Path(folder).resolve() / "installed" / "ariadra"
            shutil.copytree(SKILL, installed, ignore=shutil.ignore_patterns("__pycache__"))
            routes = set(links(installed / "SKILL.md"))
            self.assertSetEqual({p.name for p in (installed / "workflows").glob("*.md")},
                                {f"{name}.md" for name in OPERATIONS})
            self.assertCountEqual(workflow_links(installed / "SKILL.md"),
                                  [(name, f"{name}.md") for name in OPERATIONS])
            for name in ("requirements", "architecture", "decisions", "verification",
                         "agent-instructions", "tools"):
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

    def test_operation_trace(self):
        # REQ-001、REQ-009 核对入口声明和设计映射。
        for name, design in (("init", "ARCH-010"), ("change", "ARCH-007"), ("review", "ARCH-011")):
            with self.subTest(operation=name):
                path = f"skills/ariadra/workflows/{name}.md"
                result = run(SKILL, ROOT, "impact", "--path", path)
                self.assertEqual(result["direct"], [design])
                self.assertFalse(result["missing_inputs"])

    def test_reference_examples_form_one_project(self):
        # REQ-033、REQ-044、REQ-046、REQ-047
        with TemporaryDirectory() as folder:
            project = Path(folder)
            shutil.copyfile(ROOT / "examples/storage/storage.py", project / "storage.py")
            for guide, name in (("requirements", "docs/SRS.md"),
                                ("architecture", "docs/SAD.md"),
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
            report = run(SKILL, project, "check")
            self.assertEqual(report["warnings"], [])
            hit = run(SKILL, project, "impact", "--id", "REQ-001")
            self.assertEqual(hit["related"], ["ADR-001", "ARCH-001"])
            self.assertEqual(hit["files"]["REQ-001"]["verification"], ["tests/test_storage.py"])

    def test_markdown_example(self):
        # REQ-033、REQ-037、REQ-044、REQ-045、REQ-046、REQ-047
        with TemporaryDirectory() as folder:
            project = Path(folder).resolve() / "storage"
            shutil.copytree(ROOT / "examples/storage", project,
                            ignore=shutil.ignore_patterns("__pycache__"))
            for path in project.rglob("*.md"):
                for target in links(path):
                    self.assertTrue(target.is_relative_to(project) and target.exists(),
                                    (path, target))
            report = run(SKILL, project, "check")
            self.assertEqual(report["warnings"], [])
            count = report["requirements"]
            self.assertGreater(count, 0)
            self.assertEqual(report["with_design"], count)
            self.assertEqual(report["with_verification_files"], count)
            source = run(SKILL, project, "impact", "--path", "storage.py")
            self.assertIn("ARCH-001", source["direct"])
            self.assertIn("ADR-001", source["related"])
            tests = run(SKILL, project, "impact", "--path", "tests/test_storage.py")
            requirements = {key for key in source["related"] if key.startswith("REQ-")}
            self.assertEqual(len(requirements), count)
            self.assertEqual(set(tests["direct"]), requirements)
            annotated = {item["id"] for item in tests["evidence"] if item.get("symbol")}
            self.assertEqual(annotated, requirements)
            self.assertFalse((project / ".ariadra").exists())

    def test_repository_scope(self):
        # REQ-034、REQ-055
        result = run(SKILL, ROOT, "impact", "--path", "examples/storage/storage.py",
                     "--path", "examples/storage/tests/test_storage.py")
        self.assertEqual(result["direct"], [])
        rules = run(SKILL, ROOT, "impact", "--path", "AGENTS.md", "--path", ".ariadra/config.json")
        self.assertEqual(rules["project_rules"], [".ariadra/config.json", "AGENTS.md"])

    def test_feature_trace(self):
        # REQ-004、REQ-007
        graph = run(SKILL, ROOT, "impact", "--id", "REQ-007")
        self.assertIn("ARCH-003", graph["related"])
        self.assertIn("ADR-002", graph["related"])
        self.assertFalse(any(key.startswith("REQ-") for key in graph["related"]))
        code = run(SKILL, ROOT, "impact", "--path", "skills/ariadra/scripts/catalog.py")
        self.assertIn("ARCH-003", code["direct"])
        self.assertIn("REQ-007", code["related"])
        self.assertIn("ADR-002", code["related"])
