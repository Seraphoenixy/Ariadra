# 验证与测试

沿用项目测试框架。根据需求的输入和预期结果编写断言，覆盖正常、边界和异常条件。接口或存储格式变化时核对调用方、失败处理及读写结果。修复缺陷时复现原条件并复测，重构时沿用原判据。

按项目约束选择范围。局部改动运行涉及的测试文件与检查，跨模块改动增加受影响的集成路径，仅架构级改动运行全量回归。核对用例确实执行，交付时报告命令、结果、失败差异及未验证范围。保留原判据和首次失败的复现条件。无法自动验证时，只需说明未验证范围。

## 示例与模板

测试代码直接承载可执行判据。Python 可在用例名、文档字符串或注释中标注编号，其他语言使用独立注释行。也可在需求下直接写测试文件路径。

```python
import unittest
from storage import decode, encode


class StorageTests(unittest.TestCase):
    def test_default(self):
        # REQ-001
        self.assertFalse(encode(b"x" * 1023)[0])
        self.assertTrue(encode(b"x" * 1024)[0])

    def test_invalid(self):
        # REQ-004
        for value in (True, 1.5, 0, 65537):
            with self.subTest(value=value), self.assertRaises(ValueError):
                encode(b"x", value)

    def test_read_old(self):
        # REQ-005
        first = encode(b"abc", 3)
        second = encode(b"abc", 4)
        self.assertTrue(first[0])
        self.assertFalse(second[0])
        self.assertTrue(encode(b"abc", 1)[0])
        self.assertEqual(decode(first), b"abc")
        self.assertEqual(decode(second), b"abc")
```
