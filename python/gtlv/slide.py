"""滑动验证码求解：原生背景还原与缺口识别 + 拟人轨迹生成。

gt 将滑动背景切成 52 片乱序下发。背景还原与逐列缺口识别在 Rust 原生层（``_native.slide_find_gap``）
完成，无需 Pillow 依赖；轨迹生成与编码保留在 Python 层。
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import List, Sequence, Tuple

from ._native import slide_find_gap as _native_slide_find_gap
from .exceptions import UnsolvableImageError

__all__ = ["SlideResult", "solve"]


@dataclass(frozen=True)
class SlideResult:
    distance: int
    """缺口相对滑块起点的水平位移，还原后的 260px 坐标系。"""
    encrypted_track: str
    """gt 编码后的拟人滑动轨迹。"""


def solve(bg: bytes, fullbg: bytes) -> SlideResult:
    """由带缺口背景与完整背景求解滑动距离，并生成轨迹。

    图像无法解码、尺寸不足或未能定位缺口时，抛出
    :class:`~gtlv.exceptions.UnsolvableImageError`，调用方应更换图像重试。
    """

    try:
        distance = _native_slide_find_gap(bg, fullbg)
    except (RuntimeError, ValueError) as exc:
        raise UnsolvableImageError(str(exc)) from exc
    if distance <= 0:
        raise UnsolvableImageError("gap not found (distance={})".format(distance))
    return SlideResult(distance=distance, encrypted_track=_encode_track(_make_track(distance)))


def _make_track(distance: int) -> List[Tuple[int, int, int]]:
    """生成拟人滑动轨迹，元素为 (x, y, 时间)。"""

    track: List[Tuple[int, int, int]] = [
        (random.randint(-50, -10), random.randint(-50, -10), 0),
        (0, 0, 0),
    ]
    count = 30 + distance // 2
    timestamp = random.randint(50, 100)
    last_x = 0
    for index in range(count):
        progress = index / count
        x = int(math.floor((1.0 - 2.0 ** (-10.0 * progress)) * distance + 0.5))
        timestamp += random.randint(10, 20)
        if x == last_x:
            continue
        track.append((x, 0, timestamp))
        last_x = x
    if track:
        track.append(track[-1])
    return track


_TRACK_ALPHABET = "()*,-./0123456789:?@ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqr"
# 常见的小位移组合各有单字符表示，省去逐个编码。
_SHORTHAND = {
    (1, 0): "s", (2, 0): "t", (1, -1): "u", (1, 1): "v", (0, 1): "w",
    (0, -1): "x", (3, 0): "y", (2, -1): "z", (2, 1): "~",
}


def _encode_value(value: int) -> str:
    base = len(_TRACK_ALPHABET)
    magnitude = abs(value)
    quotient = min(magnitude // base, base - 1)
    out = "!" if value < 0 else ""
    if quotient > 0:
        out += "$" + _TRACK_ALPHABET[quotient]
    return out + _TRACK_ALPHABET[magnitude % base]


def _encode_track(track: Sequence[Tuple[int, int, int]]) -> str:
    """把轨迹编码成 gt 的三段式字符串。"""

    if len(track) < 2:
        return ""

    steps: List[Tuple[int, int, int]] = []
    carried_time = 0
    for previous, current in zip(track, track[1:]):
        dx = current[0] - previous[0]
        dy = current[1] - previous[1]
        dt = current[2] - previous[2]
        if dx == 0 and dy == 0 and dt == 0:
            continue
        if dx == 0 and dy == 0:
            carried_time += dt
        else:
            steps.append((dx, dy, dt + carried_time))
            carried_time = 0
    if carried_time and steps:
        last_dx, last_dy, _ = steps[-1]
        steps.append((last_dx, last_dy, carried_time))

    horizontal: List[str] = []
    vertical: List[str] = []
    timing: List[str] = []
    for dx, dy, dt in steps:
        shorthand = _SHORTHAND.get((dx, dy))
        if shorthand is not None:
            vertical.append(shorthand)
        else:
            horizontal.append(_encode_value(dx))
            vertical.append(_encode_value(dy))
        timing.append(_encode_value(dt))

    return "{}!!{}!!{}".format("".join(horizontal), "".join(vertical), "".join(timing))
