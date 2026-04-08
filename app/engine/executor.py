from __future__ import annotations

import time
from typing import Optional

from PySide6 import QtCore

from engine import actions, vision
from engine.model import FlowGraph, Node, NodeType
from engine.report import ReportWriter


class NodeFailure(RuntimeError):
    def __init__(
        self,
        reason: str,
        summary: str = "",
        stdout: str = "",
        stderr: str = "",
    ) -> None:
        super().__init__(reason)
        self.reason = reason
        self.summary = summary
        self.stdout = stdout
        self.stderr = stderr


class FlowExecutor(QtCore.QThread):
    log_signal = QtCore.Signal(str)
    finished_signal = QtCore.Signal(bool, str)
    node_state_signal = QtCore.Signal(str, str)
    failure_signal = QtCore.Signal(str, str, str, float, str, str, str)

    def __init__(
        self,
        graph: FlowGraph,
        report_writer: ReportWriter,
        *,
        enable_global_limit: bool = True,
        max_steps: int = 200,
        max_seconds: float = 300.0,
        enable_node_limit: bool = False,
    ) -> None:
        super().__init__()
        self.graph = graph
        self.report = report_writer
        self._stop_requested = False
        self._ended_by_end = False
        self._enable_global_limit = enable_global_limit
        self._max_steps = max_steps
        self._max_seconds = max_seconds
        self._enable_node_limit = enable_node_limit

    def request_stop(self) -> None:
        self._stop_requested = True

    def run(self) -> None:
        try:
            self._ended_by_end = False
            success = self._run_flow()
            if self._ended_by_end:
                message = "流程已结束"
            else:
                message = "流程执行完成" if success else "流程执行失败"
            self.finished_signal.emit(success, message)
        except Exception as exc:
            self._log(f"执行异常: {exc}")
            self.finished_signal.emit(False, f"执行异常: {exc}")

    def _run_flow(self) -> bool:
        start_node = self._find_start()
        if not start_node:
            self._log("未找到开始节点")
            return False
        current = start_node
        last_result: Optional[bool] = None
        step_index = 0
        run_start = time.time()
        visit_counts: dict[str, int] = {}

        while current and not self._stop_requested:
            step_index += 1
            self._log(f"执行节点: {current.name}")
            self.node_state_signal.emit(current.id, "running")
            self.report.start_step(step_index, current)
            start_time = time.time()
            try:
                self._check_loop_limits(
                    step_index, run_start, current, visit_counts
                )
                result = self._execute_node(current, last_result, step_index)
                last_result = result if result is not None else last_result
                success = True
                error_message = ""
                stdout = ""
                stderr = ""
                summary = ""
            except NodeFailure as exc:
                success = False
                error_message = exc.reason
                stdout = exc.stdout
                stderr = exc.stderr
                summary = exc.summary or self._param_summary(current)
                self._log(f"节点失败: {current.name} - {exc.reason}")
            except Exception as exc:
                success = False
                error_message = str(exc)
                stdout = ""
                stderr = ""
                summary = self._param_summary(current)
                self._log(f"节点失败: {current.name} - {exc}")
            duration = time.time() - start_time
            self.report.finish_step(step_index, current, success, duration, error_message)
            self.node_state_signal.emit(
                current.id, "success" if success else "failure"
            )

            if not success:
                self.failure_signal.emit(
                    current.name,
                    current.type.value,
                    error_message,
                    duration,
                    summary,
                    stdout,
                    stderr,
                )
                return False

            if current.type == NodeType.END:
                self._log("流程已结束")
                self._ended_by_end = True
                break

            next_id = self._next_node_id(current, last_result)
            if not next_id:
                break
            current = self.graph.nodes.get(next_id)

        return not self._stop_requested

    def _check_loop_limits(
        self,
        step_index: int,
        run_start: float,
        current: Node,
        visit_counts: dict[str, int],
    ) -> None:
        if self._enable_global_limit:
            if self._max_steps > 0 and step_index > self._max_steps:
                raise NodeFailure(
                    f"触发全局步数上限（{step_index} / {self._max_steps}）",
                    summary=self._param_summary(current),
                )
            elapsed = time.time() - run_start
            if self._max_seconds > 0 and elapsed > self._max_seconds:
                raise NodeFailure(
                    f"触发全局时长上限（{elapsed:.1f}s / {self._max_seconds:.1f}s）",
                    summary=self._param_summary(current),
                )
        if self._enable_node_limit:
            visit_counts[current.id] = visit_counts.get(current.id, 0) + 1
            max_visits = int(current.params.get("max_visits", 0))
            if max_visits > 0 and visit_counts[current.id] > max_visits:
                raise NodeFailure(
                    f"节点超过最大进入次数（{visit_counts[current.id]} / {max_visits}）",
                    summary=self._param_summary(current),
                )

    def _find_start(self) -> Optional[Node]:
        for node in self.graph.nodes.values():
            if node.type == NodeType.START:
                return node
        return None

    def _next_node_id(self, node: Node, last_result: Optional[bool]) -> Optional[str]:
        if node.type in {
            NodeType.COND_APPEAR,
            NodeType.COND_DISAPPEAR,
            NodeType.COND_API_REQ,
            NodeType.COND_API_RESP,
            NodeType.DECISION,
        }:
            if last_result is True:
                return node.true_id or node.next_id
            if last_result is False:
                return node.false_id or node.next_id
        return node.next_id

    def _execute_node(
        self, node: Node, last_result: Optional[bool], step_index: int
    ) -> Optional[bool]:
        if node.type == NodeType.START:
            return None
        if node.type == NodeType.END:
            return None

        if node.type == NodeType.ACTION_WAIT:
            wait_seconds = float(node.params.get("wait_seconds", 1.0))
            time.sleep(wait_seconds)
            return None

        if node.type in (NodeType.ACTION_CLICK, NodeType.ACTION_DOUBLE_CLICK):
            click_mode = str(node.params.get("click_mode", "template")).strip()
            template_path = str(node.params.get("template_path", "")).strip()
            threshold = float(node.params.get("threshold", 0.8))
            timeout = float(node.params.get("timeout", 10.0))
            if click_mode == "template":
                if not template_path:
                    raise NodeFailure("缺少模板图", summary=self._param_summary(node))
                ok = actions.click_with_template(
                    template_path,
                    threshold,
                    timeout,
                    double=node.type == NodeType.ACTION_DOUBLE_CLICK,
                )
                if not ok:
                    raise NodeFailure("模板未匹配到，无法点击", summary=self._param_summary(node))
            else:
                x = int(node.params.get("click_x", 0))
                y = int(node.params.get("click_y", 0))
                actions.click_at(x, y, double=node.type == NodeType.ACTION_DOUBLE_CLICK)
            return None

        if node.type == NodeType.ACTION_SCRIPT:
            return self._run_script_action(node)

        if node.type == NodeType.ACTION_SCREENSHOT:
            label = str(node.params.get("screenshot_label", "")).strip()
            mode = str(node.params.get("screenshot_mode", "full")).strip()
            region = node.params.get("screenshot_region")
            region_tuple = None
            if isinstance(region, (list, tuple)) and len(region) == 4:
                region_tuple = (
                    int(region[0]),
                    int(region[1]),
                    int(region[2]),
                    int(region[3]),
                )
            if mode == "region" and not region_tuple:
                raise NodeFailure("截图区域未设置", summary=self._param_summary(node))
            path = self.report.save_screenshot(
                step_index, label, mode=mode, region=region_tuple
            )
            self._log(f"已截图: {path}")
            return None

        if node.type == NodeType.COND_APPEAR:
            template_path = str(node.params.get("template_path", "")).strip()
            threshold = float(node.params.get("threshold", 0.8))
            timeout = float(node.params.get("timeout", 10.0))
            if not template_path:
                raise NodeFailure("缺少模板图", summary=self._param_summary(node))
            result = vision.wait_for_template(
                template_path, threshold, timeout, appear=True
            )
            return result

        if node.type == NodeType.COND_DISAPPEAR:
            template_path = str(node.params.get("template_path", "")).strip()
            threshold = float(node.params.get("threshold", 0.8))
            timeout = float(node.params.get("timeout", 10.0))
            if not template_path:
                raise NodeFailure("缺少模板图", summary=self._param_summary(node))
            result = vision.wait_for_template(
                template_path, threshold, timeout, appear=False
            )
            return result

        if node.type in (NodeType.COND_API_REQ, NodeType.COND_API_RESP):
            self._log("接口节点占位，默认返回 True")
            return True

        if node.type == NodeType.DECISION:
            return self._evaluate_decision(node)

        return None

    def _run_script_action(self, node: Node) -> Optional[bool]:
        cmd = str(node.params.get("script_cmd", "")).strip()
        cwd = str(node.params.get("script_cwd", "")).strip() or None
        timeout = float(node.params.get("script_timeout", 30.0))
        mode = str(node.params.get("script_success_mode", "exit_code"))
        keyword = str(node.params.get("script_keyword", "")).strip()
        ignore_case = bool(node.params.get("script_ignore_case", True))
        code, stdout, stderr, _ = actions.run_command(cmd, cwd=cwd, timeout=timeout)
        output = f"{stdout}\n{stderr}"
        if mode == "exit_code":
            if code != 0:
                raise NodeFailure(
                    f"脚本退出码 {code}",
                    summary=self._param_summary(node),
                    stdout=stdout,
                    stderr=stderr,
                )
        elif mode in ("keyword", "regex"):
            if not keyword:
                raise NodeFailure(
                    "脚本关键字/正则为空",
                    summary=self._param_summary(node),
                    stdout=stdout,
                    stderr=stderr,
                )
            if not actions.output_matches(
                output, keyword, mode=mode, ignore_case=ignore_case
            ):
                raise NodeFailure(
                    "脚本输出不匹配",
                    summary=self._param_summary(node),
                    stdout=stdout,
                    stderr=stderr,
                )
        return None

    def _evaluate_decision(self, node: Node) -> bool:
        conditions = node.params.get("conditions", [])
        if not isinstance(conditions, list):
            conditions = []
        results: dict[str, bool] = {}
        for idx, cond in enumerate(conditions):
            if not isinstance(cond, dict):
                continue
            cid = str(cond.get("id") or f"C{idx+1}").upper()
            cond["id"] = cid
            results[cid] = self._evaluate_condition(cond)
        expr = str(node.params.get("condition_expr", "")).strip()
        if not results:
            return True
        if not expr:
            return list(results.values())[0]
        return self._eval_expression(expr, results)

    def _evaluate_condition(self, cond: dict) -> bool:
        ctype = str(cond.get("type", "template"))
        if ctype == "template":
            path = str(cond.get("template_path", "")).strip()
            if not path:
                raise NodeFailure("条件缺少模板图")
            threshold = float(cond.get("threshold", 0.8))
            timeout = float(cond.get("timeout", 10.0))
            mode = str(cond.get("template_mode", "appear"))
            appear = mode != "disappear"
            return vision.wait_for_template(path, threshold, timeout, appear=appear)
        if ctype == "script":
            cmd = str(cond.get("script_cmd", "")).strip()
            cwd = str(cond.get("script_cwd", "")).strip() or None
            timeout = float(cond.get("script_timeout", 30.0))
            mode = str(cond.get("script_success_mode", "exit_code"))
            keyword = str(cond.get("script_keyword", "")).strip()
            ignore_case = bool(cond.get("script_ignore_case", True))
            code, stdout, stderr, _ = actions.run_command(cmd, cwd=cwd, timeout=timeout)
            output = f"{stdout}\n{stderr}"
            if mode == "exit_code":
                return code == 0
            if not keyword:
                raise NodeFailure("条件脚本关键字/正则为空")
            return actions.output_matches(
                output, keyword, mode=mode, ignore_case=ignore_case
            )
        if ctype == "timeout":
            seconds = float(cond.get("timeout_seconds", 1.0))
            time.sleep(seconds)
            return True
        return False

    def _eval_expression(self, expr: str, values: dict[str, bool]) -> bool:
        tokens = self._tokenize(expr)
        output: list[str] = []
        ops: list[str] = []
        precedence = {"!": 3, "&": 2, "|": 1}

        def pop_ops(min_prec: int, right_assoc: bool = False) -> None:
            while ops:
                top = ops[-1]
                if top == "(":
                    break
                if right_assoc:
                    if precedence.get(top, 0) > min_prec:
                        output.append(ops.pop())
                    else:
                        break
                else:
                    if precedence.get(top, 0) >= min_prec:
                        output.append(ops.pop())
                    else:
                        break

        for token in tokens:
            if token in ("&", "|"):
                pop_ops(precedence[token])
                ops.append(token)
            elif token == "!":
                pop_ops(precedence[token], right_assoc=True)
                ops.append(token)
            elif token == "(":
                ops.append(token)
            elif token == ")":
                while ops and ops[-1] != "(":
                    output.append(ops.pop())
                if not ops or ops[-1] != "(":
                    raise NodeFailure("条件表达式括号不匹配")
                ops.pop()
            else:
                output.append(token)

        while ops:
            if ops[-1] in ("(", ")"):
                raise NodeFailure("条件表达式括号不匹配")
            output.append(ops.pop())

        stack: list[bool] = []
        for token in output:
            if token in ("&", "|", "!"):
                if token == "!":
                    if not stack:
                        raise NodeFailure("条件表达式缺少操作数")
                    stack.append(not stack.pop())
                else:
                    if len(stack) < 2:
                        raise NodeFailure("条件表达式缺少操作数")
                    b = stack.pop()
                    a = stack.pop()
                    stack.append(a and b if token == "&" else a or b)
            else:
                key = token.upper()
                if key not in values:
                    raise NodeFailure(f"条件表达式引用不存在的条件: {token}")
                stack.append(bool(values[key]))
        if len(stack) != 1:
            raise NodeFailure("条件表达式解析失败")
        return stack[0]

    def _tokenize(self, expr: str) -> list[str]:
        tokens: list[str] = []
        i = 0
        while i < len(expr):
            ch = expr[i]
            if ch.isspace():
                i += 1
                continue
            if ch in ("&", "|", "!", "(", ")"):
                tokens.append(ch)
                i += 1
                continue
            start = i
            while i < len(expr) and expr[i].isalnum():
                i += 1
            tokens.append(expr[start:i])
        return tokens

    def _param_summary(self, node: Node) -> str:
        params = node.params
        max_visits = int(params.get("max_visits", 0))
        suffix = f" | 最大进入次数: {max_visits}" if max_visits > 0 else ""
        if node.type in (NodeType.ACTION_CLICK, NodeType.ACTION_DOUBLE_CLICK):
            mode = params.get("click_mode", "template")
            if mode == "template":
                return f"模板: {params.get('template_path','')}{suffix}"
            return f"坐标: ({params.get('click_x',0)}, {params.get('click_y',0)}){suffix}"
        if node.type == NodeType.ACTION_WAIT:
            total = float(params.get("wait_seconds", 1.0) or 0.0)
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
                return f"等待: {''.join(parts)}{suffix}"
            if total >= 60.0:
                m = int(total // 60.0)
                s = total - m * 60.0
                if s <= 0:
                    return f"等待: {m}分{suffix}"
                return f"等待: {m}分{s:g}秒{suffix}"
            return f"等待: {total:g}秒{suffix}"
        if node.type == NodeType.ACTION_SCREENSHOT:
            return f"截图: {params.get('screenshot_mode','full')}{suffix}"
        if node.type == NodeType.ACTION_SCRIPT:
            return f"脚本: {params.get('script_cmd','')}{suffix}"
        if node.type in (NodeType.COND_APPEAR, NodeType.COND_DISAPPEAR):
            return f"模板: {params.get('template_path','')}{suffix}"
        if node.type == NodeType.DECISION:
            return f"表达式: {params.get('condition_expr','')}{suffix}"
        return suffix.lstrip(" |")

    def _log(self, message: str) -> None:
        self.report.add_log(message)
        self.log_signal.emit(message)
