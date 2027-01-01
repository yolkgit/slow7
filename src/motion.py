"""본문용 모션그래픽(움직이는 WebP) 생성.

스톡 사진(Pexels) 대신 글 자체의 내용으로 그림을 만든다.
  - 글에 숫자 표가 있으면 → 막대가 자라나는 차트
  - 없으면 → 소제목이 하나씩 나타나는 요점 카드
아래쪽에는 달리는 사람이 트랙을 따라 움직인다.

숫자와 문구는 전부 글 본문(content_html)에서 뽑는다. 새로 지어내는 값은 없다.
출력: 800x450 움직이는 WebP (반복 재생).
"""
from __future__ import annotations

import html as _html
import math
import re
from pathlib import Path

from PIL import Image, ImageDraw

from .card_generator import _load_font

W, H = 800, 450
BG = (12, 14, 18)
FG = (245, 247, 250)
MUTED = (150, 158, 170)
ACCENT = (200, 255, 60)   # 슬로우7 라임
TRACK = (52, 58, 68)

GROW_FRAMES = 26      # 내용이 나타나는 구간
HOLD_FRAMES = 14      # 다 나온 뒤 달리는 사람만 움직이는 구간
FRAME_MS = 90

_TAG = re.compile(r"<[^>]+>")
_NUM = re.compile(r"-?\d+(?:[.,]\d+)?")


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(_TAG.sub("", fragment))).strip()


# ---------- 본문에서 그릴 내용 뽑기 ----------

def _first_number(s: str) -> float | None:
    m = _NUM.search(s.replace(",", ""))
    return float(m.group(0)) if m else None


def extract_bars(content_html: str) -> dict | None:
    """첫 번째 '숫자 열이 있는 표'를 막대 차트 자료로 바꾼다."""
    for table in re.findall(r"<table[\s\S]*?</table>", content_html):
        rows = []
        for tr in re.findall(r"<tr[\s\S]*?</tr>", table):
            cells = [_text(c) for c in re.findall(r"<t[hd][^>]*>([\s\S]*?)</t[hd]>", tr)]
            if cells:
                rows.append(cells)
        if len(rows) < 3:
            continue
        head, body = rows[0], rows[1:]
        ncol = len(head)
        body = [r for r in body if len(r) == ncol][:5]
        if len(body) < 2 or ncol < 2:
            continue
        for col in range(1, ncol):
            cells = [r[col] for r in body]
            nums = [_first_number(c) for c in cells]
            if any(n is None or n < 0 for n in nums):
                continue
            if any(len(c) > 18 for c in cells) or any(len(r[0]) > 16 for r in body):
                continue
            if max(nums) <= 0 or len(set(nums)) < 2:
                continue
            return {
                "kind": "bars",
                "caption": f"{head[0]}별 {head[col]}",
                "items": [(r[0], cells[i], nums[i]) for i, r in enumerate(body)],
            }
    return None


_SKIP_H2 = ("참고 자료", "함께 읽으면", "체크리스트", "마무리", "정리하며")


def extract_points(content_html: str) -> dict | None:
    """소제목(h2)을 요점으로 쓴다."""
    heads = [_text(h) for h in re.findall(r"<h2[^>]*>([\s\S]*?)</h2>", content_html)]
    heads = [h for h in heads if h and not any(s in h for s in _SKIP_H2)][:5]
    if len(heads) < 2:
        return None
    return {"kind": "points", "caption": "이 글에서 다루는 것", "items": heads}


def build_spec(title: str, content_html: str) -> dict | None:
    spec = extract_bars(content_html) or extract_points(content_html)
    if spec:
        spec["title"] = _text(title)
    return spec


# ---------- 그리기 ----------

