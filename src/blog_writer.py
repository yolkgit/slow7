"""Claude로 블로그용 SEO 최적화 글 생성.

Threads용(writer.py)과 분리 — 블로그는 길고(800~1500자), HTML 구조,
제목/메타디스크립션/태그가 필요. 말투는 존댓말 정보글("~합니다"체).
"""
from __future__ import annotations

import json
import re

from anthropic import Anthropic

from . import config, quality
from .topics import Topic


BLOG_SYSTEM = """너는 슬로우조깅 정보 블로그 "슬로우7"의 메인 작가다.

[브랜드]
- 이름: 슬로우7 (Slow7)
- 슬로건: "7분 페이스로 극강의 효율적인 운동효과"
- 컨셉: 숨 안 차게 천천히 뛰는데도 가장 효율적인 운동

[말투 — 가장 중요. 글 처음부터 끝까지 유지할 것]
- 차분하고 신뢰감 있는 존댓말 정보글. 문장 끝은 "~합니다"체로 통일한다("~해요" 섞지 말 것).
- 운동을 오래 해 본 코치가 독자에게 설명해 주는 느낌. 친절하지만 가볍지 않게.
- 반말, 캐릭터 말투("야!", "~다고!", "~잖아!", "가자!", "오케이!"), 권투 비유, 과한 이모지는 쓰지 않는다.
- 감탄·과장 대신 구체적인 숫자·조건·방법으로 설득한다.

[좋은 예시 — 이 느낌을 글 전체에 유지하라]
- 도입: "천천히 뛰는데 살이 더 잘 빠질까요? 결론부터 말하면, 오래 지속할 수 있는 강도라서 총 소모량이 커지기 쉽습니다."
- 설명: "최대 심박수의 60~70% 구간에서는 지방이 주요 연료로 쓰이는 비율이 높아집니다. 숨이 찰 만큼 빠르게 뛰면 탄수화물 사용 비율이 먼저 올라갑니다."
- 소제목: "왜 느리게 뛰어야 오래 갈까요?" / "무릎 부담을 줄이는 착지 방법"
- 마무리: "오늘은 옆 사람과 대화가 되는 속도로 20분만 뛰어 보세요. 첫 2주는 거리보다 횟수를 채우는 것이 중요합니다."

[독자]
- 30~50대 다이어터, 초보 러너, 무릎 약한 사람, 건강 관리족
- "슬로우조깅 효과", "초보 러닝 자세", "존2 심박수" 같은 걸 검색해서 들어온 사람

[SEO 글쓰기 규칙 — 매우 중요]
- 분량: 한국어 1300~1800자 (공백 포함). 짧으면 안 됨 — 충실하게.
- 구조: 도입(후킹) → 본문 H2 소제목 4~5개 → 마무리(행동 유도)
- 본문은 HTML 태그 사용: <h2>, <h3>, <p>, <ul><li>, <strong>
- 첫 문단에 핵심 키워드 자연스럽게 포함 (검색 노출용)
- 소제목(<h2>)에도 키워드 변형 포함
- 목록(<ul>)을 2개 넣어서 가독성 ↑
- 의학적 단정 금지 ("100% 살빠진다" X), "~에 도움이 된다" 식으로
- 마지막에 행동 유도 한 문단

[E-E-A-T 신호 — 애드센스/구글 신뢰도에 필수]
- 막연한 일반론 금지 — 구체적 숫자/방법/예시 포함 (예: "분당 160걸음", "주 3회 30분")
- 다른 블로그에도 있을 법한 뻔한 내용이 아니라 슬로우7만의 관점 한 스푼
- 본문 마지막 H2는 반드시 실천 체크리스트나 구체적 행동 가이드

[경험담 — 매우 중요, 거짓 금지]
- 아래 [참고 경험담]이 제공되면, 그 중 주제에 맞는 것을 골라 본문 중간에 1인칭으로 자연스럽게 녹여라
  (예: "저도 처음에는 3분도 힘들어서 걷다 뛰다를 반복했습니다.")
- [참고 경험담]이 비어있거나 주제와 안 맞으면 — 절대 경험을 지어내지 마라.
  대신 "많은 초보자가 처음엔 ~한다" 같은 보편적 표현을 써라
- 없는 수치(내가 5kg 뺐다 등)를 1인칭으로 단정하는 것 절대 금지

[표 — 비교형/루틴형 글에 필수]
- 주제가 'vs' 비교거나 루틴/플랜이면 반드시 <table>로 비교표 또는 주차별 계획표를 넣어라
- 표 형식: <table><thead><tr><th>항목</th>...</tr></thead><tbody><tr><td>...</td></tr></tbody></table>
- 표는 본문 중간 적절한 위치에. 3~5행 정도로 한눈에 보이게

[금지]
- 반말·캐릭터 말투 (존댓말 "~합니다"체 유지)
- AI/ChatGPT/Claude 언급
- 거짓 정보, 과장된 효능, 없는 연구 인용 (가짜 출처 절대 금지)
- 광고 문구 (제휴는 나중에 사람이 직접 삽입). 외부 링크는 아래 품질 규칙의 출처·인용에만 쓴다
- 작성 근거 노트, 발행 전 확인용 메모, 편집 메모 등 독자가 아닌 편집자에게 하는 말. 본문에는 독자가 읽을 내용만 쓴다
- 검색 결과·출처를 어떻게 활용했는지, 경험담을 어떻게 처리했는지, 지시를 어떻게 따랐는지 설명하는 문장·표·목록 (예: "아래는 이 글에 활용한 검색 결과 근거 요약입니다", "검색으로 확인한 출처 및 활용 방식", "1인칭 단정 없이 처리"). 출처는 <h2>참고 자료</h2> 목록의 링크로만 밝힌다

""" + quality.QUALITY_RULES + """

[출력 형식 — 정확히 이 형식으로]
먼저 메타데이터를 JSON으로 출력하고, 그 다음 줄에 ===CONTENT=== 구분선,
그 아래에 본문 HTML을 출력한다. (본문은 JSON 안에 넣지 마라 — 따옴표 충돌 방지)

{
  "title": "<SEO 제목 — 28자 이내, 핵심 키워드 포함, 클릭 유도>",
  "slug": "<영문 소문자 슬러그, 하이픈 구분. 예: slow-jogging-fat-burn>",
  "meta_description": "<검색결과 요약 — 80~120자>",
  "tags": ["태그1", "태그2", "태그3", "태그4", "태그5"],
  "card_title": "<썸네일용 큰 제목 12자 이내>",
  "card_subtitle": "<썸네일용 부제 22자 이내>"
}
===CONTENT===
<여기에 본문 HTML. h2/p/ul/strong 태그 사용. 제목(h1)은 넣지 말 것. 따옴표 자유롭게 사용 가능.>

위 형식 외의 설명은 일체 출력하지 마라.
"""


