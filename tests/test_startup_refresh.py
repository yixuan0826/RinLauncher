"""启动方式的后台刷新：退出时不能把信号打到已析构的对象上。

现象是 pytest / 真机退出时刷 ``Signal source has been deleted``：刷新线程是
daemon，``ConfigManager`` 先析构，回调后到。修法两条腿：``main()`` 退出前
等完在途刷新；回调侧对已析构对象不发信号。
"""

from __future__ import annotations

import threading
import time

from rin_launcher import autostart, config_manager


def _wait_until_idle(timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while autostart._refresh_threads and time.monotonic() < deadline:
        time.sleep(0.01)


def test_flush_returns_the_thread_count_and_clears_finished(monkeypatch):
    """跑完的刷新要从跟踪集合里移除，flush 不能报幽灵线程。"""
    monkeypatch.setattr(autostart, "_query_task_status", lambda: (False, False))
    monkeypatch.setattr(autostart, "_store_task_cache", lambda *a, **k: None)

    autostart.refresh_task_exists_async()
    pending = autostart.flush_pending_refresh(timeout=5.0)

    assert pending == 0
    assert autostart._refresh_threads == set()


def test_flush_waits_for_slow_refresh(monkeypatch):
    """回调还没跑完时 flush 必须等它，退出前不给析构抢跑的机会。"""
    monkeypatch.setattr(autostart, "_store_task_cache", lambda *a, **k: None)
    released = threading.Event()
    called = []

    def slow_status():
        released.wait(5.0)
        return False, False

    monkeypatch.setattr(autostart, "_query_task_status", slow_status)

    autostart.refresh_task_exists_async(on_done=lambda value: called.append(value))
    timer = threading.Timer(0.2, released.set)
    timer.start()
    try:
        pending = autostart.flush_pending_refresh(timeout=5.0)
    finally:
        timer.cancel()

    assert pending == 0
    assert called == [False]


def test_flush_is_bounded_when_refresh_never_finishes(monkeypatch):
    """挂死的刷新不能把退出卡住：flush 必须按超时返回而不是永久阻塞。"""
    monkeypatch.setattr(autostart, "_store_task_cache", lambda *a, **k: None)
    released = threading.Event()
    monkeypatch.setattr(
        autostart, "_query_task_status",
        lambda: (released.wait(30.0), False))

    autostart.refresh_task_exists_async()
    try:
        started = time.monotonic()
        pending = autostart.flush_pending_refresh(timeout=0.2)
        elapsed = time.monotonic() - started
    finally:
        released.set()
        _wait_until_idle()

    assert elapsed < 5.0
    assert pending == 1


def test_callback_skips_emitting_after_manager_is_gone(tmp_path, qapp):
    """ConfigManager 的 C++ 对象已删时，回调不能再 emit。

    ``shiboken6.delete`` 只销毁 C++ 侧，Python 壳还在，``weakref`` 依然活得
    到 —— 所以这里断言的是「回调不往已删除的 QObject 上发信号」，而不是
    weakref 为空。
    """
    import shiboken6

    manager = config_manager.ConfigManager(config_dir=tmp_path)
    callback = manager._startup_refresh_callback()

    shiboken6.delete(manager)
    assert not shiboken6.isValid(manager)

    # 修好之前这里会抛 RuntimeError: Internal C++ object already deleted。
    callback(True)
