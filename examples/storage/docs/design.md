# 存储设计

本项目交付一个存储组件。[存储需求](requirements.md)定义备份和恢复结果。

## 架构设计

### 架构分层

组件只有编解码层，使用标准库 `zlib`。备份与恢复程序在组件外读写记录并持有数据，组件每次调用只处理传入的一条记录。

### 模块划分与职责

| 所属层 | 模块 | 主要职责 | 协作边界 | 对应需求 |
| --- | --- | --- | --- | --- |
| 编解码层 | ARCH-001 写入编码模块 | 校验阈值，根据原始长度返回压缩标记与内容 | 备份程序保存标记和内容，组件不保留原始记录 | [压缩条件](requirements.md#压缩条件)、[单条记录编解码](requirements.md#单条记录编解码) |
| 编解码层 | ARCH-002 记录解码模块 | 按标记直接返回或解压内容 | 恢复程序提供历史记录，组件按记录标记还原内容 | [恢复历史记录](requirements.md#恢复历史记录) |

### 项目结构

```text
storage/                    存储组件项目根目录
├─ storage.py               [01] 提供写入编码与记录解码入口
├─ docs/                    [02] 记录组件契约、实现边界与决策
│  ├─ requirements.md       定义写入与读回的验收条件
│  ├─ design.md             说明模块分工与异常处理
│  └─ decisions/            保存记录格式的选择依据
│     └─ ADR-001.md         说明压缩标记与历史记录的兼容条件
├─ tests/                   [03] 验证编解码行为
│  └─ test_storage.py       检查阈值边界、非法输入和记录读回
└─ AGENTS.md                规定修改范围与测试入口
```

**[01] `storage.py`**　备份程序导入 `encode`，恢复程序导入 `decode`。写入编码模块和记录解码模块随同一个 Python 源文件交付，使用 Python 3.10+ 在调用方进程中同步运行。记录的保存和读取由调用方负责。

**[02] `docs/`**　写入阈值影响后续编码。修改记录格式时，还需按 [ADR-001](decisions/ADR-001.md) 核对历史记录的读回条件。

**[03] `tests/`**　[组件测试](../tests/test_storage.py)直接导入交付文件，比较边界输入的标记和读回字节。测试和资料不参与运行时编解码。

## 详细设计

### 记录传递

#### 记录传递数据流图

**写入编码模块**只返回标记和内容。备份程序把两者一起保存，恢复程序读出后交给**记录解码模块**，组件本身不持有历史记录。

```mermaid
flowchart TB
  %% ariadra:dataflow
  backup("备份程序") -->|原始字节与可选阈值| Encode["写入编码模块"]
  Encode -->|压缩标记与记录内容| backup
  backup -->|标记与内容二元组| records[("外部记录存储")]
  records -->|历史记录| restore("恢复程序")
  restore -->|标记与内容| Decode["记录解码模块"]
  Decode -->|原始字节| restore
```

#### 记录传递控制流图

编码失败时没有记录可写。恢复时依据记录自身的标记选择解码方式，无需重新取得备份时的阈值。

```mermaid
sequenceDiagram
  participant B as 备份程序
  participant E as encode
  participant S as 记录存储
  participant R as 恢复程序
  participant D as decode
  B->>E: 原始字节，可选阈值
  alt 阈值非法
    E-->>B: ValueError，无记录
  else 编码成功
    E-->>B: 标记和内容
    B->>S: 一起保存标记和内容
    R->>S: 请求历史记录
    S-->>R: 原记录
    R->>D: 标记和内容
    D-->>R: 原始字节或解压异常
  end
```

备份程序持有原始字节串，接收并一起保存布尔标记和内容。恢复程序读取同一条记录，将二元组交给组件。模块不访问存储介质，不保留阈值或历史记录。记录的覆盖、保留和删除由外部程序管理。

### ARCH-001 写入编码模块

实现位置　[storage.py](../storage.py)

#### 写入编码数据流图

**写入编码模块**使用原始字节长度和本次阈值选择编码方式。返回的布尔标记说明内容是否经过压缩，阈值留在本次调用内。

```mermaid
flowchart TB
  %% ariadra:dataflow
  backup("备份程序") -->|原始字节与可选阈值| Encode["写入编码模块"]
  Encode -->|待压缩字节| zlib("zlib")
  zlib -->|压缩结果| Encode
  Encode -->|标记与记录内容| backup
```

#### 写入编码控制流图

先校验阈值，再比较长度。长度等于阈值时进入压缩分支，压缩异常时调用方得不到部分记录。

```mermaid
flowchart TD
  In[调用 encode] --> Valid{整数且在闭区间内}
  Valid -->|否| Invalid[抛出 ValueError]
  Valid -->|是| Size{原始长度达到阈值}
  Size -->|否| Raw[返回假和原始字节]
  Size -->|是| Zip[调用 zlib 压缩]
  Zip -->|成功| Packed[返回真和压缩字节]
  Zip -->|失败| Failed[异常传给备份程序]
```

`encode(payload, threshold=1024)` 的 `payload` 为原始字节串。`threshold` 由备份程序按次传入，省略时由 Python 绑定默认值 1024 字节。显式传入零或 `None` 会进入校验失败分支。阈值只决定本次编码方式，不进入记录。

| 按顺序判定 | 数据处理与返回 | 交给备份程序的结果 |
| --- | --- | --- |
| `type(threshold) is not int` 或超出闭区间 1 至 65536 | 在读取长度之前抛出 `ValueError`，包括布尔值 | 无记录，原始输入保留 |
| 原始字节数小于阈值 | 无需压缩，返回 `(False, payload)` | 标记为假，内容与原始字节串相同 |
| 原始字节数达到或超过阈值 | 调用 `zlib.compress(payload)` | 成功返回 `(True, 压缩结果)`，异常直接传出，无部分记录 |

### ARCH-002 记录解码模块

实现位置　[storage.py](../storage.py)

#### 记录解码数据流图

**记录解码模块**只接收保存的二元组。未压缩内容直接交回恢复程序，已压缩内容经解压后交回。

```mermaid
flowchart TB
  %% ariadra:dataflow
  restore("恢复程序") -->|历史标记与内容| Decode["记录解码模块"]
  Decode -->|已压缩的字节| zlib("zlib")
  zlib -->|解压后的字节| Decode
  Decode -->|原始字节| restore
```

#### 记录解码控制流图

标记决定是否调用解压函数。解包或解压失败时异常传给恢复程序，原记录保持不变。

```mermaid
flowchart TB
  Call[调用 decode] --> Unpack{解包成功}
  Unpack -->|否| Fail[向恢复程序传出异常]
  Unpack -->|是| Flag{压缩标记为真}
  Flag -->|否| Return[返回原始字节]
  Flag -->|是| Decode[调用 zlib 解压]
  Decode -->|成功| Return
  Decode -->|失败| Fail
```

`decode(record)` 先将记录解包为 `compressed` 和 `payload`。标记为假时直接返回内容，为真时调用 `zlib.decompress(payload)` 并返回解压后的字节串。两条成功路径都把原始字节交还恢复程序。

解包或解压失败时异常直接传给恢复程序，不交付部分字节，也不改写已保存记录。该异常传播方式来自当前实现，损坏记录的对外错误类型尚无需求约定。

更改默认阈值无需迁移已保存的记录。更改记录格式时须同时核对编码、解码和历史记录的读取，依据见 [ADR-001](decisions/ADR-001.md)。
