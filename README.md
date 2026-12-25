# Ariadra

**Agent-Oriented Software Lifecycle Management Framework**

Ariadra 是面向 AI Agent 的软件生命周期管理框架。个人开发者可以用它在项目中维护需求、软件设计、决策依据、测试和 Agent 工作约束。即使更换客户端或丢失会话记录，开发者仍可从项目文件查明一项功能在哪里实现、为什么这样设计，以及修改后如何验证。

[存储示例](examples/storage/README.md)以默认压缩阈值从 1024 字节改为 2048 字节为例，说明如何定位写入代码和边界测试，以及为什么已保存的记录仍可读取。

## 在编程客户端使用

1. 将完整的 [skills/ariadra/](skills/ariadra/) 复制到客户端的 Skill 搜索目录，保留子目录。仅支持读取文件的客户端可让 Agent 按本地绝对路径打开 [SKILL.md](skills/ariadra/SKILL.md)。
2. 在客户端打开要开发的项目。客户端支持显式调用时可使用 `$ariadra`，也可以直接描述任务。
3. 已有项目可先做一次只读分析，再决定需要补充哪些资料。

> 使用 Ariadra 分析笔记保存功能。分别跟踪正常保存和空标题输入，指出需求、实现和测试的位置。仅从代码推断的行为单列为待确认事项。暂不修改文件。

### 按任务选择操作

可以用自然语言直接提出任务，也可以显式指定 `init`、`change` 或 `review`。同一个已有项目，操作取决于本次需要的结果。

| Agent 操作 | 适用范围 | 请求示例 |
| --- | --- | --- |
| [`init`](skills/ariadra/workflows/init.md) | 初始化资料，默认建立并运行文档与实现的一致性检查 | `$ariadra init` |
| [`change`](skills/ariadra/workflows/change.md) | 实施修改并自动维护受影响的检查 | `$ariadra change 将默认压缩阈值改为 2048 字节，保留已有记录的读法。` |
| [`review`](skills/ariadra/workflows/review.md) | 只读核对指定范围的检查覆盖、差异和证据 | `$ariadra review 评审压缩阈值变更。` |

例如，`$ariadra review 检查整个项目` 和 `$ariadra review 评审写入接口` 使用同一流程。两者均保持目标项目只读。确认需要修订的范围后，可用 `change` 实施修改。

用户明确提出的要求可作为开发依据。Agent 对实现中观察到的行为注明证据位置，未经确认的推断不作为验收判据。遇到冲突时保留原判据，只有依赖该决定的修改需要暂停。

