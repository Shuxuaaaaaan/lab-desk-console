from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QPropertyAnimation, QEasingCurve
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QApplication
)


class PresenceCountdownPill(QWidget):
    """
    轻量悬浮工位在座倒计时确认条 (置顶无边框，居于屏幕右下角任务栏上方)
    """

    confirmed = pyqtSignal()
    timeout = pyqtSignal()
    lock_now = pyqtSignal()

    def __init__(self, duration_seconds: int = 30, parent=None):
        super().__init__(parent)
        self.duration = duration_seconds
        self.remaining = duration_seconds

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._init_ui()

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.setDuration(200)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(10)

        # 容器背景样式
        self.setStyleSheet("""
            PresenceCountdownPill {
                background-color: #1e2430;
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 12px;
            }
            QLabel {
                font-family: "Segoe UI Variable Display", "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
                color: #e2e8f0;
            }
            QPushButton.confirm-btn {
                background-color: #2563eb;
                border: none;
                border-radius: 6px;
                color: #ffffff;
                font-size: 11px;
                font-weight: 600;
                padding: 5px 12px;
            }
            QPushButton.confirm-btn:hover {
                background-color: #3b82f6;
            }
            QPushButton.lock-btn {
                background-color: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 6px;
                color: #94a3b8;
                font-size: 11px;
                padding: 5px 10px;
            }
            QPushButton.lock-btn:hover {
                background-color: rgba(255, 255, 255, 0.16);
                color: #f1f5f9;
            }
        """)

        # 倒计时高亮指示
        self.lbl_timer = QLabel(f"⏱ {self.remaining}s")
        self.lbl_timer.setStyleSheet("color: #f59e0b; font-weight: 700; font-size: 12px;")
        layout.addWidget(self.lbl_timer)

        # 提示文案
        self.lbl_text = QLabel("未检测到手机在网，请确认在座")
        self.lbl_text.setStyleSheet("color: #cbd5e1; font-size: 11px;")
        layout.addWidget(self.lbl_text)

        layout.addStretch()

        # 「我在工位」确认按钮
        btn_confirm = QPushButton("我仍在工位")
        btn_confirm.setProperty("class", "confirm-btn")
        btn_confirm.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_confirm.clicked.connect(self._on_confirmed)
        layout.addWidget(btn_confirm)

        # 「立即锁屏」按钮
        btn_lock = QPushButton("锁屏关灯")
        btn_lock.setProperty("class", "lock-btn")
        btn_lock.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_lock.clicked.connect(self._on_lock_now)
        layout.addWidget(btn_lock)

    def start_countdown(self, seconds: int = 30):
        self.duration = seconds
        self.remaining = seconds
        self.lbl_timer.setText(f"⏱ {self.remaining}s")

        self.adjustSize()
        screen = QApplication.primaryScreen().availableGeometry()
        margin = 16
        x = screen.right() - self.width() - margin
        y = screen.bottom() - self.height() - margin
        self.move(x, y)

        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self.show()
        self._anim.start()

        self._timer.start()

    def dismiss(self):
        self._timer.stop()
        self._anim.stop()
        self._anim.setStartValue(self.windowOpacity())
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self._do_hide)
        self._anim.start()

    def _do_hide(self):
        try:
            self._anim.finished.disconnect(self._do_hide)
        except Exception:
            pass
        self.hide()

    def _tick(self):
        self.remaining -= 1
        if self.remaining > 0:
            self.lbl_timer.setText(f"⏱ {self.remaining}s")
        else:
            self._timer.stop()
            self.dismiss()
            self.timeout.emit()

    def _on_confirmed(self):
        self.dismiss()
        self.confirmed.emit()

    def _on_lock_now(self):
        self.dismiss()
        self.lock_now.emit()
