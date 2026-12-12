"""点选求解：推理与指派。"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

from . import matching
from ._native import Detector
from .exceptions import UnsolvableImageError

__all__ = ["ClickResult", "Solver"]

# 提示词字数的合法范围。
MIN_PROMPT_CHARS = 2
MAX_PROMPT_CHARS = 4

# 默认检测置信度阈值。检测分数近乎二值：真答案格多在 0.8 以上，误检要到 0.005 以下才出现。
# 取值落在这段空档里，以召回笔画稀疏或贴边被截断的格；超量由原生侧的答案格数量上限截断兜底。
DEFAULT_CONF_THRESHOLD = 0.1


@dataclass(frozen=True)
class ClickResult:
    """按提交顺序排列的点击坐标。"""

    coords: List[Tuple[float, float]]
    confidences: List[float]
    k: int
    """提示词字数。"""
    m: int
    """答案格数量，含干扰字，可大于 k。"""
    margin: float = math.inf
    """全局指派裕度（次优排列总距离 - 最优排列总距离）；值越小越接近歧义边界。

    仅有一种合法排列时为 ``math.inf``。自行构造结果而不计算裕度时也取默认的 ``math.inf``，
    表示「无歧义信息」，不会触发 :class:`~gtlv.client.Client` 的 ``min_margin`` 换图。
    """


class Solver:
    """点选求解器：进程内构造一次、反复调用 :meth:`solve`。

    构造需加载模型，耗时数百毫秒。:meth:`solve` 可从多个线程并发调用，推理期间释放 GIL。
    """

    def __init__(self, *, _detector: Optional[Detector] = None) -> None:
        self._detector = _detector if _detector is not None else Detector()

    @classmethod
    def from_model(cls, model: bytes) -> "Solver":
        """从外部单路 YOLO26-JDE NNEF 模型字节构造求解器。

        模型字节为空时抛出 :class:`ValueError`，无法解析或优化时抛出 :class:`RuntimeError`。
        这是配置错误而非图像问题，故不使用 :class:`~gtlv.exceptions.UnsolvableImageError`。
        """

        return cls(_detector=Detector.from_model(model))

    def solve(self, image: bytes, conf_threshold: float = DEFAULT_CONF_THRESHOLD) -> ClickResult:
        """求解一张点选验证码图（PNG/JPEG 字节）。

        图像无法求解时抛出 :class:`~gtlv.exceptions.UnsolvableImageError`，
        调用方应更换图像重试。
        """

        try:
            result = self._detector.detect(image, conf_threshold)
        except (RuntimeError, ValueError) as exc:  # 空字节、图像无法解码或推理失败
            raise UnsolvableImageError(str(exc)) from exc

        m = len(result.detections)
        k = len(result.prompt_features)
        if result.prompt_box is None:
            raise UnsolvableImageError("no prompt box detected")
        if m == 0:
            raise UnsolvableImageError("no answer boxes detected")
        if not MIN_PROMPT_CHARS <= k <= MAX_PROMPT_CHARS:
            raise UnsolvableImageError("prompt char count out of range: k={}".format(k))
        if m < k:
            raise UnsolvableImageError(
                "detection missed targets: {} tiles < {} targets".format(m, k)
            )
        if len(result.answer_features) != m:
            raise UnsolvableImageError(
                "feature count mismatch: {} features for {} detections".format(
                    len(result.answer_features), m
                )
            )

        matches, margin = matching.assign_with_margin(
            result.prompt_features, result.answer_features
        )
        if not matches:
            raise UnsolvableImageError("assignment produced no matches")

        coords: List[Tuple[float, float]] = []
        confidences: List[float] = []
        for match in matches:
            x_min, y_min, x_max, y_max = result.detections[match.answer_index].bbox
            coords.append(((x_min + x_max) / 2, (y_min + y_max) / 2))
            confidences.append(1.0 / (1.0 + match.distance))

        return ClickResult(coords=coords, confidences=confidences, k=k, m=m, margin=margin)
