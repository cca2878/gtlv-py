//! `gtlv-core` 的 Python 绑定。
//!
//! 检测框、特征向量、提示词字数与滑动缺口定位由 Rust 原生提供；指派、`w` 生成与轨迹编码在 Python 层实现。
//!
//! 模型由 `gtlv-core` 经 `include_bytes!` 携带，无需模型文件或临时目录。

use gtlv_core::{Engine, PerfTimer};
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;

/// 一个检测框。
#[pyclass(frozen, get_all)]
pub struct Detection {
    /// 原图像素坐标 `(x_min, y_min, x_max, y_max)`。
    pub bbox: (f64, f64, f64, f64),
    pub confidence: f64,
    pub class_id: i32,
}

#[pymethods]
impl Detection {
    fn __repr__(&self) -> String {
        format!(
            "Detection(bbox={:?}, confidence={:.3})",
            self.bbox, self.confidence
        )
    }
}

/// 一次推理的完整产物。
#[pyclass(frozen, get_all)]
pub struct DetectResult {
    /// 答案格，已完成 NMS 与数量截断。
    pub detections: Vec<Py<Detection>>,
    /// 各答案格的 L2 归一化特征，与 `detections` 一一对应且顺序一致。
    pub answer_features: Vec<Vec<f64>>,
    /// 提示词各字的 L2 归一化特征，按自左至右排列。
    pub prompt_features: Vec<Vec<f64>>,
    /// 提示词整体框；未检出时为 `None`。
    pub prompt_box: Option<(f64, f64, f64, f64)>,
}

#[pymethods]
impl DetectResult {
    fn __repr__(&self) -> String {
        format!(
            "DetectResult(m={}, k={})",
            self.detections.len(),
            self.prompt_features.len()
        )
    }
}

/// 推理器：进程内构造一次、反复调用 `detect`。
///
/// 构造开销以模型加载与图优化为主（数百毫秒），应复用而非每次求解都新建。
/// 底层 `gtlv_core::Engine` 为 `Send + Sync` 且无内部可变状态，`detect` 可从多个线程并发调用。
#[pyclass(frozen)]
pub struct Detector {
    engine: Engine,
}

#[pymethods]
impl Detector {
    /// 加载内置模型并构造推理器。
    #[new]
    fn new(py: Python<'_>) -> PyResult<Self> {
        // 加载不触及 Python 对象；释放 GIL 使调用方的事件循环不被阻塞。
        let engine = py
            .detach(Engine::new)
            .map_err(|e| PyRuntimeError::new_err(format!("load models: {e}")))?;
        Ok(Self { engine })
    }

    /// 从外部 NNEF 模型字节构造推理器（单路 YOLO26-JDE）。
    #[staticmethod]
    fn from_model(py: Python<'_>, model: &[u8]) -> PyResult<Self> {
        if model.is_empty() {
            return Err(PyValueError::new_err("model bytes must not be empty"));
        }
        let engine = py
            .detach(|| Engine::from_bytes(model))
            .map_err(|e| PyRuntimeError::new_err(format!("load model: {e}")))?;
        Ok(Self { engine })
    }

    /// 对一张验证码图（PNG/JPEG 字节）做检测与特征提取。
    #[pyo3(signature = (image, conf_threshold = 0.1))]
    fn detect(
        &self,
        py: Python<'_>,
        image: &[u8],
        conf_threshold: f32,
    ) -> PyResult<Py<DetectResult>> {
        if image.is_empty() {
            return Err(PyValueError::new_err("empty image"));
        }
        // 推理不触及 Python 对象；释放 GIL 使多线程可并行推理。
        let result = py.detach(|| {
            let timer = PerfTimer::new(false);
            self.engine
                .detect_and_extract(image, conf_threshold, &timer)
                .map_err(|e| e.to_string())
        });
        let result = result.map_err(PyRuntimeError::new_err)?;

        let detections = result
            .detections
            .iter()
            .map(|d| {
                Py::new(
                    py,
                    Detection {
                        bbox: (
                            d.bbox.x_min as f64,
                            d.bbox.y_min as f64,
                            d.bbox.x_max as f64,
                            d.bbox.y_max as f64,
                        ),
                        confidence: d.confidence as f64,
                        class_id: d.class_id,
                    },
                )
            })
            .collect::<PyResult<Vec<_>>>()?;

        // 特征以 f64 上交：指派要求按 f64 累加距离，在边界处一次转换即可。
        let widen = |features: &Vec<Vec<f32>>| -> Vec<Vec<f64>> {
            features
                .iter()
                .map(|f| f.iter().map(|&v| v as f64).collect())
                .collect()
        };

        Py::new(
            py,
            DetectResult {
                detections,
                answer_features: widen(&result.answer_features),
                prompt_features: widen(&result.prompt_features),
                prompt_box: result.prompt_box.map(|b| {
                    (
                        b.x_min as f64,
                        b.y_min as f64,
                        b.x_max as f64,
                        b.y_max as f64,
                    )
                }),
            },
        )
    }
}

/// 还原滑动验证码乱序背景并返回缺口水平像素距离（0 表示未找到缺口）。
#[pyfunction]
fn slide_find_gap(py: Python<'_>, bg: &[u8], fullbg: &[u8]) -> PyResult<u32> {
    if bg.is_empty() || fullbg.is_empty() {
        return Err(PyValueError::new_err("empty image"));
    }
    py.detach(|| gtlv_core::slide::find_gap(bg, fullbg))
        .map_err(|e| PyRuntimeError::new_err(e.to_string()))
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Detector>()?;
    m.add_class::<DetectResult>()?;
    m.add_class::<Detection>()?;
    m.add_function(wrap_pyfunction!(slide_find_gap, m)?)?;
    m.add("__doc__", "gtlv-core 推理引擎与滑动缺口定位的原生绑定。")?;
    Ok(())
}
