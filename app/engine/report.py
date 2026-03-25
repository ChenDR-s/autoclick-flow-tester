from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import List, Optional

from engine.model import Node


@dataclass
class StepResult:
    index: int
    node_name: str
    node_type: str
    success: bool
    duration: float
    error: str


@dataclass
class ReportWriter:
    report_dir: str
    steps: List[StepResult] = field(default_factory=list)
    logs: List[str] = field(default_factory=list)

    @staticmethod
    def create_report_dir() -> str:
        root = os.path.abspath("reports")
        os.makedirs(root, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        report_dir = os.path.join(root, ts)
        os.makedirs(report_dir, exist_ok=True)
        os.makedirs(os.path.join(report_dir, "screenshots"), exist_ok=True)
        return report_dir

    def start_step(self, index: int, node: Node) -> None:
        self.logs.append(f"开始步骤 {index}: {node.name}")

    def finish_step(
        self, index: int, node: Node, success: bool, duration: float, error: str
    ) -> None:
        self.steps.append(
            StepResult(
                index=index,
                node_name=node.name,
                node_type=node.type.value,
                success=success,
                duration=duration,
                error=error,
            )
        )
        if error:
            self.logs.append(f"步骤 {index} 失败: {error}")
        else:
            self.logs.append(f"步骤 {index} 成功，耗时 {duration:.2f}s")

    def add_log(self, message: str) -> None:
        self.logs.append(message)

    def save_screenshot(
        self,
        step_index: int,
        label: str = "",
        mode: str = "full",
        region: Optional[tuple[int, int, int, int]] = None,
    ) -> str:
        try:
            from PIL import ImageGrab
        except Exception as exc:
            raise RuntimeError("缺少截图依赖") from exc
        if mode == "region" and region:
            x, y, w, h = region
            img = ImageGrab.grab(
                bbox=(x, y, x + w, y + h), all_screens=True
            )
        else:
            img = ImageGrab.grab(all_screens=True)
        safe_label = label.replace(" ", "_") if label else "screenshot"
        filename = f"step_{step_index:03d}_{safe_label}.png"
        path = os.path.join(self.report_dir, "screenshots", filename)
        img.save(path)
        return path

    def write_html(self) -> str:
        report_path = os.path.join(self.report_dir, "report.html")
        rows = []
        for step in self.steps:
            status = "成功" if step.success else "失败"
            rows.append(
                f"<tr><td>{step.index}</td><td>{step.node_name}</td><td>{step.node_type}</td>"
                f"<td>{status}</td><td>{step.duration:.2f}s</td><td>{step.error}</td></tr>"
            )
        log_lines = "<br>".join(self.logs)
        html = f"""
        <html>
        <head>
            <meta charset="utf-8" />
            <title>测试报告</title>
            <style>
                body {{ font-family: Arial, sans-serif; background:#f5f7fa; padding:20px; }}
                table {{ width:100%; border-collapse:collapse; background:#fff; }}
                th, td {{ border:1px solid #cbd5e0; padding:8px; text-align:left; }}
                th {{ background:#2b6cb0; color:#fff; }}
                .log {{ background:#fff; padding:12px; border:1px solid #cbd5e0; }}
            </style>
        </head>
        <body>
            <h2>自动化测试报告</h2>
            <h3>步骤列表</h3>
            <table>
                <tr><th>#</th><th>节点</th><th>类型</th><th>结果</th><th>耗时</th><th>错误</th></tr>
                {"".join(rows)}
            </table>
            <h3>日志</h3>
            <div class="log">{log_lines}</div>
            <h3>截图目录</h3>
            <p>{os.path.join(self.report_dir, "screenshots")}</p>
        </body>
        </html>
        """
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(html)
        return report_path
