# 项目专用检查

Agent 根据项目的真实入口和原始判据建立、维护或核查检查。Ariadra 命令只读取项目资料和适配器输出，不执行项目代码。项目检查由目标项目的测试环境运行。

## 三个流程的交付条件

对已有测试执行[用例追溯](verification.md#用例追溯)。用例提取与编号检查分开，先枚举测试声明，再读取各自的标注。禁止只扫描含有编号的行。现有逐用例标记可由项目适配器转换为[用例清单](tools.md#用例检查与查询)。专项脚本按场景名称与实际注册清单核对。纯工程检查单列，测试数据、模拟接口和基准文件不作为产品实现。

使用同一文件内一条已标注和一条漏标的用例验证漏项诊断。另查编号失效、工程检查无对象、参数化用例和无测试的需求。移除最后一个用例后仍能查询需求实现。自动核对无法判定断言是否支持所标条款，需复核调用路径和实际断言。

| 操作 | 默认处理 | 交付依据 |
| --- | --- | --- |
| `init` | 盘点已有文档和实现，建立缺少的映射、通用检查、项目专用断言及统一入口。已有 CI 复用同一入口。 | 命令能在项目根或指定工作目录重复执行。报告执行结果、暂缺的依据和未覆盖项。 |
| `change` | 对照变更前后实际入口，维护受影响的映射、提取器、断言和执行路径。保留仍有效的检查。 | 反例能因预期偏差失败，恢复后重跑。新增文件可按路径反查，删除和改名无旧路径残留。 |
| `review` | 在指定范围独立枚举需要覆盖的对象，与实际检查和运行结果比较。只返回报告。 | 标明已覆盖、失败、遗漏与未核实的对象及原因，保持目标文件清单和内容不变。 |

完整初始化包含检查接入。用户明确限制写入范围时保留范围外的文件。项目尚无实现时，先将 `python <Skill目录>/scripts/ariadra.py --root . check` 接入基础命令。已有实现时使用 `check --consistency`，按适用条件增加覆盖规则和项目测试。项目 CI 使用可取得的固定版本，命令避免依赖开发机的绝对路径。没有 CI 时保留本地入口。

例如，新增文件位于现有扫描目录之外时，原命令可能仍返回成功。用 `impact --path` 核实该文件能否定位到设计，检查目录选择、排除项和提取器输入是否都覆盖新增文件。评审报告列出漏项，实施变更时更新所有受影响的入口并验证遗漏可被检测。覆盖统计中的文件数仅表示已纳入的范围。

## 从项目确定检查范围

1. 读取项目约束、需求、设计、构建清单、测试目录和 CI 入口。用 [impact](tools.md#影响查询) 从文件和编号双向查询，沿注册、调用和写入路径补查未命中的入口。
2. 从用户指定的风险、已有缺陷和跨文件约束选择可验证的行为。例如，增加一条路由后，哪些宿主必须暴露该方法和路径，哪些宿主必须拒绝。先核实现有用例实际比较了什么。已有覆盖时补缺失分支或反例。
3. 对每条规则明确判据原件、独立的实际来源、匹配标识、范围与例外、失败样例。用任务上下文记录这些信息，避免在项目中再维护一份清单。若两端都来自同一常量或同一生成文件，另找可观察结果。只有实现证据时，把未确认的业务约束单列，继续处理已有依据的部分。
4. 有多个适用规则时，先处理能导致数据丢失、访问范围变化、接口不兼容或文档遗漏的路径。按用户要求覆盖其余范围。无对应功能的项目跳过相关规则。

## 选择实现位置

| 已确认的检查对象 | 实现方式 |
| --- | --- |
| 编号、关联、链接、已标记模块图 | 复用 [Ariadra 一致性检查](tools.md#一致性检查)。 |
| 必查文件、关键关联 | 在项目配置中使用 `coverage.sources`、`coverage.bindings`。只在原件中登记实现位置。 |
| 存储键、持久化文件名和配置字段 | 复用 [`coverage.settings`](tools.md#覆盖规则与配置事实)。通过 `--facts` 提交名称与源码位置。项目测试另行验证[实际读写路径](#持久化配置的实际读写路径)。 |
| 涉及运行时注册、真实取值、行为边界、框架语义或项目特有文档结构 | 在项目现有测试框架中写独立断言。通用命令不接收任意代码、插件路径或自定义命令。 |

项目中已有测试工程时沿用其语言、依赖、命名和执行方式。例如，TypeScript 项目可以用编译器语法树和现有测试运行器，Python 项目可以用 `ast` 和 `unittest`。不要为了套用示例引入另一套运行环境。

## 从两端取证

按实际项目选择下表中的方法。表中例子不自动成为项目要求。

| 对象 | 判据与独立取证 | 可触发失败的变更 |
| --- | --- | --- |
| 分册、目录树与说明 | 从文档目录和源码根枚举真实文件与目录，对照总入口、返回链接、树层级、分支编号与说明。按项目规则排除生成物。 | 新增分册未收录，移动子目录后旧路径仍存在于说明 |
| 模块、图表与职责 | 复用通用模块检查。项目要求图表配对时，按功能章节核对图名、顺序、图前说明、索引和参与者。使用项目已有解析器验证实际语法。 | 删除控制流图、错换图前负责模块、损坏图表围栏 |
| HTTP、代理、消息与工具 | 从规范取得操作标识、方法、访问范围与参数。在测试宿主捕获实际注册或通过内存协议枚举，对不同宿主分别比较。 | 同路径换方法、漏掉一个宿主、增加未公开的操作、放宽参数边界 |
| 数据模型与迁移 | 从数据设计或独立契约取得字段、类型和约束，在临时库运行真实迁移后查询元数据。保留旧库升级、重复迁移和数据保留的行为用例。 | 删列、改类型、升级丢失已有记录 |
| 配置与权限 | 从条款取得缺省值、单位、上下限和失败策略，调用实际读取器或入口，对省略、覆盖、边界内外、损坏、重启分别断言。 | 把秒当毫秒、等号方向改变、无效配置放行 |
| 依赖与翻译 | 从架构许可和基准语言取约束，解析导入、公开导出、语言键与具名参数。区分类型导入、运行依赖和测试代码。 | 绕过公开入口、译文漏参数 |
| 性能与界面 | 从已确认预算和基准取判据，固定设备条件、样本、计时起止和重复次数，分别测冷启动、缓存命中、取消与过期结果。 | 超过预算、图片尺寸不符、旧请求覆盖新视图 |

## 持久化配置的实际读写路径

从已确认的需求、配置设计或兼容性契约取得位置和格式。文件要核对基准目录和相对路径，键值存储要核对作用域、命名空间和完整键名。期望位置不能取自被测常量、路径构造函数或提取器输出。位置尚未约定时，说明缺少的依据，继续验证已确认的行为。

按项目支持的方向分别执行，使用临时目录、隔离账户或测试存储。

1. **读取**　在约定位置直接预置可区别于默认值的有效数据，绕过被测保存入口。用新实例或按契约重新加载，通过真实读取入口核对返回结果。存在多个作用域时，在另一作用域放入不同值以验证隔离。
2. **写入**　通过真实保存入口提交新值，等待约定的写入完成条件，独立检查存储中的实际位置和内容。按契约核实旧值更新和其他位置未受影响。无法直接检查底层存储时，使用可独立观测目标位置和写入结果的测试宿主，缺少证据的方向列为未核实。
3. **反例**　在临时副本保留声明和文档，分别只改读取位置、只改写入位置，再让两者同时指向同一错误位置。核对相应断言失败并恢复复测。名称检查和同一实现的保存读回都可能在第三种情况下通过。只读评审仅在隔离副本验证，报告各方向的实际覆盖。

## 编写并交付

- 使用真实入口。优先使用内存宿主、临时目录和临时数据库。按项目授权启动外部进程。隔离个人数据、凭据、网络和生产服务，结束后释放资源。
- 先校验输入再比较。区分空结果与读取失败。列出范围内允许为空的情况。按稳定标识检查重复项后再建集合，双向报告缺失、多出及属性变化。只执行契约允许的规范化。对数值保留单位与等号边界。
- 诊断包含原件位置、实现入口、对象标识、期望和实际差异。敏感数据仅展示字段名。解析失败、必要输入缺失和未运行不能算作通过。
- 用正确样例运行一次。在临时副本或内存输入中，每次只改一侧的一个条件，检查命令须因预期差异返回非零，并核对具体诊断。恢复后重跑。原件已存在偏差时保留原判据，按授权修复或报告。禁止删减断言、缩小扫描范围或重录基准来消除失败。
- 复用原有测试发现机制或将脚本加入项目检查命令。串行执行时传递每一步的失败状态，管道中检查提取器退出码和输出有效性。已有 CI 在授权范围内复用同一命令。没有 CI 时提供可在本地执行的入口。保留项目原有测试独立运行能力。
- 同步受影响的验证说明、结构树和项目长期约束。交付时说明实际执行的目录、命令、覆盖对象、反例、结果与仍需人工核对的范围。仅请求评审时返回差异和可行的验证路径。

## 示例一　提取项目配置

以下示例配合[覆盖规则与配置事实](tools.md#覆盖规则与配置事实)中的项目配置和设计表。假定项目约定 `src/store.py` 中以 `_FILE` 结尾的模块级常量声明持久化文件名，例如 `STATE_FILE = "state.txt"`。将以下代码放入项目的 `checks/settings.py`，在项目根目录运行。实际项目若使用间接引用、模板字符串或框架注册，须改用对应的语法或注册信息。

```python
import ast
import json
from pathlib import Path

path = Path("src/store.py")
entries = []
for node in ast.parse(path.read_text(encoding="utf-8"), filename=str(path)).body:
    if not isinstance(node, ast.Assign):
        continue
    for target in node.targets:
        if not isinstance(target, ast.Name) or not target.id.endswith("_FILE"):
            continue
        value = node.value
        if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
            raise ValueError(f"{path}:{node.lineno} 无法提取 {target.id} 的文件名")
        entries.append({"path": path.as_posix(), "line": node.lineno, "key": value.value})
if not entries:
    raise ValueError(f"{path} 未找到文件名声明")
print(json.dumps({"settings": entries}))
```

检查入口先运行提取器，成功后把输出传给 `python <Skill目录>/scripts/ariadra.py --root . check --consistency --facts -` 的标准输入。添加一个未登记的 `_FILE` 常量时，检查报告该文件和行号。仅更改注释时，提取结果保持不变。不得将配置值或凭据作为名称输出。

## 示例二　独立核对数据库结构

此例使用 Python 标准库。项目约定 `docs/columns.md` 只包含一张三列表，`schema.sql` 是建立新库的实际入口。已有迁移框架的项目直接调用迁移入口。以下两段是临时项目的样例输入，接入真实项目时保留项目原件。

```markdown
| 表 | 列 | 类型 |
| --- | --- | --- |
| notes | id | INTEGER |
| notes | title | TEXT |
```

```sql
CREATE TABLE notes (id INTEGER PRIMARY KEY, title TEXT NOT NULL);
```

项目测试文件 `tests/test_columns.py` 从文档读取期望值，在内存数据库执行建表语句并查询实际列。测试只比较表名、列名和声明类型。主键、空值约束和数据迁移需要独立断言。

```python
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path


class ColumnContract(unittest.TestCase):
    # 工程检查 表结构与设计一致性
    def test_documented_columns(self):
        lines = Path("docs/columns.md").read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(lines[:2], ["| 表 | 列 | 类型 |", "| --- | --- | --- |"])
        expected = {}
        for line_no, row in enumerate(lines[2:], 3):
            where = f"docs/columns.md:{line_no}"
            self.assertTrue(row.startswith("|") and row.endswith("|"), where)
            cells = [cell.strip() for cell in row[1:-1].split("|")]
            self.assertTrue(len(cells) == 3 and all(cells), where)
            table, column, kind = cells
            self.assertNotIn((table, column), expected, f"{where} 重复列 {table}.{column}")
            expected[table, column] = kind.upper()
        self.assertTrue(expected, "docs/columns.md 缺少数据行")
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(Path("schema.sql").read_text(encoding="utf-8"))
            actual = {(table, column): kind.upper() for table, column, kind in db.execute(
                "SELECT t.name, c.name, c.type FROM sqlite_schema AS t "
                "JOIN pragma_table_info(t.name) AS c "
                "WHERE t.type = 'table' AND t.name NOT GLOB 'sqlite_*'"
            )}
        self.assertTrue(actual, "schema.sql 未创建业务表")
        missing = sorted(expected.keys() - actual.keys())
        extra = sorted(actual.keys() - expected.keys())
        changed = {key: (expected[key], actual[key]) for key in sorted(expected.keys() & actual.keys())
                   if expected[key] != actual[key]}
        self.assertFalse(missing or extra or changed,
                         f"docs/columns.md 与 schema.sql 差异，缺少 {missing}，"
                         f"多出 {extra}，类型变化（期望、实际）{changed}")
```

在项目根执行 `python -m unittest discover -s tests -v`。仅将建表语句中的 `title TEXT` 改为 `title INTEGER` 时，测试应指出 `notes.title` 类型差异。恢复后，分别尝试删除一条文档记录、增加重复行和清空数据行，确认每种情况都产生对应错误。

## 示例三　验证配置的读写位置

沿用示例一和[配置设计表](tools.md#覆盖规则与配置事实)。临时项目的 `src/store.py` 在调用方指定的根目录下使用 `profile/state.txt`，内容为 UTF-8 文本。接入已有项目时改用实际入口。

```python
from pathlib import Path

STATE_FILE = "state.txt"


def load(root):
    path = Path(root) / "profile" / STATE_FILE
    return path.read_text(encoding="utf-8") if path.exists() else "default"


def save(root, value):
    path = Path(root) / "profile" / STATE_FILE
    path.parent.mkdir(exist_ok=True)
    path.write_text(value, encoding="utf-8")
```

在 `tests/test_storage.py` 中按设计表给出相对路径。此例约定保存只产生一个状态文件。允许产生其他文件的项目按各自的契约核对。

```python
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.store import load, save


class StorageLocation(unittest.TestCase):
    # REQ-001
    def test_read_location(self):
        with TemporaryDirectory() as root:
            expected = Path(root) / "profile/state.txt"
            expected.parent.mkdir()
            expected.write_text("existing", encoding="utf-8")
            self.assertEqual(load(root), "existing", "读取 profile/state.txt")

    # REQ-001
    def test_write_location(self):
        with TemporaryDirectory() as root:
            save(root, "updated")
            files = [p.relative_to(root).as_posix() for p in Path(root).rglob("*") if p.is_file()]
            self.assertEqual(files, ["profile/state.txt"])
            self.assertEqual((Path(root) / "profile/state.txt").read_text(encoding="utf-8"), "updated")
```

保持 `STATE_FILE` 不变，仅将两处 `"profile"` 换成 `"other"`。保存后仍能读回刚写入的值，配置名称也与设计表匹配。读取断言会发现已有数据未被读取，写入断言会指出实际文件为 `other/state.txt`。

## 合并到项目命令

已有检查命令的项目直接接入原命令。以下 `checks/verify.py` 演示没有现成入口时如何组合上述三个示例。执行目录为项目根，首个参数是独立安装的 Skill 目录。项目和 CI 均可执行 `python checks/verify.py <Skill目录>`。每个子步骤通过后才运行下一步，原有单元测试仍可独立执行。

```python
from pathlib import Path
import subprocess
import sys
import unittest

cli = Path(sys.argv[1]) / "scripts" / "ariadra.py"
facts = subprocess.run([sys.executable, "checks/settings.py"], stdout=subprocess.PIPE)
if facts.returncode:
    raise SystemExit(facts.returncode)
report = subprocess.run([sys.executable, str(cli), "--root", ".", "check",
                         "--consistency", "--facts", "-"], input=facts.stdout)
if report.returncode:
    raise SystemExit(report.returncode)
sys.path.insert(0, str(Path.cwd()))
suite = unittest.defaultTestLoader.discover("tests")
if not suite.countTestCases():
    raise SystemExit("未发现项目测试")
raise SystemExit(0 if unittest.TextTestRunner().run(suite).wasSuccessful() else 1)
```

独立试运行时在临时项目提供上述三个示例的文件、工具指南中的项目配置和设计表，以及以下 `docs/requirements.md`。接入已有项目时使用其真实原件、构建命令和项目约束。

```markdown
本项目有 1 个软件配置项，即存储组件。

## 存储组件

### 功能需求

#### 状态保存

##### 状态文件

REQ-001　保存成功后，存储组件应更新本机状态文件。读取时文件缺失则使用默认值。
```
