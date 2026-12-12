import math
import unittest
from concurrent.futures import ThreadPoolExecutor

from gtlv import ClickResult, Solver
from gtlv._native import Detector
from gtlv.exceptions import UnsolvableImageError
from test_slide import _encode_rgb_png


def _blocks_png(width: int, height: int, cell: int) -> bytes:
    """确定性黑白块图：内置模型会在上面检出框，从而产出非空特征，用于比较并发与串行输出。"""

    pixels = bytearray()
    for y in range(height):
        for x in range(width):
            dark = (x // cell) % 2 == 1 and (y // cell) % 3 == 1 and y < 300
            pixels.extend((0, 0, 0) if dark else (240, 240, 240))
    return _encode_rgb_png(width, height, pixels)


class EmbeddedModelTests(unittest.TestCase):
    def test_embedded_models_load_and_reject_non_images(self):
        solver = Solver()
        with self.assertRaises(UnsolvableImageError):
            solver.solve(b"not an image")
        with self.assertRaises(UnsolvableImageError):
            solver.solve(b"")

    def test_from_model_rejects_invalid_and_empty_bytes(self):
        # 模型错误是配置问题，不得伪装成「换图可解」的 UnsolvableImageError。
        with self.assertRaises(ValueError):
            Solver.from_model(b"")
        with self.assertRaises(RuntimeError):
            Solver.from_model(b"not nnef")

    def test_concurrent_inference_matches_sequential(self):
        detector = Detector()
        images = [_blocks_png(344, 384, cell) for cell in (20, 24, 28, 32)]

        def run(image: bytes):
            r = detector.detect(image, 0.0001)
            return (
                [(d.bbox, d.confidence) for d in r.detections],
                r.answer_features,
                r.prompt_features,
            )

        sequential = [run(image) for image in images]
        # 至少一张图要产出特征，否则比较的只是空列表。
        self.assertTrue(any(features for _, features, _ in sequential))
        with ThreadPoolExecutor(max_workers=4) as pool:
            concurrent = list(pool.map(run, images * 2))
        self.assertEqual(concurrent, sequential * 2)

    def test_click_result_without_margin_carries_no_ambiguity_signal(self):
        res = ClickResult(coords=[(1.0, 2.0)], confidences=[0.9], k=1, m=2)
        self.assertTrue(math.isinf(res.margin))


if __name__ == "__main__":
    unittest.main()
