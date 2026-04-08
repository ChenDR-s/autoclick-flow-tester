from __future__ import annotations

from typing import Dict, Optional, Tuple
import math
import os

from PySide6 import QtCore, QtGui, QtWidgets

from engine.model import ConnectionKind, FlowGraph, Node, NodeType


GRID_SIZE = 20
ALIGN_THRESHOLD = 6
NODE_WIDTH = 150
NODE_HEIGHT = 64
GLOW_MARGIN = 6
ARROW_SIZE = 16.0
ARROW_BACK_OFFSET = 2.0

THEME = {
    "bg": "#F8FAFC",
    "grid": "#E7ECF3",
    "grid_major": "#D9E0EA",
    "edge_next": "#1E293B",
    "edge_true": "#2D6A4F",
    "edge_false": "#B91C1C",
    "text": "#0F172A",
    "text_sub": "#64748B",
    "select": "#D4AF37",
    "select_fill": (212, 175, 55, 36),
    "invalid": "#B91C1C",
    "cycle": "#C0841A",
    "running_fill": "#FEF3C7",
    "running_pen": "#D4AF37",
    "success_fill": "#E8F5ED",
    "success_pen": "#2D6A4F",
    "failure_fill": "#FCECEC",
    "failure_pen": "#B91C1C",
    "pending_pen": "#D4AF37",
}


class EdgeItem(QtWidgets.QGraphicsPathItem):
    def __init__(self, source: "NodeItem", target: "NodeItem", kind: ConnectionKind) -> None:
        super().__init__()
        self.source = source
        self.target = target
        self.kind = kind
        self.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setZValue(-1)
        self._update_pen()
        self.update_path()

    def _update_pen(self) -> None:
        color = QtGui.QColor(THEME["edge_next"])
        if self.kind == ConnectionKind.TRUE:
            color = QtGui.QColor(THEME["edge_true"])
        elif self.kind == ConnectionKind.FALSE:
            color = QtGui.QColor(THEME["edge_false"])
        pen = QtGui.QPen(color, 4)
        if self.isSelected():
            pen.setWidth(6)
        self.setPen(pen)

    def update_path(self) -> None:
        start = self.source.sceneBoundingRect().center()
        end = self.target.sceneBoundingRect().center()
        path = QtGui.QPainterPath()
        path.moveTo(start)
        mid_x = (start.x() + end.x()) / 2
        path.cubicTo(mid_x, start.y(), mid_x, end.y(), end.x(), end.y())
        self.setPath(path)

    def paint(self, painter: QtGui.QPainter, option: QtWidgets.QStyleOptionGraphicsItem, widget=None) -> None:
        self._update_pen()
        super().paint(painter, option, widget)
        self._draw_arrow(painter)
        self._draw_label(painter)

    def _draw_arrow(self, painter: QtGui.QPainter) -> None:
        path = self.path()
        if path.isEmpty():
            return
        total_len = path.length()
        if total_len < 0.001:
            return

        # 1) Find the boundary where the path exits the target shape (search from end backwards).
        shape_path = self.target.mapToScene(self.target.shape())
        step = min(0.02, 20.0 / total_len)
        t_inside = 1.0
        t_outside = None
        for i in range(1, 80):
            t = max(0.0, 1.0 - i * step)
            if not shape_path.contains(path.pointAtPercent(t)):
                t_outside = t
                break
            t_inside = t
        if t_outside is None:
            t_boundary = 1.0
        else:
            lo = t_outside
            hi = t_inside
            for _ in range(16):
                mid = (lo + hi) / 2
                if shape_path.contains(path.pointAtPercent(mid)):
                    hi = mid
                else:
                    lo = mid
            t_boundary = hi

        # 2) Move back along the curve by a fixed distance so the arrow doesn't cover the node.
        back_offset = ARROW_BACK_OFFSET
        tip_t = max(0.0, t_boundary - (back_offset / total_len))
        tip = path.pointAtPercent(tip_t)

        # 3) Direction = tangent along the curve at tip.
        dir_delta = min(0.01, 10.0 / total_len)
        prev_t = max(0.0, tip_t - dir_delta)
        prev = path.pointAtPercent(prev_t)
        dx = tip.x() - prev.x()
        dy = tip.y() - prev.y()
        length = math.hypot(dx, dy)
        if length < 0.001:
            return
        ux = dx / length
        uy = dy / length

        arrow_size = ARROW_SIZE
        wing = arrow_size * 0.6
        back = QtCore.QPointF(ux * arrow_size, uy * arrow_size)
        perp = QtCore.QPointF(-uy, ux)
        p1 = QtCore.QPointF(
            tip.x() - back.x() + perp.x() * wing,
            tip.y() - back.y() + perp.y() * wing,
        )
        p2 = QtCore.QPointF(
            tip.x() - back.x() - perp.x() * wing,
            tip.y() - back.y() - perp.y() * wing,
        )
        arrow_head = QtGui.QPolygonF([tip, p1, p2])
        painter.setBrush(self.pen().color())
        painter.drawPolygon(arrow_head)

    def _draw_label(self, painter: QtGui.QPainter) -> None:
        label = self.kind.value.upper()
        start = self.source.sceneBoundingRect().center()
        end = self.target.sceneBoundingRect().center()
        mid = QtCore.QPointF((start.x() + end.x()) / 2, (start.y() + end.y()) / 2)
        padding = 4
        font = painter.font()
        font.setPointSize(8)
        painter.setFont(font)
        metrics = QtGui.QFontMetrics(font)
        text_rect = metrics.boundingRect(label)
        rect = QtCore.QRectF(
            mid.x() - text_rect.width() / 2 - padding,
            mid.y() - text_rect.height() / 2 - padding,
            text_rect.width() + padding * 2,
            text_rect.height() + padding * 2,
        )
        color = QtGui.QColor(THEME["edge_next"])
        if self.kind == ConnectionKind.TRUE:
            color = QtGui.QColor(THEME["edge_true"])
        elif self.kind == ConnectionKind.FALSE:
            color = QtGui.QColor(THEME["edge_false"])
        painter.setBrush(QtGui.QColor("#ffffff"))
        painter.setPen(QtGui.QPen(color, 1.2))
        painter.drawRoundedRect(rect, 6, 6)
        painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignCenter, label)


