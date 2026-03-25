# -*- coding: utf-8 -*-
import os
import math
from PIL import Image, ImageDraw, ImageFont

base_dir = r"D:\AI_Project\Auto_click\app\assets"
os.makedirs(base_dir, exist_ok=True)

W, H = 700, 400
BG = (226, 232, 240)
PANEL = (248, 250, 252)
PANEL_BORDER = (203, 213, 225)
CANVAS = (255, 255, 255)
LINE_BLUE = (37, 99, 235)
TEXT = (30, 41, 59)
SUB = (100, 116, 139)
GREEN = (34, 197, 94)
RED = (239, 68, 68)

try:
    font = ImageFont.truetype("arial.ttf", 14)
    font_b = ImageFont.truetype("arial.ttf", 16)
except Exception:
    font = ImageFont.load_default()
    font_b = ImageFont.load_default()


def ease(t):
    return 0.5 - 0.5 * math.cos(math.pi * t)


def lerp(a, b, t):
    return a + (b - a) * t


def jitter(t, amp=1.2):
    return math.sin(t * 6.3) * amp, math.cos(t * 5.1) * amp


def draw_layout(draw):
    draw.rectangle((0, 0, W, H), fill=BG)
    draw.rounded_rectangle((10, 10, 210, 390), 10, fill=PANEL, outline=PANEL_BORDER)
    draw.text((20, 16), "Controls", fill=TEXT, font=font_b)
    draw.rounded_rectangle((20, 46, 200, 160), 8, fill=CANVAS, outline=PANEL_BORDER)
    draw.text((26, 50), "Node Pool", fill=SUB, font=font)
    draw.rounded_rectangle((20, 170, 200, 214), 8, fill=CANVAS, outline=PANEL_BORDER)
    draw.text((26, 174), "Line Pool", fill=SUB, font=font)
    draw.rounded_rectangle((20, 224, 200, 370), 8, fill=CANVAS, outline=PANEL_BORDER)
    draw.text((26, 228), "Properties", fill=SUB, font=font)
    draw.rounded_rectangle((220, 10, 690, 310), 10, fill=CANVAS, outline=PANEL_BORDER)
    draw.text((230, 16), "Flow Canvas", fill=TEXT, font=font_b)
    draw.rounded_rectangle((220, 320, 690, 390), 10, fill=PANEL, outline=PANEL_BORDER)
    draw.text((230, 326), "Hints / Logs", fill=SUB, font=font)


def draw_node(draw, cx, cy, label, fill=(255, 255, 255), outline=(148, 163, 184), selected=False):
    w, h = 110, 40
    x0, y0 = cx - w // 2, cy - h // 2
    x1, y1 = cx + w // 2, cy + h // 2
    draw.rounded_rectangle((x0+2, y0+2, x1+2, y1+2), 8, fill=(0, 0, 0, 20))
    draw.rounded_rectangle((x0, y0, x1, y1), 8, fill=fill, outline=outline)
    if selected:
        draw.rounded_rectangle((x0-4, y0-4, x1+4, y1+4), 10, outline=LINE_BLUE, width=2)
        draw.rounded_rectangle((x0-6, y0-6, x1+6, y1+6), 12, outline=(59, 130, 246, 120), width=2)
    try:
        tw = draw.textlength(label, font=font)
    except Exception:
        tw = len(label) * 7
    draw.text((cx - tw / 2, cy - 8), label, fill=TEXT, font=font)


def draw_cursor(img, x, y, pressed=False):
    d = ImageDraw.Draw(img)
    pts = [(x, y), (x + 12, y + 6), (x + 6, y + 12)]
    d.polygon(pts, fill=(30, 41, 59))
    if pressed:
        d.ellipse((x-6, y-6, x+10, y+10), outline=LINE_BLUE, width=2)


def draw_click_ripple(draw, x, y, frame, total=10):
    t = frame / max(1, total-1)
    r = lerp(6, 26, t)
    alpha = int(120 * (1 - t))
    col = (59, 130, 246, alpha)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dl = ImageDraw.Draw(layer)
    dl.ellipse((x-r, y-r, x+r, y+r), outline=col, width=2)
    draw.bitmap((0, 0), layer, fill=None)


