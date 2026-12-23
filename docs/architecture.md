# Ariadra 软件架构设计

待评审。本设计说明[需求](requirements.md)如何落实到 Skill、目标项目文件和本地命令。接手项目时，可先读下例，再按修改对象查阅相应章节。

## 1 从一次修改定位资料

开发者提出“把默认压缩阈值改为 2048 字节”。在[存储示例](../examples/storage/README.md)中，调用方传入的显式阈值和已保存记录的读法都应保持不变。

在仓库根目录执行 `python skills/ariadra/scripts/ariadra.py --root examples/storage impact --id REQ-001`。以下编号属于示例项目。

| 查阅顺序 | 所得信息 | 对本次修改的作用 |
| --- | --- | --- |
| [默认值要求](../examples/storage/docs/SRS.md#写入记录) | 省略阈值时使用 1024 字节 | 仅修改这项默认值，保留显式阈值的范围和比较规则 |
| [写入设计](../examples/storage/docs/SAD.md#arch-001-写入编码)和 [encode](../examples/storage/storage.py) | 默认参数在编码入口生效 | 核对调用方是否省略参数，同步默认参数和设计说明 |
| [压缩标记的选择依据](../examples/storage/docs/decisions/ADR-001.md) | 读取方按记录标记解码 | 读取路径和记录格式保持不变 |
| [边界与读回测试](../examples/storage/tests/test_storage.py) | 默认值用例覆盖阈值前一个字节和等号边界 | 更新为 2047 和 2048 字节，复测显式阈值、非法输入及历史记录读回 |

查询结果能定位文件。实际修改范围还取决于调用方如何使用参数。仅请求影响分析时，`review` 返回上述范围和验证建议，项目文件保持原样。用户授权修改默认值后，`change` 在指定范围内实施变更。

## 2 系统边界

```mermaid
flowchart TD
    U[开发者] -->|请求与决定| A[客户端中的 Agent]
    S[Skill 入口] -->|选择流程与指南| A
    A -->|读取或按授权修改| P[目标项目文档、源码与测试]
    A -->|指定项目根目录| C[本地命令]
    C -->|读取原件与标注| P
    C -->|仅工作区查询| G[Git]
    C -->|编号、诊断或关联位置| A
    A -->|执行项目原有命令| T[构建和测试]
    T -->|实测结果| A
    A -->|变更、证据及未决事项| U
```

- **客户端**提供文件访问和命令执行环境。开发者决定需求和有歧义的关键选择。
- **Skill** 随 `skills/ariadra/` 独立分发。Agent 读取适用规则、核对语义并在授权范围内修改原件。
- **目标项目**保存可直接阅读的资料、实现和测试。项目可以只使用 Markdown 和现有测试框架。
- **本地工具**在一次调用中建立内存目录，返回结果后结束。工具只读项目文件，不导入测试模块，不代替项目的测试命令。

## 3 Agent 处理路径

### ARCH-001 任务分派与权限

关联需求　REQ-001、REQ-009、REQ-010、REQ-011、REQ-020

实现位置　[Skill 入口](../skills/ariadra/SKILL.md)、[客户端入口信息](../skills/ariadra/agents/openai.yaml)

Agent 读取工作约束，按交付结果从同一入口选择流程。自然语言和显式操作名共用下列分派规则。

| 请求 | 操作与流程 | 边界 |
| --- | --- | --- |
| 建立或补充缺少的工程资料 | [`init`](../skills/ariadra/workflows/init.md) | 保留已有资料和原有实现 |
| 实施修改或修订已过期的资料 | [`change`](../skills/ariadra/workflows/change.md) | 只写入用户授权的对象 |
| 只需分析结果、差异清单或评审意见 | [`review`](../skills/ariadra/workflows/review.md) | 保持目标项目只读 |

已有代码时，补建缺失的设计说明属于 `init`，按已决定的变更更新现有设计属于 `change`，检查设计是否过期属于 `review`。项目规模和检查范围不改变操作名。冲突未解决时只暂停相关修改。

每项操作对应一份同名流程。Agent 按需选取指南和只读命令。操作选择由 Skill 说明，命令行只解析 `next-id`、`check` 和 `impact`。选择依据见 [ADR-001](decisions/ADR-001.md)。

### ARCH-010 建立资料

关联需求　REQ-002、REQ-003、REQ-012、REQ-013、REQ-014、REQ-015、REQ-016、REQ-017、REQ-018、REQ-064

实现位置　[建立资料](../skills/ariadra/workflows/init.md)、[需求指南](../skills/ariadra/references/requirements.md)、[架构指南](../skills/ariadra/references/architecture.md)、[决策指南](../skills/ariadra/references/decisions.md)、[验证指南](../skills/ariadra/references/verification.md)、[工作约束指南](../skills/ariadra/references/agent-instructions.md)

新项目从用户任务提取可验收结果，确定模块分工、失败路径和验证方法。已有项目先沿现有入口追踪正常与失败路径，核对文档、实现和断言。推断的行为附证据列为待确认事项，无法还原的动机注明未知。

两种情况均按项目规模和现有目录补齐用户要求的内容。资料随代码保存，链接采用项目内路径，测试由项目原有命令执行。移除 Skill 不改变项目的运行依赖。

### ARCH-007 维护项目

关联需求　REQ-003、REQ-019、REQ-020、REQ-021、REQ-022、REQ-023、REQ-025

实现位置　[维护项目](../skills/ariadra/workflows/change.md)、[验证指南](../skills/ariadra/references/verification.md)

先确定要改变和保持的行为，反查关联设计和用例，再沿代码补查未标注的调用方。功能变化时同步需求、设计、实现和断言。仅内部结构变化时沿用原判据。长期开发规则改变时才调整项目工作约束。

实现已先行修改时，按用户给出的变更依据检查差异。仅要求同步资料时，保留代码和测试。修复缺陷时记录触发输入、预期和实测结果，修复后按同一条件复测。

### ARCH-011 只读评审

关联需求　REQ-003、REQ-011、REQ-017、REQ-018、REQ-024、REQ-026、REQ-027、REQ-028、REQ-066

实现位置　[只读评审](../skills/ariadra/workflows/review.md)

从需求、文件或工作区差异定位关联资料。接手项目时还原功能入口、设计依据和验证方法。核对差异时分别指出实现偏差和过期资料。仅有实现证据时单列待确认行为。

指定范围时沿直接相关的调用、数据和验证路径核查。用户要求检查整个项目时，再从实际入口、主要模块和测试目录反查未登记的行为。交付结果说明证据、影响和未检查范围，保持项目文件不变。

## 4 本地工具处理路径

[命令入口](../skills/ariadra/scripts/ariadra.py)解析 `--root` 和子命令。项目根目录决定路径边界。显式查询和结构检查只需 Python 标准库。以下各步共用同一次读取产生的目录。

```mermaid
flowchart LR
    A[读取范围与 Markdown] --> B[登记定义与位置]
    B --> C[解析引用]
    C --> D[next-id]
    C --> E[读取测试标注]
    E --> F[check]
    E --> H[impact]
    G[显式起点或 Git 差异] --> H
```

### ARCH-003 扫描范围与编号

关联需求　REQ-005、REQ-007、REQ-033、REQ-034、REQ-035、REQ-036、REQ-040、REQ-042、REQ-043、REQ-065

实现位置　[命令分派](../skills/ariadra/scripts/ariadra.py)、[目录与编号](../skills/ariadra/scripts/catalog.py)、[工具说明](../skills/ariadra/references/tools.md)

`configuration` 按字段合并默认扫描范围与可选的 `.ariadra/config.json`。`local` 校验路径及解析后的目标。递归扫描跳过依赖目录、构建产物、目录链接和独立子项目。本仓库将条目定义范围限定为需求、架构和决策原件，将测试范围限定为 `tests/`。框架和存储示例分别管理编号。

`read_catalog` 先登记所有定义，再处理引用，允许引用写在定义之前。`Catalog.add` 遇到重号即报告两处位置。`next_id` 跳过测试扫描，只对现存同类正式编号求最大值。缺失指定文档范围时停止发号。删除最大编号后该编号可能再次出现，多个工作区也可能得到相同结果。详见 [ADR-002](decisions/ADR-002.md) 和 [ADR-004](decisions/ADR-004.md)。

### ARCH-008 文档条目与文件链接

关联需求　REQ-037、REQ-038、REQ-041、REQ-044、REQ-045、REQ-046

实现位置　[文本识别](../skills/ariadra/scripts/discovery.py)、[关联登记](../skills/ariadra/scripts/catalog.py)

`markdown` 跳过示例围栏、缩进、引用和注释，保留行号。`sections` 以编号行开始条目，同级或更高层标题结束当前章节。未编号设计章节明确列出关联需求时，以文件路径和章节标题定位。重命名会改变该位置。

`references` 提取编号、字段和链接。`resolve_link` 从文档目录解析 Markdown 链接，明确的测试或实现字段优先于文件命名规则。直接填写的路径按项目根目录解析。`connect` 将不同类别的关联按决策指向设计、设计指向需求的方向登记。无法解析的编号保留引用位置供诊断。提取规则见 [ADR-004](decisions/ADR-004.md)。

### ARCH-009 测试标注

关联需求　REQ-047、REQ-048

实现位置　[测试发现](../skills/ariadra/scripts/catalog.py)、[静态提取](../skills/ariadra/scripts/discovery.py)

`add_tests` 读取约定的测试文件或配置指定的范围。Python 用语法树识别测试函数名和文档字符串，用词法标记读取注释。其他语言只按行识别独立注释及从行首开始的块注释，复杂字符串中的类注释文本可能误判。

`associate` 对文件路径去重，另在 `evidence` 中保留标注行号和可识别的测试函数名。没有可识别标注时可在文档中直接引用测试文件。静态提取的取舍见 [ADR-004](decisions/ADR-004.md)。

### ARCH-004 结构检查与诊断

关联需求　REQ-041、REQ-051、REQ-052、REQ-053、REQ-063

实现位置　[结构检查](../skills/ariadra/scripts/relations.py)、[命令返回](../skills/ariadra/scripts/ariadra.py)

`inspect` 逐项检查工作约束、文件和关联，再按需求编号汇总。一个需求关联多个设计只计一次。有验证文件且所列文件均存在时，才计入验证文件齐全的需求数。

| 条件 | 处理结果 |
| --- | --- |
| 缺少设计、测试或实现关联 | 记入 `warnings`，仅有提示时返回 0 |
| 明确引用的文件或编号不存在，或测试解析失败 | 记入 `errors`，`check` 返回 1，仍报告其他可检查的条目 |
| 解析无法继续，如编号冲突、配置无效或路径越界 | 向标准错误输出原因，返回 2，修正原件后重新运行 |

结构检查不判断需求依据、设计合理性或用例是否通过。分级依据见 [ADR-005](decisions/ADR-005.md)。

### ARCH-005 变更影响定位

关联需求　REQ-004、REQ-055、REQ-056、REQ-057、REQ-067、REQ-068、REQ-069

实现位置　[查询入口](../skills/ariadra/scripts/ariadra.py)、[文件差异与关联选择](../skills/ariadra/scripts/relations.py)

1. `impact` 接收编号或路径。未指定起点时，`changed` 从 Git 收集工作区差异和未跟踪文件。改名按删除与新增处理，尚无提交时纳入暂存文件。
2. 按文档、实现文件或验证文件取得直接命中项。仅从验证路径命中的条目按测试查询处理。显式指定同一编号时按编号查询处理。
3. `related_entries` 从每个直接命中项分别选取关联。需求经直接设计查决策，决策经直接设计查需求。设计只取直接关联。测试只回查直接相关的需求和设计。结果合并去重，选择依据见 [ADR-006](decisions/ADR-006.md)。
4. 返回直接项、关联项、原文位置、实现和验证路径及证据。配置和工作约束单列，未映射路径留给 Agent 核查。读取范围缺失影响所有查询，其余诊断按相关条目和文件筛选。

查询只使用当前原件。被删除的关联需查阅 Git 历史，未记入资料的调用关系须从源码确认。

## 5 修改入口

| 修改对象 | 先查阅 | 验证方式 |
| --- | --- | --- |
| 操作选择、资料写法 | [入口](../skills/ariadra/SKILL.md)及对应流程和指南 | [独立发行测试](../tests/test_project.py)及指南示例的关联检查 |
| 编号、链接或测试识别 | [catalog.py](../skills/ariadra/scripts/catalog.py) 和 [discovery.py](../skills/ariadra/scripts/discovery.py) | [标注提取与反查](../tests/test_discovery.py) |
| 诊断、路径查询或 Git 差异 | [relations.py](../skills/ariadra/scripts/relations.py) 和 [ariadra.py](../skills/ariadra/scripts/ariadra.py) | [命令行用例](../tests/test_cli.py) |
| 项目目录或分发路径 | [.ariadra/config.json](../.ariadra/config.json) 和 Skill 内相对链接 | [资料与链接检查](../tests/check_docs.py) |

例如，调整编号分配时，在仓库根目录执行 `python skills/ariadra/scripts/ariadra.py --root . impact --id REQ-007`。从 ARCH-003 定位 `Catalog.next_id`，核对同类最大值、重号和文档缺失用例。检查未编号设计是否仍能反查且不占用正式编号。

运行命令和回归范围见 [AGENTS.md](../AGENTS.md#运行与检查)。
