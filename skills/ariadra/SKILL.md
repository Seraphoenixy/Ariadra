---
name: ariadra
description: 用户要求使用 Ariadra、建立项目资料、维护需求与设计、分析变更影响或评审项目时使用。根据请求选择 init、change 或 review。普通编码和测试请求无需启动完整流程。
---

# Ariadra

确定目标项目，读取适用的工作约束。用户可直接描述任务，也可指定操作名。按交付目标选择下表中的流程，只读取本次需要的指南。

| Agent 操作 | 适用请求 | 写入范围 |
| --- | --- | --- |
| [`init`](workflows/init.md) | 为新项目建立资料，或从已有项目梳理并补建缺失资料 | 按需创建或补充指定资料，保留已有内容 |
| [`change`](workflows/change.md) | 实施功能变更、修复缺陷、重构，或根据已授权的变更同步资料和测试 | 只修改授权范围内受影响的文件 |
| [`review`](workflows/review.md) | 分析现状或变更影响、核对差异、评审指定范围或检查整个项目 | 只读，直接返回结果 |

仅请求分析、比较或建议时使用 `review`。操作名不扩大授权范围。用户同时要求分析和实施时，先说明影响，再按授权执行相应修改。

## 工程资料

按需读取[需求](references/requirements.md)、[架构](references/architecture.md)、[决策](references/decisions.md)、[验证](references/verification.md)或[工作约束](references/agent-instructions.md)。沿用项目已有格式，示例中的编号、路径和命令按目标项目替换。

用户明确提出的要求可作为开发依据。仅从实现或测试推断的行为列为待确认事项，注明证据位置。不得按实现擅自改写要求或验收判据。遇到冲突、影响实现的歧义、重大设计选择或不可逆风险时，列明影响，仅暂停依赖用户决定的修改。

## 本地工具

三个操作均由 Agent 执行。按需调用[只读脚本](references/tools.md)查询编号（`next-id`）、检查引用（`check`）或定位关联（`impact`）。工具不写入项目资料，验证结论以实际断言和执行结果为准。
