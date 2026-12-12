import struct
import unittest
import zlib

from gtlv.exceptions import UnsolvableImageError
from gtlv.slide import _encode_track, _make_track, solve

# 与 Rust 侧一致的乱序切片映射，用于构造可控合成测试图（不依赖 Pillow）。
_OFFSETS = (
    39, 38, 48, 49, 41, 40, 46, 47, 35, 34, 50, 51, 33, 32, 28, 29, 27, 26,
    36, 37, 31, 30, 44, 45, 43, 42, 12, 13, 23, 22, 14, 15, 21, 20, 8, 9,
    25, 24, 6, 7, 3, 2, 0, 1, 11, 10, 4, 5, 19, 18, 16, 17,
)


def _encode_rgb_png(width: int, height: int, pixels: bytearray) -> bytes:
    """用纯标准库把 RGB 像素编码为 PNG 字节（零外部依赖）。"""

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    row_stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # 行过滤类型 0（不过滤）
        raw.extend(pixels[y * row_stride : (y + 1) * row_stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), level=1))
        + chunk(b"IEND", b"")
    )


def _solid_rgb(width: int, height: int, color=(200, 200, 200)) -> bytearray:
    return bytearray(bytes(color) * (width * height))


class SlideTests(unittest.TestCase):
    def test_solve_finds_synthetic_gap_on_scrambled_backgrounds(self):
        w, h = 312, 160
        full = _solid_rgb(w, h, (200, 200, 200))
        bg = bytearray(full)
        # 目标还原位置 x=130 对应 index=13（target_x=130..140, target_y=0..80）
        offset = _OFFSETS[13]
        src_x = (offset % 26) * 12
        src_y = 80 if offset > 25 else 0
        for dy in range(80):
            for dx in range(8):
                pos = ((src_y + dy) * w + (src_x + dx)) * 3
                bg[pos : pos + 3] = bytes((10, 10, 10))

        result = solve(_encode_rgb_png(w, h, bg), _encode_rgb_png(w, h, full))
        self.assertEqual(result.distance, 130)
        self.assertEqual(result.encrypted_track.count("!!"), 2)

    def test_solve_rejects_identical_images(self):
        full_png = _encode_rgb_png(312, 160, _solid_rgb(312, 160))
        with self.assertRaises(UnsolvableImageError):
            solve(full_png, full_png)

    def test_solve_rejects_undersized_backgrounds(self):
        small_png = _encode_rgb_png(300, 160, _solid_rgb(300, 160))
        with self.assertRaises(UnsolvableImageError):
            solve(small_png, small_png)

    def test_solve_rejects_undecodable_and_empty_bytes(self):
        with self.assertRaises(UnsolvableImageError):
            solve(b"bad", b"bad")
        with self.assertRaises(UnsolvableImageError):
            solve(b"", b"")

    def test_track_advances_monotonically_to_the_target(self):
        track = _make_track(120)
        self.assertEqual(track[1], (0, 0, 0))
        xs = [point[0] for point in track[1:]]
        self.assertEqual(xs, sorted(xs))
        self.assertGreaterEqual(max(xs), 108)

    def test_encoded_track_has_three_segments(self):
        self.assertEqual(_encode_track(_make_track(120)).count("!!"), 2)

    def test_encoding_matches_the_reference_implementation(self):
        # 与 Go 参考实现在相同输入上的输出逐字符比对，含 $ 进位分支。
        self.assertEqual(
            _encode_track([(0, 0, 0), (5, 0, 12), (9, 0, 25), (9, 0, 40)]),
            ".--!!(((!!568",
        )
        self.assertEqual(
            _encode_track([(0, 0, 0), (1, 0, 5), (3, 0, 9), (70, 0, 300), (70, 0, 320)]),
            "$)*$)*!!st((!!.-$-LA",
        )


if __name__ == "__main__":
    unittest.main()
