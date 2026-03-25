from __future__ import annotations

import time
from typing import Optional, Tuple


def _ensure_deps():
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        from PIL import ImageGrab  # noqa: F401
    except Exception as exc:
        raise RuntimeError(
            "缺少依赖，请先安装 requirements.txt 中的库"
        ) from exc


def capture_screen() -> "object":
    _ensure_deps()
    from PIL import ImageGrab

    return ImageGrab.grab(all_screens=True)


def find_template(
    template_path: str,
    threshold: float = 0.8,
) -> Optional[Tuple[int, int, float]]:
    _ensure_deps()
    import cv2
    import numpy as np

    if not template_path:
        return None

    screen = capture_screen()
    screen_bgr = cv2.cvtColor(np.array(screen), cv2.COLOR_RGB2BGR)
    template = cv2.imread(template_path)
    if template is None:
        return None

    res = cv2.matchTemplate(screen_bgr, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    if max_val < threshold:
        return None
    h, w = template.shape[:2]
    center_x = max_loc[0] + w // 2
    center_y = max_loc[1] + h // 2
    return center_x, center_y, max_val


def wait_for_template(
    template_path: str,
    threshold: float,
    timeout: float,
    appear: bool = True,
    poll_interval: float = 0.5,
) -> bool:
    start = time.time()
    while time.time() - start <= timeout:
        found = find_template(template_path, threshold)
        if appear and found:
            return True
        if not appear and not found:
            return True
        time.sleep(poll_interval)
    return False
