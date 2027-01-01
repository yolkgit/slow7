"""블로그 전면 개편본(overhaul/)을 워드프레스에 반영한다. Anthropic API 는 쓰지 않는다.

하는 일
  1) overhaul/posts/{id}.html 을 해당 글에 덮어쓴다 (첫 줄 <!-- title: … --> 이 새 제목).
     - 스톡 사진 대신 글 내용으로 만든 모션그래픽(움직이는 WebP)을 첫 소제목 아래에 넣는다.
  2) overhaul/merge_map.json 의 "합쳐서 없앨 글"을 비공개(draft)로 돌린다.
     옛 주소는 server/mu-plugins/slow7-merged-redirects.php 가 남긴 글로 301 보낸다
     (플러그인 파일을 워드프레스 컨테이너에 다시 복사해야 적용된다 — overhaul/README.md 참고).
  3) 봇의 내부 링크 목록(review_queue)에서 없앤 글을 빼고, 남긴 글 제목을 새 제목으로 맞춘다.

사용법 (서버의 slow7-bot 폴더에서):
    .venv/bin/python -m scripts.apply_overhaul            # 검사만 (아무것도 바꾸지 않음)
    .venv/bin/python -m scripts.apply_overhaul --apply    # 실제 반영
    .venv/bin/python -m scripts.apply_overhaul --apply --only 540,449   # 일부만
이미 반영한 글(본문에 slow7-overhaul 표시)은 건너뛰므로 여러 번 돌려도 된다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, db, motion, quality, wordpress_client

DIR = config.ROOT / "overhaul"
MARK = "slow7-overhaul:v1"
_TITLE_RE = re.compile(r"^\s*<!--\s*title:\s*(.+?)\s*-->\s*\n", re.S)


def _insert_after_first_h2(content: str, block: str) -> str:
    m = re.search(r"</h2>", content)
    if not m:
        return block + "\n" + content
    return content[: m.end()] + "\n" + block + "\n" + content[m.end():]


def _problems(body: str) -> list[str]:
    out = []
    plain = re.sub(r"<[^>]+>", "", body)
    if len(plain) < 1500:
        out.append(f"본문이 너무 짧음({len(plain)}자)")
    if "의학적 진단이나 치료를 대신하지" not in body:
        out.append("면책 문구 없음")
    if "참고 자료" not in body:
        out.append("참고 자료 없음")
    _, n = quality.strip_internal_notes(body)
    if n:
        out.append(f"작업 메모로 보이는 문단 {n}개")
    if "**" in body or "pexels" in body.lower():
        out.append("마크다운 기호 또는 스톡 사진이 남아 있음")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="워드프레스에 실제 반영")
    ap.add_argument("--only", default="", help="쉼표로 구분한 글 ID만 처리")
    args = ap.parse_args()
    only = {int(x) for x in args.only.split(",") if x.strip()}

    merge_map = {int(k): int(v) for k, v in json.loads((DIR / "merge_map.json").read_text()).items()}
    files = sorted((DIR / "posts").glob("*.html"), key=lambda f: int(f.stem))
    posts = {p["id"]: p for p in wordpress_client.list_posts_raw()}
    print(f"고친 글 {len(files)}편, 합쳐서 없앨 글 {len(merge_map)}편 ({'반영' if args.apply else '검사만'})")
    db.init()

    ok = fail = skip = 0
    updated: set[int] = set()
    for f in files:
        pid = int(f.stem)
        if only and pid not in only:
            continue
        p = posts.get(pid)
        if not p:
            print(f"✗ {pid} 워드프레스에 공개 상태로 없는 글")
            fail += 1
            continue
        if MARK in p["content"]["raw"]:
            print(f"- {pid} 이미 반영됨, 건너뜀")
            updated.add(pid)
            skip += 1
            continue
        text = f.read_text(encoding="utf-8")
        m = _TITLE_RE.match(text)
        if not m:
            print(f"✗ {pid} 제목 줄 없음")
            fail += 1
            continue
        title, body = m.group(1), text[m.end():].rstrip() + "\n"
        problems = _problems(body)
        if problems:
            print(f"✗ {pid} {title}: {problems}")
            fail += 1
            continue
        spec = motion.build_spec(title, body)
        if not args.apply:
            print(f"✓ {pid} 검사 통과 [{spec['kind'] if spec else '그림 없음'}] {title}")
            ok += 1
            continue
        try:
            if spec:
                path = motion.render(spec, config.MEDIA_DIR / f"motion_{pid}.webp")
                alt = motion.alt_text(spec)
                mid = wordpress_client.upload_media(path, alt_text=alt)
                src = wordpress_client.media_url(mid) if mid else ""
                if src:
                    body = _insert_after_first_h2(body, motion.figure_html(src, alt))
                path.unlink(missing_ok=True)
            result = wordpress_client.update_post(pid, title=title, content_html=body)
            db.update_review_content(str(pid), body, title)
            updated.add(pid)
            print(f"✓ {pid} 반영됨 {result.get('link', '')}")
            ok += 1
            time.sleep(1)
        except Exception as e:
            print(f"✗ {pid} 반영 실패: {e}")
            fail += 1

    # 합친 글은 남긴 글이 반영된 뒤에만 내린다 (내용이 사라지는 일이 없게)
    hidden = 0
    for mid, kept in sorted(merge_map.items()):
        if only and kept not in only:
            continue
        if mid not in posts:
            continue  # 이미 비공개
        if kept not in updated:
            print(f"- {mid} → {kept}: 남긴 글이 아직 반영되지 않아 그대로 둠")
            continue
        if args.apply:
            try:
                wordpress_client.update_post(mid, status="draft")
                db.mark_review_status(str(mid), "merged")
                hidden += 1
            except Exception as e:
                print(f"✗ {mid} 비공개 전환 실패: {e}")
                fail += 1
        else:
            print(f"· {mid} → {kept} 로 합쳐짐 (반영 시 비공개 + 301)")

    print(f"\n완료: 성공 {ok}, 실패 {fail}, 건너뜀 {skip}, 비공개 전환 {hidden}")
    return 0 if fail == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
