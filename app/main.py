from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from PySide6 import QtCore, QtGui, QtWidgets

from engine.executor import FlowExecutor
from engine.model import ConnectionKind, FlowGraph, Node, NodeType
from engine.report import ReportWriter
from ui.flow_scene import FlowScene
from ui.flow_view import FlowView
from ui.region_selector import RegionSelector

APP_TITLE = "AutoClick Flow Tester"


class NodePoolList(QtWidgets.QListWidget):
    MAX_VISIBLE_ROWS = 3

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
        self.setFlow(QtWidgets.QListView.Flow.LeftToRight)
        self.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
        self.setWrapping(True)
        self.setSpacing(6)
        self.setIconSize(QtCore.QSize(80, 36))
        self.setGridSize(QtCore.QSize(104, 60))
        self.setMovement(QtWidgets.QListView.Movement.Static)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.setDragEnabled(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DragOnly)
        self.setWordWrap(True)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(
            """
            QListWidget { outline: 0; }
            QListWidget::item:focus { outline: none; }
            QListWidget::item {
                border: 2px solid transparent;
                border-radius: 8px;
                background: transparent;
            }
            QListWidget::item:selected, QListWidget::item:selected:active {
                border: 2px solid #D4AF37;
                background: rgba(212, 175, 55, 0.12);
            }
            """
        )

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        self.update_height_for_items()

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        super().showEvent(event)
        QtCore.QTimer.singleShot(0, self.update_height_for_items)

    def update_height_for_items(self) -> None:
        count = self.count()
        if count <= 0:
            return
        view_width = max(self.viewport().width(), self.width(), 480)
        grid = self.gridSize()
        columns = max(1, int(view_width // grid.width()))
        rows = (count + columns - 1) // columns

        # 固定显示 3 行，如果实际行数不足则按实际行数
        show_rows = min(rows, self.MAX_VISIBLE_ROWS)

        # 轻微压缩间距以塞进 3 行
        if rows > self.MAX_VISIBLE_ROWS:
            self.setSpacing(2)
        else:
            self.setSpacing(6)

        spacing = self.spacing()
        height = show_rows * grid.height() + max(0, show_rows - 1) * spacing
        height += self.frameWidth() * 2 + 6
        self.setFixedHeight(height)

    def mimeData(self, items: list[QtWidgets.QListWidgetItem]) -> QtCore.QMimeData:
        mime = QtCore.QMimeData()
        if items:
            node_type = items[0].data(QtCore.Qt.ItemDataRole.UserRole)
            if isinstance(node_type, NodeType):
                mime.setData(
                    "application/x-autoclick-node", node_type.value.encode("utf-8")
                )
            elif isinstance(node_type, str):
                mime.setData("application/x-autoclick-node", node_type.encode("utf-8"))
        return mime

    def startDrag(self, supportedActions: QtCore.Qt.DropActions) -> None:
        items = self.selectedItems()
        if not items:
            return
        drag = QtGui.QDrag(self)
        drag.setMimeData(self.mimeData(items))
        icon = items[0].icon()
        if not icon.isNull():
            pixmap = icon.pixmap(self.iconSize())
            drag.setPixmap(pixmap)
            drag.setHotSpot(pixmap.rect().center())
        drag.exec(supportedActions)

    @staticmethod
    def make_icon(node_type: NodeType, label: str) -> QtGui.QIcon:
        pixmap = QtGui.QPixmap(80, 36)
        pixmap.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(pixmap)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        fill = QtGui.QColor("#ffffff")
        outline = QtGui.QColor("#94A3B8")
        if node_type == NodeType.START:
            fill = QtGui.QColor("#EEF2FF")
            outline = QtGui.QColor("#1E3A8A")
        elif node_type == NodeType.END:
            fill = QtGui.QColor("#F1F5F9")
            outline = QtGui.QColor("#64748B")
        elif node_type == NodeType.DECISION:
            fill = QtGui.QColor("#FFF7E6")
            outline = QtGui.QColor("#D4AF37")
        elif node_type in (NodeType.COND_APPEAR, NodeType.COND_DISAPPEAR):
            fill = QtGui.QColor("#ECF7F1")
            outline = QtGui.QColor("#2D6A4F")
        elif node_type in (NodeType.ACTION_CLICK, NodeType.ACTION_DOUBLE_CLICK):
            fill = QtGui.QColor("#F4F0FF")
            outline = QtGui.QColor("#6D28D9")
        elif node_type == NodeType.ACTION_SCREENSHOT:
            fill = QtGui.QColor("#ECFBF8")
            outline = QtGui.QColor("#0F766E")
        elif node_type == NodeType.ACTION_WAIT:
            fill = QtGui.QColor("#F5F6F8")
            outline = QtGui.QColor("#94A3B8")
        elif node_type == NodeType.ACTION_SCRIPT:
            fill = QtGui.QColor("#FCEEEF")
            outline = QtGui.QColor("#B91C1C")
        elif node_type in (NodeType.COND_API_REQ, NodeType.COND_API_RESP):
            fill = QtGui.QColor("#E6F7FA")
            outline = QtGui.QColor("#0891B2")
        pen = QtGui.QPen(outline, 1.4)
        painter.setPen(pen)
        painter.setBrush(fill)
        rect = QtCore.QRectF(6, 6, pixmap.width() - 12, pixmap.height() - 12)
        if node_type in (NodeType.START, NodeType.END):
            painter.drawEllipse(rect)
        elif node_type == NodeType.DECISION:
            diamond = QtGui.QPolygonF(
                [
                    QtCore.QPointF(rect.center().x(), rect.top()),
                    QtCore.QPointF(rect.right(), rect.center().y()),
                    QtCore.QPointF(rect.center().x(), rect.bottom()),
                    QtCore.QPointF(rect.left(), rect.center().y()),
                ]
            )
            painter.drawPolygon(diamond)
        else:
            painter.drawRoundedRect(rect, 8, 8)
        font = painter.font()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QtGui.QPen(QtGui.QColor("#2d3748")))
        metrics = QtGui.QFontMetrics(font)
        text = metrics.elidedText(label, QtCore.Qt.TextElideMode.ElideRight, int(rect.width()) - 6)
        painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignCenter, text)
        painter.end()
        return QtGui.QIcon(pixmap)


class LinePoolList(QtWidgets.QListWidget):
    MAX_VISIBLE_ROWS = 1

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
        self.setFlow(QtWidgets.QListView.Flow.LeftToRight)
        self.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
        self.setWrapping(True)
        self.setSpacing(6)
        self.setIconSize(QtCore.QSize(80, 32))
        self.setGridSize(QtCore.QSize(104, 54))
        self.setMovement(QtWidgets.QListView.Movement.Static)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.setWordWrap(True)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(
            """
            QListWidget { outline: 0; }
            QListWidget::item:focus { outline: none; }
            QListWidget::item {
                border: 2px solid transparent;
                border-radius: 8px;
                background: transparent;
            }
            QListWidget::item:selected, QListWidget::item:selected:active {
                border: 2px solid #D4AF37;
                background: rgba(212, 175, 55, 0.12);
            }
            """
        )

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        self.update_height_for_items()

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        super().showEvent(event)
        QtCore.QTimer.singleShot(0, self.update_height_for_items)

    def update_height_for_items(self) -> None:
        count = self.count()
        if count <= 0:
            return
        grid = self.gridSize()
        view_width = max(self.viewport().width(), self.width(), 320)
        columns = max(1, int(view_width // grid.width()))
        rows = (count + columns - 1) // columns
        show_rows = min(rows, self.MAX_VISIBLE_ROWS)
        spacing = self.spacing()
        height = show_rows * grid.height() + max(0, show_rows - 1) * spacing
        height += self.frameWidth() * 2 + 6
        self.setFixedHeight(height)

    @staticmethod
    def make_icon(kind: str, label: str) -> QtGui.QIcon:
        pixmap = QtGui.QPixmap(80, 32)
        pixmap.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(pixmap)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        color = QtGui.QColor("#1E293B")
        if kind == "true":
            color = QtGui.QColor("#2D6A4F")
        elif kind == "false":
            color = QtGui.QColor("#B91C1C")
        pen = QtGui.QPen(color, 3)
        painter.setPen(pen)
        y = pixmap.height() // 2 - 4
        start = QtCore.QPointF(8, y)
        end = QtCore.QPointF(pixmap.width() - 10, y)
        painter.drawLine(start, end)
        # Arrow head
        angle = 0.0
        arrow_size = 8
        p1 = QtCore.QPointF(
            end.x() - arrow_size * 0.9,
            end.y() - arrow_size * 0.6,
        )
        p2 = QtCore.QPointF(
            end.x() - arrow_size * 0.9,
            end.y() + arrow_size * 0.6,
        )
        painter.setBrush(color)
        painter.drawPolygon(QtGui.QPolygonF([end, p1, p2]))

        font = painter.font()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QtGui.QPen(QtGui.QColor("#2d3748")))
        rect = QtCore.QRectF(4, y + 2, pixmap.width() - 8, 14)
        painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignCenter, label)
        painter.end()
        return QtGui.QIcon(pixmap)