class NodeItem(QtWidgets.QGraphicsItem):
    def __init__(self, node: Node) -> None:
        super().__init__()
        self.node = node
        self.setFlags(
            QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self._fill = QtGui.QColor("#ffffff")
        self._pen = QtGui.QPen(QtGui.QColor(THEME["text"]), 1.2)
        self._base_fill = QtGui.QColor("#ffffff")
        self._base_pen = QtGui.QPen(QtGui.QColor(THEME["text"]), 1.2)
        self._collapsed = False
        self.text_item = QtWidgets.QGraphicsTextItem(node.name, self)
        self.text_item.setDefaultTextColor(QtGui.QColor(THEME["text"]))
        self._update_text_position()
        self.summary_item = QtWidgets.QGraphicsTextItem("", self)
        self.summary_item.setDefaultTextColor(QtGui.QColor(THEME["text_sub"]))
        self._update_summary()
        self.edges: list[EdgeItem] = []
        self._pending = False
        self._flash = False
        self._invalid = False
        self._cycle = False
        self._apply_base_style()

    def _apply_base_style(self) -> None:
        fill = QtGui.QColor("#ffffff")
        pen = QtGui.QPen(QtGui.QColor("#94A3B8"), 1.4)
        if self.node.type == NodeType.START:
            fill = QtGui.QColor("#EEF2FF")
            pen = QtGui.QPen(QtGui.QColor("#1E3A8A"), 1.8)
        elif self.node.type == NodeType.END:
            fill = QtGui.QColor("#F1F5F9")
            pen = QtGui.QPen(QtGui.QColor("#64748B"), 1.6)
        elif self.node.type == NodeType.DECISION:
            fill = QtGui.QColor("#FFF7E6")
            pen = QtGui.QPen(QtGui.QColor("#D4AF37"), 1.8)
        elif self.node.type in (NodeType.COND_APPEAR, NodeType.COND_DISAPPEAR):
            fill = QtGui.QColor("#ECF7F1")
            pen = QtGui.QPen(QtGui.QColor("#2D6A4F"), 1.6)
        elif self.node.type in (NodeType.ACTION_CLICK, NodeType.ACTION_DOUBLE_CLICK):
            fill = QtGui.QColor("#F4F0FF")
            pen = QtGui.QPen(QtGui.QColor("#6D28D9"), 1.6)
        elif self.node.type == NodeType.ACTION_SCREENSHOT:
            fill = QtGui.QColor("#ECFBF8")
            pen = QtGui.QPen(QtGui.QColor("#0F766E"), 1.6)
        elif self.node.type == NodeType.ACTION_WAIT:
            fill = QtGui.QColor("#F5F6F8")
            pen = QtGui.QPen(QtGui.QColor("#94A3B8"), 1.4)
        elif self.node.type == NodeType.ACTION_SCRIPT:
            fill = QtGui.QColor("#FCEEEF")
            pen = QtGui.QPen(QtGui.QColor("#B91C1C"), 1.6)
        elif self.node.type in (NodeType.COND_API_REQ, NodeType.COND_API_RESP):
            fill = QtGui.QColor("#E6F7FA")
            pen = QtGui.QPen(QtGui.QColor("#0891B2"), 1.6)
        self._base_fill = fill
        self._base_pen = pen
        self._fill = QtGui.QColor(self._base_fill)
        self._pen = QtGui.QPen(self._base_pen)

    def boundingRect(self) -> QtCore.QRectF:  # type: ignore[override]
        height = 38 if self._collapsed else NODE_HEIGHT
        return QtCore.QRectF(
            -GLOW_MARGIN,
            -GLOW_MARGIN,
            NODE_WIDTH + GLOW_MARGIN * 2,
            height + GLOW_MARGIN * 2,
        )

    def _base_rect(self) -> QtCore.QRectF:
        height = 38 if self._collapsed else NODE_HEIGHT
        return QtCore.QRectF(0, 0, NODE_WIDTH, height)

    def base_scene_rect(self) -> QtCore.QRectF:
        return self.mapRectToScene(self._base_rect())

    def shape(self) -> QtGui.QPainterPath:  # type: ignore[override]
        rect = self._base_rect()
        path = QtGui.QPainterPath()
        if self.node.type in (NodeType.START, NodeType.END):
            path.addEllipse(rect)
            return path
        if self.node.type == NodeType.DECISION:
            diamond = QtGui.QPolygonF(
                [
                    QtCore.QPointF(rect.center().x(), rect.top()),
                    QtCore.QPointF(rect.right(), rect.center().y()),
                    QtCore.QPointF(rect.center().x(), rect.bottom()),
                    QtCore.QPointF(rect.left(), rect.center().y()),
                ]
            )
            path.addPolygon(diamond)
            return path
        path.addRoundedRect(rect, 8, 8)
        return path

    def paint(self, painter: QtGui.QPainter, option, widget=None) -> None:  # type: ignore[override]
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(self._pen)
        painter.setBrush(self._fill)
        rect = self._base_rect()
        if self.node.type in (NodeType.START, NodeType.END):
            painter.drawEllipse(rect)
            if self._cycle:
                cycle_pen = QtGui.QPen(QtGui.QColor(THEME["cycle"]), 3.0)
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.setPen(cycle_pen)
                painter.drawEllipse(rect.adjusted(-6, -6, 6, 6))
            if self._invalid:
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.setPen(QtGui.QPen(QtGui.QColor(THEME["invalid"]), 2.2))
                painter.drawEllipse(rect.adjusted(-3, -3, 3, 3))
            if self._flash:
                painter.setBrush(QtGui.QColor(239, 68, 68, 50))
                painter.setPen(QtCore.Qt.PenStyle.NoPen)
                painter.drawEllipse(rect.adjusted(-4, -4, 4, 4))
            if self.isSelected():
                painter.setBrush(QtGui.QColor(*THEME["select_fill"]))
                painter.setPen(QtCore.Qt.PenStyle.NoPen)
                painter.drawEllipse(rect.adjusted(-4, -4, 4, 4))
                sel_pen = QtGui.QPen(QtGui.QColor(THEME["select"]), 2.4)
                sel_pen.setStyle(QtCore.Qt.PenStyle.DashLine)
                painter.setPen(sel_pen)
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.drawEllipse(rect.adjusted(-1, -1, 1, 1))
            return
        if self.node.type == NodeType.DECISION:
            diamond = QtGui.QPolygonF(
                [
                    QtCore.QPointF(rect.center().x(), rect.top()),
                    QtCore.QPointF(rect.right(), rect.center().y()),
                    QtCore.QPointF(rect.center().x(), rect.bottom()),
                    QtCore.QPointF(rect.left(), rect.center().y()),
                ]
            )
            painter.drawPolygon(diamond)
            if self._cycle:
                glow = QtGui.QPolygonF(
                    [
                        QtCore.QPointF(rect.center().x(), rect.top() - 6),
                        QtCore.QPointF(rect.right() + 6, rect.center().y()),
                        QtCore.QPointF(rect.center().x(), rect.bottom() + 6),
                        QtCore.QPointF(rect.left() - 6, rect.center().y()),
                    ]
                )
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.setPen(QtGui.QPen(QtGui.QColor(THEME["cycle"]), 3.0))
                painter.drawPolygon(glow)
            if self._invalid:
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.setPen(QtGui.QPen(QtGui.QColor(THEME["invalid"]), 2.2))
                painter.drawPolygon(diamond)
            if self._flash:
                glow = QtGui.QPolygonF(
                    [
                        QtCore.QPointF(rect.center().x(), rect.top() - 4),
                        QtCore.QPointF(rect.right() + 4, rect.center().y()),
                        QtCore.QPointF(rect.center().x(), rect.bottom() + 4),
                        QtCore.QPointF(rect.left() - 4, rect.center().y()),
                    ]
                )
                painter.setBrush(QtGui.QColor(239, 68, 68, 50))
                painter.setPen(QtCore.Qt.PenStyle.NoPen)
                painter.drawPolygon(glow)
            if self.isSelected():
                glow = QtGui.QPolygonF(
                    [
                        QtCore.QPointF(rect.center().x(), rect.top() - 4),
                        QtCore.QPointF(rect.right() + 4, rect.center().y()),
                        QtCore.QPointF(rect.center().x(), rect.bottom() + 4),
                        QtCore.QPointF(rect.left() - 4, rect.center().y()),
                    ]
                )
                painter.setBrush(QtGui.QColor(*THEME["select_fill"]))
                painter.setPen(QtCore.Qt.PenStyle.NoPen)
                painter.drawPolygon(glow)
                sel_pen = QtGui.QPen(QtGui.QColor(THEME["select"]), 2.4)
                sel_pen.setStyle(QtCore.Qt.PenStyle.DashLine)
                painter.setPen(sel_pen)
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.drawPolygon(diamond)
            return
        painter.drawRoundedRect(rect, 8, 8)
        if self._cycle:
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.setPen(QtGui.QPen(QtGui.QColor(THEME["cycle"]), 3.0))
            painter.drawRoundedRect(rect.adjusted(-6, -6, 6, 6), 10, 10)
        if self._invalid:
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.setPen(QtGui.QPen(QtGui.QColor(THEME["invalid"]), 2.2))
            painter.drawRoundedRect(rect.adjusted(-3, -3, 3, 3), 9, 9)
        if self._flash:
            painter.setBrush(QtGui.QColor(239, 68, 68, 50))
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect.adjusted(-4, -4, 4, 4), 10, 10)
        if self.isSelected():
            painter.setBrush(QtGui.QColor(*THEME["select_fill"]))
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect.adjusted(-4, -4, 4, 4), 10, 10)
            sel_pen = QtGui.QPen(QtGui.QColor(THEME["select"]), 2.4)
            sel_pen.setStyle(QtCore.Qt.PenStyle.DashLine)
            painter.setPen(sel_pen)
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), 9, 9)

    def itemChange(self, change: QtWidgets.QGraphicsItem.GraphicsItemChange, value):
        if change == QtWidgets.QGraphicsItem.GraphicsItemChange.ItemPositionChange:
            if isinstance(value, QtCore.QPointF):
                modifiers = QtWidgets.QApplication.keyboardModifiers()
                if modifiers & QtCore.Qt.KeyboardModifier.ShiftModifier:
                    return value
                grid = GRID_SIZE
                x = round(value.x() / grid) * grid
                y = round(value.y() / grid) * grid
                snapped = QtCore.QPointF(x, y)
                scene = self.scene()
                if isinstance(scene, FlowScene):
                    return scene.apply_alignment(self, snapped)
                return snapped
        if change == QtWidgets.QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            for edge in self.edges:
                edge.update_path()
        return super().itemChange(change, value)

    def update_label(self) -> None:
        self.text_item.setPlainText(self.node.name)
        self._update_text_position()
        self._update_summary()

    def _update_text_position(self) -> None:
        rect = self._base_rect()
        text_rect = self.text_item.boundingRect()
        x = rect.center().x() - text_rect.width() / 2
        y = rect.center().y() - text_rect.height() / 2 - (6 if self._collapsed else 8)
        self.text_item.setPos(x, y)

    def _update_summary(self) -> None:
        summary = self._build_summary()
        self.summary_item.setPlainText(summary)
        self.summary_item.setVisible(not self._collapsed and bool(summary))
        rect = self._base_rect()
        text_rect = self.summary_item.boundingRect()
        x = rect.center().x() - text_rect.width() / 2
        y = rect.center().y() + 10
        self.summary_item.setPos(x, y)

    def _build_summary(self) -> str:
        params = self.node.params
        if self.node.type in (
            NodeType.COND_APPEAR,
            NodeType.COND_DISAPPEAR,
            NodeType.ACTION_CLICK,
            NodeType.ACTION_DOUBLE_CLICK,
        ):
            mode = params.get("click_mode", "template")
            path = str(params.get("template_path", ""))
            name = os.path.basename(path) if path else ""
            threshold = params.get("threshold", "")
            if mode == "coordinate" and self.node.type in (
                NodeType.ACTION_CLICK,
                NodeType.ACTION_DOUBLE_CLICK,
            ):
                return f"{params.get('click_x', 0)},{params.get('click_y', 0)}"
            if name:
                return f"{name} / {threshold}"
        if self.node.type == NodeType.ACTION_WAIT:
            total = float(params.get("wait_seconds", 0.0) or 0.0)
            if total < 0:
                total = 0.0
            if total >= 3600.0:
                h = int(total // 3600.0)
                rem = total - h * 3600.0
                m = int(rem // 60.0)
                s = rem - m * 60.0
                parts: list[str] = [f"{h}时"]
                if m > 0:
                    parts.append(f"{m}分")
                if s > 0:
                    parts.append(f"{s:g}秒")
                return "".join(parts) if len(parts) > 1 else f"{h}时"
            if total >= 60.0:
                m = int(total // 60.0)
                s = total - m * 60.0
                if s <= 0:
                    return f"{m}分"
                return f"{m}分{s:g}秒"
            return f"{total:g}秒"
        if self.node.type == NodeType.ACTION_SCREENSHOT:
            label = params.get("screenshot_label", "")
            return f"{label}" if label else "screenshot"
        if self.node.type == NodeType.ACTION_SCRIPT:
            cmd = str(params.get("script_cmd", ""))
            return os.path.basename(cmd) if cmd else "script"
        if self.node.type == NodeType.DECISION:
            expr = str(params.get("condition_expr", ""))
            return expr if expr else "expr"
        return ""

    def toggle_collapsed(self) -> None:
        self.prepareGeometryChange()
        self._collapsed = not self._collapsed
        self._update_text_position()
        self._update_summary()
        self.update()

    def set_pending(self, pending: bool) -> None:
        self._pending = pending
        if pending:
            self._pen = QtGui.QPen(QtGui.QColor(THEME["pending_pen"]), 2.2)
        else:
            self._pen = QtGui.QPen(self._base_pen)
        self.update()

    def set_running(self, running: bool) -> None:
        if running:
            self._fill = QtGui.QColor(THEME["running_fill"])
            self._pen = QtGui.QPen(QtGui.QColor(THEME["running_pen"]), 2.2)
        else:
            self._fill = QtGui.QColor(self._base_fill)
            self._pen = QtGui.QPen(self._base_pen)
        self.update()

    def set_success(self, success: bool) -> None:
        if success:
            self._fill = QtGui.QColor(THEME["success_fill"])
            self._pen = QtGui.QPen(QtGui.QColor(THEME["success_pen"]), 2)
        else:
            self._fill = QtGui.QColor(THEME["failure_fill"])
            self._pen = QtGui.QPen(QtGui.QColor(THEME["failure_pen"]), 2)
        self.update()

    def set_flash(self, flashing: bool) -> None:
        self._flash = flashing
        self.update()

    def set_invalid(self, invalid: bool) -> None:
        self._invalid = invalid
        self.update()

    def set_cycle(self, cycle: bool) -> None:
        self._cycle = cycle
        self.update()


class FlowScene(QtWidgets.QGraphicsScene):
    node_selected = QtCore.Signal(object)
    request_connection = QtCore.Signal(str, str)
    request_connection_kind = QtCore.Signal(str, str, str)
    node_run_state = QtCore.Signal(str, str)
    graph_changed = QtCore.Signal()

    def __init__(self, graph: FlowGraph) -> None:
        super().__init__()
        self.graph = graph
        self.node_items: Dict[str, NodeItem] = {}
        self.edge_items: list[EdgeItem] = []
        self.setBackgroundBrush(QtGui.QColor(THEME["bg"]))
        self._connect_mode = False
        self._pending_source: Optional[NodeItem] = None
        self._chain_source: Optional[NodeItem] = None
        self._preview_edge: Optional[QtWidgets.QGraphicsPathItem] = None
        self._align_v_line: Optional[QtWidgets.QGraphicsLineItem] = None
        self._align_h_line: Optional[QtWidgets.QGraphicsLineItem] = None
        self._clipboard: Optional[Tuple[NodeType, str, dict]] = None
        self._param_clipboard: Optional[dict] = None
        self._auto_connect = False
        self._last_selected_node_id: Optional[str] = None
        self._last_scene_pos: Optional[QtCore.QPointF] = None
        self._drag_start: Optional[QtCore.QPointF] = None
        self._init_guides()

    def _init_guides(self) -> None:
        pen = QtGui.QPen(QtGui.QColor("#94A3B8"), 1.5, QtCore.Qt.PenStyle.DashLine)
        self._align_v_line = QtWidgets.QGraphicsLineItem()
        self._align_h_line = QtWidgets.QGraphicsLineItem()
        self._align_v_line.setPen(pen)
        self._align_h_line.setPen(pen)
        self._align_v_line.setZValue(-0.5)
        self._align_h_line.setZValue(-0.5)
        self._align_v_line.hide()
        self._align_h_line.hide()
        self.addItem(self._align_v_line)
        self.addItem(self._align_h_line)

    def set_connect_mode(self, enabled: bool) -> None:
        self._connect_mode = enabled
        if not enabled:
            self._clear_pending()

    def set_auto_connect(self, enabled: bool) -> None:
        self._auto_connect = enabled

    def set_graph(self, graph: FlowGraph) -> None:
        self.graph = graph

    def load_graph(self, graph: FlowGraph) -> None:
        self.clear()
        self.node_items.clear()
        self.edge_items.clear()
        self.graph = graph
        self._pending_source = None
        self._chain_source = None
        self._preview_edge = None
        self._align_v_line = None
        self._align_h_line = None
        self._init_guides()
        for node in graph.nodes.values():
            self.add_node_item(node, QtCore.QPointF(node.x, node.y))
        self.refresh_edges()

    def add_node_item(self, node: Node, pos: QtCore.QPointF) -> None:
        item = NodeItem(node)
        item.setPos(pos)
        self.addItem(item)
        self.node_items[node.id] = item

    def create_node_at(self, node_type: NodeType | str, pos: QtCore.QPointF) -> None:
        source_item: Optional[NodeItem] = None
        if self._auto_connect:
            selected = [i for i in self.selectedItems() if isinstance(i, NodeItem)]
            if len(selected) == 1:
                source_item = selected[0]
            elif self._last_selected_node_id:
                source_item = self.node_items.get(self._last_selected_node_id)
        node = self.graph.add_node(node_type, x=pos.x(), y=pos.y())
        self.add_node_item(node, pos)
        item = self.node_items.get(node.id)
        if item:
            self.clearSelection()
            item.setSelected(True)
            self._last_selected_node_id = item.node.id
        self.node_selected.emit(node)
        self._last_scene_pos = pos
        if source_item and source_item.node.type != NodeType.END and node.type != NodeType.START:
            if source_item.node.next_id and source_item.node.next_id != node.id:
                result = QtWidgets.QMessageBox.question(
                    None,
                    "覆盖连线？",
                    "已存在 Next 连线，是否自动覆盖？",
                )
                if result != QtWidgets.QMessageBox.StandardButton.Yes:
                    self.graph_changed.emit()
                    return
            self.graph.set_connection(source_item.node.id, node.id, ConnectionKind.NEXT)
            self.refresh_edges()
        self.graph_changed.emit()

    def flash_node(self, node_id: str, times: int = 2, interval_ms: int = 220) -> None:
        item = self.node_items.get(node_id)
        if not item:
            return
        state = {"on": False, "count": 0}

        def toggle() -> None:
            if not item:
                return
            state["on"] = not state["on"]
            item.set_flash(state["on"])
            if state["on"]:
                state["count"] += 1
                if state["count"] >= times:
                    timer.stop()
                    item.set_flash(False)

        timer = QtCore.QTimer(self)
        timer.setInterval(interval_ms)
        timer.timeout.connect(toggle)
        timer.start()
        toggle()

    def set_invalid_nodes(self, invalid_ids: set[str]) -> None:
        for node_id, item in self.node_items.items():
            item.set_invalid(node_id in invalid_ids)

    def set_cycle_nodes(self, cycle_ids: set[str]) -> None:
        for node_id, item in self.node_items.items():
            item.set_cycle(node_id in cycle_ids)

    def update_node_label(self, node: Node) -> None:
        item = self.node_items.get(node.id)
        if item:
            item.update_label()

    def refresh_edges(self) -> None:
        for edge in self.edge_items:
            self.removeItem(edge)
        self.edge_items = []
        for item in self.node_items.values():
            item.edges = []
        for node in self.graph.nodes.values():
            self._add_edge_if(node, node.next_id, ConnectionKind.NEXT)
            self._add_edge_if(node, node.true_id, ConnectionKind.TRUE)
            self._add_edge_if(node, node.false_id, ConnectionKind.FALSE)

    def _add_edge_if(self, node: Node, target_id: Optional[str], kind: ConnectionKind) -> None:
        if not target_id:
            return
        source_item = self.node_items.get(node.id)
        target_item = self.node_items.get(target_id)
        if not source_item or not target_item:
            return
        edge = EdgeItem(source_item, target_item, kind)
        edge.setToolTip(kind.value.upper())
        source_item.edges.append(edge)
        target_item.edges.append(edge)
        self.edge_items.append(edge)
        self.addItem(edge)

    def apply_alignment(self, item: NodeItem, pos: QtCore.QPointF) -> QtCore.QPointF:
        snap_x = pos.x()
        snap_y = pos.y()
        guide_x: Optional[float] = None
        guide_y: Optional[float] = None
        for other in self.node_items.values():
            if other is item:
                continue
            ox = other.pos().x()
            oy = other.pos().y()
            if abs(snap_x - ox) <= ALIGN_THRESHOLD:
                snap_x = ox
                guide_x = ox
            if abs(snap_y - oy) <= ALIGN_THRESHOLD:
                snap_y = oy
                guide_y = oy
        self._update_guides(guide_x, guide_y)
        return QtCore.QPointF(snap_x, snap_y)

    def _update_guides(self, guide_x: Optional[float], guide_y: Optional[float]) -> None:
        rect = self.itemsBoundingRect().adjusted(-120, -120, 120, 120)
        if self._align_v_line:
            if guide_x is None:
                self._align_v_line.hide()
            else:
                self._align_v_line.setLine(guide_x, rect.top(), guide_x, rect.bottom())
                self._align_v_line.show()
        if self._align_h_line:
            if guide_y is None:
                self._align_h_line.hide()
            else:
                self._align_h_line.setLine(rect.left(), guide_y, rect.right(), guide_y)
                self._align_h_line.show()

    def _clear_guides(self) -> None:
        if self._align_v_line:
            self._align_v_line.hide()
        if self._align_h_line:
            self._align_h_line.hide()

    def mousePressEvent(self, event: QtWidgets.QGraphicsSceneMouseEvent) -> None:
        if not (event.modifiers() & QtCore.Qt.KeyboardModifier.AltModifier):
            self._clear_chain()
        item = self.itemAt(event.scenePos(), QtGui.QTransform())
        item = self._resolve_node_item(item)
        if isinstance(item, NodeItem):
            self.node_selected.emit(item.node)
            self._last_selected_node_id = item.node.id
            if event.modifiers() & QtCore.Qt.KeyboardModifier.AltModifier:
                if event.button() == QtCore.Qt.MouseButton.LeftButton:
                    self._handle_chain_click(item)
            elif self._connect_mode and event.button() == QtCore.Qt.MouseButton.LeftButton:
                self._drag_start = event.scenePos()
                self._handle_connection_click(item)
        else:
            self.node_selected.emit(None)
            if self._connect_mode:
                self._clear_pending()
            self._clear_chain()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QtWidgets.QGraphicsSceneMouseEvent) -> None:
        item = self.itemAt(event.scenePos(), QtGui.QTransform())
        item = self._resolve_node_item(item)
        if isinstance(item, NodeItem):
            self._begin_rename(item)
            return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event: QtWidgets.QGraphicsSceneMouseEvent) -> None:
        self._last_scene_pos = event.scenePos()
        if self._chain_source and not (event.modifiers() & QtCore.Qt.KeyboardModifier.AltModifier):
            self._clear_chain()
        if (self._connect_mode and self._pending_source) or self._chain_source:
            hover_item = self.itemAt(event.scenePos(), QtGui.QTransform())
            hover_item = self._resolve_node_item(hover_item)
            if isinstance(hover_item, NodeItem) and hover_item.node.type == NodeType.START:
                self._clear_preview_edge()
                super().mouseMoveEvent(event)
                return
            self._update_preview_edge(event.scenePos())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QtWidgets.QGraphicsSceneMouseEvent) -> None:
        self._clear_guides()
        if self._connect_mode and self._pending_source and self._drag_start:
            delta = event.scenePos() - self._drag_start
            if QtCore.QLineF(QtCore.QPointF(0, 0), delta).length() > 6:
                item = self.itemAt(event.scenePos(), QtGui.QTransform())
                item = self._resolve_node_item(item)
                if isinstance(item, NodeItem) and item is not self._pending_source:
                    if item.node.type == NodeType.START:
                        QtWidgets.QMessageBox.information(None, "提示", "开始节点不能作为连线终点")
                        self._clear_pending()
                        self._drag_start = None
                        super().mouseReleaseEvent(event)
                        return
                    source = self._pending_source
                    self._clear_pending()
                    self.request_connection.emit(source.node.id, item.node.id)
                else:
                    self._clear_pending()
        self._drag_start = None
        super().mouseReleaseEvent(event)

    def keyReleaseEvent(self, event: QtGui.QKeyEvent) -> None:
        if event.key() == QtCore.Qt.Key.Key_Alt and self._chain_source:
            self._clear_chain()
            event.accept()
            return
        super().keyReleaseEvent(event)

    def _handle_connection_click(self, item: NodeItem) -> None:
        if self._pending_source is None:
            if item.node.type == NodeType.END:
                QtWidgets.QMessageBox.information(None, "提示", "结束节点不能作为连线起点")
                return
            self._pending_source = item
            item.set_pending(True)
            self._ensure_preview_edge()
            return
        if self._pending_source is item:
            self._clear_pending()
            return
        source = self._pending_source
        if item.node.type == NodeType.START:
            QtWidgets.QMessageBox.information(None, "提示", "开始节点不能作为连线终点")
            return
        self._clear_pending()
        self.request_connection.emit(source.node.id, item.node.id)

    def _handle_chain_click(self, item: NodeItem) -> None:
        if self._chain_source is None:
            if item.node.type == NodeType.END:
                QtWidgets.QMessageBox.information(None, "提示", "结束节点不能作为连线起点")
                return
            self._chain_source = item
            item.set_pending(True)
            self._ensure_preview_edge()
            return
        if self._chain_source is item:
            self._clear_chain()
            return
        source = self._chain_source
        if source.node.type == NodeType.END:
            QtWidgets.QMessageBox.information(None, "提示", "结束节点不能作为连线起点")
            self._clear_chain()
            return
        if item.node.type == NodeType.START:
            QtWidgets.QMessageBox.information(None, "提示", "开始节点不能作为连线终点")
            return
        self.request_connection_kind.emit(source.node.id, item.node.id, "next")
        source.set_pending(False)
        self._chain_source = item
        item.set_pending(True)
        if self._last_scene_pos:
            self._update_preview_edge(self._last_scene_pos)
        self.refresh_edges()

    def _clear_pending(self) -> None:
        if self._pending_source:
            self._pending_source.set_pending(False)
        self._pending_source = None
        self._clear_preview_edge()

    def _clear_chain(self) -> None:
        if self._chain_source:
            self._chain_source.set_pending(False)
        self._chain_source = None
        self._clear_preview_edge()

    def cancel_connections(self) -> None:
        self._clear_pending()
        self._clear_chain()
        self._clear_guides()

    def _ensure_preview_edge(self) -> None:
        if self._preview_edge:
            return
        pen = QtGui.QPen(QtGui.QColor(THEME["select"]), 2, QtCore.Qt.PenStyle.DashLine)
        self._preview_edge = QtWidgets.QGraphicsPathItem()
        self._preview_edge.setPen(pen)
        self._preview_edge.setZValue(-0.8)
        self.addItem(self._preview_edge)

    def _update_preview_edge(self, pos: QtCore.QPointF) -> None:
        source_item = self._pending_source or self._chain_source
        if not source_item:
            return
        if source_item.node.type == NodeType.END:
            self._clear_preview_edge()
            return
        self._ensure_preview_edge()
        start = source_item.sceneBoundingRect().center()
        end = pos
        path = QtGui.QPainterPath()
        path.moveTo(start)
        mid_x = (start.x() + end.x()) / 2
        path.cubicTo(mid_x, start.y(), mid_x, end.y(), end.x(), end.y())
        if self._preview_edge:
            self._preview_edge.setPath(path)

    def _clear_preview_edge(self) -> None:
        if self._preview_edge:
            self.removeItem(self._preview_edge)
        self._preview_edge = None

    def _resolve_node_item(self, item):
        if isinstance(item, NodeItem):
            return item
        if isinstance(item, QtWidgets.QGraphicsTextItem):
            parent = item.parentItem()
            if isinstance(parent, NodeItem):
                return parent
        return item

    def contextMenuEvent(self, event: QtWidgets.QGraphicsSceneContextMenuEvent) -> None:
        item = self.itemAt(event.scenePos(), QtGui.QTransform())
        item = self._resolve_node_item(item)
        if isinstance(item, NodeItem):
            self._show_node_menu(item, event.screenPos())
            return
        if isinstance(item, EdgeItem):
            self._show_edge_menu(item, event.screenPos())
            return
        super().contextMenuEvent(event)

    def _show_node_menu(self, item: NodeItem, pos: QtCore.QPoint) -> None:
        menu = QtWidgets.QMenu()
        act_delete = menu.addAction("删除节点")
        act_copy = menu.addAction("复制节点")
        act_copy_params = menu.addAction("复制参数")
        act_paste_params = menu.addAction("粘贴参数")
        act_paste_params.setEnabled(self._param_clipboard is not None)
        act_collapse = menu.addAction("折叠/展开")
        menu.addSeparator()
        act_start = menu.addAction("设为开始")
        act_end = menu.addAction("设为结束")
        chosen = menu.exec(pos)
        if chosen == act_delete:
            self._delete_node(item)
        elif chosen == act_copy:
            self._copy_node(item)
        elif chosen == act_copy_params:
            self._copy_params(item)
        elif chosen == act_paste_params:
            self._paste_params(item)
        elif chosen == act_collapse:
            item.toggle_collapsed()
            for edge in item.edges:
                edge.update_path()
        elif chosen == act_start:
            self._set_node_type(item, NodeType.START)
        elif chosen == act_end:
            self._set_node_type(item, NodeType.END)

    def _show_edge_menu(self, edge: EdgeItem, pos: QtCore.QPoint) -> None:
        menu = QtWidgets.QMenu()
        act_delete = menu.addAction("删除连线")
        menu.addSeparator()
        act_next = menu.addAction("设为 Next")
        act_true = menu.addAction("设为 True")
        act_false = menu.addAction("设为 False")
        chosen = menu.exec(pos)
        if chosen == act_delete:
            self._delete_edge(edge)
        elif chosen == act_next:
            self._set_edge_kind(edge, ConnectionKind.NEXT)
        elif chosen == act_true:
            self._set_edge_kind(edge, ConnectionKind.TRUE)
        elif chosen == act_false:
            self._set_edge_kind(edge, ConnectionKind.FALSE)

    def _delete_edge(self, edge: EdgeItem) -> None:
        node = edge.source.node
        if edge.kind == ConnectionKind.NEXT and node.next_id == edge.target.node.id:
            node.next_id = None
        if edge.kind == ConnectionKind.TRUE and node.true_id == edge.target.node.id:
            node.true_id = None
        if edge.kind == ConnectionKind.FALSE and node.false_id == edge.target.node.id:
            node.false_id = None
        self.refresh_edges()
        self.graph_changed.emit()

    def _set_edge_kind(self, edge: EdgeItem, kind: ConnectionKind) -> None:
        node = edge.source.node
        target_id = edge.target.node.id
        if edge.kind == kind:
            return
        if edge.kind == ConnectionKind.NEXT:
            node.next_id = None
        if edge.kind == ConnectionKind.TRUE:
            node.true_id = None
        if edge.kind == ConnectionKind.FALSE:
            node.false_id = None
        if kind == ConnectionKind.NEXT:
            node.next_id = target_id
        elif kind == ConnectionKind.TRUE:
            node.true_id = target_id
        elif kind == ConnectionKind.FALSE:
            node.false_id = target_id
        self.refresh_edges()
        self.graph_changed.emit()

    def _delete_node(self, item: NodeItem) -> None:
        if self._pending_source is item:
            self._clear_pending()
        self.graph.remove_node(item.node.id)
        self.removeItem(item)
        self.node_items.pop(item.node.id, None)
        if self._last_selected_node_id == item.node.id:
            self._last_selected_node_id = None
        self.refresh_edges()
        self.node_selected.emit(None)
        self.graph_changed.emit()

    def _copy_node(self, item: NodeItem) -> None:
        node = item.node
        copy = self.graph.add_node(node.type, x=node.x + 20, y=node.y + 20)
        copy.name = f"{node.name} 副本"
        copy.params = dict(node.params)
        self.add_node_item(copy, QtCore.QPointF(copy.x, copy.y))
        self.graph_changed.emit()

    def _copy_params(self, item: NodeItem) -> None:
        self._param_clipboard = dict(item.node.params)

    def _paste_params(self, item: NodeItem) -> None:
        if not self._param_clipboard:
            return
        item.node.params = dict(self._param_clipboard)
        item.update_label()
        self.node_selected.emit(item.node)
        self.graph_changed.emit()

    def _set_node_type(self, item: NodeItem, node_type: NodeType) -> None:
        old_type_value = item.node.type.value
        item.node.type = node_type
        if item.node.name in ("", old_type_value):
            item.node.name = node_type.value
        item.update_label()
        self.node_selected.emit(item.node)
        self.graph_changed.emit()

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        if event.key() in (QtCore.Qt.Key.Key_Delete, QtCore.Qt.Key.Key_Backspace):
            selected = self.selectedItems()
            for item in selected:
                if isinstance(item, EdgeItem):
                    self._delete_edge(item)
                elif isinstance(item, NodeItem):
                    self._delete_node(item)
            return
        if event.key() == QtCore.Qt.Key.Key_F2:
            selected = [i for i in self.selectedItems() if isinstance(i, NodeItem)]
            if selected:
                self._begin_rename(selected[0])
                return
        super().keyPressEvent(event)

    def copy_selected(self) -> None:
        selected = [i for i in self.selectedItems() if isinstance(i, NodeItem)]
        if not selected:
            return
        node = selected[0].node
        self._clipboard = (node.type, node.name, dict(node.params))

    def paste_copy(self) -> None:
        if not self._clipboard:
            return
        node_type, name, params = self._clipboard
        pos = getattr(self, "_last_scene_pos", None)
        if not isinstance(pos, QtCore.QPointF):
            pos = QtCore.QPointF(80, 80)
        copy = self.graph.add_node(node_type, x=pos.x() + 20, y=pos.y() + 20)
        copy.name = f"{name} 副本"
        copy.params = dict(params)
        self.add_node_item(copy, QtCore.QPointF(copy.x, copy.y))
        self.graph_changed.emit()

    def _begin_rename(self, item: NodeItem) -> None:
        pos = item.sceneBoundingRect().center()
        text, ok = QtWidgets.QInputDialog.getText(
            None, "重命名节点", "节点名称：", text=item.node.name
        )
        if ok and text.strip():
            item.node.name = text.strip()
            item.update_label()
            self.graph_changed.emit()

    def update_positions(self) -> None:
        for node_id, item in self.node_items.items():
            node = self.graph.nodes.get(node_id)
            if node:
                node.x = item.pos().x()
                node.y = item.pos().y()

    def update_run_state(self, node_id: str, state: str) -> None:
        item = self.node_items.get(node_id)
        if not item:
            return
        if state == "running":
            item.set_running(True)
        elif state == "success":
            item.set_success(True)
        elif state == "failure":
            item.set_success(False)
        elif state == "idle":
            item.set_running(False)
        if state in ("success", "failure"):
            self.node_run_state.emit(node_id, state)

    def drawBackground(self, painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
        super().drawBackground(painter, rect)
        grid = GRID_SIZE
        left = int(rect.left()) - (int(rect.left()) % grid)
        top = int(rect.top()) - (int(rect.top()) % grid)
        lines = []
        major_lines = []
        for x in range(left, int(rect.right()) + grid, grid):
            line = QtCore.QLineF(x, rect.top(), x, rect.bottom())
            if x % (grid * 5) == 0:
                major_lines.append(line)
            else:
                lines.append(line)
        for y in range(top, int(rect.bottom()) + grid, grid):
            line = QtCore.QLineF(rect.left(), y, rect.right(), y)
            if y % (grid * 5) == 0:
                major_lines.append(line)
            else:
                lines.append(line)
        painter.setPen(QtGui.QPen(QtGui.QColor(THEME["grid"]), 1))
        painter.drawLines(lines)
        painter.setPen(QtGui.QPen(QtGui.QColor(THEME["grid_major"]), 1.4))
        painter.drawLines(major_lines)
