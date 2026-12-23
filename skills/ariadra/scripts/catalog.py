"""读取目标项目资料，从原件提取条目位置和关联。"""

from collections import defaultdict
from dataclasses import dataclass, field
import json
import os
from pathlib import Path, PureWindowsPath
import re
import tokenize

from discovery import (IGNORED, TEST_EXTENSIONS, is_test, markdown, references, sections,
                       test_references)


CONFIG = ".ariadra/config.json"
IDENTIFIER = re.compile(r"(REQ|ARCH|ADR)-([0-9]+)")


def unique_mapping(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"字段重复 {name}")
        result[name] = value
    return result


def local(root, name):
    if (not isinstance(name, str) or not name.strip() or "\\" in name
            or ":" in name or "\0" in name or PureWindowsPath(name).drive
            or any(part in ("", ".", "..") for part in name.split("/"))):
        raise ValueError(f"需要项目内使用 / 分隔的相对路径 {name!r}")
    path = root / name
    if not path.resolve().is_relative_to(root):
        raise ValueError(f"路径超出项目 {name}")
    return path


def record(name, section):
    where = f"{name}:{section.line}"
    key = section.key
    if "#" not in key:
        match = IDENTIFIER.fullmatch(key)
        number = int(match[2]) if match else 0
        if number == 0 or match[2] != f"{number:03d}":
            raise ValueError(f"{where} 编号格式错误 {key}")
    return dict(id=key, title=section.title, document=name,
                location=where, links=[], source=[], verification=[])


@dataclass
class Catalog:
    root: Path
    instructions: list[str]
    records: dict[str, dict] = field(default_factory=dict)
    errors: list[tuple[str | None, str]] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    missing_documents: list[str] = field(default_factory=list)

    def diagnostics(self, scope=None):
        """读取范围缺失影响所有查询，其余问题按条目或文件定位。"""
        return [message for key, message in self.errors
                if scope is None or key is None or key in scope]

    def add(self, item):
        key = item["id"]
        if key in self.records:
            raise ValueError(f"编号重复 {key} {self.records[key]['location']} 与 {item['location']}")
        self.records[key] = item

    def next_id(self, kind):
        """只查询当前原件。未编号章节不占号。"""
        if self.missing_documents:
            raise ValueError(f"资料路径缺失，无法分配编号 {self.missing_documents}")
        numbers = (int(match[2]) for key in self.records
                   if (match := IDENTIFIER.fullmatch(key)) and match[1] == kind)
        return f"{kind}-{max(numbers, default=0) + 1:03d}"


def configuration(root):
    path = local(root, CONFIG)
    config = {}
    if path.exists():
        try:
            config = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_mapping)
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"{CONFIG} 解析失败 {exc}") from exc
        if not isinstance(config, dict):
            raise ValueError(f"{CONFIG} 需要 JSON 对象")
        for key, names in config.items():
            if key not in {"documents", "instructions", "tests"}:
                raise ValueError(f"{CONFIG} 未知字段 {key}")
            if (not isinstance(names, list)
                    or any(not isinstance(n, str) or not n.strip() for n in names)
                    or len(set(names)) != len(names)):
                raise ValueError(f"{CONFIG} 的 {key} 需要无重复的非空字符串列表")
            for name in names:
                local(root, name)
    if "documents" not in config:
        names = ["docs", "SRS.md", "SAD.md", "requirements.md", "architecture.md", "decisions"]
        names.extend(p.name for p in sorted(root.glob("ADR-*.md")))
        config["documents"] = [n for n in names if (root / n).exists()]
    if "instructions" not in config:
        config["instructions"] = ["AGENTS.md"] if (root / "AGENTS.md").exists() else []
    return config


def walk_files(root, path):
    """跳过目录链接、构建产物和嵌套项目。"""
    def fail(error):
        raise error

    if path.is_file():
        yield path
        return
    for current, dirs, files in os.walk(path, onerror=fail):
        here = Path(current)
        dirs[:] = sorted(d for d in dirs if d not in IGNORED
                          and not (here / d).is_symlink()
                          and (here / d).resolve().is_relative_to(root)
                          and not (here / d / CONFIG).is_file()
                          and not (here / d / ".git").exists())
        for f in sorted(files):
            yield here / f


