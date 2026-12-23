# 存储示例工作约束

在本目录运行 `python -m unittest discover -s tests -v`。使用 Python 3.10 及以上版本的标准库。编解码接口位于 [storage.py](storage.py)。

按[需求](docs/SRS.md)和[设计](docs/SAD.md)核对受影响的接口。在测试函数的文档字符串中标明需求编号。调整阈值规则时核对默认值、等号边界、非法配置和历史读回。调整记录格式时同步检查读写接口并更新[决策记录](docs/decisions/ADR-001.md)。变更完成时列出对应需求、设计与测试结果。
