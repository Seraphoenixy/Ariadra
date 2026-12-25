# Ariadra 项目工作约束

## 入口与边界

- 使用[仓库内的 Skill](skills/ariadra/SKILL.md)。发行单元为 `skills/ariadra/`，单独复制后入口、流程、指南和脚本须可用。脚本只读目标项目。涉及写入的测试使用临时目录。
- [根配置](.ariadra/config.json)限定框架文档范围。[存储示例](examples/storage/README.md)使用独立编号，查询时指定 `--root examples/storage`。
- [需求](docs/requirements.md)区分 Agent 和工具的行为。[设计](docs/design.md#24-修改入口)列出修改位置及对应测试。[决策](docs/decisions/)保留长期取舍与历史依据。
- 仅修改授权范围内的资料。文字只陈述行为、条件和结果。仅在必要且获授权时使用子代理。

## 运行与检查

在仓库根目录使用 Python 3.10+ 标准库，无需编译。Git 差异测试需要 Git。

| 范围 | 命令 |
| --- | --- |
| 命令行、追溯和 Git 差异 | `python -m unittest discover -s tests -p test_cli.py -v` |
| Markdown、文件关联和扫描范围 | `python -m unittest discover -s tests -p test_discovery.py -v` |
| Skill 操作、独立发行、指南和示例接入 | `python -m unittest discover -s tests -p test_project.py -v` |
| 框架资料与本地链接 | `python -m unittest discover -s tests -p check_docs.py -v` |
| 已有用例的需求标注 | `python -B skills/ariadra/scripts/ariadra.py --root . check --cases tests --cases tests/check_docs.py` |
| 存储示例行为 | `python -m unittest discover -s examples/storage/tests -t examples/storage -v` |

普通修改只运行涉及的测试文件和对应检查。跨模块修改增加相关集成路径。仅架构级修改执行全量回归，用 `python -m unittest discover -s tests -v` 运行前三组，再运行资料和示例检查。

定位资料缺口时运行 `python skills/ariadra/scripts/ariadra.py --root . check`。无法自动验证的部分简述未验证范围，不另建复核清单。