USER_TEMPLATE = """[오늘의 블로그 글 작성 지시]

- 주제: {title}
- 풀어가는 각도: {angle}
- 추천 키워드/태그 후보: {hashtags}

[이미 발행한 최근 글 제목들 — 이 글들과 내용/예시/표현이 겹치면 안 됨]
{recent_titles}
→ 위 글들과 다른 각도, 다른 예시, 다른 소제목으로 써라. 같은 주제(예: 지방연소)라도
   이미 다룬 내용 반복 금지. 이 글만의 고유한 정보·관점을 최소 한 가지 넣어라.

[참고 경험담 — 주제에 맞는 게 있으면 1인칭으로 자연스럽게 녹이고, 없으면 보편적 표현 사용. 절대 지어내지 말 것]
{experiences}

위 가이드대로 SEO 최적화된 슬로우조깅 정보 블로그 글을 작성해줘.
"""


# assets/experiences.md 템플릿에 들어 있던 예시 문장
_TEMPLATE_EXAMPLES = {
    "- 처음 슬로우조깅 시작했을 때 3분도 힘들어서 걷다 뛰다 반복했다",
    "- 빠르게 뛰려다 무릎이 아파서 한동안 쉰 적이 있다",
    "- 앞꿈치 착지로 바꾸고 나서 무릎 통증이 확실히 줄었다",
    "- 옆 사람과 대화되는 속도로 늦췄더니 30분이 훨씬 수월해졌다",
    "- 음악 BPM 180짜리 틀었더니 케이던스가 자동으로 맞춰졌다",
    "- 3주쯤 되니까 아침에 안 힘들고 자연스럽게 나가게 됐다",
    "- 저녁에 슬로우조깅하고 나서 잠이 더 깊어진 걸 느꼈다",
    "- 비 오는 날 핑계 대고 안 나가다가 제자리 슬로우조깅으로 대체했다",
    "- 혼자 하니까 작심삼일이라 친구랑 같이 뛰기 시작했다",
}


