# Ariadra

**Agent-Oriented Software Lifecycle Management Framework**

Ariadra 是面向 AI Agent 的软件生命周期管理框架。个人开发者可以用它在项目中维护需求、架构设计、决策依据、测试和 Agent 工作约束。即使更换客户端或丢失会话记录，开发者仍可从项目文件查明一项功能在哪里实现、为什么这样设计，以及修改后如何验证。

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
| [`init`](skills/ariadra/workflows/init.md) | 为新项目建立资料，或为已有项目补齐缺失的部分 | 为现有存储模块补写设计说明，保留已有需求和代码。 |
| [`change`](skills/ariadra/workflows/change.md) | 实施功能变更、修复缺陷、重构或同步资料 | 默认阈值已按要求改为 2048 字节，只更新相关需求和设计。 |
| [`review`](skills/ariadra/workflows/review.md) | 只读分析现状、评估影响、核对差异或评审局部与整个项目 | 核对压缩阈值的需求、实现和断言，只列出差异。 |

例如，`$ariadra review 检查整个项目` 和 `$ariadra review 评审写入接口` 使用同一流程。两者均保持目标项目只读。确认需要修订的范围后，可用 `change` 实施修改。

用户明确提出的要求可作为开发依据。Agent 对实现中观察到的行为注明证据位置，未经确认的推断不作为验收判据。遇到冲突时保留原判据，只有依赖该决定的修改需要暂停。

## 试用三个只读脚本命令

Agent 操作由 Skill 解释。本地脚本只提供 `next-id`、`check` 和 `impact`，各操作均可按需调用。在 Ariadra 仓库根目录使用 Python 3.10+ 标准库即可运行以下示例，无需注册 Skill 或安装第三方包。按工作区差异查询时还需要 Git。

```sh
python skills/ariadra/scripts/ariadra.py --root examples/storage check
python skills/ariadra/scripts/ariadra.py --root examples/storage impact --id REQ-001
python skills/ariadra/scripts/ariadra.py --root examples/storage next-id REQ
```

| 只读命令 | 示例结果 |
| --- | --- |
| `check` | 5 条需求均有关联设计和验证文件。`warnings` 和 `errors` 均为空。 |
| `impact` | REQ-001 对应 [ARCH-001 写入编码](examples/storage/docs/SAD.md#arch-001-写入编码)和 [ADR-001 压缩标记](examples/storage/docs/decisions/ADR-001.md)。`evidence` 可定位到 [test_default](examples/storage/tests/test_storage.py)。 |
| `next-id` | 返回 `REQ-006`。仅查询编号，不预留或写入。 |

运行示例自己的测试，核对默认值、合法端点、异常输入和历史记录读回。

```sh
python -m unittest discover -s examples/storage/tests -t examples/storage -v
```

## 接入自己的项目

脚本路径指向 Ariadra 的发行目录，`--root` 指向已存在的目标项目。`--path` 使用相对目标项目根目录的路径。普通 Markdown 项目可直接使用。需要调整[扫描范围](skills/ariadra/references/tools.md#可选的扫描范围)时才添加 `.ariadra/config.json`。

按实际规模选用下列资料。已有项目可沿用原目录、文档和测试框架。移除 Skill 后仍能直接阅读、修改和验证项目。

| 信息 | 小项目中的存放位置 | 需要更新的条件 |
| --- | --- | --- |
| [需求](skills/ariadra/references/requirements.md) | README 或 `docs/requirements.md` | 用户可观察的行为、边界或验收条件变化 |
| [架构](skills/ariadra/references/architecture.md) | `docs/architecture.md` | 模块职责、接口或关键路径变化 |
| [决策](skills/ariadra/references/decisions.md) | 按需建立 `docs/decisions/` | 重要取舍会限制后续修改，且难以从代码还原理由 |
| [验证](skills/ariadra/references/verification.md) | 项目原有测试和检查规则 | 新增行为、修复缺陷或改变验收条件 |
| [工作约束](skills/ariadra/references/agent-instructions.md) | `AGENTS.md` | 入口、运行命令或长期开发限制变化 |

需要自动追溯时，在需求中定义编号，在设计中引用编号并标明实现位置，在测试中标注相同编号。默认扫描范围不含 README，使用 README 登记需求时应在 `documents` 中同时列出 README 和其他需要扫描的资料。详见[本地工具说明](skills/ariadra/references/tools.md)。

## 维护 Ariadra

本仓库使用[独立配置](.ariadra/config.json)管理框架自身。框架和存储示例分别编号。以下资料供评审。

- [需求规格说明](docs/requirements.md)区分 Agent 任务与本地工具行为。
- [架构设计](docs/architecture.md)从一次默认值修改说明模块协作、数据流和修改入口。
- 设计依据包括[单一入口](docs/decisions/ADR-001.md)、[读取原件](docs/decisions/ADR-002.md)、[关联提取](docs/decisions/ADR-004.md)、[分级检查](docs/decisions/ADR-005.md)和[影响范围](docs/decisions/ADR-006.md)。[ADR-003](docs/decisions/ADR-003.md)保留已停止使用的方案。
- [项目工作约束](AGENTS.md#运行与检查)列出运行环境和测试命令。[自动化测试](tests/)覆盖本地工具、Skill 发行目录和示例接入。

当前仓库尚未指定开源许可证。