def _fit(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def _runner(draw: ImageDraw.ImageDraw, x: float, ground: float, phase: float) -> None:
    """막대 사람. 느린 조깅처럼 보폭은 짧게, 위아래 움직임은 작게."""
    bob = abs(math.sin(phase)) * 3
    hip = (x, ground - 26 - bob)
    neck = (x + 3, ground - 50 - bob)
    draw.ellipse([neck[0] - 7, neck[1] - 16, neck[0] + 7, neck[1] - 2], fill=ACCENT)
    draw.line([hip, neck], fill=ACCENT, width=4)
    for sign in (1, -1):
        a = math.sin(phase) * 0.55 * sign
        knee = (hip[0] + math.sin(a) * 13, hip[1] + math.cos(a) * 13)
        lift = max(0.0, -math.sin(phase) * sign) * 6
        foot = (knee[0] + math.sin(a - 0.5) * 13, min(ground, knee[1] + math.cos(a - 0.5) * 13 - lift))
        draw.line([hip, knee, foot], fill=ACCENT, width=4, joint="curve")
        s = (neck[0] - 1, neck[1] + 5)
        hand = (s[0] - math.sin(a) * 11, s[1] + 11)
        draw.line([s, hand], fill=ACCENT, width=3)


def _frame(spec: dict, i: int, total: int, fonts: dict) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    grow = i / (GROW_FRAMES - 1) if i < GROW_FRAMES else 1.0

    d.text((40, 30), _fit(d, spec["title"], fonts["title"], W - 80), font=fonts["title"], fill=FG)
    d.text((40, 74), _fit(d, spec["caption"], fonts["small"], W - 80), font=fonts["small"], fill=ACCENT)

    top, bottom = 120, 350
    items = spec["items"]
    n = len(items)
    row_h = (bottom - top) / n

    if spec["kind"] == "bars":
        vmax = max(v for _, _, v in items)
        label_w = 170
        bar_x = 40 + label_w + 12
        bar_max = W - bar_x - 170
        for k, (label, shown, v) in enumerate(items):
            y = top + row_h * k + row_h / 2
            t = _ease(grow * 1.35 - k * 0.12)
            d.text((40, y - 13), _fit(d, label, fonts["body"], label_w), font=fonts["body"], fill=FG)
            bh = min(26, row_h * 0.5)
            d.rounded_rectangle([bar_x, y - bh / 2, bar_x + bar_max, y + bh / 2], radius=6, fill=TRACK)
            w = bar_max * (v / vmax) * t
            if w > 6:
                d.rounded_rectangle([bar_x, y - bh / 2, bar_x + w, y + bh / 2], radius=6, fill=ACCENT)
            if t > 0.85:
                d.text((bar_x + bar_max + 12, y - 13), _fit(d, shown, fonts["body"], 150), font=fonts["body"], fill=FG)
    else:
        for k, label in enumerate(items):
            y = top + row_h * k + row_h / 2
            t = _ease(grow * 1.5 - k * 0.2)
            if t <= 0:
                continue
            x = 40 + (1 - t) * 40
            color = tuple(int(BG[c] + (FG[c] - BG[c]) * t) for c in range(3))
            d.ellipse([x, y - 13, x + 26, y + 13], outline=ACCENT, width=3)
            d.text((x + 8, y - 12), str(k + 1), font=fonts["small"], fill=ACCENT)
            d.text((x + 42, y - 14), _fit(d, label, fonts["body"], W - 130), font=fonts["body"], fill=color)

    ground = 410
    d.line([40, ground + 2, W - 40, ground + 2], fill=TRACK, width=3)
    for k in range(9):
        x = 40 + (W - 80) * k / 8
        d.line([x, ground + 2, x, ground + 9], fill=TRACK, width=2)
    p = i / total
    _runner(d, 50 + (W - 100) * p, ground, p * math.pi * 2 * 9)
    d.text((W - 40 - d.textlength("슬로우7", font=fonts["small"]), ground + 14), "슬로우7", font=fonts["small"], fill=MUTED)
    return img


def render(spec: dict, out_path: Path) -> Path:
    fonts = {"title": _load_font(30), "body": _load_font(22), "small": _load_font(18)}
    total = GROW_FRAMES + HOLD_FRAMES
    frames = [_frame(spec, i, total, fonts) for i in range(total)]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        out_path, format="WEBP", save_all=True, append_images=frames[1:],
        duration=FRAME_MS, loop=0, quality=72, method=4,
    )
    return out_path


def figure_html(src: str, alt: str) -> str:
    alt = _html.escape(alt, quote=True)
    return (
        f'<figure class="slow7-motion"><img src="{src}" alt="{alt}" width="{W}" height="{H}" '
        f'loading="lazy" style="max-width:100%;height:auto;border-radius:8px;"></figure>'
    )


def alt_text(spec: dict) -> str:
    if spec["kind"] == "bars":
        body = ", ".join(f"{label} {shown}" for label, shown, _ in spec["items"])
    else:
        body = ", ".join(spec["items"])
    return f"{spec['title']} — {spec['caption']}: {body}"[:300]


def make_for_post(title: str, content_html: str, out_path: Path) -> tuple[Path, str] | None:
    """글 내용으로 모션그래픽을 만든다. 그릴 내용이 없으면 None."""
    spec = build_spec(title, content_html)
    if not spec:
        return None
    return render(spec, out_path), alt_text(spec)
