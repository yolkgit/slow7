"""슬로우7 워드프레스 자동 발행 스크립트.

사용법:
    python -m scripts.publish_blog            # 토픽 자동 선택 후 발행
    python -m scripts.publish_blog m_fat_burn # 특정 토픽 키 지정

흐름:
    1) 최근 안 쓴 토픽 선택 (성과 가중)
    2) Claude로 SEO 블로그 글 생성 (제목/본문HTML/메타/태그)
    3) 카드 썸네일 생성 → 워드프레스에 대표이미지 업로드
    4) 워드프레스에 글 발행
    5) DB에 이력 기록 (중복 방지 + 성과 추적)
"""
from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import blog_writer, card_generator, config, db, motion, topics, wordpress_client


def _insert_before_disclaimer(content_html: str, html_block: str) -> str:
    """면책 문구(<hr>로 시작) 앞에 블록 삽입. 없으면 맨 끝에."""
    idx = content_html.rfind("<hr>")
    if idx >= 0:
        return content_html[:idx] + html_block + "\n" + content_html[idx:]
    return content_html.rstrip() + "\n" + html_block


def _insert_after_first_h2(content_html: str, html_block: str) -> str:
    """첫 번째 </h2> 다음에 블록 삽입 (본문 중간 이미지용)."""
    import re
    m = re.search(r"</h2>", content_html)
    if m:
        pos = m.end()
        return content_html[:pos] + "\n" + html_block + "\n" + content_html[pos:]
    # h2 없으면 첫 문단 뒤
    m = re.search(r"</p>", content_html)
    if m:
        pos = m.end()
        return content_html[:pos] + "\n" + html_block + "\n" + content_html[pos:]
    return html_block + "\n" + content_html


def _build_related_links_html(exclude_wp_id: str | None) -> str:
    """발행된 글 중 최대 4개를 '함께 읽으면 좋은 글'로."""
    links = db.published_blog_links(limit=4, exclude_wp_id=exclude_wp_id)
    if not links:
        return ""
    items = "".join(f'<li><a href="{l["link"]}">{l["title"]}</a></li>' for l in links)
    return f"<h2>함께 읽으면 좋은 글</h2>\n<ul>{items}</ul>"


def _build_series_html(topic) -> str:
    """연재 편이면 진행 상황 + 다음 편 예고 블록.

    '다음 편이 언제 나오는지'를 명시해야 재방문할 이유가 생긴다.
    (월·수·금 발행이므로 다음 발행일을 계산해 함께 적는다)
    """
    pos = topics.series_position(topic.key)
    if not pos:
        return ""
    n, total = pos
    nxt = topics.series_next_of(topic.key)

    head = (
        f'<p style="margin:0 0 8px;font-size:.9rem;color:#8a6a4a">'
        f'📚 <strong>{topics.SERIES_TITLE}</strong> · {n}편 / 총 {total}편</p>'
    )
    if not nxt:
        tail = (
            '<p style="margin:0;font-size:.92rem">이걸로 4주 프로그램은 끝! '
            '여기까지 왔으면 진짜 대단한 거다. 이제 네 페이스로 계속 가면 돼.</p>'
        )
    else:
        from datetime import date, timedelta
        d = date.today()
        for _ in range(1, 8):  # 다음 발행일(월·수·금) 찾기
            d += timedelta(days=1)
            if d.weekday() in (0, 2, 4):
                break
        tail = (
            f'<p style="margin:0;font-size:.92rem">👉 <strong>다음 편</strong> '
            f'({d.month}/{d.day} 발행): {nxt.title.split("] ")[-1]}</p>'
        )
    return (
        '<div style="margin:28px 0;padding:16px 18px;border-radius:12px;'
        'background:#fff3e8;border:1px solid #f3d3b6">' + head + tail + '</div>'
    )


