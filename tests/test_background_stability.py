"""Stress regressions for bounded background work and worker recovery."""

import threading
import time

import pytest

from rin_launcher import config_manager, config_system
from rin_launcher.system_controls import SystemControls


def test_timed_out_start_menu_scan_cannot_spawn_a_second_worker(
    qapp, tmp_path, monkeypatch
):
    manager = config_manager.ConfigManager(config_dir=tmp_path)
    scan_started = threading.Event()
    release_scan = threading.Event()
    scan_calls = 0
    timeouts = []

    def scan(force=False):
        nonlocal scan_calls
        scan_calls += 1
        scan_started.set()
        release_scan.wait(2.0)
        return []

    monkeypatch.setattr(config_system.start_menu, "cached_start_menu_apps", lambda: None)
    monkeypatch.setattr(config_system.start_menu, "list_start_menu_apps", scan)
    monkeypatch.setattr(
        config_system.QTimer, "singleShot",
        lambda _delay, callback: timeouts.append(callback),
    )

    try:
        manager.refreshStartMenuApps()
        assert scan_started.wait(2.0)
        assert manager._start_menu_scan_inflight
        timeouts[0]()
        assert not manager.startMenuLoading

        manager.refreshStartMenuApps()
        assert scan_calls == 1
        assert manager._start_menu_scan_inflight
    finally:
        release_scan.set()
        deadline = time.monotonic() + 2.0
        while manager._start_menu_scan_inflight and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        manager.stopWatching()

    assert not manager._start_menu_scan_inflight


def test_action_workers_are_bounded_under_repeated_requests(qapp, tmp_path):
    manager = config_manager.ConfigManager(config_dir=tmp_path)
    release_actions = threading.Event()
    all_workers_started = threading.Event()
    started: list[str] = []
    lock = threading.Lock()
    notifications: list[tuple[str, str]] = []

    class BlockingExecutor:
        def execute(self, action):
            with lock:
                started.append(action["name"])
                if len(started) == config_manager.ACTION_WORKER_LIMIT:
                    all_workers_started.set()
            release_actions.wait(2.0)
            return True

    manager.action_executor = BlockingExecutor()
    manager.showToast.connect(lambda message, level: notifications.append((message, level)))
    acquired = 0
    try:
        for index in range(config_manager.ACTION_WORKER_LIMIT):
            manager.executeAction({"type": "file", "name": f"action-{index}"})

        assert all_workers_started.wait(2.0)
        manager.executeAction({"type": "file", "name": "overflow"})
        assert len(started) == config_manager.ACTION_WORKER_LIMIT
        assert ("操作过于频繁，请稍后重试", "warning") in notifications

        release_actions.set()
        acquired = 0
        deadline = time.monotonic() + 2.0
        while (acquired < config_manager.ACTION_WORKER_LIMIT
               and time.monotonic() < deadline):
            if manager._action_slots.acquire(blocking=False):
                acquired += 1
            else:
                time.sleep(0.01)
        assert acquired == config_manager.ACTION_WORKER_LIMIT
    finally:
        release_actions.set()
        manager.stopWatching()
        for _ in range(acquired):
            manager._action_slots.release()


def test_action_thread_start_failure_releases_capacity(qapp, tmp_path, monkeypatch):
    manager = config_manager.ConfigManager(config_dir=tmp_path)
    notifications: list[tuple[str, str]] = []
    manager.action_executor = object()
    manager.showToast.connect(lambda message, level: notifications.append((message, level)))

    def fail_start(_thread):
        raise RuntimeError("thread limit")

    monkeypatch.setattr(threading.Thread, "start", fail_start)
    manager.executeAction({"type": "file", "name": "failed"})

    assert ("系统资源不足，操作未能启动", "error") in notifications
    acquired = 0
    try:
        while manager._action_slots.acquire(blocking=False):
            acquired += 1
        assert acquired == config_manager.ACTION_WORKER_LIMIT
    finally:
        for _ in range(acquired):
            manager._action_slots.release()
        manager.stopWatching()


def test_start_menu_thread_start_failure_resets_loading_state(
    qapp, tmp_path, monkeypatch
):
    manager = config_manager.ConfigManager(config_dir=tmp_path)
    notifications: list[tuple[str, str]] = []
    manager.showToast.connect(lambda message, level: notifications.append((message, level)))
    monkeypatch.setattr(config_system.start_menu, "cached_start_menu_apps", lambda: None)
    monkeypatch.setattr(config_system.QTimer, "singleShot", lambda *_args: None)

    def fail_start(_thread):
        raise RuntimeError("thread limit")

    monkeypatch.setattr(threading.Thread, "start", fail_start)
    try:
        manager.refreshStartMenuApps()
        assert not manager._start_menu_scan_inflight
        assert not manager.startMenuLoading
        assert ("系统资源不足，开始菜单扫描未能启动", "error") in notifications
    finally:
        manager.stopWatching()


@pytest.mark.parametrize(
    ("task", "method", "busy_property"),
    (("wifi", "toggle_wifi", "wifiBusy"),
     ("hotspot", "toggle_hotspot", "hotspotBusy")),
)
def test_winrt_task_exceptions_clear_busy_state(qapp, task, method, busy_property):
    controls = SystemControls()
    controls._network.load = lambda: False

    def fail_task():
        raise RuntimeError(task)

    setattr(controls._network, method, fail_task)
    setattr(controls, f"_{task}_busy", True)

    try:
        controls._ensure_winrt_thread()
        controls._winrt_queue.put(task)
        deadline = time.monotonic() + 2.0
        while getattr(controls, busy_property) and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        assert not getattr(controls, busy_property)
    finally:
        controls.stop()
