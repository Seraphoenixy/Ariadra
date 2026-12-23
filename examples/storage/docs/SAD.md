# 存储设计

待评审。[存储需求](SRS.md)规定写入和读取结果。调用方负责保存记录，编解码模块只处理单条记录，不持有配置或历史数据。

## ARCH-001 写入编码

关联需求　REQ-001、REQ-002、REQ-003、REQ-004

[storage.py](../storage.py) 的 `encode(payload, threshold=1024)` 接收字节串和可选阈值。先检查阈值类型及闭区间，布尔值、其他非整数或越界值触发 `ValueError`，调用方得不到可保存的记录。

达到阈值时返回 `(True, zlib.compress(payload))`，否则返回 `(False, payload)`。比较时使用压缩前的字节数。阈值只对本次调用生效。

## ARCH-002 记录解码

关联需求　REQ-005

[storage.py](../storage.py) 的 `decode(record)` 只读记录中的标记和内容。标记为真时调用 `zlib.decompress`，否则直接返回内容。解压错误传给调用方。

更改默认阈值无需迁移已保存的记录。更改记录格式时须同时核对编码、解码和历史记录的读取，依据见 [ADR-001](decisions/ADR-001.md)。
