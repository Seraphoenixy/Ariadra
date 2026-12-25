# 存储示例

本项目演示如何从需求找到实现和决策。所有编号只在本目录内有效。示例资料待评审，运行环境为 Python 3.10+ 标准库。

## 默认阈值在哪里生效

调用方省略阈值时，[`encode`](storage.py) 按原始字节数决定是否压缩。

| 输入 | 写入结果 | 验证位置 |
| --- | --- | --- |
| 默认阈值，1023 字节 | 返回未压缩标记和原始字节串 | `test_default` |
| 默认阈值，1024 字节 | 返回已压缩标记和压缩结果 | `test_default` |
| 显式阈值为 1 或 65536 | 接受两个端点，在数据长度达到阈值时压缩 | `test_limits` |
| 阈值为 0、65537、布尔值或非整数 | 抛出 `ValueError`，不返回记录 | `test_invalid` |
| 先后使用不同阈值写入相同内容 | 两种记录都能逐字节还原 | `test_read_old` |

输入条件见[存储需求](docs/requirements.md)，读写路径见[存储设计](docs/design.md)。调用方须一起保存压缩标记和内容。`decode` 按记录标记决定是否解压，因此改变后续写入阈值不需要重写已有记录。选择依据见 [ADR-001](docs/decisions/ADR-001.md)。

## 从不同起点查询

在 **Ariadra 仓库根目录** 执行。`--path` 相对于 `examples/storage`。

```sh
python skills/ariadra/scripts/ariadra.py --root examples/storage check
python skills/ariadra/scripts/ariadra.py --root examples/storage impact --id REQ-001
python skills/ariadra/scripts/ariadra.py --root examples/storage impact --path storage.py
python skills/ariadra/scripts/ariadra.py --root examples/storage check --cases tests
python skills/ariadra/scripts/ariadra.py --root examples/storage impact --cases tests --id REQ-004
```

检查应找到 5 条需求，每条都能定位到设计。查询范围取决于起点。

| 起点 | `direct` 直接命中 | `related` 关联项 |
| --- | --- | --- |
| `REQ-001` | 默认值需求 | ARCH-001、ADR-001 |
| `storage.py` | ARCH-001、ARCH-002 | 5 条需求及 ADR-001 |

查询单条需求时，`files` 给出实现文件，`evidence` 给出文档中的关联位置。示例行为由[存储测试](tests/test_storage.py)独立验证。

## 复核一次变更

在本目录的独立副本中，将默认值从 1024 改为 2048 字节。

1. 更新 REQ-001、ARCH-001 和 `encode` 的默认参数。
2. 在 `test_default` 中验证 2047 字节保持原样，2048 字节开始压缩。
3. 保持显式阈值范围、比较符和记录格式不变。核对读取已有记录仍按标记解码。

在**示例副本根目录**执行以下命令。预期 4 个用例全部通过。项目约束见 [AGENTS.md](AGENTS.md)。

```sh
python -m unittest discover -s tests -v
```
