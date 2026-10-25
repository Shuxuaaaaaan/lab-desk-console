from PyQt6.QtCore import Qt, QSize, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QSlider, QFrame
)
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush

DARK_STYLE = """
QWidget {
    font-family: "Segoe UI Variable Display", "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    color: #e2e8f0;
}

/* 核心输入框 */
QLineEdit {
    background-color: #161920;
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 6px;
    color: #f8fafc;
    padding: 5px 8px;
    font-size: 12px;
}
QLineEdit:focus {
    border: 1px solid #3b82f6;
    background-color: #1a1e27;
}

/* 预设场景小按钮 */
QPushButton.scene-btn {
    background-color: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 6px;
    color: #94a3b8;
    padding: 6px 0;
    font-size: 12px;
    font-weight: 500;
}
QPushButton.scene-btn:hover {
    background-color: rgba(255, 255, 255, 0.12);
    color: #f8fafc;
    border-color: rgba(255, 255, 255, 0.2);
}
QPushButton.scene-btn:pressed {
    background-color: rgba(255, 255, 255, 0.08);
}

/* 齿轮图标按钮 */
QPushButton.icon-btn {
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 7px;
    color: #cbd5e1;
    font-size: 12px;
}
QPushButton.icon-btn:hover {
    background-color: rgba(255, 255, 255, 0.15);
    color: #ffffff;
    border-color: rgba(255, 255, 255, 0.25);
}

/* 主操作按钮 */
QPushButton.primary-btn {
    background-color: #2563eb;
    border: none;
    border-radius: 8px;
    color: #ffffff;
    font-size: 12px;
    font-weight: 600;
    padding: 8px;
}
QPushButton.primary-btn:hover {
    background-color: #3b82f6;
}

/* 次级操作按钮 */
QPushButton.sub-btn {
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 6px;
    color: #94a3b8;
    font-size: 11px;
    padding: 4px 8px;
}
QPushButton.sub-btn:hover {
    background-color: rgba(255, 255, 255, 0.12);
    color: #f1f5f9;
}

/* 复选框美化 */
QCheckBox {
    color: #e2e8f0;
    font-size: 11px;
    spacing: 7px;
}
QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid rgba(255, 255, 255, 0.2);
    background: rgba(255, 255, 255, 0.05);
}
QCheckBox::indicator:hover {
    border-color: #38bdf8;
    background: rgba(56, 189, 248, 0.1);
}
QCheckBox::indicator:checked {
    border: 4px solid #2563eb;
    background: #ffffff;
}

/* 滚动条美化 */
QScrollBar:vertical {
    background: transparent;
    width: 5px;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 0.2);
    border-radius: 2px;
    min-height: 20px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""


class CardContainer(QWidget):
    """
    深色磨砂微件卡片
    必须开启 WA_StyledBackground，否则 QWidget 子类在 QSS 中不会绘制背景色与边框
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("""
            CardContainer {
                background-color: #1a1e26;
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 12px;
            }
        """)


class DevicePill(QWidget):
    """
    外设电量单项胶囊小组件（摒弃 Emoji，纯文字排版 + 状态色彩）
    """
    def __init__(self, category_name: str, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("""
            DevicePill {
                background-color: rgba(255, 255, 255, 0.035);
                border: 1px solid rgba(255, 255, 255, 0.06);
                border-radius: 8px;
            }
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)

        self.lbl_title = QLabel(category_name)
        self.lbl_title.setStyleSheet("font-size: 11px; color: #94a3b8; font-weight: 500;")

        self.lbl_val = QLabel("未连接")
        self.lbl_val.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #64748b; font-weight: 600;")
        self.lbl_val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(self.lbl_title)
        layout.addStretch()
        layout.addWidget(self.lbl_val)

    def set_status(self, battery: int = None, connected: bool = True):
        if not connected or battery is None:
            self.lbl_val.setText("未连接")
            self.lbl_val.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #64748b;")
        else:
            self.lbl_val.setText(f"{battery}%")
            if battery <= 20:
                self.lbl_val.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #f59e0b; font-weight: 600;")
            else:
                self.lbl_val.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #f1f5f9; font-weight: 600;")


class SwitchToggle(QWidget):
    """精美开关组件"""
    toggled = pyqtSignal(bool)

    def __init__(self, checked: bool = True, parent=None):
        super().__init__(parent)
        self.setFixedSize(34, 19)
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

        # 胶囊底色
        bg_color = QColor(37, 99, 235) if self._checked else QColor(255, 255, 255, 25)
        p.setBrush(QBrush(bg_color))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(0, 0, self.width(), self.height(), 9, 9)

        # 滑动圆点
        p.setBrush(QBrush(QColor("#ffffff")))
        x = self.width() - 16 if self._checked else 3
        p.drawEllipse(x, 3, 13, 13)


class ThinProgressBar(QWidget):
    """极细流光进度条"""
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
            groove_style = """
                QSlider::groove:horizontal {
                    height: 5px;
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #f59e0b, stop:0.5 #fef08a, stop:1 #bae6fd);
                    border-radius: 2px;
                }
            """
        else:
            groove_style = """
                QSlider::groove:horizontal {
                    height: 5px;
                    background: rgba(255, 255, 255, 0.18);
                    border-radius: 2px;
                }
                QSlider::sub-page:horizontal {
                    background: #f1f5f9;
                    border-radius: 2px;
                }
            """

        self.setStyleSheet(f"""
            QSlider {{
                height: 20px;
            }}
            {groove_style}
            QSlider::handle:horizontal {{
                background: #ffffff;
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
                border: 1px solid rgba(0, 0, 0, 0.25);
            }}
            QSlider::handle:horizontal:hover {{
                background: #f8fafc;
            }}
        """)

    def setValue(self, val: int):
        if self._step > 1:
            val = round(val / self._step) * self._step
        super().setValue(val)