def make_node_pool_demo(path):
    frames = []
    total = 52
    for i in range(total):
        img = Image.new("RGBA", (W, H), BG)
        d = ImageDraw.Draw(img)
        draw_layout(d)
        draw_node(d, 110, 86, "Start")
        draw_node(d, 110, 132, "Click")
        draw_node(d, 340, 140, "Start", selected=(i>=18 and i<26))
        draw_node(d, 520, 140, "Click", selected=(i>=40 and i<48))

        if i < 26:
            t = ease(min(i, 23) / 23)
            sx, sy = 110, 86
            ex, ey = 340, 140
            mx = lerp(sx, ex, t)
            my = lerp(sy, ey, t)
            jx, jy = jitter(i / 10.0)
            draw_node(d, mx, my, "Start", fill=(239, 246, 255), outline=LINE_BLUE)
            draw_cursor(img, mx + 18 + jx, my + 10 + jy, pressed=True)
            if 16 <= i <= 25:
                draw_click_ripple(d, ex, ey, i-16)
        else:
            t = ease((i - 26) / 25)
            sx, sy = 110, 132
            ex, ey = 520, 140
            mx = lerp(sx, ex, t)
            my = lerp(sy, ey, t)
            jx, jy = jitter(i / 12.0)
            draw_node(d, mx, my, "Click", fill=(239, 246, 255), outline=LINE_BLUE)
            draw_cursor(img, mx + 18 + jx, my + 10 + jy, pressed=True)
            if 40 <= i <= 49:
                draw_click_ripple(d, ex, ey, i-40)

        d.text((250, 340), "Drag nodes from pool to canvas", fill=SUB, font=font)
        frames.append(img.convert("RGB"))
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=80, loop=0)


def make_line_pool_demo(path):
    frames = []
    total = 60
    for i in range(total):
        img = Image.new("RGBA", (W, H), BG)
        d = ImageDraw.Draw(img)
        draw_layout(d)
        d.rounded_rectangle((30, 178, 70, 206), 6, outline=PANEL_BORDER)
        d.rounded_rectangle((80, 178, 120, 206), 6, outline=PANEL_BORDER)
        d.rounded_rectangle((130, 178, 170, 206), 6, outline=PANEL_BORDER)
        d.text((38, 184), "N", fill=SUB, font=font)
        d.text((88, 184), "T", fill=SUB, font=font)
        d.text((138, 184), "F", fill=SUB, font=font)

        draw_node(d, 360, 140, "Decision", selected=(i>=26 and i<34))
        draw_node(d, 540, 140, "Click", selected=(i>=34 and i<42))

        if i < 18:
            d.rounded_rectangle((80, 178, 120, 206), 6, outline=GREEN, width=2)
            jx, jy = jitter(i / 9.0)
            draw_cursor(img, 100 + jx, 175 + jy, pressed=True)
            if i >= 8:
                draw_click_ripple(d, 100, 192, i-8)
            d.text((250, 340), "Select line type: True", fill=SUB, font=font)
        elif i < 42:
            t = ease((i - 18) / 23)
            sx, sy = 360, 140
            ex, ey = 540, 140
            mx = lerp(sx+55, ex-55, t)
            my = lerp(sy, ey, t)
            d.line((sx + 55, sy, mx, my), fill=GREEN, width=3)
            d.polygon([(mx, my), (mx-8, my-5), (mx-8, my+5)], fill=GREEN)
            jx, jy = jitter(i / 11.0)
            draw_cursor(img, mx + 14 + jx, my - 8 + jy, pressed=True)
            d.text((250, 340), "Connect: source -> target", fill=SUB, font=font)
        else:
            d.line((415, 140, 485, 140), fill=GREEN, width=3)
            d.polygon([(485, 140), (477, 135), (477, 145)], fill=GREEN)
            jx, jy = jitter(i / 10.0)
            draw_cursor(img, 500 + jx, 210 + jy, pressed=False)
            d.text((250, 340), "True line connected", fill=SUB, font=font)

        frames.append(img.convert("RGB"))
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=80, loop=0)


make_node_pool_demo(os.path.join(base_dir, "node_pool_demo.gif"))
make_line_pool_demo(os.path.join(base_dir, "line_pool_demo.gif"))
print("GIFs created in", base_dir)
