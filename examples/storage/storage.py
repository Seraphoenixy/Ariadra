"""按写入阈值选择记录编码。"""

import zlib


def encode(payload: bytes, threshold: int = 1024) -> tuple[bool, bytes]:
    if type(threshold) is not int or not 1 <= threshold <= 65536:
        raise ValueError("阈值必须是 1 到 65536 之间的整数")
    if len(payload) >= threshold:
        return True, zlib.compress(payload)
    return False, payload


def decode(record: tuple[bool, bytes]) -> bytes:
    compressed, payload = record
    return zlib.decompress(payload) if compressed else payload