class PropertyPanel(QtWidgets.QWidget):
    node_changed = QtCore.Signal(Node)

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._node: Optional[Node] = None
        self._row_widgets: Dict[str, tuple[QtWidgets.QLabel, QtWidgets.QWidget]] = {}
        self._cond_rows: Dict[str, tuple[QtWidgets.QLabel, QtWidgets.QWidget]] = {}
        self._current_cond_index: Optional[int] = None
        self._decision_split_user_sized = False
        self._cond_split_user_sized = False
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        header_row = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("节点属性")
        title.setStyleSheet("font-weight: 600;")
        header_row.addWidget(title)
        header_row.addStretch(1)
        # 仅显示当前节点属性，不提供“全部属性”切换
        layout.addLayout(header_row)

        self.desc_label = QtWidgets.QLabel("")
        self.desc_label.setWordWrap(True)
        self.desc_label.setStyleSheet("color: #4b5563; font-size: 12px;")
        layout.addWidget(self.desc_label)
        self.empty_label = QtWidgets.QLabel("请选择节点")
        self.empty_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setStyleSheet("color: #6b7280;")

        self.name_edit = QtWidgets.QLineEdit()
        self.type_label = QtWidgets.QLabel("-")
        self.click_mode = QtWidgets.QComboBox()
        self.click_mode.addItems(["模板", "坐标"])

        self.template_path = QtWidgets.QLineEdit()
        self.template_path.setMinimumWidth(160)
        self.template_path.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Fixed,
        )
        self.template_btn = QtWidgets.QPushButton("选择")
        self.template_btn.setMaximumWidth(60)
        self.capture_btn = QtWidgets.QPushButton("截取")
        self.capture_btn.setMaximumWidth(60)
        template_wrap = QtWidgets.QWidget()
        template_layout = QtWidgets.QHBoxLayout(template_wrap)
        template_layout.setContentsMargins(0, 0, 0, 0)
        template_layout.addWidget(self.template_path)
        template_layout.addWidget(self.template_btn)
        template_layout.addWidget(self.capture_btn)

        self.threshold = QtWidgets.QDoubleSpinBox()
        self.threshold.setRange(0.1, 1.0)
        self.threshold.setSingleStep(0.05)
        self.threshold.setValue(0.8)

        self.timeout = QtWidgets.QDoubleSpinBox()
        self.timeout.setRange(0.1, 300.0)
        self.timeout.setSingleStep(1.0)
        self.timeout.setValue(10.0)

        self.click_x = QtWidgets.QSpinBox()
        self.click_x.setRange(-9999, 9999)
        self.click_y = QtWidgets.QSpinBox()
        self.click_y.setRange(-9999, 9999)
        click_wrap = QtWidgets.QWidget()
        click_layout = QtWidgets.QHBoxLayout(click_wrap)
        click_layout.setContentsMargins(0, 0, 0, 0)
        click_layout.addWidget(QtWidgets.QLabel("X"))
        click_layout.addWidget(self.click_x)
        click_layout.addWidget(QtWidgets.QLabel("Y"))
        click_layout.addWidget(self.click_y)

        self.wait_hours = QtWidgets.QSpinBox()
        self.wait_hours.setRange(0, 24)
        self.wait_hours.setSingleStep(1)
        self.wait_hours.setValue(0)

        self.wait_minutes = QtWidgets.QSpinBox()
        self.wait_minutes.setRange(0, 59)
        self.wait_minutes.setSingleStep(1)
        self.wait_minutes.setValue(0)

        self.wait_seconds = QtWidgets.QDoubleSpinBox()
        self.wait_seconds.setRange(0.0, 59.9)
        self.wait_seconds.setSingleStep(0.5)
        self.wait_seconds.setValue(1.0)

        wait_wrap = QtWidgets.QWidget()
        wait_layout = QtWidgets.QHBoxLayout(wait_wrap)
        wait_layout.setContentsMargins(0, 0, 0, 0)
        wait_layout.addWidget(self.wait_hours)
        wait_layout.addWidget(QtWidgets.QLabel("时"))
        wait_layout.addSpacing(8)
        wait_layout.addWidget(self.wait_minutes)
        wait_layout.addWidget(QtWidgets.QLabel("分钟"))
        wait_layout.addSpacing(8)
        wait_layout.addWidget(self.wait_seconds)
        wait_layout.addWidget(QtWidgets.QLabel("秒"))

        self.max_visits = QtWidgets.QSpinBox()
        self.max_visits.setRange(0, 9999)
        self.max_visits.setValue(0)
        self.max_visits.setSpecialValueText("不限")

        self.screenshot_label = QtWidgets.QLineEdit()
        self.screenshot_mode = QtWidgets.QComboBox()
        self.screenshot_mode.addItems(["全屏", "区域"])
        self.screenshot_region_label = QtWidgets.QLabel("未设置")
        self.screenshot_region_btn = QtWidgets.QPushButton("选择区域")
        region_wrap = QtWidgets.QWidget()
        region_layout = QtWidgets.QHBoxLayout(region_wrap)
        region_layout.setContentsMargins(0, 0, 0, 0)
        region_layout.addWidget(self.screenshot_region_label)
        region_layout.addWidget(self.screenshot_region_btn)

        self.script_cmd = QtWidgets.QLineEdit()
        self.script_cwd = QtWidgets.QLineEdit()
        self.script_timeout = QtWidgets.QDoubleSpinBox()
        self.script_timeout.setRange(0.1, 600.0)
        self.script_timeout.setSingleStep(1.0)
        self.script_timeout.setValue(30.0)
        self.script_success_mode = QtWidgets.QComboBox()
        self.script_success_mode.addItems(["退出码", "关键字", "正则"])
        self.script_keyword = QtWidgets.QLineEdit()
        self.script_ignore_case = QtWidgets.QCheckBox("忽略大小写")
        self.template_preview = QtWidgets.QLabel("无模板")
        self.template_preview.setMinimumHeight(80)
        self.template_preview.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.template_preview.setStyleSheet(
            "border: 1px dashed #a0aec0; background: #edf2f7; color: #4a5568;"
        )

        self.group_basic = QtWidgets.QGroupBox("基础")
        self.group_basic.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Maximum,
        )
        basic_layout = QtWidgets.QVBoxLayout(self.group_basic)
        basic_layout.setContentsMargins(4, 4, 4, 4)
        basic_form = QtWidgets.QFormLayout()
        basic_form.setLabelAlignment(QtCore.Qt.AlignmentFlag.AlignLeft)
        basic_form.setFormAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        basic_form.setHorizontalSpacing(8)
        basic_form.setVerticalSpacing(6)
        basic_form.setFieldGrowthPolicy(
            QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        self._add_row(basic_form, "name", "名称", self.name_edit)
        self._add_row(basic_form, "type", "类型", self.type_label)
        self._add_row(basic_form, "click_mode", "点击方式", self.click_mode)
        self._add_row(basic_form, "template", "模板图", template_wrap)
        self._add_row(basic_form, "threshold", "阈值", self.threshold)
        self._add_row(basic_form, "timeout", "超时(秒)", self.timeout)
        self._add_row(basic_form, "click_coords", "点击坐标", click_wrap)
        self._add_row(basic_form, "wait", "等待", wait_wrap)
        self._add_row(basic_form, "max_visits", "最大进入次数", self.max_visits)
        self._add_row(basic_form, "template_preview", "模板预览", self.template_preview)
        basic_layout.addLayout(basic_form)

        self.group_screenshot = QtWidgets.QGroupBox("截图")
        self.group_screenshot.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Maximum,
        )
        screenshot_layout = QtWidgets.QVBoxLayout(self.group_screenshot)
        screenshot_layout.setContentsMargins(4, 4, 4, 4)
        screenshot_form = QtWidgets.QFormLayout()
        screenshot_form.setLabelAlignment(QtCore.Qt.AlignmentFlag.AlignLeft)
        screenshot_form.setFormAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        screenshot_form.setHorizontalSpacing(8)
        screenshot_form.setVerticalSpacing(6)
        screenshot_form.setFieldGrowthPolicy(
            QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        self._add_row(screenshot_form, "screenshot_label", "截图名", self.screenshot_label)
        self._add_row(screenshot_form, "screenshot_mode", "截图方式", self.screenshot_mode)
        self._add_row(screenshot_form, "screenshot_region", "截图区域", region_wrap)
        screenshot_layout.addLayout(screenshot_form)

        self.group_script = QtWidgets.QGroupBox("脚本")
        self.group_script.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Maximum,
        )
        script_layout = QtWidgets.QVBoxLayout(self.group_script)
        script_layout.setContentsMargins(4, 4, 4, 4)
        script_form = QtWidgets.QFormLayout()
        script_form.setLabelAlignment(QtCore.Qt.AlignmentFlag.AlignLeft)
        script_form.setFormAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        script_form.setHorizontalSpacing(8)
        script_form.setVerticalSpacing(6)
        script_form.setFieldGrowthPolicy(
            QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        self._add_row(script_form, "script_cmd", "脚本命令", self.script_cmd)
        self._add_row(script_form, "script_cwd", "工作目录", self.script_cwd)
        self._add_row(script_form, "script_timeout", "脚本超时", self.script_timeout)
        self._add_row(script_form, "script_success_mode", "成功判定", self.script_success_mode)
        self._add_row(script_form, "script_keyword", "关键字/正则", self.script_keyword)
        self._add_row(script_form, "script_ignore_case", "忽略大小写", self.script_ignore_case)
        script_layout.addLayout(script_form)

        self.decision_panel = self._build_decision_panel()
        self.decision_panel.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Maximum,
        )

        stack = QtWidgets.QVBoxLayout()
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(8)
        stack.addWidget(self.group_basic)
        stack.addWidget(self.group_screenshot)
        stack.addWidget(self.group_script)
        stack.addStretch(1)
        top_groups = QtWidgets.QWidget()
        top_groups.setLayout(stack)
        top_groups.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Maximum,
        )
        self._top_groups = top_groups

        self._decision_split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        self._decision_split.setChildrenCollapsible(False)
        self._decision_split.setHandleWidth(6)
        self._decision_split.addWidget(top_groups)
        self._decision_split.addWidget(self.decision_panel)
        self._decision_split.setStretchFactor(0, 1)
        self._decision_split.setStretchFactor(1, 1)
        self._decision_split.splitterMoved.connect(self._on_decision_split_moved)

        self.content_container = QtWidgets.QWidget()
        content_layout = QtWidgets.QVBoxLayout(self.content_container)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(6)
        content_layout.addWidget(self._decision_split, 1)
        content_layout.addStretch(0)

        self.empty_container = QtWidgets.QWidget()
        empty_layout = QtWidgets.QVBoxLayout(self.empty_container)
        empty_layout.setContentsMargins(0, 0, 0, 0)
        empty_layout.addStretch(1)
        empty_layout.addWidget(self.empty_label)
        empty_layout.addStretch(1)

        self.content_stack = QtWidgets.QStackedWidget()
        self.content_stack.addWidget(self.empty_container)
        self.content_stack.addWidget(self.content_container)
        layout.addWidget(self.content_stack, 1)

        self.template_btn.clicked.connect(self._choose_template)
        self.capture_btn.clicked.connect(self._capture_template)
        self.screenshot_region_btn.clicked.connect(self._capture_screenshot_region)
        self.click_mode.currentTextChanged.connect(self._emit_change)
        self.screenshot_mode.currentTextChanged.connect(self._emit_change)
        self.script_success_mode.currentTextChanged.connect(self._emit_change)

        for widget in [
            self.name_edit,
            self.template_path,
            self.threshold,
            self.timeout,
            self.click_x,
            self.click_y,
            self.wait_hours,
            self.wait_minutes,
            self.wait_seconds,
            self.max_visits,
            self.screenshot_label,
            self.script_cmd,
            self.script_cwd,
            self.script_timeout,
            self.script_keyword,
        ]:
            if isinstance(widget, QtWidgets.QLineEdit):
                widget.textChanged.connect(self._emit_change)
            else:
                widget.valueChanged.connect(self._emit_change)
        self.script_ignore_case.stateChanged.connect(self._emit_change)
        self.click_mode.currentTextChanged.connect(self._apply_click_mode_visibility)
        self.screenshot_mode.currentTextChanged.connect(self._apply_screenshot_mode_visibility)
        self.script_success_mode.currentTextChanged.connect(self._apply_script_mode_visibility)
        self._apply_visibility(None)

    def _add_row(
        self,
        form: QtWidgets.QFormLayout,
        key: str,
        label: str,
        widget: QtWidgets.QWidget,
    ) -> None:
        lbl = QtWidgets.QLabel(label)
        lbl.setMinimumWidth(88)
        form.addRow(lbl, widget)
        self._row_widgets[key] = (lbl, widget)

    def _set_row_visible(self, key: str, visible: bool) -> None:
        pair = self._row_widgets.get(key)
        if not pair:
            return
        label, widget = pair
        label.setVisible(visible)
        widget.setVisible(visible)

    def _apply_visibility(self, node_type: Optional[NodeType]) -> None:
        if node_type is None:
            for key in self._row_widgets:
                self._set_row_visible(key, False)
            self.group_basic.setVisible(False)
            self.group_screenshot.setVisible(False)
            self.group_script.setVisible(False)
            self.decision_panel.setVisible(False)
            self.empty_label.setVisible(True)
            self.desc_label.setVisible(False)
            if hasattr(self, "content_stack"):
                self.content_stack.setCurrentWidget(self.empty_container)
            self._adjust_group_sizes()
            return
        show_template = node_type in {
            NodeType.ACTION_CLICK,
            NodeType.ACTION_DOUBLE_CLICK,
            NodeType.COND_APPEAR,
            NodeType.COND_DISAPPEAR,
        }
        show_click = node_type in {NodeType.ACTION_CLICK, NodeType.ACTION_DOUBLE_CLICK}
        show_wait = node_type == NodeType.ACTION_WAIT
        show_screenshot = node_type == NodeType.ACTION_SCREENSHOT
        show_script = node_type == NodeType.ACTION_SCRIPT
        show_decision = node_type == NodeType.DECISION

        self._set_row_visible("click_mode", show_click)
        self._set_row_visible("template", show_template)
        self._set_row_visible("threshold", show_template)
        self._set_row_visible("timeout", show_template)
        self._set_row_visible("click_coords", show_click)
        self._set_row_visible("wait", show_wait)
        self._set_row_visible("max_visits", True)
        self._set_row_visible("screenshot_label", show_screenshot)
        self._set_row_visible("screenshot_mode", show_screenshot)
        self._set_row_visible("screenshot_region", show_screenshot)
        self._set_row_visible("script_cmd", show_script)
        self._set_row_visible("script_cwd", show_script)
        self._set_row_visible("script_timeout", show_script)
        self._set_row_visible("script_success_mode", show_script)
        self._set_row_visible("script_keyword", show_script)
        self._set_row_visible("script_ignore_case", show_script)
        self._set_row_visible("template_preview", show_template)
        self.group_basic.setVisible(True)
        self.group_screenshot.setVisible(show_screenshot)
        self.group_script.setVisible(show_script)
        self.decision_panel.setVisible(show_decision)
        if hasattr(self, "_decision_split"):
            if show_decision:
                self._apply_splitter_defaults()
            else:
                self._decision_split.setSizes([1, 0])
        self.empty_label.setVisible(False)
        self.desc_label.setVisible(True)
        if hasattr(self, "content_stack"):
            self.content_stack.setCurrentWidget(self.content_container)
        self._apply_click_mode_visibility()
        self._apply_screenshot_mode_visibility()
        self._apply_script_mode_visibility()
        self._adjust_group_sizes()

    def _adjust_group_sizes(self) -> None:
        qmax = 16777215
        groups: list[QtWidgets.QWidget] = []
        for name in ("group_basic", "group_screenshot", "group_script", "decision_panel"):
            widget = getattr(self, name, None)
            if isinstance(widget, QtWidgets.QWidget):
                groups.append(widget)
        for grp in groups:
            layout = grp.layout()
            if layout:
                layout.invalidate()
                layout.activate()
            grp.adjustSize()
            if grp.isVisible():
                grp.setMinimumHeight(grp.sizeHint().height())
                grp.setMaximumHeight(qmax)
            else:
                grp.setMinimumHeight(0)
                grp.setMaximumHeight(0)
        if hasattr(self, "_top_groups"):
            self._top_groups.adjustSize()
            if (
                self.group_basic.isVisible()
                or self.group_screenshot.isVisible()
                or self.group_script.isVisible()
            ):
                self._top_groups.setMinimumHeight(self._top_groups.sizeHint().height())
                self._top_groups.setMaximumHeight(qmax)
            else:
                self._top_groups.setMinimumHeight(0)
                self._top_groups.setMaximumHeight(0)
        self._apply_splitter_defaults()

    def _apply_splitter_defaults(self) -> None:
        if (
            hasattr(self, "_decision_split")
            and self.decision_panel.isVisible()
            and not self._decision_split_user_sized
        ):
            top_h = max(self._top_groups.minimumSizeHint().height(), 200)
            decision_h = max(self.decision_panel.minimumSizeHint().height(), 240)
            self._decision_split.setSizes([top_h, decision_h])
        if (
            hasattr(self, "_cond_split")
            and self.decision_panel.isVisible()
            and not self._cond_split_user_sized
        ):
            self._cond_split.setSizes([190, 360])

    def _on_decision_split_moved(self, _: int, __: int) -> None:
        self._decision_split_user_sized = True

    def _on_cond_split_moved(self, _: int, __: int) -> None:
        self._cond_split_user_sized = True

    def _apply_click_mode_visibility(self) -> None:
        if self._node and self._node.type in {
            NodeType.ACTION_CLICK,
            NodeType.ACTION_DOUBLE_CLICK,
        }:
            self._set_row_visible("template", True)
            self._set_row_visible("threshold", True)
            self._set_row_visible("timeout", True)
            self._set_row_visible("template_preview", True)
            self._set_row_visible("click_coords", True)
            self._adjust_group_sizes()
            return
        if not self._node or self._node.type not in {
            NodeType.ACTION_CLICK,
            NodeType.ACTION_DOUBLE_CLICK,
        }:
            return
        mode = self.click_mode.currentText()
        is_template = mode == "模板"
        self._set_row_visible("template", is_template)
        self._set_row_visible("threshold", is_template)
        self._set_row_visible("timeout", is_template)
        self._set_row_visible("template_preview", is_template)
        self._set_row_visible("click_coords", not is_template)
        self._adjust_group_sizes()

    def _apply_screenshot_mode_visibility(self) -> None:
        if self._node and self._node.type == NodeType.ACTION_SCREENSHOT:
            self._set_row_visible("screenshot_region", True)
            self._adjust_group_sizes()
            return
        if not self._node or self._node.type != NodeType.ACTION_SCREENSHOT:
            return
        mode = self.screenshot_mode.currentText()
        self._set_row_visible("screenshot_region", mode == "区域")
        self._adjust_group_sizes()

    def _apply_script_mode_visibility(self) -> None:
        if self._node and self._node.type == NodeType.ACTION_SCRIPT:
            self._set_row_visible("script_keyword", True)
            self._set_row_visible("script_ignore_case", True)
            self._adjust_group_sizes()
            return
        if not self._node or self._node.type != NodeType.ACTION_SCRIPT:
            return
        mode = self.script_success_mode.currentText()
        show_keyword = mode in {"关键字", "正则"}
        self._set_row_visible("script_keyword", show_keyword)
        self._set_row_visible("script_ignore_case", show_keyword)
        self._adjust_group_sizes()

    def _build_decision_panel(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QGroupBox("判断条件")
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        list_wrap = QtWidgets.QWidget()
        list_layout = QtWidgets.QVBoxLayout(list_wrap)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.setSpacing(4)

        self.cond_list = QtWidgets.QListWidget()
        self.cond_list.setMinimumHeight(90)
        self.cond_add_btn = QtWidgets.QPushButton("添加条件")
        self.cond_remove_btn = QtWidgets.QPushButton("删除条件")
        btn_row = QtWidgets.QHBoxLayout()
        btn_row.addWidget(self.cond_add_btn)
        btn_row.addWidget(self.cond_remove_btn)
        list_layout.addWidget(self.cond_list, 1)
        list_layout.addLayout(btn_row)
        list_wrap.setMinimumHeight(120)

        form_wrap = QtWidgets.QWidget()
        form_layout = QtWidgets.QVBoxLayout(form_wrap)
        form_layout.setContentsMargins(0, 0, 0, 0)
        form_layout.setSpacing(4)

        form = QtWidgets.QFormLayout()
        form.setLabelAlignment(QtCore.Qt.AlignmentFlag.AlignLeft)
        form.setFormAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(6)
        form.setFieldGrowthPolicy(
            QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        self.cond_type = QtWidgets.QComboBox()
        self.cond_type.addItems(["模板匹配", "脚本结果", "超时"])
        self.cond_template_mode = QtWidgets.QComboBox()
        self.cond_template_mode.addItems(["出现", "消失"])
        self.cond_template_path = QtWidgets.QLineEdit()
        self.cond_template_path.setMinimumWidth(160)
        self.cond_template_path.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Fixed,
        )
        self.cond_template_btn = QtWidgets.QPushButton("选择")
        self.cond_template_btn.setMaximumWidth(60)
        self.cond_template_capture = QtWidgets.QPushButton("截取")
        self.cond_template_capture.setMaximumWidth(60)
        cond_template_wrap = QtWidgets.QWidget()
        cond_template_layout = QtWidgets.QHBoxLayout(cond_template_wrap)
        cond_template_layout.setContentsMargins(0, 0, 0, 0)
        cond_template_layout.addWidget(self.cond_template_path)
        cond_template_layout.addWidget(self.cond_template_btn)
        cond_template_layout.addWidget(self.cond_template_capture)

        self.cond_threshold = QtWidgets.QDoubleSpinBox()
        self.cond_threshold.setRange(0.1, 1.0)
        self.cond_threshold.setSingleStep(0.05)
        self.cond_threshold.setValue(0.8)
        self.cond_timeout = QtWidgets.QDoubleSpinBox()
        self.cond_timeout.setRange(0.1, 300.0)
        self.cond_timeout.setSingleStep(1.0)
        self.cond_timeout.setValue(10.0)

        self.cond_script_cmd = QtWidgets.QLineEdit()
        self.cond_script_cwd = QtWidgets.QLineEdit()
        self.cond_script_timeout = QtWidgets.QDoubleSpinBox()
        self.cond_script_timeout.setRange(0.1, 600.0)
        self.cond_script_timeout.setSingleStep(1.0)
        self.cond_script_timeout.setValue(30.0)
        self.cond_script_success_mode = QtWidgets.QComboBox()
        self.cond_script_success_mode.addItems(["退出码", "关键字", "正则"])
        self.cond_script_keyword = QtWidgets.QLineEdit()
        self.cond_script_ignore_case = QtWidgets.QCheckBox("忽略大小写")

        self.cond_timeout_seconds = QtWidgets.QDoubleSpinBox()
        self.cond_timeout_seconds.setRange(0.1, 600.0)
        self.cond_timeout_seconds.setSingleStep(0.5)
        self.cond_timeout_seconds.setValue(1.0)

        self.cond_expr = QtWidgets.QLineEdit()
        self.cond_expr.setPlaceholderText("例如: C1 & (C2 | !C3)")

        self._add_cond_row(form, "cond_type", "类型", self.cond_type)
        self._add_cond_row(form, "cond_template_mode", "模板模式", self.cond_template_mode)
        self._add_cond_row(form, "cond_template", "模板图", cond_template_wrap)
        self._add_cond_row(form, "cond_threshold", "阈值", self.cond_threshold)
        self._add_cond_row(form, "cond_timeout", "超时(秒)", self.cond_timeout)
        self._add_cond_row(form, "cond_script_cmd", "脚本命令", self.cond_script_cmd)
        self._add_cond_row(form, "cond_script_cwd", "工作目录", self.cond_script_cwd)
        self._add_cond_row(form, "cond_script_timeout", "脚本超时", self.cond_script_timeout)
        self._add_cond_row(form, "cond_script_success_mode", "成功判定", self.cond_script_success_mode)
        self._add_cond_row(form, "cond_script_keyword", "关键字/正则", self.cond_script_keyword)
        self._add_cond_row(form, "cond_script_ignore_case", "忽略大小写", self.cond_script_ignore_case)
        self._add_cond_row(form, "cond_timeout_seconds", "超时秒数", self.cond_timeout_seconds)

        form_layout.addLayout(form)
        form_layout.addWidget(QtWidgets.QLabel("条件表达式"))
        form_layout.addWidget(self.cond_expr)
        form_wrap.setMinimumHeight(220)

        self._cond_split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        self._cond_split.setChildrenCollapsible(False)
        self._cond_split.setHandleWidth(6)
        self._cond_split.addWidget(list_wrap)
        self._cond_split.addWidget(form_wrap)
        self._cond_split.setStretchFactor(0, 1)
        self._cond_split.setStretchFactor(1, 2)
        self._cond_split.splitterMoved.connect(self._on_cond_split_moved)
        layout.addWidget(self._cond_split, 1)

        self.cond_add_btn.clicked.connect(self._add_condition)
        self.cond_remove_btn.clicked.connect(self._remove_condition)
        self.cond_list.currentItemChanged.connect(self._on_condition_selected)
        self.cond_type.currentTextChanged.connect(self._apply_condition_type_visibility)
        self.cond_expr.textChanged.connect(self._on_expr_changed)

        for widget in [
            self.cond_template_path,
            self.cond_threshold,
            self.cond_timeout,
            self.cond_script_cmd,
            self.cond_script_cwd,
            self.cond_script_timeout,
            self.cond_script_keyword,
            self.cond_script_ignore_case,
            self.cond_timeout_seconds,
        ]:
            if isinstance(widget, QtWidgets.QLineEdit):
                widget.textChanged.connect(self._on_condition_field_changed)
            elif isinstance(widget, QtWidgets.QCheckBox):
                widget.stateChanged.connect(self._on_condition_field_changed)
            else:
                widget.valueChanged.connect(self._on_condition_field_changed)

        self.cond_script_success_mode.currentTextChanged.connect(
            self._on_condition_field_changed
        )
        self.cond_script_success_mode.currentTextChanged.connect(
            self._apply_condition_type_visibility
        )
        self.cond_template_mode.currentTextChanged.connect(
            self._on_condition_field_changed
        )
        self.cond_template_btn.clicked.connect(self._choose_condition_template)
        self.cond_template_capture.clicked.connect(self._capture_condition_template)

        self._apply_condition_type_visibility()
        return panel

    def _add_cond_row(
        self, form: QtWidgets.QFormLayout, key: str, label: str, widget: QtWidgets.QWidget
    ) -> None:
        lbl = QtWidgets.QLabel(label)
        lbl.setMinimumWidth(88)
        form.addRow(lbl, widget)
        self._cond_rows[key] = (lbl, widget)

    def _set_cond_row_visible(self, key: str, visible: bool) -> None:
        if key not in self._cond_rows:
            return
        lbl, widget = self._cond_rows[key]
        lbl.setVisible(visible)
        widget.setVisible(visible)

    def _apply_condition_type_visibility(self) -> None:
        cond_type = self.cond_type.currentText()
        is_template = cond_type == "模板匹配"
        is_script = cond_type == "脚本结果"
        is_timeout = cond_type == "超时"
        self._set_cond_row_visible("cond_template_mode", is_template)
        self._set_cond_row_visible("cond_template", is_template)
        self._set_cond_row_visible("cond_threshold", is_template)
        self._set_cond_row_visible("cond_timeout", is_template)
        self._set_cond_row_visible("cond_script_cmd", is_script)
        self._set_cond_row_visible("cond_script_cwd", is_script)
        self._set_cond_row_visible("cond_script_timeout", is_script)
        self._set_cond_row_visible("cond_script_success_mode", is_script)
        show_cond_keyword = is_script and self.cond_script_success_mode.currentText() in {
            "关键字",
            "正则",
        }
        self._set_cond_row_visible("cond_script_keyword", show_cond_keyword)
        self._set_cond_row_visible("cond_script_ignore_case", show_cond_keyword)
        self._set_cond_row_visible("cond_timeout_seconds", is_timeout)
        if hasattr(self, "decision_panel"):
            self._adjust_group_sizes()

    def _choose_template(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "选择模板图", os.getcwd(), "Images (*.png *.jpg *.jpeg *.bmp)"
        )
        if path:
            self.template_path.setText(path)
            self._update_preview(path)

    def _capture_template(self) -> None:
        self._capture_template_to(self.template_path)

    def _choose_condition_template(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "选择模板图", os.getcwd(), "Images (*.png *.jpg *.jpeg *.bmp)"
        )
        if path:
            self.cond_template_path.setText(path)

    def _capture_condition_template(self) -> None:
        self._capture_template_to(self.cond_template_path)

    def _capture_template_to(self, target: QtWidgets.QLineEdit) -> None:
        try:
            from PIL import ImageGrab, ImageQt
        except Exception:
            QtWidgets.QMessageBox.warning(self, "提示", "缺少截图依赖")
            return
        main_window = self.window()
        main_window.hide()
        QtWidgets.QApplication.processEvents()
        img = ImageGrab.grab(all_screens=True)
        qimg = ImageQt.ImageQt(img)
        pixmap = QtGui.QPixmap.fromImage(qimg)
        rect = RegionSelector.select(pixmap)
        main_window.show()
        if not rect or rect.width() < 5 or rect.height() < 5:
            return
        template_dir = os.path.join(os.getcwd(), "data", "templates")
        os.makedirs(template_dir, exist_ok=True)
        name = time.strftime("template_%Y%m%d_%H%M%S.png")
        path = os.path.join(template_dir, name)
        cropped = pixmap.copy(rect)
        cropped.save(path, "PNG")
        target.setText(path)
        if target is self.template_path:
            self._update_preview(path)

    def _capture_screenshot_region(self) -> None:
        try:
            from PIL import ImageGrab, ImageQt
        except Exception:
            QtWidgets.QMessageBox.warning(self, "提示", "缺少截图依赖")
            return
        main_window = self.window()
        main_window.hide()
        QtWidgets.QApplication.processEvents()
        img = ImageGrab.grab(all_screens=True)
        qimg = ImageQt.ImageQt(img)
        pixmap = QtGui.QPixmap.fromImage(qimg)
        rect = RegionSelector.select(pixmap)
        main_window.show()
        if not rect or rect.width() < 5 or rect.height() < 5:
            return
        self.screenshot_mode.setCurrentText("区域")
        self.screenshot_region_label.setText(
            f"{rect.x()},{rect.y()},{rect.width()},{rect.height()}"
        )
        if self._node:
            self._node.params["screenshot_region"] = [
                rect.x(),
                rect.y(),
                rect.width(),
                rect.height(),
            ]
            self._node.params["screenshot_mode"] = "region"
            self.node_changed.emit(self._node)

    def _ensure_conditions(self) -> list[dict]:
        if not self._node:
            return []
        conds = self._node.params.get("conditions")
        if not isinstance(conds, list):
            conds = []
            self._node.params["conditions"] = conds
        return conds

    def _load_conditions(self) -> None:
        if not self._node or self._node.type != NodeType.DECISION:
            self.decision_panel.setVisible(False)
            return
        conds = self._ensure_conditions()
        self.decision_panel.setVisible(True)
        self.cond_list.blockSignals(True)
        self.cond_list.clear()
        for idx, cond in enumerate(conds):
            if "id" not in cond:
                cond["id"] = f"C{idx+1}"
            item = QtWidgets.QListWidgetItem(self._condition_item_text(cond))
            item.setData(QtCore.Qt.ItemDataRole.UserRole, idx)
            self.cond_list.addItem(item)
        self.cond_list.blockSignals(False)
        expr = self._node.params.get("condition_expr", "")
        self.cond_expr.setText(expr)
        if conds:
            self.cond_list.setCurrentRow(0)
        else:
            self._current_cond_index = None

    def _condition_item_text(self, cond: dict) -> str:
        cid = cond.get("id", "C?")
        ctype = cond.get("type", "template")
        label = {"template": "模板", "script": "脚本", "timeout": "超时"}.get(
            ctype, "条件"
        )
        summary = ""
        if ctype == "template":
            path = cond.get("template_path", "")
            summary = os.path.basename(path) if path else ""
        elif ctype == "script":
            summary = cond.get("script_cmd", "")
        elif ctype == "timeout":
            summary = f"{cond.get('timeout_seconds', 1.0)}s"
        return f"{cid} {label} {summary}".strip()

    def _on_condition_selected(
        self,
        current: Optional[QtWidgets.QListWidgetItem],
        previous: Optional[QtWidgets.QListWidgetItem],
    ) -> None:
        self._save_current_condition()
        if not current:
            self._current_cond_index = None
            return
        idx = current.data(QtCore.Qt.ItemDataRole.UserRole)
        self._current_cond_index = idx
        conds = self._ensure_conditions()
        if idx is None or idx >= len(conds):
            return
        cond = conds[idx]
        self._load_condition_fields(cond)

    def _save_current_condition(self) -> None:
        if self._current_cond_index is None:
            return
        conds = self._ensure_conditions()
        if self._current_cond_index >= len(conds):
            return
        cond = conds[self._current_cond_index]
        cond_type = self.cond_type.currentText()
        if cond_type == "模板匹配":
            cond["type"] = "template"
            cond["template_mode"] = (
                "appear" if self.cond_template_mode.currentText() == "出现" else "disappear"
            )
            cond["template_path"] = self.cond_template_path.text().strip()
            cond["threshold"] = float(self.cond_threshold.value())
            cond["timeout"] = float(self.cond_timeout.value())
        elif cond_type == "脚本结果":
            cond["type"] = "script"
            cond["script_cmd"] = self.cond_script_cmd.text().strip()
            cond["script_cwd"] = self.cond_script_cwd.text().strip()
            cond["script_timeout"] = float(self.cond_script_timeout.value())
            cond["script_success_mode"] = {
                "退出码": "exit_code",
                "关键字": "keyword",
                "正则": "regex",
            }.get(self.cond_script_success_mode.currentText(), "exit_code")
            cond["script_keyword"] = self.cond_script_keyword.text().strip()
            cond["script_ignore_case"] = self.cond_script_ignore_case.isChecked()
        else:
            cond["type"] = "timeout"
            cond["timeout_seconds"] = float(self.cond_timeout_seconds.value())
        self._refresh_condition_item_text()
        self.node_changed.emit(self._node)

    def _load_condition_fields(self, cond: dict) -> None:
        blockers = [
            QtCore.QSignalBlocker(self.cond_type),
            QtCore.QSignalBlocker(self.cond_template_mode),
            QtCore.QSignalBlocker(self.cond_template_path),
            QtCore.QSignalBlocker(self.cond_threshold),
            QtCore.QSignalBlocker(self.cond_timeout),
            QtCore.QSignalBlocker(self.cond_script_cmd),
            QtCore.QSignalBlocker(self.cond_script_cwd),
            QtCore.QSignalBlocker(self.cond_script_timeout),
            QtCore.QSignalBlocker(self.cond_script_success_mode),
            QtCore.QSignalBlocker(self.cond_script_keyword),
            QtCore.QSignalBlocker(self.cond_script_ignore_case),
            QtCore.QSignalBlocker(self.cond_timeout_seconds),
        ]
        ctype = cond.get("type", "template")
        if ctype == "template":
            self.cond_type.setCurrentText("模板匹配")
            mode = cond.get("template_mode", "appear")
            self.cond_template_mode.setCurrentText("出现" if mode == "appear" else "消失")
            self.cond_template_path.setText(cond.get("template_path", ""))
            self.cond_threshold.setValue(float(cond.get("threshold", 0.8)))
            self.cond_timeout.setValue(float(cond.get("timeout", 10.0)))
        elif ctype == "script":
            self.cond_type.setCurrentText("脚本结果")
            self.cond_script_cmd.setText(cond.get("script_cmd", ""))
            self.cond_script_cwd.setText(cond.get("script_cwd", ""))
            self.cond_script_timeout.setValue(float(cond.get("script_timeout", 30.0)))
            mode = cond.get("script_success_mode", "exit_code")
            mode_text = {"exit_code": "退出码", "keyword": "关键字", "regex": "正则"}.get(mode, "退出码")
            self.cond_script_success_mode.setCurrentText(mode_text)
            self.cond_script_keyword.setText(cond.get("script_keyword", ""))
            self.cond_script_ignore_case.setChecked(bool(cond.get("script_ignore_case", True)))
        else:
            self.cond_type.setCurrentText("超时")
            self.cond_timeout_seconds.setValue(float(cond.get("timeout_seconds", 1.0)))
        del blockers
        self._apply_condition_type_visibility()

    def _refresh_condition_item_text(self) -> None:
        if self._current_cond_index is None:
            return
        item = self.cond_list.item(self._current_cond_index)
        conds = self._ensure_conditions()
        if item and self._current_cond_index < len(conds):
            item.setText(self._condition_item_text(conds[self._current_cond_index]))

    def _on_condition_field_changed(self) -> None:
        self._save_current_condition()

    def _on_expr_changed(self) -> None:
        if self._node:
            self._node.params["condition_expr"] = self.cond_expr.text().strip()
            self.node_changed.emit(self._node)

    def _add_condition(self) -> None:
        if not self._node:
            return
        conds = self._ensure_conditions()
        idx = 1
        existing = {c.get("id") for c in conds if isinstance(c, dict)}
        while f"C{idx}" in existing:
            idx += 1
        cond = {
            "id": f"C{idx}",
            "type": "template",
            "template_mode": "appear",
            "template_path": "",
            "threshold": 0.8,
            "timeout": 10.0,
        }
        conds.append(cond)
        self._load_conditions()
        if self.cond_list.count() > 0:
            self.cond_list.setCurrentRow(self.cond_list.count() - 1)
        self.node_changed.emit(self._node)

    def _remove_condition(self) -> None:
        if self._current_cond_index is None:
            return
        conds = self._ensure_conditions()
        if self._current_cond_index < len(conds):
            conds.pop(self._current_cond_index)
        self._current_cond_index = None
        self._load_conditions()
        self.node_changed.emit(self._node)

    def set_node(self, node: Optional[Node]) -> None:
        self._node = node
        if not node:
            self._set_enabled(False)
            self.name_edit.setText("")
            self.type_label.setText("-")
            self._update_preview("")
            self.desc_label.setText("")
            self._apply_visibility(None)
            return
        self._set_enabled(True)
        widgets = [
            self.name_edit,
            self.template_path,
            self.threshold,
            self.timeout,
            self.click_x,
            self.click_y,
            self.wait_hours,
            self.wait_minutes,
            self.wait_seconds,
        self.max_visits,
        self.screenshot_label,
        self.script_cmd,
        self.script_cwd,
        self.script_timeout,
        self.script_keyword,
            self.click_mode,
            self.screenshot_mode,
            self.script_success_mode,
            self.script_ignore_case,
        ]
        blockers = [QtCore.QSignalBlocker(w) for w in widgets]
        self.name_edit.setText(node.name)
        self.type_label.setText(node.type.value)
        self.desc_label.setText(self._node_description(node.type))
        self.template_path.setText(node.params.get("template_path", ""))
        self.threshold.setValue(float(node.params.get("threshold", 0.8)))
        self.timeout.setValue(float(node.params.get("timeout", 10.0)))
        self.click_x.setValue(int(node.params.get("click_x", 0)))
        self.click_y.setValue(int(node.params.get("click_y", 0)))
        total_wait = float(node.params.get("wait_seconds", 1.0))
        if total_wait < 0:
            total_wait = 0.0
        if total_wait > 86400.0:
            total_wait = 86400.0
        hours = int(total_wait // 3600.0)
        minutes = int((total_wait - hours * 3600.0) // 60.0)
        seconds = float(total_wait - hours * 3600.0 - minutes * 60.0)
        if hours > 24:
            hours = 24
            minutes = 0
            seconds = 0.0
        if hours == 24:
            minutes = 0
            seconds = 0.0
        if seconds >= 60.0:
            seconds = 59.9
        self.wait_hours.setValue(hours)
        self.wait_minutes.setValue(minutes)
        self.wait_seconds.setValue(seconds)
        self.max_visits.setValue(int(node.params.get("max_visits", 0)))
        self.screenshot_label.setText(node.params.get("screenshot_label", ""))
        self.script_cmd.setText(node.params.get("script_cmd", ""))
        self.script_cwd.setText(node.params.get("script_cwd", ""))
        self.script_timeout.setValue(float(node.params.get("script_timeout", 30.0)))
        self.script_keyword.setText(node.params.get("script_keyword", ""))
        self.script_ignore_case.setChecked(bool(node.params.get("script_ignore_case", True)))
        click_mode = node.params.get("click_mode", "template")
        self.click_mode.setCurrentText("模板" if click_mode == "template" else "坐标")
        mode = node.params.get("screenshot_mode", "full")
        self.screenshot_mode.setCurrentText("区域" if mode == "region" else "全屏")
        script_mode = node.params.get("script_success_mode", "exit_code")
        script_mode_text = {
            "exit_code": "退出码",
            "keyword": "关键字",
            "regex": "正则",
        }.get(script_mode, "退出码")
        self.script_success_mode.setCurrentText(script_mode_text)
        region = node.params.get("screenshot_region")
        if isinstance(region, (list, tuple)) and len(region) == 4:
            self.screenshot_region_label.setText(
                f"{region[0]},{region[1]},{region[2]},{region[3]}"
            )
        else:
            self.screenshot_region_label.setText("未设置")
        del blockers
        self._update_preview(node.params.get("template_path", ""))
        self._apply_visibility(node.type)
        self._load_conditions()

    def is_show_all(self) -> bool:
        return False

    def _node_description(self, node_type: NodeType) -> str:
        return {
            NodeType.START: "流程起点，仅用于标记开始位置。",
            NodeType.END: "流程终点，执行到此结束。",
            NodeType.COND_APPEAR: "等待模板图像出现后继续执行。",
            NodeType.COND_DISAPPEAR: "等待模板图像消失后继续执行。",
            NodeType.COND_API_REQ: "接口请求节点（当前为占位，后续可扩展）。",
            NodeType.COND_API_RESP: "接口返回节点（当前为占位，后续可扩展）。",
            NodeType.ACTION_CLICK: "执行单击动作，可用模板匹配或坐标定位。",
            NodeType.ACTION_DOUBLE_CLICK: "执行双击动作，可用模板匹配或坐标定位。",
            NodeType.ACTION_SCRIPT: "执行命令/脚本，并按退出码或输出判断成功。",
            NodeType.ACTION_SCREENSHOT: "截图并保存到报告，可全屏或区域。",
            NodeType.ACTION_WAIT: "等待指定时长后继续执行。",
            NodeType.DECISION: "多条件判断，支持 & | ! 组合，走 True/False 分支。",
        }.get(node_type, "")

    def _set_enabled(self, enabled: bool) -> None:
        for widget in [
            self.name_edit,
            self.template_path,
            self.template_btn,
            self.capture_btn,
            self.threshold,
            self.timeout,
            self.click_x,
            self.click_y,
            self.wait_hours,
            self.wait_minutes,
            self.wait_seconds,
            self.max_visits,
            self.screenshot_label,
            self.screenshot_mode,
            self.screenshot_region_btn,
            self.script_cmd,
            self.script_cwd,
            self.script_timeout,
            self.script_success_mode,
            self.script_keyword,
            self.script_ignore_case,
            self.click_mode,
            self.group_basic,
            self.group_screenshot,
            self.group_script,
            self.decision_panel,
            self.cond_list,
            self.cond_add_btn,
            self.cond_remove_btn,
            self.cond_type,
            self.cond_template_mode,
            self.cond_template_path,
            self.cond_template_btn,
            self.cond_template_capture,
            self.cond_threshold,
            self.cond_timeout,
            self.cond_script_cmd,
            self.cond_script_cwd,
            self.cond_script_timeout,
            self.cond_script_success_mode,
            self.cond_script_keyword,
            self.cond_script_ignore_case,
            self.cond_timeout_seconds,
            self.cond_expr,
        ]:
            widget.setEnabled(enabled)

    def _emit_change(self) -> None:
        if not self._node:
            return
        self._node.name = self.name_edit.text().strip() or self._node.type.value
        self._node.params["template_path"] = self.template_path.text().strip()
        self._node.params["threshold"] = float(self.threshold.value())
        self._node.params["timeout"] = float(self.timeout.value())
        self._node.params["click_x"] = int(self.click_x.value())
        self._node.params["click_y"] = int(self.click_y.value())
        total_wait = (
            float(self.wait_hours.value()) * 3600.0
            + float(self.wait_minutes.value()) * 60.0
            + float(self.wait_seconds.value())
        )
        if total_wait > 86400.0:
            total_wait = 86400.0
        if total_wait < 0.0:
            total_wait = 0.0
        self._node.params["wait_seconds"] = total_wait
        self._node.params["max_visits"] = int(self.max_visits.value())
        self._node.params["screenshot_label"] = self.screenshot_label.text().strip()
        self._node.params["script_cmd"] = self.script_cmd.text().strip()
        self._node.params["script_cwd"] = self.script_cwd.text().strip()
        self._node.params["script_timeout"] = float(self.script_timeout.value())
        self._node.params["script_keyword"] = self.script_keyword.text().strip()
        self._node.params["script_ignore_case"] = self.script_ignore_case.isChecked()
        self._node.params["click_mode"] = (
            "template" if self.click_mode.currentText() == "模板" else "coordinate"
        )
        self._node.params["screenshot_mode"] = (
            "region" if self.screenshot_mode.currentText() == "区域" else "full"
        )
        self._node.params["script_success_mode"] = {
            "退出码": "exit_code",
            "关键字": "keyword",
            "正则": "regex",
        }.get(self.script_success_mode.currentText(), "exit_code")
        self.node_changed.emit(self._node)
        if self.sender() is self.template_path:
            self._update_preview(self.template_path.text().strip())
        self._apply_click_mode_visibility()
        self._apply_screenshot_mode_visibility()
        self._apply_script_mode_visibility()

    def _update_preview(self, path: str) -> None:
        if not path or not os.path.exists(path):
            self.template_preview.setText("无模板")
            self.template_preview.setPixmap(QtGui.QPixmap())
            return
        pixmap = QtGui.QPixmap(path)
        if pixmap.isNull():
            self.template_preview.setText("无法读取")
            self.template_preview.setPixmap(QtGui.QPixmap())
            return
        scaled = pixmap.scaled(
            self.template_preview.width(),
            self.template_preview.height(),
            QtCore.Qt.AspectRatioMode.KeepAspectRatio,
            QtCore.Qt.TransformationMode.SmoothTransformation,
        )
        self.template_preview.setPixmap(scaled)

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        if self._node:
            self._update_preview(self.template_path.text().strip())


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1380, 820)

        self.graph = FlowGraph.default_graph()
        self.executor: Optional[FlowExecutor] = None
        self.report_writer: Optional[ReportWriter] = None
        self._selected_node: Optional[Node] = None
        self._last_running_node_id: Optional[str] = None
        self._preview_timer: Optional[QtCore.QTimer] = None
        self._preview_current_id: Optional[str] = None
        self._preview_prev_id: Optional[str] = None
        self._preview_steps: int = 0
        self._preview_started_at: Optional[float] = None
        self._preview_max_steps: Optional[int] = None
        self._preview_max_seconds: Optional[float] = None
        self._preview_use_global_limit: bool = False
        self._last_validation_reasons: Dict[str, List[str]] = {}
        self._last_cycle_nodes: set[str] = set()
        self._line_pool_single_shot: bool = False
        self._line_pool_selected_kind: Optional[str] = None

        self._build_ui()
        self._refresh_scene()

    def _build_ui(self) -> None:
        central = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.setCentralWidget(central)

        self.top_bar = self._build_top_bar()
        self.main_panel = self._build_main_panel()
        self.flow_panel = self._build_flow_panel()
        self.monitor_panel = self._build_monitor_panel()
        self._apply_soft_shadow(self.top_bar)
        self._apply_soft_shadow(self.main_panel)
        self._apply_soft_shadow(self.flow_panel)
        self._apply_soft_shadow(self.monitor_panel)

        splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self.main_panel)
        splitter.addWidget(self.flow_panel)
        splitter.addWidget(self.monitor_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setHandleWidth(8)
        splitter.setSizes([520, 900, 420])
        layout.addWidget(self.top_bar, 0)
        layout.addWidget(splitter, 1)
        self._setup_shortcuts()
        self._init_overlay()

    def _build_top_bar(self) -> QtWidgets.QWidget:
        bar = QtWidgets.QWidget()
        bar.setObjectName("topBar")
        layout = QtWidgets.QHBoxLayout(bar)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(10)

        title_wrap = QtWidgets.QVBoxLayout()
        title = QtWidgets.QLabel("AutoClick Flow Studio")
        title.setObjectName("appTitle")
        subtitle = QtWidgets.QLabel("流程自动化 · 测试工作台")
        subtitle.setObjectName("appSubtitle")
        title_wrap.addWidget(title)
        title_wrap.addWidget(subtitle)
        layout.addLayout(title_wrap)

        layout.addStretch(1)

        self.run_btn = QtWidgets.QPushButton("运行")
        self.stop_btn = QtWidgets.QPushButton("停止")
        self.preview_btn = QtWidgets.QPushButton("预演")
        self.run_btn.setObjectName("primaryButton")
        self.preview_btn.setObjectName("secondaryButton")
        self.stop_btn.setObjectName("dangerButton")
        layout.addWidget(self.run_btn)
        layout.addWidget(self.stop_btn)
        layout.addWidget(self.preview_btn)

        layout.addSpacing(8)

        self.save_btn = QtWidgets.QPushButton("保存流程")
        self.load_btn = QtWidgets.QPushButton("加载流程")
        self.save_btn.setObjectName("secondaryButton")
        self.load_btn.setObjectName("secondaryButton")
        layout.addWidget(self.save_btn)
        layout.addWidget(self.load_btn)

        self.help_btn = QtWidgets.QToolButton()
        self.help_btn.setText("?")
        self.help_btn.setToolTip("使用教程")
        self.help_btn.setFixedSize(28, 28)
        self.help_btn.clicked.connect(self._show_tutorial)
        layout.addWidget(self.help_btn)

        self.run_btn.clicked.connect(self._run_flow)
        self.stop_btn.clicked.connect(self._stop_flow)
        self.preview_btn.clicked.connect(self._preview_flow)
        self.save_btn.clicked.connect(self._save_graph)
        self.load_btn.clicked.connect(self._load_graph)
        return bar

    def _apply_soft_shadow(self, widget: QtWidgets.QWidget) -> None:
        effect = QtWidgets.QGraphicsDropShadowEffect(widget)
        effect.setBlurRadius(18)
        effect.setOffset(0, 3)
        effect.setColor(QtGui.QColor(15, 23, 42, 35))
        widget.setGraphicsEffect(effect)
    def _build_main_panel(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QWidget()
        panel.setObjectName("mainPanel")
        panel.setMinimumWidth(420)
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        top_layout = QtWidgets.QVBoxLayout()
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(6)

        header_wrap = QtWidgets.QHBoxLayout()
        header = QtWidgets.QLabel("工具")
        header.setObjectName("panelTitle")
        header_wrap.addWidget(header)
        header_wrap.addStretch(1)
        top_layout.addLayout(header_wrap)

        top_layout.addWidget(QtWidgets.QLabel("连接模式"), 0)
        connect_row = QtWidgets.QHBoxLayout()
        self.connect_mode = QtWidgets.QCheckBox("开启")
        connect_row.addWidget(self.connect_mode)
        connect_row.addWidget(QtWidgets.QLabel("当前连线："))
        self.connect_kind_label = QtWidgets.QLabel("Next")
        self.connect_kind_label.setStyleSheet("font-weight: 600; color: #1f2933;")
        connect_row.addWidget(self.connect_kind_label)
        connect_row.addStretch(1)
        self.connect_kind = QtWidgets.QComboBox()
        self.connect_kind.addItems(["Next", "True", "False"])
        self.connect_kind.setVisible(False)
        top_layout.addLayout(connect_row, 0)
        self.auto_connect = QtWidgets.QCheckBox("新增节点自动连NEXT线")
        top_layout.addWidget(self.auto_connect, 0)

        top_layout.addWidget(QtWidgets.QLabel("线池（点击选择连线类型）"), 0)
        self.line_list = LinePoolList()
        for kind, label in [("next", "Next"), ("true", "True"), ("false", "False")]:
            item = QtWidgets.QListWidgetItem("")
            item.setData(QtCore.Qt.ItemDataRole.UserRole, kind)
            item.setIcon(LinePoolList.make_icon(kind, label))
            item.setToolTip(label)
            self.line_list.addItem(item)
        self.line_list.update_height_for_items()
        top_layout.addWidget(self.line_list, 0)
        self._sync_line_pool_from_combo(self.connect_kind.currentText())

        top_layout.addWidget(QtWidgets.QLabel("节点池（拖拽到流程图）"))
        self.node_list = NodePoolList()
        for node_type in NodeType:
            item = QtWidgets.QListWidgetItem("")
            item.setData(QtCore.Qt.ItemDataRole.UserRole, node_type)
            item.setIcon(NodePoolList.make_icon(node_type, node_type.value))
            item.setToolTip(node_type.value)
            self.node_list.addItem(item)
        self.node_list.update_height_for_items()
        top_layout.addWidget(self.node_list, 0)

        self.add_btn = QtWidgets.QPushButton("添加节点")
        top_layout.addWidget(self.add_btn, 0)

        top_layout.addWidget(QtWidgets.QLabel("循环控制"), 0)
        self.loop_strict = QtWidgets.QCheckBox("严格禁止循环（检测到环则阻止运行）")
        top_layout.addWidget(self.loop_strict, 0)

        loop_row = QtWidgets.QHBoxLayout()
        self.loop_global = QtWidgets.QCheckBox("全局保护")
        self.loop_global.setChecked(True)
        self.loop_max_steps = QtWidgets.QSpinBox()
        self.loop_max_steps.setRange(1, 999999)
        self.loop_max_steps.setValue(200)
        self.loop_max_steps.setFixedWidth(80)
        self.loop_max_seconds = QtWidgets.QDoubleSpinBox()
        self.loop_max_seconds.setRange(1.0, 999999.0)
        self.loop_max_seconds.setValue(300.0)
        self.loop_max_seconds.setSingleStep(10.0)
        self.loop_max_seconds.setFixedWidth(90)
        loop_row.addWidget(self.loop_global)
        loop_row.addWidget(QtWidgets.QLabel("最大步数"))
        loop_row.addWidget(self.loop_max_steps)
        loop_row.addWidget(QtWidgets.QLabel("最大时长(s)"))
        loop_row.addWidget(self.loop_max_seconds)
        loop_row.addStretch(1)
        top_layout.addLayout(loop_row, 0)

        self.loop_node_limit = QtWidgets.QCheckBox("节点次数限制（读取“最大进入次数”）")
        top_layout.addWidget(self.loop_node_limit, 0)

        tip = QtWidgets.QLabel("提示：长按 Alt 依次点击多个节点可快速创建 Next 连线")
        tip.setStyleSheet("color: #6B7280; font-size: 11px;")
        top_layout.addWidget(tip, 0)
        tip2 = QtWidgets.QLabel("拖拽时按住 Shift 可临时关闭吸附")
        tip2.setStyleSheet("color: #6B7280; font-size: 11px;")
        top_layout.addWidget(tip2, 0)

        top_widget = QtWidgets.QWidget()
        top_widget.setLayout(top_layout)

        layout.addWidget(top_widget, 1)

        self.add_btn.clicked.connect(self._add_node)
        self.loop_global.toggled.connect(self._apply_loop_controls)
        self.loop_strict.toggled.connect(self._apply_graph_validation_ui)
        self._apply_loop_controls(self.loop_global.isChecked())
        self._pending_connect_toggle = True
        self._pending_auto_connect_toggle = True
        self.line_list.currentItemChanged.connect(self._on_line_pool_selected)
        self.line_list.itemDoubleClicked.connect(self._on_line_pool_double_clicked)
        self.connect_kind.currentTextChanged.connect(self._sync_line_pool_from_combo)

        return panel

    def _build_flow_panel(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QWidget()
        panel.setObjectName("flowPanel")
        panel.setMinimumWidth(600)
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

        title = QtWidgets.QLabel("操作流程图")
        title.setObjectName("panelTitle")

        self.scene = FlowScene(self.graph)
        self.scene.node_selected.connect(self._on_node_selected)
        self.scene.request_connection.connect(self._on_request_connection)
        self.scene.request_connection_kind.connect(self._on_request_connection_kind)
        self.scene.graph_changed.connect(self._apply_graph_validation_ui)
        if getattr(self, "_pending_connect_toggle", False):
            self.connect_mode.toggled.connect(self.scene.set_connect_mode)
            self._pending_connect_toggle = False
        if getattr(self, "_pending_auto_connect_toggle", False):
            self.auto_connect.toggled.connect(self.scene.set_auto_connect)
            self._pending_auto_connect_toggle = False

        self.view = FlowView(self.scene)
        self.view.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)

        layout.addWidget(title)
        layout.addWidget(self.view, 1)
        return panel

    def _init_overlay(self) -> None:
        self.overlay = QtWidgets.QLabel(self)
        self.overlay.setStyleSheet(
            "background: rgba(26, 32, 44, 180); color: #f7fafc; padding: 6px 10px; border-radius: 6px;"
        )
        self.overlay.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.overlay.hide()

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "overlay"):
            self.overlay.move(self.width() - self.overlay.width() - 20, 20)

    def _setup_shortcuts(self) -> None:
        QtGui.QShortcut(QtGui.QKeySequence.Save, self, activated=self._save_graph)
        QtGui.QShortcut(QtGui.QKeySequence.Open, self, activated=self._load_graph)
        QtGui.QShortcut(QtGui.QKeySequence("F5"), self, activated=self._run_flow)
        QtGui.QShortcut(QtGui.QKeySequence("Shift+F5"), self, activated=self._stop_flow)
        QtGui.QShortcut(QtGui.QKeySequence.Copy, self, activated=self._copy_node)
        QtGui.QShortcut(QtGui.QKeySequence.Paste, self, activated=self._paste_node)
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+D"), self, activated=self._duplicate_node)
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+E"), self, activated=self._toggle_connect)
        QtGui.QShortcut(QtGui.QKeySequence.Find, self, activated=self._find_node)
        QtGui.QShortcut(QtGui.QKeySequence("Escape"), self, activated=self._cancel_connect_mode)

    def _build_monitor_panel(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QWidget()
        panel.setObjectName("monitorPanel")
        panel.setMinimumWidth(320)
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        title = QtWidgets.QLabel("信息面板")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        tabs = QtWidgets.QTabWidget()
        tabs.setObjectName("infoTabs")
        layout.addWidget(tabs, 1)

        monitor_tab = QtWidgets.QWidget()
        monitor_layout = QtWidgets.QVBoxLayout(monitor_tab)
        monitor_layout.setContentsMargins(6, 6, 6, 6)
        monitor_layout.setSpacing(6)
        self.monitor_label = QtWidgets.QLabel("等待截图")
        self.monitor_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.monitor_label.setStyleSheet(
            "background: #FBFBFC; color: #0F172A; border: 1px dashed #D4AF37; border-radius: 10px;"
        )
        self.monitor_label.setMinimumHeight(220)
        monitor_layout.addWidget(self.monitor_label, 1)
        tabs.addTab(monitor_tab, "屏幕监控")

        self.monitor_timer = QtCore.QTimer(self)
        self.monitor_timer.setInterval(1200)
        self.monitor_timer.timeout.connect(self._refresh_monitor)
        self.monitor_timer.start()

        log_tab = QtWidgets.QWidget()
        log_layout = QtWidgets.QVBoxLayout(log_tab)
        log_layout.setContentsMargins(6, 6, 6, 6)
        log_layout.setSpacing(6)
        self.log_view = QtWidgets.QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(180)
        log_layout.addWidget(self.log_view, 1)
        tabs.addTab(log_tab, "运行日志")

        prop_tab = QtWidgets.QWidget()
        prop_layout = QtWidgets.QVBoxLayout(prop_tab)
        prop_layout.setContentsMargins(6, 6, 6, 6)
        prop_layout.setSpacing(6)
        self.property_panel = PropertyPanel()
        prop_layout.addWidget(self.property_panel, 1)
        tabs.addTab(prop_tab, "节点属性")
        self.property_panel.node_changed.connect(self._update_node_label)

        return panel

    def _refresh_scene(self) -> None:
        self.scene.load_graph(self.graph)
        self._apply_graph_validation_ui()

    def _on_node_selected(self, node: Optional[Node]) -> None:
        self.property_panel.set_node(node)
        self._selected_node = node
        self._update_property_placeholder()

    def _update_node_label(self, node: Node) -> None:
        self.scene.update_node_label(node)

    def _add_node(self) -> None:
        item = self.node_list.currentItem()
        if not item:
            return
        node_type = item.data(QtCore.Qt.ItemDataRole.UserRole)
        pos = getattr(self.scene, "_last_scene_pos", None)
        if not isinstance(pos, QtCore.QPointF):
            pos = QtCore.QPointF(80, 80)
        self.scene.create_node_at(node_type, pos)

    def _copy_node(self) -> None:
        self.scene.copy_selected()

    def _paste_node(self) -> None:
        self.scene.paste_copy()

    def _duplicate_node(self) -> None:
        self.scene.copy_selected()
        self.scene.paste_copy()

    def _toggle_connect(self) -> None:
        self.connect_mode.setChecked(not self.connect_mode.isChecked())

    def _find_node(self) -> None:
        text, ok = QtWidgets.QInputDialog.getText(self, "查找节点", "关键词：")
        if not ok or not text.strip():
            return
        keyword = text.strip().lower()
        matches = []
        for node_id, node in self.graph.nodes.items():
            if keyword in node.name.lower() or keyword in node.type.value.lower():
                matches.append((node_id, f"{node.name} ({node.type.value})"))
        if not matches:
            QtWidgets.QMessageBox.information(self, "查找节点", "未找到匹配节点")
            return
        if len(matches) == 1:
            node_id, _ = matches[0]
        else:
            items = [m[1] for m in matches]
            choice, ok2 = QtWidgets.QInputDialog.getItem(
                self, "查找节点", "选择节点：", items, 0, False
            )
            if not ok2:
                return
            node_id = matches[items.index(choice)][0]
        item = self.scene.node_items.get(node_id)
        if item:
            self.scene.clearSelection()
            item.setSelected(True)
            self.view.centerOn(item)

    def _show_tutorial(self) -> None:
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("使用教程")
        dialog.resize(820, 640)
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        title = QtWidgets.QLabel("AutoClick Flow Tester 使用教程")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(title)

        tabs = QtWidgets.QTabWidget()
        tabs.setDocumentMode(True)
        layout.addWidget(tabs, 1)

        def make_browser(html: str) -> QtWidgets.QTextBrowser:
            browser = QtWidgets.QTextBrowser()
            browser.setOpenExternalLinks(False)
            browser.setHtml(html)
            browser.setStyleSheet("QTextBrowser { background: #ffffff; }")
            return browser

        quick_html = (
            "<div style='font-size:12px; line-height:1.6;'>"
            "<b>一页速记</b><br><br>"
            "1) 从节点池拖拽节点到画布。<br>"
            "2) 按住 Alt 依次点节点，快速连 Next。<br>"
            "3) 选中节点在右侧配置模板/坐标/脚本/截图。<br>"
            "4) 点“预演”检查，再点“运行”。<br>"
            "5) 失败会弹窗定位，并把节点闪红。<br>"
            "6) 报告自动生成 HTML。<br><br>"
            "<b>练手流程（5 步）</b><br>"
            "开始 → 元素出现 → 单击 → 截图 → 结束。<br><br>"
            "<b>常用动作速查</b>"
            "<table border='1' cellspacing='0' cellpadding='4' style='border-collapse:collapse;'>"
            "<tr><th>动作</th><th>方式</th></tr>"
            "<tr><td>平移画布</td><td>按住空格拖动</td></tr>"
            "<tr><td>缩放画布</td><td>滚轮</td></tr>"
            "<tr><td>快速连 Next</td><td>按住 Alt 依次点击节点</td></tr>"
            "<tr><td>True/False 连线</td><td>开启连接模式，选择类型后点源/目标</td></tr>"
            "<tr><td>复制节点</td><td>Ctrl+C / Ctrl+V 或 Ctrl+D</td></tr>"
            "</table>"
            "</div>"
        )

        detail_html = (
            "<div style='font-size:12px; line-height:1.6;'>"
            "<b>1. 界面结构</b><br>"
            "左侧：工具区（连接模式/线池/节点池）；中间：流程图画布；右侧：信息面板（监控/日志/节点属性）。<br><br>"
            "<b>循环控制</b><br>"
            "左侧“循环控制”可选择严格禁止循环、全局步数/时长保护、节点次数限制（读取“最大进入次数”）。<br><br>"
            "<b>2. 快速上手（推荐流程）</b>"
            "<ol>"
            "<li>从节点池拖拽节点到画布（或选中后点“添加节点”）。</li>"
            "<li>按住 Alt 依次点击节点，快速生成 Next 连线。</li>"
            "<li>选中节点，在右侧“节点属性”里设置模板/坐标/截图/脚本等参数。</li>"
            "<li>点击“预演”检查流程是否连通，再点“运行”。</li>"
            "</ol>"
            "<b>3. 线池 + 节点池协作方式</b>"
            "<ol>"
            "<li>先用节点池拖出节点到画布。</li>"
            "<li>需要 Next 连线时：按住 Alt 依次点击多个节点。</li>"
            "<li>需要 True/False 时：点击线池中的 <b>True</b> 或 <b>False</b>，系统会自动进入连线模式。</li>"
            "<li>此时依次点击“源节点 → 目标节点”即可完成 True/False 连线。</li>"
            "<li>连线完成会自动退出；双击已选线可取消连线模式。</li>"
            "<li>如果想切回 Next，只需点击线池的 <b>Next</b>。</li>"
            "</ol>"
            "<b>4. 画布操作</b>"
            "<ul>"
            "<li>双击节点改名；右键节点可删除/复制/复制参数/粘贴参数。</li>"
            "<li>空格拖动画布，滚轮缩放。</li>"
            "<li>拖拽节点时按住 Shift 可临时关闭吸附。</li>"
            "</ul>"
            "<b>5. 连线方式</b>"
            "<ul>"
            "<li><b>Alt 连 Next</b>：按住 Alt 依次点击多个节点，自动建立 Next 连线（带预览线）。</li>"
            "<li><b>连接模式</b>：勾选“开启”，选择 Next/True/False，再依次点击源/目标。</li>"
            "<li><b>新增节点自动连NEXT线</b>：开启后，新节点会从当前选中节点自动接 Next（已有连线会询问覆盖）。</li>"
            "</ul>"
            "<b>6. 节点类型与作用</b>"
            "<ul>"
            "<li>开始/结束：流程入口与终点。</li>"
            "<li>元素出现/消失：模板匹配，返回 True/False。</li>"
            "<li>单击/双击：模板匹配或坐标点击。</li>"
            "<li>截图：全屏或区域截图。</li>"
            "<li>等待：按秒等待。</li>"
            "<li>执行脚本：运行命令并根据退出码/关键字/正则判断成功。</li>"
            "<li>判断条件：多条件组合，表达式用 & | ! 和括号。</li>"
            "<li>接口请求/返回：当前为占位节点，默认 True。</li>"
            "</ul>"
            "<b>7. 参数配置要点</b>"
            "<ul>"
            "<li>模板类节点：模板图 + 阈值 + 超时。</li>"
            "<li>坐标点击：X/Y 坐标。</li>"
            "<li>截图区域：点击“选择区域”。</li>"
            "<li>脚本：命令、工作目录、超时；成功判定可选退出码/关键字/正则。</li>"
            "<li>最大进入次数：配合“节点次数限制”用于循环控制。</li>"
            "</ul>"
            "</div>"
        )

        rules_html = (
            "<div style='font-size:12px; line-height:1.6;'>"
            "<b>连线校验规则（违规会红色高亮并阻止运行/保存/预演）</b>"
            "<ul>"
            "<li>开始节点必须唯一，只能出线，不能入线。</li>"
            "<li>结束节点只能入线，不能出线。</li>"
            "<li>其他节点必须有进入线与出去线。</li>"
            "<li>判断条件节点必须同时连 True 和 False。</li>"
            "<li>非条件类节点不能连接 True/False。</li>"
            "<li>所有节点必须从开始节点可达，开始节点必须能到达至少一个结束节点。</li>"
            "</ul>"
            "<b>循环处理策略（可组合）</b>"
            "<ul>"
            "<li><b>严格禁止循环</b>：检测到环路就阻止运行/保存/预演。</li>"
            "<li><b>全局保护</b>：限制最大步数与最大运行时长，触发后失败并弹窗。</li>"
            "<li><b>节点次数限制</b>：读取节点“最大进入次数”，超过则失败。</li>"
            "</ul>"
            "<b>预演与运行</b>"
            "<ul>"
            "<li><b>预演</b>：只走流程并高亮节点，不执行实际动作，默认走 True/Next。</li>"
            "<li><b>运行</b>：F5 开始；Shift+F5 停止；执行中节点会高亮显示进度。</li>"
            "<li>失败会弹窗：节点名称/类型/失败原因/执行耗时/参数摘要/输出摘要。</li>"
            "<li>成功或结束会生成 HTML 报告（含日志、步骤、耗时、截图等）。</li>"
            "</ul>"
            "<b>快捷键</b>"
            "<table border='1' cellspacing='0' cellpadding='4' style='border-collapse:collapse;'>"
            "<tr><th>操作</th><th>快捷键</th></tr>"
            "<tr><td>保存/加载</td><td>Ctrl+S / Ctrl+O</td></tr>"
            "<tr><td>查找节点</td><td>Ctrl+F</td></tr>"
            "<tr><td>复制/粘贴</td><td>Ctrl+C / Ctrl+V</td></tr>"
            "<tr><td>复制节点</td><td>Ctrl+D</td></tr>"
            "<tr><td>运行/停止</td><td>F5 / Shift+F5</td></tr>"
            "<tr><td>快速连 Next</td><td>Alt + 连续点击</td></tr>"
            "</table><br>"
            "<b>表达式示例（判断条件）</b>"
            "<ul>"
            "<li><code>C1 &amp; C2</code>：两个条件都为 True</li>"
            "<li><code>C1 | C2</code>：任意一个为 True</li>"
            "<li><code>!C1</code>：条件 C1 取反</li>"
            "<li><code>(C1 &amp; !C2) | C3</code>：组合示例</li>"
            "</ul>"
            "<b>脚本成功判定示例</b>"
            "<ul>"
            "<li>退出码：0 为成功，非 0 为失败</li>"
            "<li>关键字：输出包含指定文本即成功</li>"
            "<li>正则：输出匹配正则即成功</li>"
            "</ul>"
            "<b>常见问题排查</b>"
            "<ul>"
            "<li>节点变红：查看弹窗提示，通常是连线规则不满足。</li>"
            "<li>模板匹配不到：提高阈值或重新截取模板。</li>"
            "<li>脚本失败：检查退出码、关键字/正则是否匹配。</li>"
            "<li>运行中止：可能触发全局步数/时长上限或节点次数限制。</li>"
            "</ul>"
            "</div>"
        )

        samples_html = (
            "<div style='font-size:12px; line-height:1.6;'>"
            "<b>示例流程</b><br><br>"
            "<b>示例 A：常规点击 + 截图</b><br>"
            "开始 → 元素出现 → 单击 → 截图 → 结束<br><br>"
            "<b>示例 B：判断条件分支</b><br>"
            "开始 → 判断条件（C1 &amp; !C2） → True：单击 → 结束<br>"
            "　　　　　　　　　　　　　　　False：等待 → 结束<br><br>"
            "<b>示例 C：脚本驱动</b><br>"
            "开始 → 执行脚本（退出码/关键字） → 截图 → 结束<br><br>"
            "<b>Demo：线池 + 节点池协作（一步步）</b><br>"
            "1) 从节点池拖出：开始、判断条件、单击、等待、结束。<br>"
            "2) 按住 Alt 依次点：开始 → 判断条件 → 结束（建立 Next 线）。<br>"
            "3) 点击线池的 <b>True</b>，再点“判断条件 → 单击”。<br>"
            "4) 点击线池的 <b>False</b>，再点“判断条件 → 等待”。<br>"
            "5) 若要回到 Next，点击线池的 <b>Next</b>。<br><br>"
            "<b>模板匹配小贴士</b>"
            "<ul>"
            "<li>尽量裁剪出“独特且稳定”的图块（避免动态区域）。</li>"
            "<li>首次匹配困难时，可适当降低阈值（例如 0.8 → 0.7）。</li>"
            "<li>多屏环境下，确认截图或模板来自目标屏幕。</li>"
            "</ul>"
            "</div>"
        )

        tabs.addTab(make_browser(quick_html), "一页速记")
        tabs.addTab(make_browser(detail_html), "详细说明")
        tabs.addTab(make_browser(rules_html), "规则/快捷键")
        tabs.addTab(make_browser(samples_html), "示例流程")

        demo_tab = QtWidgets.QWidget()
        demo_layout = QtWidgets.QVBoxLayout(demo_tab)
        demo_layout.setContentsMargins(12, 12, 12, 12)
        demo_layout.setSpacing(10)

        hint = QtWidgets.QLabel("动图演示（示意动画）")
        hint.setStyleSheet("font-weight: 600;")
        demo_layout.addWidget(hint)

        assets_dir = os.path.join(os.path.dirname(__file__), "assets")
        gif_items = [
            ("线池 + 节点池协作", os.path.join(assets_dir, "line_pool_demo.gif")),
            ("基础流程拖拽与连线", os.path.join(assets_dir, "node_pool_demo.gif")),
        ]
        for title_text, gif_path in gif_items:
            title = QtWidgets.QLabel(title_text)
            title.setStyleSheet("color: #2d3748; font-weight: 600;")
            demo_layout.addWidget(title)
            label = QtWidgets.QLabel()
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            label.setMinimumHeight(180)
            label.setStyleSheet("background: #f8fafc; border: 1px dashed #cbd5e0;")
            if os.path.exists(gif_path):
                movie = QtGui.QMovie(gif_path)
                movie.setCacheMode(QtGui.QMovie.CacheMode.CacheAll)
                label.setMovie(movie)
                movie.start()
            else:
                label.setText(f"未找到动图：{gif_path}")
            demo_layout.addWidget(label)

        demo_layout.addStretch(1)
        tabs.addTab(demo_tab, "动图演示")

        btn_row = QtWidgets.QHBoxLayout()
        btn_row.addStretch(1)
        close_btn = QtWidgets.QPushButton("关闭")
        close_btn.clicked.connect(dialog.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        dialog.exec()

    def _save_graph(self) -> None:
        ok, message, _ = self._validate_graph_detail()
        if not ok:
            QtWidgets.QMessageBox.warning(self, "流程校验失败", message)
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "保存流程", os.getcwd(), "Flow Graph (*.json)"
        )
        if not path:
            return
        self.scene.update_positions()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.graph.to_dict(), f, ensure_ascii=False, indent=2)
        self._log(f"已保存流程: {path}")

    def _load_graph(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "加载流程", os.getcwd(), "Flow Graph (*.json)"
        )
        if not path:
            return
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.graph = FlowGraph.from_dict(data)
        self.scene.set_graph(self.graph)
        self._refresh_scene()
        self._log(f"已加载流程: {path}")
        self._update_property_placeholder()

    def _on_request_connection(self, source_id: str, target_id: str) -> None:
        if not self.connect_mode.isChecked():
            return
        kind = self.connect_kind.currentText().lower()
        if kind not in ("next", "true", "false"):
            kind = "next"
        self._connect_nodes(source_id, target_id, kind)

    def _on_request_connection_kind(self, source_id: str, target_id: str, kind: str) -> None:
        if kind not in ("next", "true", "false"):
            kind = "next"
        self._connect_nodes(source_id, target_id, kind)

    def _connect_nodes(self, source_id: str, target_id: str, kind: str) -> None:
        source = self.graph.nodes.get(source_id)
        if not source:
            return
        if source.type == NodeType.END:
            QtWidgets.QMessageBox.information(self, "提示", "结束节点不能作为连线起点")
            return
        bool_nodes = {
            NodeType.COND_APPEAR,
            NodeType.COND_DISAPPEAR,
            NodeType.COND_API_REQ,
            NodeType.COND_API_RESP,
            NodeType.DECISION,
        }
        if kind in ("true", "false") and source.type not in bool_nodes:
            QtWidgets.QMessageBox.information(self, "提示", "该节点类型不支持 True/False 连线")
            return
        target = self.graph.nodes.get(target_id)
        if target and target.type == NodeType.START:
            QtWidgets.QMessageBox.information(self, "提示", "开始节点不能作为连线终点")
            return
        existing = None
        if kind == "next":
            existing = source.next_id
        elif kind == "true":
            existing = source.true_id
        elif kind == "false":
            existing = source.false_id
        if existing and existing != target_id:
            result = QtWidgets.QMessageBox.question(
                self,
                "覆盖连线？",
                f"该节点已存在 {kind.upper()} 连线，是否覆盖？",
            )
            if result != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        self.graph.set_connection(source_id, target_id, ConnectionKind(kind))
        self.scene.refresh_edges()
        self._apply_graph_validation_ui()
        if self._line_pool_single_shot:
            self._line_pool_single_shot = False
            self.connect_mode.setChecked(False)
            if hasattr(self, "scene"):
                self.scene.set_connect_mode(False)
            self._clear_line_pool_selection()

    def _update_property_placeholder(self) -> None:
        # 现在占位提示在 PropertyPanel 内部处理，无需外部控制
        return

    def _run_flow(self) -> None:
        if self.executor and self.executor.isRunning():
            self._log("流程正在运行")
            return
        if self._preview_timer and self._preview_timer.isActive():
            self._log("预演进行中，无法运行")
            return
        ok, message, invalid_ids = self._validate_graph_detail()
        if not ok:
            QtWidgets.QMessageBox.warning(self, "流程校验失败", message)
            self._apply_graph_validation_ui(invalid_ids)
            return
        for node_id in list(self.graph.nodes.keys()):
            self.scene.update_run_state(node_id, "idle")
        self.scene.update_positions()
        report_dir = ReportWriter.create_report_dir()
        self.report_writer = ReportWriter(report_dir)
        self.executor = FlowExecutor(
            self.graph,
            self.report_writer,
            enable_global_limit=self.loop_global.isChecked(),
            max_steps=int(self.loop_max_steps.value()),
            max_seconds=float(self.loop_max_seconds.value()),
            enable_node_limit=self.loop_node_limit.isChecked(),
        )
        self.executor.log_signal.connect(self._log)
        self.executor.finished_signal.connect(self._on_run_finished)
        self.executor.node_state_signal.connect(self.scene.update_run_state)
        self.executor.node_state_signal.connect(self._update_overlay)
        self.executor.failure_signal.connect(self._on_node_failure)
        self.executor.start()
        self._log("开始执行流程")

    def _stop_flow(self) -> None:
        if self.executor and self.executor.isRunning():
            self.executor.request_stop()
            self._log("请求停止执行")
        if self._preview_timer and self._preview_timer.isActive():
            self._preview_timer.stop()
            self._preview_timer = None
            self._preview_current_id = None
            self._preview_prev_id = None
            self._preview_started_at = None
            self._preview_max_steps = None
            self._preview_max_seconds = None
            self._preview_use_global_limit = False
            self._update_overlay("", "idle")
            self._log("已停止预演")

    def _on_run_finished(self, success: bool, message: str) -> None:
        self._log(message)
        if self.report_writer:
            report_path = self.report_writer.write_html()
            self._log(f"已生成报告: {report_path}")
        if message == "流程已结束":
            QtWidgets.QMessageBox.information(self, "提示", "流程已结束")
        self._update_overlay("", "idle")

    def _on_node_failure(
        self,
        node_name: str,
        node_type: str,
        reason: str,
        duration: float,
        summary: str,
        stdout: str,
        stderr: str,
    ) -> None:
        detail = []
        detail.append(f"节点名称：{node_name}")
        detail.append(f"节点类型：{node_type}")
        detail.append(f"失败原因：{reason}")
        detail.append(f"执行耗时：{duration:.2f}s")
        if summary:
            detail.append(f"参数摘要：{summary}")
        if stdout or stderr:
            out_lines = (stdout + "\n" + stderr).strip().splitlines()
            snippet = "\n".join(out_lines[-20:]) if out_lines else ""
            if snippet:
                detail.append("\n输出摘要：\n" + snippet)
        fail_node_id = self._last_running_node_id
        if not fail_node_id:
            for node_id, node in self.graph.nodes.items():
                if node.name == node_name and node.type.value == node_type:
                    fail_node_id = node_id
                    break
        if fail_node_id and hasattr(self, "view"):
            item = self.scene.node_items.get(fail_node_id)
            if item:
                self.view.centerOn(item)
                self.view.ensureVisible(item)
                self.scene.flash_node(fail_node_id, times=3)
        QtWidgets.QMessageBox.critical(self, "节点执行失败", "\n".join(detail))

    def _preview_flow(self) -> None:
        if self.executor and self.executor.isRunning():
            self._log("流程正在运行，无法预演")
            return
        if self._preview_timer and self._preview_timer.isActive():
            self._log("预演正在进行")
            return
        ok, message, invalid_ids = self._validate_graph_detail()
        if not ok:
            QtWidgets.QMessageBox.warning(self, "流程校验失败", message)
            self._apply_graph_validation_ui(invalid_ids)
            return
        start_nodes = [n for n in self.graph.nodes.values() if n.type == NodeType.START]
        start_node = start_nodes[0] if start_nodes else None
        if not start_node:
            self._log("未找到开始节点，无法预演")
            return
        for node_id in list(self.graph.nodes.keys()):
            self.scene.update_run_state(node_id, "idle")
        self._preview_current_id = start_node.id
        self._preview_prev_id = None
        self._preview_steps = 0
        self._preview_started_at = time.time()
        if self.loop_global.isChecked():
            self._preview_max_steps = int(self.loop_max_steps.value())
            self._preview_max_seconds = float(self.loop_max_seconds.value())
            self._preview_use_global_limit = True
        else:
            self._preview_max_steps = max(200, len(self.graph.nodes) * 5)
            self._preview_max_seconds = None
            self._preview_use_global_limit = False
        self._preview_timer = QtCore.QTimer(self)
        self._preview_timer.setInterval(600)
        self._preview_timer.timeout.connect(self._preview_tick)
        self._preview_timer.start()
        self._log("开始预演（默认走 True/Next）")

    def _preview_tick(self) -> None:
        if not self._preview_current_id:
            if self._preview_prev_id:
                self.scene.update_run_state(self._preview_prev_id, "success")
                self._preview_prev_id = None
            if self._preview_timer:
                self._preview_timer.stop()
                self._preview_timer = None
            self._preview_started_at = None
            self._preview_max_steps = None
            self._preview_max_seconds = None
            self._preview_use_global_limit = False
            self._update_overlay("", "idle")
            self._log("预演结束")
            return
        if self._preview_prev_id:
            self.scene.update_run_state(self._preview_prev_id, "success")
        current_id = self._preview_current_id
        self.scene.update_run_state(current_id, "running")
        self._update_overlay(current_id, "running")
        node = self.graph.nodes.get(current_id)
        self._preview_prev_id = current_id
        self._preview_steps += 1
        if not node:
            self._preview_current_id = None
            return
        if self._preview_max_steps and self._preview_steps > self._preview_max_steps:
            msg = "预演已停止：触发全局步数上限" if self._preview_use_global_limit else "预演已停止：达到安全步数上限"
            self._log(msg)
            self._preview_current_id = None
            return
        if self._preview_max_seconds and self._preview_started_at:
            elapsed = time.time() - self._preview_started_at
            if elapsed > self._preview_max_seconds:
                self._log("预演已停止：触发全局时长上限")
                self._preview_current_id = None
                return
        self._preview_current_id = self._preview_next_id(node)

    def _preview_next_id(self, node: Node) -> Optional[str]:
        if node.type in {
            NodeType.COND_APPEAR,
            NodeType.COND_DISAPPEAR,
            NodeType.COND_API_REQ,
            NodeType.COND_API_RESP,
            NodeType.DECISION,
        }:
            return node.true_id or node.next_id or node.false_id
        return node.next_id

    def _validate_graph_detail(self) -> tuple[bool, str, set[str]]:
        nodes = list(self.graph.nodes.values())
        if not nodes:
            self._last_validation_reasons = {}
            self._last_cycle_nodes = set()
            return False, "流程为空，请先添加节点。", set()
        start_nodes = [n for n in nodes if n.type == NodeType.START]
        if len(start_nodes) != 1:
            invalid = {n.id for n in start_nodes}
            reasons: Dict[str, List[str]] = {}
            for n in start_nodes:
                reasons.setdefault(n.id, []).append("开始节点必须唯一")
            self._last_validation_reasons = reasons
            self._last_cycle_nodes = set()
            return False, "开始节点必须唯一。", invalid
        end_nodes = [n for n in nodes if n.type == NodeType.END]
        if not end_nodes:
            self._last_validation_reasons = {}
            self._last_cycle_nodes = set()
            return False, "至少需要一个结束节点。", set()
        indeg = {n.id: 0 for n in nodes}
        outdeg = {n.id: 0 for n in nodes}
        for n in nodes:
            targets = [n.next_id, n.true_id, n.false_id]
            targets = [t for t in targets if t]
            outdeg[n.id] = len(targets)
            for t in targets:
                if t in indeg:
                    indeg[t] += 1
        errors = []
        invalid: set[str] = set()
        reasons: Dict[str, List[str]] = {}

        def add_reason(node_id: str, message: str) -> None:
            reasons.setdefault(node_id, []).append(message)
            errors.append(message)
        bool_nodes = {
            NodeType.COND_APPEAR,
            NodeType.COND_DISAPPEAR,
            NodeType.COND_API_REQ,
            NodeType.COND_API_RESP,
            NodeType.DECISION,
        }
        if hasattr(self, "loop_strict") and self.loop_strict.isChecked():
            cycle_nodes = self._find_cycle_nodes()
            if cycle_nodes:
                invalid.update(cycle_nodes)
                cycle_path = self._find_cycle_path()
                if cycle_path:
                    names = [self.graph.nodes[n].name for n in cycle_path if n in self.graph.nodes]
                    path_text = " -> ".join(names)
                    msg = f"严格模式禁止循环，检测到环路：{path_text}"
                else:
                    names = [self.graph.nodes[n].name for n in cycle_nodes if n in self.graph.nodes]
                    name_text = "、".join(names[:8])
                    more = "..." if len(names) > 8 else ""
                    msg = f"严格模式禁止循环，检测到环路节点：{name_text}{more}"
                errors.append(msg)
                for node_id in cycle_nodes:
                    reasons.setdefault(node_id, []).append("严格模式禁止循环")
            self._last_cycle_nodes = set(cycle_nodes)
        else:
            self._last_cycle_nodes = set()
        for n in nodes:
            if n.type == NodeType.START:
                if outdeg[n.id] == 0:
                    invalid.add(n.id)
                    add_reason(n.id, f"开始节点必须有出去的线：{n.name}")
                if indeg[n.id] > 0:
                    invalid.add(n.id)
                    add_reason(n.id, f"开始节点不能有进入的线：{n.name}")
                if n.true_id or n.false_id:
                    invalid.add(n.id)
                    add_reason(n.id, f"开始节点只能使用 Next 连线：{n.name}")
                continue
            if n.type == NodeType.END:
                if indeg[n.id] == 0:
                    invalid.add(n.id)
                    add_reason(n.id, f"结束节点必须有进入的线：{n.name}")
                if outdeg[n.id] > 0:
                    invalid.add(n.id)
                    add_reason(n.id, f"结束节点不能有出去的线：{n.name}")
                continue
            if n.type == NodeType.DECISION:
                if not n.true_id or not n.false_id:
                    invalid.add(n.id)
                    add_reason(n.id, f"判断条件节点必须同时连接 True/False：{n.name}")
            if n.type not in bool_nodes and (n.true_id or n.false_id):
                invalid.add(n.id)
                add_reason(n.id, f"该节点不支持 True/False 连线：{n.name}")
            if indeg[n.id] == 0 or outdeg[n.id] == 0:
                if indeg[n.id] == 0 and outdeg[n.id] == 0:
                    invalid.add(n.id)
                    add_reason(n.id, f"节点必须有进有出：{n.name}")
                elif indeg[n.id] == 0:
                    invalid.add(n.id)
                    add_reason(n.id, f"节点缺少进入的线：{n.name}")
                else:
                    invalid.add(n.id)
                    add_reason(n.id, f"节点缺少出去的线：{n.name}")
        start_id = start_nodes[0].id
        reachable = self._collect_reachable(start_id)
        if len(reachable) != len(nodes):
            for n in nodes:
                if n.id not in reachable:
                    invalid.add(n.id)
                    add_reason(n.id, f"节点不可达（从开始无法到达）：{n.name}")
        if not any(n.id in reachable and n.type == NodeType.END for n in nodes):
            invalid.add(start_id)
            add_reason(start_id, "开始节点无法到达任何结束节点")
        if errors:
            self._last_validation_reasons = reasons
            return False, "\n".join(errors), invalid
        self._last_validation_reasons = {}
        return True, "", set()

    def _collect_reachable(self, start_id: str) -> set[str]:
        visited: set[str] = set()
        stack = [start_id]
        while stack:
            node_id = stack.pop()
            if node_id in visited:
                continue
            visited.add(node_id)
            node = self.graph.nodes.get(node_id)
            if not node:
                continue
            for target in (node.next_id, node.true_id, node.false_id):
                if target and target not in visited:
                    stack.append(target)
        return visited

    def _find_cycle_nodes(self) -> set[str]:
        adj: dict[str, list[str]] = {}
        for node in self.graph.nodes.values():
            targets = [node.next_id, node.true_id, node.false_id]
            adj[node.id] = [t for t in targets if t]
        visited: set[str] = set()
        in_stack: set[str] = set()
        stack: list[str] = []
        cycles: set[str] = set()

        def dfs(node_id: str) -> None:
            visited.add(node_id)
            in_stack.add(node_id)
            stack.append(node_id)
            for nxt in adj.get(node_id, []):
                if nxt not in visited:
                    dfs(nxt)
                elif nxt in in_stack:
                    try:
                        idx = stack.index(nxt)
                        cycles.update(stack[idx:])
                    except ValueError:
                        cycles.add(nxt)
            stack.pop()
            in_stack.remove(node_id)

        for node_id in list(adj.keys()):
            if node_id not in visited:
                dfs(node_id)
        return cycles

    def _find_cycle_path(self) -> Optional[List[str]]:
        adj: Dict[str, List[str]] = {}
        for node in self.graph.nodes.values():
            targets = [node.next_id, node.true_id, node.false_id]
            adj[node.id] = [t for t in targets if t]
        visited: set[str] = set()
        in_stack: set[str] = set()
        stack: List[str] = []

        def dfs(node_id: str) -> Optional[List[str]]:
            visited.add(node_id)
            in_stack.add(node_id)
            stack.append(node_id)
            for nxt in adj.get(node_id, []):
                if nxt not in visited:
                    path = dfs(nxt)
                    if path:
                        return path
                elif nxt in in_stack:
                    try:
                        idx = stack.index(nxt)
                        return stack[idx:] + [nxt]
                    except ValueError:
                        return [nxt]
            stack.pop()
            in_stack.remove(node_id)
            return None

        for node_id in list(adj.keys()):
            if node_id not in visited:
                path = dfs(node_id)
                if path:
                    return path
        return None

    def _apply_graph_validation_ui(self, invalid_ids: Optional[set[str]] = None) -> None:
        if not hasattr(self, "scene"):
            return
        if invalid_ids is None:
            _, _, invalid_ids = self._validate_graph_detail()
        self.scene.set_invalid_nodes(set(invalid_ids))
        self.scene.set_cycle_nodes(set(getattr(self, "_last_cycle_nodes", set())))
        # 失败原因提示（悬停在节点上）
        reasons = getattr(self, "_last_validation_reasons", {})
        for node_id, item in self.scene.node_items.items():
            msg_list = reasons.get(node_id) if isinstance(reasons, dict) else None
            if msg_list:
                item.setToolTip("\n".join(msg_list))
            else:
                item.setToolTip("")

    def _apply_loop_controls(self, enabled: bool) -> None:
        if not hasattr(self, "loop_max_steps"):
            return
        self.loop_max_steps.setEnabled(enabled)
        self.loop_max_seconds.setEnabled(enabled)

    def _cancel_connect_mode(self) -> None:
        # 取消连线模式 + 清空线池选择
        self.connect_mode.setChecked(False)
        if hasattr(self, "scene"):
            self.scene.set_connect_mode(False)
            self.scene.cancel_connections()
        self._line_pool_single_shot = False
        self._clear_line_pool_selection()

    def _clear_line_pool_selection(self) -> None:
        if not hasattr(self, "line_list"):
            return
        blocker = QtCore.QSignalBlocker(self.line_list)
        self.line_list.clearSelection()
        self.line_list.setCurrentRow(-1)
        del blocker
        self._line_pool_selected_kind = None

    def _on_line_pool_selected(
        self,
        current: Optional[QtWidgets.QListWidgetItem],
        previous: Optional[QtWidgets.QListWidgetItem],
    ) -> None:
        if not current:
            return
        kind = current.data(QtCore.Qt.ItemDataRole.UserRole)
        if not isinstance(kind, str):
            return
        kind_text = kind.capitalize()
        self.connect_kind.setCurrentText(kind_text)
        self.connect_kind_label.setText(kind_text)
        if not self.connect_mode.isChecked():
            self.connect_mode.setChecked(True)
        if hasattr(self, "scene"):
            self.scene.set_connect_mode(True)
        self._line_pool_single_shot = True
        self._line_pool_selected_kind = kind

    def _on_line_pool_double_clicked(self, item: QtWidgets.QListWidgetItem) -> None:
        # 双击已选中项时，取消连线效果并取消高亮
        if not item:
            return
        kind = item.data(QtCore.Qt.ItemDataRole.UserRole)
        if not isinstance(kind, str):
            return
        if kind != self._line_pool_selected_kind:
            return
        if not self._line_pool_single_shot:
            return
        self._line_pool_single_shot = False
        self.connect_mode.setChecked(False)
        if hasattr(self, "scene"):
            self.scene.set_connect_mode(False)
        self._clear_line_pool_selection()

    def _sync_line_pool_from_combo(self, text: str) -> None:
        if not hasattr(self, "line_list"):
            return
        target = text.strip().lower()
        if hasattr(self, "connect_kind_label"):
            self.connect_kind_label.setText(text.strip())
        for i in range(self.line_list.count()):
            item = self.line_list.item(i)
            if item and item.data(QtCore.Qt.ItemDataRole.UserRole) == target:
                if not item.isSelected():
                    self.line_list.setCurrentItem(item)
                break

    def _update_overlay(self, node_id: str, state: str) -> None:
        if not hasattr(self, "overlay"):
            return
        if state == "running":
            node = self.graph.nodes.get(node_id)
            if not node:
                return
            self._last_running_node_id = node_id
            self.overlay.setText(f"正在执行：{node.name}")
            self.overlay.adjustSize()
            self.overlay.show()
            self.overlay.move(self.width() - self.overlay.width() - 20, 20)
        elif state in ("success", "failure", "idle"):
            self.overlay.hide()

    def _log(self, text: str) -> None:
        self.log_view.appendPlainText(text)

    def _refresh_monitor(self) -> None:
        try:
            import pyautogui
            from PIL import ImageQt
        except Exception:
            self.monitor_label.setText("缺少截图依赖")
            return
        try:
            img = pyautogui.screenshot()
        except Exception:
            self.monitor_label.setText("截图失败")
            return
        qimg = ImageQt.ImageQt(img)
        pixmap = QtGui.QPixmap.fromImage(qimg)
        pixmap = pixmap.scaled(
            self.monitor_label.width(),
            self.monitor_label.height(),
            QtCore.Qt.AspectRatioMode.KeepAspectRatio,
            QtCore.Qt.TransformationMode.SmoothTransformation,
        )
        self.monitor_label.setPixmap(pixmap)


def main() -> None:
    app = QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(QtGui.QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(
        """
        QMainWindow { background: #F8FAFC; }
        QWidget#topBar {
            background: #FFFFFF;
            border: 1px solid #E5EAF2;
            border-radius: 14px;
        }
        QWidget#mainPanel, QWidget#flowPanel, QWidget#monitorPanel {
            background: #FFFFFF;
            border: 1px solid #E5EAF2;
            border-radius: 14px;
            padding: 2px;
        }
        QLabel#appTitle {
            color: #0F172A;
            font-weight: 700;
            font-size: 16px;
            letter-spacing: 0.6px;
        }
        QLabel#appSubtitle {
            color: #64748B;
            font-size: 11px;
            letter-spacing: 0.4px;
        }
        QLabel#panelTitle {
            color: #0F172A;
            font-weight: 600;
            font-size: 14px;
            letter-spacing: 0.3px;
        }
        QPushButton {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0F172A, stop:1 #1E293B);
            color: #FFFFFF;
            border: 1px solid #D4AF37;
            border-radius: 8px;
            padding: 6px 10px;
        }
        QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1E293B, stop:1 #0F172A); border-color: #E5C865; }
        QPushButton:pressed { background: #0B1220; border-color: #C9A227; }
        QPushButton#secondaryButton {
            background: #FFFFFF;
            color: #0F172A;
            border: 1px solid #D4AF37;
        }
        QPushButton#secondaryButton:hover { background: #FFF9E6; }
        QPushButton#primaryButton { }
        QPushButton#dangerButton {
            background: #B91C1C;
            border: 1px solid #B91C1C;
        }
        QPushButton#dangerButton:hover { background: #991B1B; border-color: #991B1B; }
        QToolButton {
            background: #0F172A;
            color: #FFFFFF;
            border: 1px solid #D4AF37;
            border-radius: 6px;
        }
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextBrowser {
            background: #FFFFFF;
            border: 1px solid #E5EAF2;
            border-radius: 6px;
            padding: 4px 6px;
            color: #0F172A;
        }
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
            border: 1px solid #D4AF37;
        }
        QGroupBox {
            border: 1px solid #E5EAF2;
            border-radius: 8px;
            margin-top: 8px;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 8px;
            padding: 0 4px;
            color: #0F172A;
        }
        QListWidget {
            background: #FFFFFF;
            border: 1px solid #E5EAF2;
            border-radius: 8px;
        }
        QCheckBox { color: #0F172A; }
        QPlainTextEdit { background: #FFFFFF; }
        QSplitter::handle { background: #E5EAF2; }
        QComboBox::drop-down { border: 0px; }
        QComboBox::down-arrow { image: none; }
        QTabWidget::pane {
            border: 1px solid #E5EAF2;
            border-radius: 10px;
            top: -1px;
        }
        QTabBar::tab {
            background: #F8FAFC;
            border: 1px solid #E5EAF2;
            padding: 6px 12px;
            border-top-left-radius: 8px;
            border-top-right-radius: 8px;
            color: #64748B;
        }
        QTabBar::tab:selected {
            background: #FFFFFF;
            color: #0F172A;
            border-color: #D4AF37;
        }
        """
    )
    window = MainWindow()
    window.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