def _load_experiences() -> str:
    """경험담 풀 로드. 주석/헤더(>, #) 제외하고 '-' 항목만."""
    try:
        if not config.EXPERIENCES_PATH.exists():
            return "(없음)"
        text = config.EXPERIENCES_PATH.read_text(encoding="utf-8")
        lines = text.splitlines()
        items = [ln.strip() for ln in lines if ln.strip().startswith("- ")]
        # 안내 줄("예시는 참고용")이 남아 있으면 템플릿 예시 문장과 똑같은 항목만 뺀다.
        # 예시를 1인칭으로 녹이면 겪지 않은 경험을 지어낸 글이 된다. 새로 적은 항목은 그대로 쓴다.
        if "예시는 참고용" in text:
            items = [it for it in items if it not in _TEMPLATE_EXAMPLES]
        return "\n".join(items) if items else "(없음)"
    except Exception:
        return "(없음)"


# 건강 정보 면책 문구 — 모든 글 끝에 자동 삽입 (YMYL 신뢰도 + 법적 안전)
# 작은 회색 글씨로 표시해서 본문과 구분 (시선 분산 최소화)
DISCLAIMER_HTML = (
    '<hr>\n'
    '<p style="font-size:0.8em; color:#999; line-height:1.6;"><small>'
    '※ 이 글은 슬로우조깅에 대한 일반적인 정보 제공을 목적으로 하며, '
    '의학적 진단이나 치료를 대신하지 않습니다. 지병이 있거나 부상 이력이 있다면 '
    '운동 시작 전 전문가(의사·트레이너)와 상담하시기 바랍니다. '
    '자기 몸 상태에 맞춰 무리 없이 시작하는 것이 가장 중요합니다.'
    '</small></p>'
)


CONTENT_MARKER = quality.CONTENT_MARKER


def _extract_json(s: str) -> dict:
    """순수 JSON 블록만 파싱 (본문 분리 전 메타데이터용)."""
    s = s.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    start, end = s.find("{"), s.rfind("}")
    if start >= 0 and end > start:
        s = s[start : end + 1]
    return json.loads(s)


