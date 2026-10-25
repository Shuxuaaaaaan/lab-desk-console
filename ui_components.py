from PyQt6.QtCore import Qt, QSize, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QSlider, QProgressBar
)
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush


DARK_STYLE = """
QWidget {
    font-family: "Segoe UI Variable Display", "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    color: #e2e8f0;
}

QScrollBar:vertical {
    border: none;
    background: transparent;
    width: 4px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 0.15);
    min-height: 20px;
    border-radius: 2px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

/* 核心输入框 */
QLineEdit {
    background-color: #1e222b;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 6px;
    color: #f8fafc;
    padding: 4px 8px;
    font-size: 12px;
}
QLineEdit:focus {
    border: 1px solid #3b82f6;
}

/* 预设场景与常规小按钮 */
QPushButton.scene-btn {
    background-color: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 6px;
    color: #94a3b8;
    padding: 5px 0;
    font-size: 12px;
}
QPushButton.scene-btn:hover {
    background-color: rgba(255, 255, 255, 0.12);
    color: #f8fafc;
    border-color: rgba(255, 255, 255, 0.15);
}
QPushButton.scene-btn:pressed {
    background-color: rgba(255, 255, 255, 0.08);
}

/* 齿轮图标按钮 */
QPushButton.icon-btn {
    background-color: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 6px;
    color: #94a3b8;
}
QPushButton.icon-btn:hover {
    background-color: rgba(255, 255, 255, 0.12);
    color: #ffffff;
}

/* 保存大按钮 */
QPushButton.primary-btn {
    background-color: #2563eb;
    border: none;
    border-radius: 8px;
    color: #ffffff;
    font-size: 12px;
    font-weight: 600;
    padding: 7px;
}
QPushButton.primary-btn:hover {
    background-color: #3b82f6;
}
"""


class CardContainer(QWidget):
    """深色磨砂微件卡片"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("""
            CardContainer {
                background-color: #171a21;
                border: 1px solid rgba(255, 255, 255, 0.05);
                border-radius: 12px;
            }
        """)


class SwitchToggle(QWidget):
    """精美胶囊开关小组件"""
    toggled = pyqtSignal(bool)

    def __init__(self, checked: bool = True, parent=None):
        super().__init__(parent)
        self.setFixedSize(32, 18)
        self._checked = checked
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool):
        if self._checked != checked:
            self._checked = checked
            self.update()
            self.toggled.emit(self._checked)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 胶囊背景
        bg_color = QColor(255, 255, 255, 65) if self._checked else QColor(255, 255, 255, 20)
        p.setBrush(QBrush(bg_color))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(0, 0, self.width(), self.height(), 9, 9)

        # 圆点
        dot_color = QColor("#ffffff") if self._checked else QColor("#64748b")
        p.setBrush(QBrush(dot_color))
        x = self.width() - 15 if self._checked else 3
        p.drawEllipse(x, 3, 12, 12)


class ThinProgressBar(QWidget):
    """3px 极细流光进度条"""
    def __init__(self, color_hex: str = "#e2e8f0", parent=None):
        super().__init__(parent)
        self.setFixedHeight(4)
        self._val = 0
        self._color = QColor(color_hex)

    def setValue(self, v: int):
        self._val = max(0, min(100, int(v)))
        self.update()

    def setColor(self, color_hex: str):
        self._color = QColor(color_hex)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 轨道背景
        p.setBrush(QBrush(QColor(255, 255, 255, 20)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(0, 0, self.width(), self.height(), 2, 2)

        # 进度高亮
        if self._val > 0:
            p.setBrush(QBrush(self._color))
            w = int(self.width() * (self._val / 100.0))
            p.drawRoundedRect(0, 0, max(4, w), self.height(), 2, 2)


class ModernSlider(QSlider):
    """极简现代滑块"""
    def __init__(self, min_val: int, max_val: int, step: int = 1, is_temp: bool = False, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setRange(min_val, max_val)
        self.setSingleStep(step)
        self.setPageStep(step)
        self._step = step

        if is_temp:
            # 色温渐变轨道
            groove_style = """
                QSlider::groove:horizontal {
                    height: 5px;
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #f59e0b, stop:0.5 #fef08a, stop:1 #bae6fd);
                    border-radius: 2px;
                }
            """
        else:
            # 基础深色轨道
            groove_style = """
                QSlider::groove:horizontal {
                    height: 5px;
                    background: rgba(255, 255, 255, 0.15);
                    border-radius: 2px;
                }
                QSlider::sub-page:horizontal {
                    background: #e2e8f0;
                    border-radius: 2px;
                }
            """

        self.setStyleSheet(f"""
            QSlider {{
                height: 18px;
            }}
            {groove_style}
            QSlider::handle:horizontal {{
                background: #ffffff;
                width: 12px;
                height: 12px;
                margin: -4px 0;
                border-radius: 6px;
                border: 1px solid rgba(0, 0, 0, 0.2);
            }}
            QSlider::handle:horizontal:hover {{
                background: #f8fafc;
                transform: scale(1.1);
            }}
        """)

    def setValue(self, val: int):
        if self._step > 1:
            val = round(val / self._step) * self._step
        super().setValue(val)
