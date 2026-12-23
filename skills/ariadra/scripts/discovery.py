"""静态读取 Markdown 和测试标注。所有位置均从 1 开始。"""

import ast
from dataclasses import dataclass, field
import io
from pathlib import Path
import re
import tokenize
from urllib.parse import unquote, urlsplit


FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})(.*)$")
HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+)$")
DECLARATION = re.compile(
    r"^(?:(?:\d+\.)*\d+[.)、]?\s+)?(?:需求\s*)?"
    r"(REQ|ARCH|ADR)-([0-9]+)(?=$|[\s:：、.．—-])[\s:：、.．—-]*(.*)$")
REFERENCE = re.compile(r"(?<![A-Za-z0-9])(?:REQ|ARCH|ADR)-[0-9]+(?![A-Za-z0-9])")
LINK = re.compile(r"(?<!!)\[([^\]]*)\]\((<[^>]+>|[^\s)]+)(?:\s+[^)]*)?\)")
RELATION = re.compile(r"^(?:关联需求|对应需求|相关需求|需求编号|需求|requirements?|implements)\s*[:：]?\s*", re.I)
PATH_FIELD = re.compile(
    r"^(实现位置|实现文件|源码|源文件|实现|source|验证位置|验证文件|验证|测试入口|测试文件|测试|tests?|verification)"
    r"(?:\s*[:：]\s*|\s+)(.+)$", re.I)
TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs"}
IGNORED = {".git", ".ariadra", ".venv", "venv", "node_modules", "__pycache__",
           "dist", "build", "target", "vendor", ".tox", ".pytest_cache"}
TEST_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go",
                   ".java", ".kt", ".cs", ".rs", ".c", ".h", ".cpp", ".cc", ".rb", ".php"}
TEST_ID = re.compile(r"(?<![A-Za-z0-9])(REQ|ARCH|ADR)[-_]([0-9]+)(?![A-Za-z0-9])", re.I)


def is_test(name):
    path = Path(name)
    stem = path.stem.lower()
    return (path.suffix.lower() in TEST_EXTENSIONS and
            (any(p.lower() in TEST_DIRS for p in path.parts[:-1])
             or stem.startswith(("test_", "spec_"))
             or stem.endswith(("_test", ".test", "_spec", ".spec"))
             or path.stem.endswith(("Test", "Tests", "Spec"))))


@dataclass
class Section:
    key: str
    title: str
    line: int
    level: int
    body: list[tuple[int, str]] = field(default_factory=list)


def markdown(path):
    """跳过代码围栏和注释，保留原文行号。"""
    marker = None
    comment = False
    for i, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if marker:
            match = FENCE.match(line)
            if match and match[1].startswith(marker) and not match[2].strip():
                marker = None
            continue
        if comment:
            if "-->" not in line:
                continue
            line = line.split("-->", 1)[1]
            comment = False
        line = re.sub(r"<!--.*?-->", "", line)
        if "<!--" in line:
            comment = True
            line = line.split("<!--", 1)[0]
        match = FENCE.match(line)
        if match:
            marker = match[1]
        elif not line.startswith(("    ", "\t")) and not line.lstrip().startswith(">"):
            yield i, line


def sections(name, lines):
    """编号行开始新条款。未编号的模块仅在明确列出关联需求时建档。"""
    path = Path(name)
    design = (path.stem.lower() in {"sad", "architecture", "design"}
              or "architecture" in path.parts or "架构" in path.stem)
    decision = "decisions" in path.parts or path.stem.upper().startswith("ADR-")
    current = None
    heading = None
    buffered = []
    for number, raw in lines:
        h = HEADING.match(raw)
        level = len(h[1]) if h else 0
        text = h[2] if h else re.sub(r"^ {0,3}(?:[-+*]|\d+[.)])\s+", "", raw)
        text = text.strip().replace("**", "").replace("\x60", "")
        if h:
            heading = (text, number, level)
            buffered = []
            if current and level <= current.level:
                current = None
        match = DECLARATION.match(text)
        if match and (h or (not design and not decision) or
                      (design and match[1] == "ARCH") or (decision and match[1] == "ADR")):
            key = match[1] + "-" + match[2]
            current = Section(key, match[3].strip() or key, number,
                              level or (heading[2] if heading else 1))
            yield current
            text = match[3]
        elif (not current and not decision and heading and RELATION.match(text)
              and REFERENCE.search(text)):
            title, start, depth = heading
            current = Section(f"{name}#{title}", title, start, depth, buffered)
            yield current
        if current and text:
            current.body.append((number, text))
        elif heading and not h and text:
            buffered.append((number, text))


def references(section):
    """返回关系种类、目标与来源行。Markdown 链接相对原件，字段路径相对项目根。"""
    for line, text in section.body:
        plain = LINK.sub(r"\1", text)
        for key in REFERENCE.findall(plain):
            if key != section.key:
                yield "id", key, line
        field = PATH_FIELD.match(text)
        role = None
        if field:
            role = "verification" if re.match("验证|测试|test|verification", field[1], re.I) else "source"
        for link in LINK.finditer(text):
            url = urlsplit(link[2].strip("<>"))
            if not url.scheme and not url.netloc and (url.path or url.fragment):
                yield "link", (unquote(url.path), unquote(url.fragment), role), line
        if field:
            for name in re.split(r"[\s,，、;；]+", LINK.sub("", field[2]).strip("。")):
                if name and "://" not in name and ("/" in name or Path(name).suffix):
                    yield role, name, line


def python_markers(text):
    """仅取测试函数名、函数文档字符串和注释，排除普通字符串中的测试数据。"""
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            yield node.lineno, node.name, node.name
            doc = ast.get_docstring(node, clean=False)
            if doc:
                for i, row in enumerate(doc.splitlines(), node.body[0].lineno):
                    yield i, row, node.name
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.COMMENT:
            yield token.start[0], token.string, ""


def comment_lines(text):
    """其他语言只读取独立注释行和行首开始的块注释。"""
    block = False
    for number, line in enumerate(text.splitlines(), 1):
        line = line.lstrip()
        if block or line.startswith("/*"):
            content, end, _ = line.partition("*/")
            block = not end
            yield number, content, ""
        elif line.startswith(("//", "#")):
            yield number, line, ""


def test_references(path):
    text = path.read_text(encoding="utf-8-sig")
    markers = python_markers(text) if path.suffix.lower() == ".py" else comment_lines(text)
    return sorted({(line, f"{kind.upper()}-{num}", symbol)
                   for line, row, symbol in markers for kind, num in TEST_ID.findall(row)})