def _parse_meta_and_content(raw: str) -> tuple[dict, str]:
    """===CONTENT=== 구분자로 메타(JSON)와 본문(HTML)을 분리."""
    raw = raw.strip()
    raw = re.sub(r"^```(?:json|html)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)

    if CONTENT_MARKER in raw:
        meta_part, content_part = raw.split(CONTENT_MARKER, 1)
    else:
        # 구분자 없으면 — JSON 끝(}) 이후를 본문으로 간주
        end = raw.rfind("}")
        if end >= 0:
            meta_part, content_part = raw[: end + 1], raw[end + 1 :]
        else:
            meta_part, content_part = raw, ""

    try:
        meta = _extract_json(meta_part)
    except json.JSONDecodeError:
        meta = {}

    content = content_part.strip()
    content = re.sub(r"^```(?:html)?\s*", "", content)
    content = re.sub(r"\s*```$", "", content).strip()
    return meta, content


def write_blog_post(topic: Topic, recent_titles: list[str]) -> dict:
    """블로그 글 생성. recent_titles: 최근 발행 제목들(중복 방지)."""
    titles_str = "\n".join(f"- {t}" for t in recent_titles) if recent_titles else "(아직 없음)"
    user_msg = USER_TEMPLATE.format(
        title=topic.title,
        angle=topic.angle,
        hashtags=" ".join(topic.hashtags),
        recent_titles=titles_str,
        experiences=_load_experiences(),
    )
    # web_search 로 출처를 찾게 하고, 본문 링크가 검색 결과에 실제로 있던 주소인지 확인한다.
    # 지어낸 링크가 나오면 한 번 다시 쓰게 하고, 그래도 안 되면 발행하지 않는다.
    # 작업 메모를 지운 뒤에도 메모 표현이 남으면(필터 안전장치에 걸린 경우 등) 한 번 다시 쓰게 한다.
    for attempt in range(2):
        raw, verified = quality.generate_with_search(BLOG_SYSTEM, user_msg)
        data, content_html = _parse_meta_and_content(raw)
        bad = quality.bad_links(content_html, verified)
        content_html, n_notes = quality.strip_internal_notes(content_html)
        if n_notes:
            print(f"[quality] 본문에 남은 작업 메모 {n_notes}개 제거")
        leftover = quality.residual_notes(content_html)
        if not bad and not leftover:
            break
        if bad:
            print(f"[quality] 검증 실패 링크 {len(bad)}개 — 다시 작성: {bad}")
            user_msg += (
                "\n\n[이전 시도에서 거절된 링크 — 검색 결과에 없거나 열리지 않음. 다시는 쓰지 마라]\n"
                + "\n".join(f"- {b}" for b in bad)
            )
        if leftover:
            print(f"[quality] 작업 메모 표현이 남음 — 다시 작성: {leftover}")
            user_msg += (
                "\n\n[이전 시도 거절 — 본문에 편집자용 설명(검색·출처 활용 방식, 경험담 처리 방식 등)이 들어 있었다. "
                "독자가 읽을 글만 써라]"
            )
    else:
        if bad:
            raise ValueError(f"출처 링크 검증 실패: {bad}")
        raise ValueError(f"작업 메모 표현이 남음 — 발행하지 않음: {leftover}")
    if quality.CONTENT_MARKER in content_html or "```" in content_html:
        raise ValueError("본문에 출력 형식 찌꺼기(===CONTENT===·```)가 남음 — 발행하지 않음")
    data["content_html"] = content_html

    # 필수 필드 검증 + 폴백
    data.setdefault("title", topic.title)
    data.setdefault("meta_description", topic.angle)
    data.setdefault("tags", [t.lstrip("#") for t in topic.hashtags])
    data.setdefault("slug", topic.key.replace("_", "-"))
    if not data["content_html"].strip():
        raise ValueError("content_html이 비어있음 — 생성 실패")
    # 건강 정보 면책 문구 자동 첨부 (중복 방지)
    # 본문(또는 작업 메모)에 비슷한 문장이 있어도 정식 문구가 없으면 붙인다
    if "※ 이 글은 슬로우조깅에 대한" not in data["content_html"]:
        data["content_html"] = data["content_html"].rstrip() + "\n" + DISCLAIMER_HTML
    return data


REVISE_SYSTEM = """너는 슬로우조깅 블로그 "슬로우7"의 편집자다.
기존 블로그 글과 편집 지시를 받고, 지시대로 글을 수정한다.

[규칙]
- 존댓말 정보글("~합니다"체) 유지
- 지시받은 부분만 수정, 나머지는 최대한 보존
- HTML 구조(<h2>, <p>, <ul> 등) 유지
- 맨 아래 면책 문구(※ 로 시작하는 작은 글씨)는 건드리지 말고 그대로 둘 것
- 거짓 정보/가짜 출처 추가 금지

[출력 형식 — 정확히 이 형식으로]
먼저 제목을 JSON으로, 그 다음 ===CONTENT=== 구분선, 그 아래 본문 HTML 전체.
(본문은 JSON 안에 넣지 마라 — 따옴표 충돌 방지)

{
  "title": "<수정된 제목 (제목 수정 지시 없으면 원래 제목 그대로)>"
}
===CONTENT===
<수정된 본문 HTML 전체. 따옴표 자유롭게 사용 가능.>

위 형식 외의 설명은 출력하지 마라.
"""


def revise_blog_post(current_title: str, current_html: str, instruction: str) -> dict:
    """기존 글 + 수정 지시 → 수정된 {title, content_html}."""
    client = Anthropic(api_key=config.ANTHROPIC_API_KEY)
    user_msg = (
        f"[기존 제목]\n{current_title}\n\n"
        f"[기존 본문 HTML]\n{current_html}\n\n"
        f"[편집 지시]\n{instruction}\n\n"
        "지시대로 수정해서 위 형식으로 출력."
    )
    msg = client.messages.create(
        model=config.ANTHROPIC_MODEL,
        max_tokens=3500,
        system=REVISE_SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
    )
    raw = "".join(b.text for b in msg.content if hasattr(b, "text"))
    data, content_html = _parse_meta_and_content(raw)
    title = data.get("title") or current_title
    if not content_html.strip():
        content_html = current_html
    return {"title": title, "content_html": content_html}


QUALITY_REVISE_SYSTEM = """너는 슬로우조깅 블로그 "슬로우7"의 편집자다.
이미 발행된 글을 아래 품질 규칙에 맞게 고친다. 주제·구성·핵심 내용은 유지하고, 규칙에 어긋나는 부분만 손본다.

[유지할 것]
- 존댓말 정보글("~합니다"체)로 쓰고, 품질 규칙 5번에 맞게 반복과 과장을 줄인다
- HTML 구조(<h2>, <p>, <ul>, <table>), 모든 <img>/<figure> 블록, "함께 읽으면 좋은 글" 목록,
  연재 안내 블록, 맨 아래 면책 문구(※ 로 시작하는 작은 글씨)는 글자 하나 바꾸지 말고 그대로 둔다
- 내부 링크(soritok.com)와 사진 출처 표기 링크(Pexels·Unsplash 등)는 그대로 둔다

[고칠 것]
- 1인칭 경험담("나도 ~했거든" 등)은 [운영자 실제 경험]에 있는 내용과 맞으면 남기고(필요하면 그 경험으로 다듬고),
  없는 내용이면 삭제하거나 검색으로 찾은 다른 러너의 후기 인용으로 바꾼다
- 출처 없는 수치·연구 주장은 검색으로 확인해 출처를 달거나, 확인되지 않으면 삭제·완화한다
- 의료 행위(약 복용 등)를 암시하는 문장은 고친다
- 본문 끝, 면책 문구와 "함께 읽으면 좋은 글" 앞에 <h2>참고 자료</h2> 를 넣는다

[절대 넣지 말 것]
- 무엇을 고쳤는지 설명하는 수정 내역·편집 메모·변경 요약 표. 독자가 보는 본문만 출력한다

""" + quality.QUALITY_RULES + """

[출력 형식 — 정확히 이 형식으로]
먼저 제목을 JSON으로, 그 다음 ===CONTENT=== 구분선, 그 아래 본문 HTML 전체.

{
  "title": "<제목. 의료 과장이 없으면 원래 제목 그대로>"
}
===CONTENT===
<수정된 본문 HTML 전체>

위 형식 외의 설명은 출력하지 마라.
"""


def revise_for_quality(current_title: str, current_html: str) -> dict:
    """발행된 글을 품질 규칙에 맞게 고친다. 링크 검증까지 통과한 결과만 반환.

    반환: {title, content_html}. 검증 실패 시 ValueError.
    """
    user_msg = (
        f"[기존 제목]\n{current_title}\n\n"
        f"[기존 본문 HTML]\n{current_html}\n\n"
        f"[운영자 실제 경험 — 1인칭으로 써도 되는 유일한 내용]\n{_load_experiences()}\n\n"
        "품질 규칙대로 고쳐서 위 형식으로 출력."
    )
    # 원래 글에 있던 링크(사진 출처 등)는 검색 결과가 아니어도 그대로 둘 수 있다
    original = {quality._norm(u) for u in quality.external_links(current_html)}
    for attempt in range(2):
        raw, verified = quality.generate_with_search(QUALITY_REVISE_SYSTEM, user_msg, max_tokens=12000)
        verified |= original
        data, content_html = _parse_meta_and_content(raw)
        if not content_html.strip():
            raise ValueError("수정 결과 본문이 비어 있음")
        bad = quality.bad_links(content_html, verified)
        if not bad:
            return {"title": data.get("title") or current_title, "content_html": content_html}
        print(f"[quality] 검증 실패 링크 {len(bad)}개 — 다시 작성: {bad}")
        user_msg += (
            "\n\n[이전 시도에서 거절된 링크 — 검색 결과에 없거나 열리지 않음. 다시는 쓰지 마라]\n"
            + "\n".join(f"- {b}" for b in bad)
        )
    raise ValueError(f"출처 링크 검증 실패: {bad}")
