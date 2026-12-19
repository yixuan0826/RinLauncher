"""main.py 的启动期支撑：崩溃钩子、QML 日志、日志初始化、内嵌字体与托盘桥。

1.2.12 自 main.py 拆出（纯搬运，入口与对外函数名不变）。
"""

import logging
import sys
import tempfile
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from rin_launcher import logging_setup, runtime
from rin_launcher.config_manager import ConfigManager

logger = logging.getLogger(__name__)

# 由 main.py 在导入本模块后回填（归一到安装 exe 的结果）。
_ADOPTED_EXECUTABLE: tuple[str, str] | None = None

def _install_crash_handler() -> None:
    """windowed 包里没有 stderr：未捕获异常落一份文本，方便用户回传。"""

    def hook(exc_type, exc_value, exc_tb) -> None:
        try:
            Path(tempfile.gettempdir(), "RinLauncher-crash.log").write_text(
                "".join(traceback.format_exception(exc_type, exc_value, exc_tb)),
                encoding="utf-8")
        except OSError:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = hook


def _install_qml_logging() -> None:
    """把 QML 的警告/错误接进日志：windowed 包里 stderr 是空的。"""
    from PySide6.QtCore import QtMsgType, qInstallMessageHandler

    def handler(mode, context, message):
        where = f"{context.file}:{context.line}" if context.file else "?"
        text = f"{where}: {message}"
        if mode in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg,
                    QtMsgType.QtFatalMsg):
            logger.warning("%s", text)
        else:
            logger.debug("%s", text)

    qInstallMessageHandler(handler)


def _setup_logging(config_manager: ConfigManager) -> None:
    level_name = str(config_manager.config["settings"].get("logLevel", "INFO")).upper()
    # 诊断模式 / appmodset 的 debug：临时把级别拉到 DEBUG。
    if "--diagnostic" in sys.argv[1:] or config_manager.app_mode.debug:
        level_name = "DEBUG"
    log_file = logging_setup.setup(
        config_manager.config_dir, level_name, console=sys.stdout is not None)
    logger.info("Log file: %s", log_file)


def _log_runtime_info() -> None:
    """把启动路径写进日志：排查「自启动 / 重启指向旧 python.exe」时先看这里。"""
    info = runtime.describe()
    logger.info(
        "Runtime: frozen=%s exe=%s raw=%s image=%s argv0=%s app_dir=%s "
        "bundle=%s launch=%s meipass=%s",
        info["frozen"], info["executable"], info["rawExecutable"],
        info["processImage"] or "-", info["argv0"], info["appDir"],
        info["bundleRoot"], info["launchTarget"], info["meipass"] or "-")
    if _ADOPTED_EXECUTABLE is not None:
        previous, canonical = _ADOPTED_EXECUTABLE
        image = Path(info["processImage"]) if info["processImage"] else None
        if image is not None and image.name.lower() != "rinlauncher.exe":
            # 真正的改名副本 / 旧快捷方式：进程映像不是 RinLauncher.exe。
            logger.warning(
                "当前进程由 %s 启动，不是 RinLauncher.exe；已把程序路径归一到 %s",
                info["processImage"], canonical)
        else:
            # Nuitka standalone 的默认行为：sys.executable 是 <安装目录>\python.exe。
            logger.info(
                "Nuitka 的 sys.executable 指向 %s，已归一到 %s",
                previous, canonical)
    target = Path(info["launchTarget"])
    if info["frozen"] == "True" and not target.is_file():
        logger.error(
            "找不到 RinLauncher.exe，自启动 / 重启 / 更新都会失败："
            "launch=%s app_dir=%s", target, info["appDir"])


BUNDLED_FONT_FILES = (
    "MiSans-Medium.otf",
    "MiSans-Bold.otf",
)


def _install_bundled_font() -> None:
    """把随包的 MiSans 两个字重（Medium / Bold）注册成界面字体。

    RinUI 的 ``utils.qml`` 把字体族硬编码成 ``Microsoft YaHei``，只设
    ``QApplication`` 默认字体不会生效 —— 还得给这些族名挂替换表。
    缺文件时跳过该字重，全缺就沿用系统字体，不报错。
    """
    from PySide6.QtGui import QFont

    font_dir = runtime.bundle_root() / "assets" / "fonts"
    families: list[str] = []
    loaded = 0
    missing: list[str] = []
    for name in BUNDLED_FONT_FILES:
        path = font_dir / name
        if not path.is_file():
            missing.append(name)
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        registered = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        if not registered:
            missing.append(name)
            continue
        loaded += 1
        for family in registered:
            if family not in families:
                families.append(family)
    if not families:
        logger.warning("内置字体全部加载失败，沿用系统字体：%s", font_dir)
        return
    if missing:
        logger.warning("内置字体缺字重，只用了已加载的：%s", ", ".join(missing))
    family = families[0]
    # RinUI 与项目内 QML 里出现过的字体族名都映射过去。
    for alias in ("Microsoft YaHei", "Segoe UI", "Segoe UI Variable"):
        QFont.insertSubstitution(alias, family)
    app_font = QApplication.font()
    app_font.setFamily(family)
    # MiSans 的 OS/2 usWeightClass 用非标准刻度：Normal 305、Regular 330、
    # Medium 380、Demibold 450、Bold 630。只打包 Medium 与 Bold 两个文件：
    # RinUI 的 Text 对正文请求 Font.Normal(400)、对标题请求 Font.DemiBold(600)，
    # 这两个请求分别落到 380 与 630，正好就是正文与强调两档，不再有 330/450
    # 混用导致同一页出现两套粗细的问题。
    app_font.setWeight(QFont.Weight(380))
    QApplication.setFont(app_font)
    logger.info("内置字体已加载：%s（%d 个字重文件，正文 weight=380）", family, loaded)


class TrayMenuBridge(QObject):
    """把 Python 侧的托盘右键事件送进 QML 引擎。

    以前用 ``QMetaObject.invokeMethod`` 直接调 QML 里定义的 JS 函数，但 QML
    松类型参数的签名是 ``QVariant``，``Q_ARG(int, …)`` 匹配不上，调用会**静默
    失败**（返回值没检查，所以连日志都没有），表现就是「右键点托盘什么都不发生」。
    信号没有类型匹配问题：QML 侧一个 ``Connections`` 就能接住。
    """

    showMenu = Signal(int, int)