def main(topic_key: str | None = None) -> int:
    missing = config.validate_wp(require_claude=True)
    if missing:
        print(f"환경변수 누락: {missing}")
        return 2

    db.init()

    # 발행 주기 제한 — 양보다 운영자 기록이 들어간 글 한 편이 낫다 (2027-01 결정: 주 1회)
    if not topic_key:
        if config.REVIEW_MODE and db.pending_review_count() > 0:
            print("[blog] 검수(기록 대기) 중인 글이 있어 새 글을 만들지 않음")
            waiting = db.oldest_pending_review()
            try:
                from src import telegram_client
                telegram_client.send_message(
                    f"⏳ 아직 발행 안 된 글이 있어 새 글은 쉬어요.\n<b>{waiting['title']}</b>\n"
                    f"사진이나 \"기록: …\"을 보낸 뒤 <b>발행</b>, 안 쓸 글이면 <b>건너뛰기</b>."
                )
            except Exception as e:
                print(f"[blog] 텔레그램 알림 실패: {e}")
            return 0
        if config.MIN_DAYS_BETWEEN_POSTS > 0:
            gap = time.time() - db.last_blog_post_at()
            if gap < config.MIN_DAYS_BETWEEN_POSTS * 86400:
                print(f"[blog] 마지막 글 생성 후 {gap / 86400:.1f}일 — "
                      f"{config.MIN_DAYS_BETWEEN_POSTS}일이 안 돼 건너뜀")
                return 0

    # 블로그로 이미 쓴 토픽(과 사실상 같은 토픽)은 다시 쓰지 않는다
    exclude = topics.covered_keys(db.blog_topic_keys())

    # 토픽 선택
    if topic_key:
        topic = next((t for t in topics.all_topics() if t.key == topic_key), None)
        if not topic:
            print(f"토픽 키 못 찾음: {topic_key}")
            return 2
        if topic_key in exclude:
            print(f"⚠️  '{topic_key}'는 최근 발행한 토픽이야. 비슷한 글 중복 위험! "
                  f"(그래도 진행 — 내용은 최근 제목과 차별화됨)")
    elif (series_topic := topics.next_series_topic(set(db.recent_topic_keys(limit=1000)))):
        # 연재가 진행 중이면 다음 편을 우선한다.
        # 순서가 어긋나면 "다음 편"을 기다릴 이유가 사라지므로 성과 가중보다 앞선다.
        topic = series_topic
        pos = topics.series_position(topic.key)
        print(f"[blog] 연재 진행: {topics.SERIES_TITLE} {pos[0]}/{pos[1]}편")
    else:
        # 블로그는 slot 구분 없이 전체 풀에서 성과 가중 선택
        import random
        scores = db.topic_scores()
        all_pool = topics.all_topics()
        candidates = [t for t in all_pool if t.key not in exclude]
        if not candidates:
            # 예전엔 여기서 전체 풀로 되돌아가 같은 주제를 다시 썼다 → 중복 글.
            # 새 토픽이 추가될 때까지 발행을 쉬고 알린다.
            msg = "[blog] 쓸 수 있는 새 토픽이 없어 오늘은 발행을 건너뜀 (src/topics.py 에 토픽 추가 필요)"
            print(msg)
            try:
                from src import telegram_client
                telegram_client.send_message(msg)
            except Exception as e:
                print(f"[blog] 텔레그램 알림 실패: {e}")
            return 0

        # 철이 아닌 주제는 뺀다 (12월에 여름 더위 글이 나가면 자동 발행 티가 난다)
        month = datetime.now().month
        seasonal_ok = [t for t in candidates if topics.in_season(t.key, month)]
        candidates = seasonal_ok or candidates

        # 최근 3개 글의 주제군을 피해서 같은 군 연달아 방지
        recent_keys = db.recent_topic_keys(limit=3)
        recent_clusters = {topics.topic_cluster(k) for k in recent_keys}
        fresh = [t for t in candidates if topics.topic_cluster(t.key) not in recent_clusters]
        pool = fresh if fresh else candidates  # 다 걸리면 원래 후보로

        # 제철 주제·요즘 러닝 뉴스에 나오는 주제를 더 자주 고른다
        try:
            from src import trends
            headlines = [i.text for i in trends.news_rss(max_items=30)]
        except Exception as e:
            print(f"[blog] 뉴스 수집 실패(무시): {e}")
            headlines = []
        weights = [
            (scores.get(t.key, 0) + 1.0) * topics.timely_weight(t, month, headlines)
            for t in pool
        ]
        topic = random.choices(pool, weights=weights, k=1)[0]
        print(f"[blog] 후보 {len(pool)}개, 뉴스 제목 {len(headlines)}건 참고")

    level = topics.topic_level(topic)
    print(f"[blog] 토픽: {topic.key} ({topic.title}) [난이도: {level}]")

    # 글 생성 (최근 발행 제목을 줘서 내용 중복 방지)
    recent_titles = db.recent_post_titles(limit=12)
    post = blog_writer.write_blog_post(topic, recent_titles)
    print(f"[blog] 제목: {post['title']}")
    print(f"[blog] 슬러그: {post['slug']}")
    print(f"[blog] 메타: {post['meta_description']}")
    print(f"[blog] 태그: {post['tags']}")

    # 본문 모션그래픽 — 스톡 사진 대신 글의 표·소제목으로 만든 움직이는 그림을 첫 H2 뒤에 삽입
    try:
        made = motion.make_for_post(
            post["title"], post["content_html"],
            config.MEDIA_DIR / f"motion_{int(time.time())}_{topic.key}.webp",
        )
        if made:
            path, alt = made
            img_id = wordpress_client.upload_media(path, alt_text=alt)
            src = wordpress_client.media_url(img_id) if img_id else ""
            if src:
                post["content_html"] = _insert_after_first_h2(
                    post["content_html"], motion.figure_html(src, alt))
                print("[blog] 본문 모션그래픽 삽입")
            try:
                path.unlink(missing_ok=True)
            except Exception:
                pass
        else:
            print("[blog] 그릴 내용(표·소제목)이 없어 모션그래픽 생략")
    except Exception as e:
        print(f"[blog] 모션그래픽 실패(무시): {e}")

    # 연재 진행 상황 + 다음 편 예고 (본문 맨 앞 — 시리즈임을 바로 알려야 한다)
    series_html = _build_series_html(topic)
    if series_html:
        post["content_html"] = series_html + "\n" + post["content_html"]
        print("[blog] 연재 안내 삽입")

    # 내부 링크 (발행된 글 → '함께 읽으면 좋은 글')
    related = _build_related_links_html(exclude_wp_id=None)
    if related:
        post["content_html"] = _insert_before_disclaimer(post["content_html"], related)
        print("[blog] 내부 링크 삽입")

    print(f"[blog] 본문 길이: {len(post['content_html'])}자")

    # 대표 이미지 (카드 썸네일)
    featured_id = None
    if config.ATTACH_CARD_IMAGE:
        try:
            filename = f"{int(time.time())}_{topic.key}.png"
            out_path = config.MEDIA_DIR / filename
            card_generator.generate(
                post.get("card_title") or topic.title,
                post.get("card_subtitle") or topic.angle,
                "evening",  # 블로그는 저녁 톤(과학/정보) 색감 사용
                out_path,
            )
            print(f"[blog] 썸네일 생성: {out_path}")
            mid = wordpress_client.upload_media(out_path, alt_text=post["title"])
            featured_id = mid or None
            print(f"[blog] 대표이미지 media_id={featured_id}")
        except Exception as e:
            print(f"[blog] 썸네일 처리 실패(무시하고 진행): {e}")

    # 검수 모드면 무조건 draft로 생성 (사용자 '발행' 응답 후 공개)
    status = "draft" if config.REVIEW_MODE else config.WP_POST_STATUS

    try:
        result = wordpress_client.create_post(
            title=post["title"],
            content_html=post["content_html"],
            excerpt=post["meta_description"],
            category=level,  # 난이도 카테고리 (초급/중급/고급)
            tags=post["tags"],
            featured_media_id=featured_id,
            slug=post["slug"],
            status=status,
            yoast_metadesc=post["meta_description"],
            yoast_focuskw=(post["tags"][0] if post.get("tags") else None),
        )
    except wordpress_client.WordPressError as e:
        print(f"[blog] ❌ 생성 실패: {e}")
        return 1

    link = result.get("link", "(unknown)")
    wp_id = result.get("id", 0)
    print(f"[blog] ✅ 초안 생성 완료 (status={status}): {link}")

    # DB 기록
    db.record_post(str(wp_id) if wp_id else None, "blog", topic.key, post["title"], link)

    # 검수 모드 — 검수 큐 등록 + 텔레그램 알림
    if config.REVIEW_MODE and wp_id:
        db.add_review(str(wp_id), topic.key, post["title"], link, post["content_html"])
        _notify_telegram(post, link, wp_id)

    return 0