def read_catalog(root, *, include_tests=True):
    config = configuration(root)
    catalog = Catalog(root, config["instructions"])
    files = set()
    for name in config["documents"]:
        path = local(root, name)
        if path.exists():
            files.update(p for p in walk_files(root, path)
                         if p.suffix.lower() == ".md")
        else:
            catalog.missing_documents.append(name)
            catalog.errors.append((None, f"资料路径缺失 {name}"))
    entries = []
    for path in sorted(files):
        name = path.relative_to(root).as_posix()
        local(root, name)
        entries.extend((name, section) for section in sections(name, markdown(path)))
    for name, section in entries:
        catalog.add(record(name, section))
    add_references(catalog, entries)
    if include_tests:
        add_tests(catalog, config)
    return catalog


def add_references(catalog, entries):
    documents = defaultdict(list)
    for key, item in catalog.records.items():
        documents[item["document"]].append(key)

    for name, section in entries:
        encountered = set()
        for kind, value, line in references(section):
            where = f"{name}:{line}"
            if kind == "link":
                target = resolve_link(catalog, documents, section.key, *value, where)
                if not target:
                    continue
                kind, value = target
            if (kind, value, line) in encountered:
                continue
            encountered.add((kind, value, line))
            if kind == "id":
                connect(catalog, section.key, value, where)
            else:
                local(catalog.root, value)
                associate(catalog, section.key, kind, value, where)


def resolve_link(catalog, documents, owner, destination, anchor, role, where):
    if destination.startswith(("/", "\\")) or "\\" in destination:
        raise ValueError(f"{where} 链接需要相对路径 {destination}")
    root = catalog.root
    path = root / catalog.records[owner]["document"]
    if destination:
        path = path.parent / destination
    try:
        target = path.resolve().relative_to(root).as_posix()
    except ValueError as exc:
        raise ValueError(f"{where} 链接超出项目 {destination}") from exc
    if target == ".":
        return None
    local(root, target)
    if role and destination:
        return role, target
    if target in documents:
        keys = documents[target]
        if anchor:
            for key in keys:
                title = catalog.records[key]["title"]
                slug = re.sub(r"[^\w\s-]", "", title).replace(" ", "-")
                candidates = (key, title, slug, f"{key}-{slug}")
                if anchor.casefold() in {s.casefold() for s in candidates}:
                    return "id", key
            if IDENTIFIER.fullmatch(anchor.upper()):
                catalog.errors.append((owner, f"{where} 文档中未找到编号 {target}#{anchor}"))
                return None
        if len(keys) == 1 and destination:
            return "id", keys[0]
        return None
    if path.suffix.lower() == ".md":
        if not path.is_file():
            catalog.errors.append((owner, f"{where} 文档链接缺失 {target}"))
        return None
    if path.suffix:
        return ("verification" if is_test(target) else "source"), target
    return None


def associate(catalog, key, field, value, where, symbol=""):
    values = catalog.records[key][field]
    if value not in values:
        values.append(value)
    evidence = dict(id=key, field=field, target=value, location=where)
    if symbol:
        evidence["symbol"] = symbol
    catalog.evidence.append(evidence)


def kind_of(key):
    return "ARCH" if "#" in key else key.partition("-")[0]


def connect(catalog, key, ref, where):
    if key == ref:
        return
    if ref not in catalog.records:
        catalog.errors.append((key, f"{where} {key} 引用不存在 {ref}"))
        return
    # 双向引用按 ADR → ARCH → REQ 归入同一条关联。
    order = {"REQ": 0, "ARCH": 1, "ADR": 2}
    if order[kind_of(key)] < order[kind_of(ref)]:
        key, ref = ref, key
    associate(catalog, key, "links", ref, where)


def add_tests(catalog, config):
    root = catalog.root
    if "tests" in config:
        paths = set()
        for name in config["tests"]:
            path = local(root, name)
            if not path.exists():
                catalog.errors.append((None, f"测试路径缺失 {name}"))
            paths.update(p for p in walk_files(root, path) if p.suffix.lower() in TEST_EXTENSIONS)
    else:
        paths = {p for p in walk_files(root, root) if is_test(p.relative_to(root))}
    for path in sorted(paths):
        name = path.relative_to(root).as_posix()
        local(root, name)
        try:
            markers = test_references(path)
        except (SyntaxError, UnicodeError, tokenize.TokenError) as exc:
            catalog.errors.append((name, f"{name} 测试解析失败 {exc}"))
            continue
        for line, key, symbol in markers:
            where = f"{name}:{line}"
            if key not in catalog.records:
                catalog.errors.append((name, f"{where} 测试引用不存在 {key}"))
            else:
                associate(catalog, key, "verification", name, where, symbol)
