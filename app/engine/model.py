from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Optional


class NodeType(str, Enum):
    START = "开始"
    END = "结束"
    COND_APPEAR = "元素出现"
    COND_DISAPPEAR = "元素消失"
    COND_API_REQ = "接口请求"
    COND_API_RESP = "接口返回"
    ACTION_CLICK = "单击"
    ACTION_DOUBLE_CLICK = "双击"
    ACTION_SCRIPT = "执行脚本"
    ACTION_SCREENSHOT = "截图"
    ACTION_WAIT = "等待"
    DECISION = "判断条件"


class ConnectionKind(str, Enum):
    NEXT = "next"
    TRUE = "true"
    FALSE = "false"


@dataclass
class Node:
    id: str
    type: NodeType
    name: str
    x: float = 0.0
    y: float = 0.0
    params: Dict[str, object] = field(default_factory=dict)
    next_id: Optional[str] = None
    true_id: Optional[str] = None
    false_id: Optional[str] = None


@dataclass
class FlowGraph:
    nodes: Dict[str, Node] = field(default_factory=dict)

    @classmethod
    def default_graph(cls) -> "FlowGraph":
        graph = cls()
        start = graph.add_node(NodeType.START, x=80, y=120)
        end = graph.add_node(NodeType.END, x=520, y=120)
        start.next_id = end.id
        return graph

    def add_node(self, node_type: NodeType | str, x: float = 140, y: float = 140) -> Node:
        resolved_type = self._resolve_type(node_type)
        node_id = str(uuid.uuid4())
        node = Node(
            id=node_id,
            type=resolved_type,
            name=resolved_type.value,
            x=x,
            y=y,
            params=self._default_params(resolved_type),
        )
        self.nodes[node_id] = node
        return node

    @staticmethod
    def _resolve_type(node_type: NodeType | str) -> NodeType:
        if isinstance(node_type, NodeType):
            return node_type
        for candidate in NodeType:
            if candidate.value == node_type or candidate.name == str(node_type):
                return candidate
        return NodeType.ACTION_CLICK

    def remove_node(self, node_id: str) -> None:
        if node_id in self.nodes:
            del self.nodes[node_id]
        for node in self.nodes.values():
            if node.next_id == node_id:
                node.next_id = None
            if node.true_id == node_id:
                node.true_id = None
            if node.false_id == node_id:
                node.false_id = None

    def set_connection(self, source_id: str, target_id: str, kind: ConnectionKind) -> None:
        node = self.nodes.get(source_id)
        if not node:
            return
        if kind == ConnectionKind.NEXT:
            node.next_id = target_id
        elif kind == ConnectionKind.TRUE:
            node.true_id = target_id
        elif kind == ConnectionKind.FALSE:
            node.false_id = target_id

    def to_dict(self) -> dict:
        return {
            "nodes": {
                node_id: {
                    "id": node.id,
                    "type": node.type.value,
                    "name": node.name,
                    "x": node.x,
                    "y": node.y,
                    "params": node.params,
                    "next_id": node.next_id,
                    "true_id": node.true_id,
                    "false_id": node.false_id,
                }
                for node_id, node in self.nodes.items()
            }
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FlowGraph":
        graph = cls()
        nodes = data.get("nodes", {})
        for node_id, raw in nodes.items():
            node_type = cls._type_from_value(raw.get("type"))
            defaults = cls._default_params(node_type)
            params = raw.get("params", {})
            if isinstance(params, dict):
                defaults.update(params)
            node = Node(
                id=node_id,
                type=node_type,
                name=raw.get("name", node_type.value),
                x=float(raw.get("x", 0)),
                y=float(raw.get("y", 0)),
                params=defaults,
                next_id=raw.get("next_id"),
                true_id=raw.get("true_id"),
                false_id=raw.get("false_id"),
            )
            graph.nodes[node_id] = node
        return graph

    @staticmethod
    def _type_from_value(value: str) -> NodeType:
        if value == "断言":
            return NodeType.DECISION
        for node_type in NodeType:
            if node_type.value == value:
                return node_type
        return NodeType.ACTION_CLICK

    @staticmethod
    def _default_params(node_type: NodeType) -> Dict[str, object]:
        base = {
            "template_path": "",
            "threshold": 0.8,
            "timeout": 10.0,
            "click_mode": "template",
            "click_x": 0,
            "click_y": 0,
            "max_visits": 0,
            "wait_seconds": 1.0,
            "screenshot_label": "",
            "screenshot_mode": "full",
            "screenshot_region": None,
            "script_cmd": "",
            "script_cwd": "",
            "script_timeout": 30.0,
            "script_success_mode": "exit_code",
            "script_keyword": "",
            "script_ignore_case": True,
            "conditions": [],
            "condition_expr": "",
        }
        return base.copy()