def _strip_html(html: str, limit: int = 400) -> str:
    """HTML 태그 제거하고 미리보기 텍스트 추출."""
    import re
    text = re.sub(r"<[^>]+>", "", html)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit] + ("…" if len(text) > limit else "")


def _notify_telegram(post: dict, link: str, wp_id) -> None:
    """검수 알림 발송."""
    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        print("[blog] 텔레그램 미설정 → 알림 생략 (draft로만 저장됨)")
        return
    try:
        from src import telegram_client
        preview = _strip_html(post["content_html"], 350)
        pending = db.pending_review_count()
        msg = (
            f"📝 <b>새 블로그 초안</b> (대기 {pending}개)\n\n"
            f"<b>{post['title']}</b>\n\n"
            f"{preview}\n\n"
            f"🏷 {' '.join('#'+t for t in post.get('tags', [])[:5])}\n"
            f"🔗 <a href=\"{link}\">미리보기</a>\n\n"
            f"━━━━━━━━━━\n"
            + (f"📸 <b>먼저 운영자 기록을 보내주세요</b> — 러닝앱 캡처나 직접 찍은 사진에 "
               f"한 줄 소감을 설명으로 달아 보내거나, \"기록: 오늘 30분, 심박 125…\"처럼 글로 보내면 "
               f"본문 위쪽에 '운영자 기록'으로 들어가요.\n"
               if config.OWNER_RECORD_REQUIRED else "")
            + f"✅ 좋으면 <b>발행</b> 이라고 답장\n"
            f"✏️ 고칠 게 있으면 수정 내용을 그대로 답장\n"
            f"   (예: \"마지막 문단 더 짧게\", \"제목 더 자극적으로\")"
        )
        telegram_client.send_message(msg)
        print("[blog] 📱 텔레그램 검수 알림 전송 완료")
    except Exception as e:
        print(f"[blog] 텔레그램 알림 실패(무시): {e}")


def _notify_failure(reason: str) -> None:
    """발행이 멈추면 텔레그램으로 알린다. 조용히 끊기면 사람이 알아챌 방법이 없다."""
    import html as _html
    try:
        from src import telegram_client
        telegram_client.send_message(
            f"❌ <b>블로그 자동 발행 실패</b>\n\n<code>{_html.escape(reason[:1500])}</code>"
        )
    except Exception as e:
        print(f"[blog] 실패 알림 전송 실패: {e}")


if __name__ == "__main__":
    import traceback

    arg = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        code = main(arg)
    except Exception as e:
        traceback.print_exc()
        _notify_failure(f"{type(e).__name__}: {e}")
        raise SystemExit(1)
    if code != 0:
        _notify_failure(f"종료 코드 {code} — 서버 logs/blog_*.log 확인 필요")
    raise SystemExit(code)
