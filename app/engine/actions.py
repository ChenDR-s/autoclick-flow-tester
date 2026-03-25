from __future__ import annotations

from typing import Optional, Tuple
import subprocess
import re
import time

from engine import vision


def _ensure_deps():
    try:
        import pyautogui  # noqa: F401
    except Exception as exc:
        raise RuntimeError("缺少 pyautogui 依赖") from exc


def click_at(x: int, y: int, double: bool = False) -> None:
    _ensure_deps()
    import pyautogui

    if double:
        pyautogui.doubleClick(x, y)
    else:
        pyautogui.click(x, y)


def click_with_template(
    template_path: str,
    threshold: float,
    timeout: float,
    double: bool = False,
) -> bool:
    found = vision.wait_for_template(template_path, threshold, timeout, appear=True)
    if not found:
        return False
    location = vision.find_template(template_path, threshold)
    if not location:
        return False
    x, y, _ = location
    click_at(x, y, double=double)
    return True


def run_command(
    cmd: str,
    cwd: str | None = None,
    timeout: float | None = None,
) -> tuple[int, str, str, float]:
    if not cmd:
        raise RuntimeError("脚本命令为空")
    start = time.time()
    try:
        completed = subprocess.run(
            cmd,
            shell=True,
            cwd=cwd or None,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"脚本超时 {timeout}s") from exc
    duration = time.time() - start
    return completed.returncode, completed.stdout or "", completed.stderr or "", duration


def output_matches(
    output: str,
    keyword: str,
    mode: str = "keyword",
    ignore_case: bool = True,
) -> bool:
    if mode == "regex":
        flags = re.IGNORECASE if ignore_case else 0
        return re.search(keyword, output, flags=flags) is not None
    if ignore_case:
        return keyword.lower() in output.lower()
    return keyword in output
