from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QSlider, QMenu
)
from PyQt6.QtGui import QPainter, QColor, QBrush, QAction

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

/* 预设 / 模式切换按钮 */
QPushButton.scene-btn {
    background-color: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 7px;
    color: #94a3b8;
    padding: 6px 0;
    font-size: 12px;
    font-weight: 500;
}
QPushButton.scene-btn:hover {
    background-color: rgba(255, 255, 255, 0.11);
    color: #f8fafc;
    border-color: rgba(255, 255, 255, 0.2);
}
QPushButton.scene-btn:pressed {
    background-color: rgba(255, 255, 255, 0.08);
}
QPushButton.scene-btn[active="true"] {
    background-color: rgba(37, 99, 235, 0.28);
    border-color: rgba(59, 130, 246, 0.7);
    color: #ffffff;
}
QPushButton.scene-btn:disabled {
    background-color: rgba(255, 255, 255, 0.02);
    border-color: rgba(255, 255, 255, 0.04);
    color: #475569;
}

/* Auto 开关胶囊按钮 */
QPushButton.pill-toggle {
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 9px;
    color: #94a3b8;
    padding: 1px 8px;
    font-size: 10px;
    font-weight: 600;
}
QPushButton.pill-toggle:hover {
    background-color: rgba(255, 255, 255, 0.12);
    color: #e2e8f0;
}
QPushButton.pill-toggle[active="true"] {
    background-color: rgba(37, 99, 235, 0.28);
    border-color: rgba(59, 130, 246, 0.7);
    color: #93c5fd;
}
QPushButton.pill-toggle:disabled {
    background-color: rgba(255, 255, 255, 0.02);
    border-color: rgba(255, 255, 255, 0.04);
    color: #475569;
}

/* 顶部图标按钮 */
QPushButton.icon-btn {
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 7px;
    color: #cbd5e1;
    font-size: 12px;
}
QPushButton.icon-btn:hover {
    background-color: rgba(255, 255, 255, 0.14);
    color: #ffffff;
    border-color: rgba(255, 255, 255, 0.24);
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
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 7px;
    color: #cbd5e1;
    font-size: 11px;
    font-weight: 500;
    padding: 0 8px;
}
QPushButton.sub-btn:hover {
    background-color: rgba(255, 255, 255, 0.12);
    color: #ffffff;
}
QPushButton.sub-btn:disabled {
    background-color: rgba(255, 255, 255, 0.02);
    color: #475569;
}

/* 可调时长胶囊按钮 */
QPushButton.chip-btn {
    background-color: rgba(255, 255, 255, 0.045);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 6px;
    color: #94a3b8;
    font-size: 11px;
    padding: 2px 7px;
}
QPushButton.chip-btn:hover {
    background-color: rgba(255, 255, 255, 0.1);
    border-color: rgba(255, 255, 255, 0.18);
    color: #f1f5f9;
}

/* 弹出菜单美化 */
QMenu {
    background-color: #181c24;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 8px;
    color: #e2e8f0;
    padding: 4px;
}
QMenu::item {
    padding: 5px 14px;
    border-radius: 5px;
    font-size: 11px;
}
QMenu::item:selected {
    background-color: #2563eb;
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background: rgba(255, 255, 255, 0.08);
    margin: 4px 6px;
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
    """深色磨砂微件卡片"""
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


class DurationChip(QPushButton):
    """可点击选预设 + 滚轮微调的极简时长标签胶囊"""
    value_changed = pyqtSignal(int)

    def __init__(
        self,
        label: str,
        value: int,
        min_val: int,
        max_val: int,
        presets: list[int],
        step: int = 5,
        unit: str = "m",
        menu_unit: str = "分钟",
        text_formatter=None,
        menu_label_formatter=None,
        parent=None,
    ):
        super().__init__(parent)
        self._label = label
        self._value = int(value)
        self._min_val = min_val
        self._max_val = max_val
        self._presets = presets
        self._step = step
        self._unit = unit
        self._menu_unit = menu_unit
        self._text_formatter = text_formatter
        self._menu_label_formatter = menu_label_formatter

        self.setProperty("class", "chip-btn")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(22)
        self.setToolTip(f"点击选择{label or '数值'}，或悬停滚轮微调")
        self.clicked.connect(self._open_menu)
        self._refresh_text()

    def set_value(self, val: int):
        self._value = max(self._min_val, min(self._max_val, int(val)))
        self._refresh_text()

    def _refresh_text(self):
        if self._text_formatter is not None:
            self.setText(self._text_formatter(self._value))
        elif self._label:
            self.setText(f"{self._label} {self._value}{self._unit}")
        else:
            self.setText(f"{self._value}{self._unit}")

    def _emit_new_value(self, val: int):
        clamped = max(self._min_val, min(self._max_val, int(val)))
        if clamped != self._value:
            self._value = clamped
            self._refresh_text()
            self.value_changed.emit(clamped)

    def wheelEvent(self, event):
        delta = self._step if event.angleDelta().y() > 0 else -self._step
        self._emit_new_value(self._value + delta)
        event.accept()

    def _open_menu(self):
        menu = QMenu(self)
        for p in self._presets:
            mark = "✓ " if p == self._value else "   "
            lbl = self._menu_label_formatter(p) if self._menu_label_formatter else f"{p} {self._menu_unit}"
            act = QAction(f"{mark}{lbl}", menu)
            act.triggered.connect(lambda _, v=p: self._emit_new_value(v))
            menu.addAction(act)

        menu.addSeparator()
        big_step = max(self._step, 5 if self._max_val >= 30 else 2)
        for d in (big_step, -big_step, 1, -1):
            if d == 1 and big_step == 1:
                continue
            sign = "+" if d > 0 else ""
            act = QAction(f"{sign}{d} {self._menu_unit}", menu)
            act.triggered.connect(lambda _, delta=d: self._emit_new_value(self._value + delta))
            menu.addAction(act)

        menu.exec(self.mapToGlobal(self.rect().bottomLeft()))


class SwitchToggle(QWidget):
    """精美开关组件（支持禁用态灰色与不可点击拦截）"""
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

    def changeEvent(self, event):
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if self.isEnabled() else Qt.CursorShape.ArrowCursor
        )
        self.update()
        super().changeEvent(event)

    def mousePressEvent(self, event):
        if not self.isEnabled():
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        enabled = self.isEnabled()
        if not enabled:
            bg_color = QColor(255, 255, 255, 14)
            knob_color = QColor(148, 163, 184, 110)
        else:
            bg_color = QColor(37, 99, 235) if self._checked else QColor(255, 255, 255, 28)
            knob_color = QColor("#ffffff")

        p.setBrush(QBrush(bg_color))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(0, 0, self.width(), self.height(), 9, 9)

        p.setBrush(QBrush(knob_color))
        x = self.width() - 16 if (self._checked and enabled) or (self._checked and not enabled) else 3
        p.drawEllipse(x, 3, 13, 13)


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
                QSlider::sub-page:horizontal:disabled {
                    background: rgba(148, 163, 184, 0.25);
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
            QSlider::handle:horizontal:disabled {{
                background: #475569;
                border-color: rgba(0, 0, 0, 0.2);
            }}
        """)

    def setValue(self, val: int):
        if self._step > 1:
            val = round(val / self._step) * self._step
        super().setValue(val)