三个流程中发现值得改进的实践经验时，Agent 都会[向用户确认](skills/ariadra/SKILL.md#实践经验的确认)是否将其沉淀为 Ariadra 通用能力。只有用户明确同意的内容才可纳入 Ariadra。

### 一致性检查随项目维护

在目标项目中执行 `$ariadra init` 即包含检查接入。已有实现时，Agent 复用现有规则和测试框架，补齐影响映射、通用检查与专用断言，提供统一的本地命令并接入已有 CI。再次初始化时只补缺项。尚无实现时先建立基础资料检查，首次加入实现后由 `change` 补齐。明确要求只编写文档时保留原脚本和 CI。

例如，新增配置文件时，`change` 自动核对存储入口、配置设计和验证命令，按需更新提取器与反例。`review` 从实际读写点核查是否有目录被排除、键名未提取或断言未运行，保留项目文件。

三个操作由 Agent 按 Skill 执行。只复制 `skills/ariadra/` 即可读取[项目专用检查指南](skills/ariadra/references/project-checks.md)和可运行示例。配置提取器向 Ariadra 提供名称和源码位置。项目测试在隔离环境中预置已有数据、检查保存结果，分别验证[持久化配置的实际读写路径](skills/ariadra/references/project-checks.md#持久化配置的实际读写路径)。

## 试用三个只读脚本命令

Agent 操作由 Skill 解释。本地脚本只提供 `next-id`、`check` 和 `impact`，各操作均可按需调用。在 Ariadra 仓库根目录使用 Python 3.10+ 标准库即可运行以下示例，无需注册 Skill 或安装第三方包。按工作区差异查询时还需要 Git。

```sh
python skills/ariadra/scripts/ariadra.py --root examples/storage check --item 存储组件
python skills/ariadra/scripts/ariadra.py --root examples/storage impact --id REQ-001
python skills/ariadra/scripts/ariadra.py --root examples/storage next-id REQ
```

| 只读命令 | 示例结果 |
| --- | --- |
| `check` | 核对软件配置项、功能块与子功能层级，确认配置项为存储组件。5 条需求均有关联设计。`warnings` 和 `errors` 均为空。 |
| `impact` | REQ-001 对应 [ARCH-001 写入编码模块](examples/storage/docs/design.md#arch-001-写入编码模块)和 [ADR-001 压缩标记](examples/storage/docs/decisions/ADR-001.md)。`evidence` 标明关联所在的文档行号。 |
| `next-id` | 返回 `REQ-006`。仅查询编号，不预留或写入。 |

运行示例自己的测试，核对默认值、合法端点、异常输入和历史记录读回。

```sh
python -m unittest discover -s examples/storage/tests -t examples/storage -v
```

## 接入自己的项目

脚本路径指向 Ariadra 的发行目录，`--root` 指向已存在的目标项目。`--path` 使用相对目标项目根目录的路径。普通 Markdown 项目可直接使用。需要调整[扫描范围](skills/ariadra/references/tools.md#可选的扫描范围)、登记配置项或启用覆盖规则时添加 `.ariadra/config.json`。

开发者确认交付对象后，可在 `.ariadra/config.json` 中登记 `items`。每次检查自动核对配置项清单、功能块和末级条款。需求采用[分层格式](skills/ariadra/references/requirements.md)，外部角色和行为由 Agent 对照用户要求评审。

按实际规模选用下列资料。已有项目可沿用原目录、文档和测试框架。移除 Skill 后仍能直接阅读、修改和验证项目。

| 信息 | 小项目中的存放位置 | 需要更新的条件 |
| --- | --- | --- |
| [需求](skills/ariadra/references/requirements.md) | README 或 `docs/requirements.md` | 用户可观察的行为、边界或验收条件变化 |
| [设计](skills/ariadra/references/design.md) | `docs/design.md` | 配置项组成与用法、模块、接口、配置参数、数据流或控制流变化 |
| [决策](skills/ariadra/references/decisions.md) | 按需建立 `docs/decisions/` | 重要取舍会限制后续修改，且难以从代码还原理由 |
| [验证](skills/ariadra/references/verification.md) | 项目原有测试和检查规则 | 新增行为、修复缺陷或改变验收条件 |
| [项目专用检查](skills/ariadra/references/project-checks.md) | 项目测试目录、检查命令及已有 CI 入口 | 项目契约、实际注册方式、配置来源或验证范围变化 |
| [工作约束](skills/ariadra/references/agent-instructions.md) | `AGENTS.md` | 入口、运行命令或长期开发限制变化 |

已有项目重新设计前，先[评估现有边界](skills/ariadra/references/design.md#现状评估与目标设计)，从多个入口核对同一状态的写入和读回。以目标结构为正文，列明当前差异、职责迁移和切换条件。

### 需求说明的组织方式

小项目在 `docs/requirements.md` 中按软件配置项分章。复杂项目以 `docs/requirements/requirements.md` 为总入口，统一说明各项的使用者和功能范围，并链接到同目录下各配置项的分册。每册包含该项完整的功能、约束和接口。整条要求及附表完全一致时可引用其他配置项的编号。详见[需求文件组织规则](skills/ariadra/references/requirements.md#单文件与按配置项分册)。

### 设计说明的组织方式

按[阅读和维护范围](skills/ariadra/references/design.md#单文件与分册)选择文件结构。

| 项目 | 入口 | 内容组织 |
| --- | --- | --- |
| 小项目 | `docs/design.md` | 用标题和页内链接组织内容，相关章节可以合并。见[存储设计](examples/storage/docs/design.md)。 |
| 复杂项目 | `docs/design/design.md` | 以架构设计和详细设计为主，按需增加接口、数据和配置等专项设计。总入口与各分册双向链接。 |

[软件设计说明](skills/ariadra/references/design.md#组织设计说明)从系统边界、设计目标和主要取舍开始。架构设计内先说明[分层与依赖](docs/design.md#架构分层)，再在[模块总表](docs/design.md#模块划分与职责)列出主要职责、协作边界和需求章节。[项目结构](docs/design.md#项目结构与软件配置项)使用[一棵完整结构树](skills/ariadra/references/design.md#项目结构树与分支说明)逐级标明目录和关键文件的职责。树下按编号和完整相对路径解释各主要分支的边界、产物及运行入口。

各级模块采用“职责名称＋模块”的命名方式。详细设计按功能说明模块协作、参数生效和状态变化，分别绘制 Mermaid 数据流图和控制流图，数据流图用架构设计的模块标识和全称连接数据提供方与接收方，箭头标明载荷。图前用文字说明负责模块、读写边界、分支条件与失败结果。工具按模块表逐行展开对应的需求章节，跨章节的个别条款可直接写编号。迁移目录时核对[扫描范围](skills/ariadra/references/tools.md#可选的扫描范围)。默认范围不含 README，使用 README 登记需求时须在 `documents` 中同时列出 README 和其他需要扫描的资料。`check` 检查结构和关联，Agent 按[完整性复核](skills/ariadra/references/design.md#完整性复核)核对设计内容和阅读路径。

复杂项目用[模块分解图和协作图](skills/ariadra/references/design.md#模块分解与协作图)分别描述组成和业务交接。`check --consistency --module-graphs` 要求三类图齐全并与职责总表一致。小项目的模块组成可用一张分解图说明，见[本项目示例](docs/design.md#模块划分与职责)。单层归属明确时可只列职责表。各功能仍分别提供数据流图与控制流图。图中标记与检查范围见[工具说明](skills/ariadra/references/tools.md#模块图检查)。

### 变更与持续集成

需求允许没有测试。每个已有产品用例在声明上一行标注实际验证的需求，例如 `# REQ-001`。纯工程检查写明检查对象。以下命令从存储示例的用例反查需求，或按编号定位用例。其他语言可以接入[用例清单](skills/ariadra/references/tools.md#用例检查与查询)。

```sh
python skills/ariadra/scripts/ariadra.py --root examples/storage check --cases tests
python skills/ariadra/scripts/ariadra.py --root examples/storage impact --cases tests --id REQ-004
```

开发前用 `impact` 定位影响范围。交付前在已有实现的项目执行 `python skills/ariadra/scripts/ariadra.py --root . check --consistency --links README.md`，核查交付范围到实现的关联和本地导航。普通 `check` 仍可用于编写中的项目。详见[检查规则](skills/ariadra/references/tools.md#一致性检查)。

项目可通过[覆盖规则](skills/ariadra/references/tools.md#覆盖规则与配置事实)指定必查源码目录、文件类型和关键需求关联。启用配置记录核对时，项目提取器通过 `--facts -` 或项目内 JSON 文件提供名称和源码位置，Ariadra 只读核对设计表格。变更涉及多个分册时，按[变更类型](skills/ariadra/references/verification.md#按变更类型核对)复核未自动判断的行为。

CI 可固定整个 `skills/ariadra/scripts/` 的版本并复用本地命令。业务项目自行检查接口、配置、数据库迁移和依赖边界。Agent 按[一致性复核](skills/ariadra/references/verification.md#一致性复核)对照变化的行为和断言，报告未核实范围。

## 维护 Ariadra

本仓库使用[独立配置](.ariadra/config.json)管理框架自身。框架和存储示例分别编号。以下资料供评审。

- [需求规格说明](docs/requirements.md)区分 Agent 任务与本地工具行为。
- [软件设计](docs/design.md)说明发行目录、模块依赖、三个操作的资料流向，以及各命令的配置、处理分支和异常结果。
- 设计依据包括[单一入口](docs/decisions/ADR-001.md)、[读取原件](docs/decisions/ADR-002.md)、[关联提取](docs/decisions/ADR-004.md)、[分级检查](docs/decisions/ADR-005.md)和[影响范围](docs/decisions/ADR-006.md)。[ADR-003](docs/decisions/ADR-003.md)记录已停止使用的状态，原方案内容未知。
- [项目工作约束](AGENTS.md#运行与检查)列出运行环境和测试命令。[自动化测试](tests/)覆盖本地工具、Skill 发行目录和示例接入。

当前仓库尚未指定开源许可证。
