"""文件容错、内部错误透传与输入释放的边界回归。"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import pywintypes
from ok import TaskDisabledException

from src.core.account_state import read_json_safe
from src.core.fishing_stats import try_upsert_fishing_session
from src.core.startup_guard import WindowsLogonTaskStore
from src.navigation.map_return import _safe_ocr
from src.runtime.pp_runtime import PPInputAdapter
from src.tasks.ClaimTasks import _safe_capture
from src.vision.onnx_runner import OnnxRunner


@pytest.mark.parametrize("content", [b"{broken", b"\xff"])
def test_json_reader_recovers_from_invalid_file_content(tmp_path, content):
    path = tmp_path / "state.json"
    path.write_bytes(content)
    first = read_json_safe(path, default=dict)
    first["changed"] = True
    assert read_json_safe(path, default=dict) == {}


def test_json_reader_recovers_from_io_error_but_exposes_programming_error(tmp_path):
    path = tmp_path / "state.json"
    path.write_text("{}", encoding="utf-8")
    with patch("pathlib.Path.read_text", side_effect=PermissionError("denied")):
        assert read_json_safe(path, default=dict) == {}
    with (
        patch("pathlib.Path.read_text", side_effect=TypeError("invalid reader")),
        pytest.raises(TypeError, match="invalid reader"),
    ):
        read_json_safe(path, default=dict)


def test_fishing_stats_recovers_from_io_error_but_exposes_invalid_arguments():
    with patch("src.core.fishing_stats.upsert_fishing_session", side_effect=OSError("disk unavailable")):
        assert try_upsert_fishing_session() is False
    with pytest.raises(TypeError):
        try_upsert_fishing_session(unknown_argument=True)


def test_action_key_resolution_exposes_broken_configuration():
    task = SimpleNamespace(
        game_key=MagicMock(side_effect=KeyError("invalid configuration")),
        normalize_key_name=str,
    )
    with pytest.raises(KeyError, match="invalid configuration"):
        PPInputAdapter(task)._resolve_action_key("forward")


def test_navigation_ocr_exposes_internal_failure():
    runtime = SimpleNamespace(ocr=MagicMock(side_effect=TypeError("invalid OCR arguments")))
    with pytest.raises(TypeError, match="invalid OCR arguments"):
        _safe_ocr(runtime, (0, 0, 20, 20), np.zeros((20, 20, 3), dtype=np.uint8))


def test_optional_capture_preserves_task_cancellation():
    runtime = SimpleNamespace(capture=MagicMock(side_effect=TaskDisabledException("cancelled")))
    with pytest.raises(TaskDisabledException, match="cancelled"):
        _safe_capture(runtime)


def test_release_attempts_remaining_inputs_before_propagating_failure():
    task = SimpleNamespace(
        key_up_action=MagicMock(side_effect=RuntimeError("key release failed")),
        mouse_up_action=MagicMock(),
        release_all_inputs=MagicMock(),
    )
    adapter = PPInputAdapter(task)
    adapter.held.add("w")
    adapter.buttons.add("left")
    with pytest.raises(RuntimeError, match="key release failed"):
        adapter.release()
    task.mouse_up_action.assert_called_once_with(key="left")
    task.release_all_inputs.assert_called_once()
    assert not adapter.held
    assert not adapter.buttons


@pytest.mark.parametrize(("method", "args", "fallback"), [
    ("list_eligible_tasks", (), []),
    ("is_enabled", (r"\ExampleTask",), None),
])
def test_task_scheduler_recovers_from_com_failure_but_exposes_internal_error(monkeypatch, method, args, fallback):
    monkeypatch.setattr("src.core.startup_guard._current_user_identity", lambda: ("sid", {"user"}))
    store = WindowsLogonTaskStore()
    store._run_in_session = MagicMock(side_effect=pywintypes.com_error(-1, "unavailable", None, None))
    assert getattr(store, method)(*args) == fallback
    store._run_in_session.side_effect = TypeError("invalid scheduler call")
    with pytest.raises(TypeError, match="invalid scheduler call"):
        getattr(store, method)(*args)


def test_onnx_loader_falls_back_on_backend_failure_but_exposes_internal_error(tmp_path):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"external model")
    core = SimpleNamespace(read_model=MagicMock(side_effect=RuntimeError("unsupported model")))
    net = MagicMock()
    with (
        patch("src.vision.onnx_runner._get_openvino_core", return_value=core),
        patch("src.vision.onnx_runner.cv2.dnn.readNetFromONNX", return_value=net) as fallback,
    ):
        assert OnnxRunner(model).backend == "opencv_dnn"
        fallback.assert_called_once_with(b"external model")
        fallback.reset_mock()
        core.read_model.side_effect = TypeError("invalid model API")
        with pytest.raises(TypeError, match="invalid model API"):
            OnnxRunner(model)
        fallback.assert_not_called()
