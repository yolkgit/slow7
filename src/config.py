"""환경 변수 로딩 + 공통 상수."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name, "").strip().lower()
    if not v:
        return default
    return v in ("1", "true", "yes", "y", "on")


THREADS_ACCESS_TOKEN = os.getenv("THREADS_ACCESS_TOKEN", "")
THREADS_USER_ID = os.getenv("THREADS_USER_ID", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
# 블로그 본문 등 품질이 중요한 긴 글 (서버에서 sonnet-4-6 사용 중)
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")
# SNS 홍보글·네이버 요약·답글 같은 짧고 빈번한 글 — 저렴한 모델로 (비용 최적화)
ANTHROPIC_MODEL_LIGHT = os.getenv("ANTHROPIC_MODEL_LIGHT", "claude-haiku-4-5-20251001")

GITHUB_REPO = os.getenv("GITHUB_REPO", "")
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main")

# ===== WordPress =====
WP_SITE_URL = os.getenv("WP_SITE_URL", "").rstrip("/")   # 예: https://slow7.co.kr
WP_USERNAME = os.getenv("WP_USERNAME", "")               # 워드프레스 로그인 아이디
WP_APP_PASSWORD = os.getenv("WP_APP_PASSWORD", "")       # Application Password (공백 포함 가능)
WP_DEFAULT_CATEGORY = os.getenv("WP_DEFAULT_CATEGORY", "슬로우조깅")
WP_POST_STATUS = os.getenv("WP_POST_STATUS", "publish")  # publish | draft

# ===== Telegram (검수 봇) =====
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# ===== Pexels (본문 이미지, 무료) =====
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")

# ===== SNS 크로스포스팅 (블로그 유입용, 자동 게시만) =====
# X (트위터) — developer.x.com 에서 발급
X_API_KEY = os.getenv("X_API_KEY", "")
X_API_SECRET = os.getenv("X_API_SECRET", "")
X_ACCESS_TOKEN = os.getenv("X_ACCESS_TOKEN", "")
X_ACCESS_SECRET = os.getenv("X_ACCESS_SECRET", "")

# 페이스북 페이지 — Graph API
FB_PAGE_ID = os.getenv("FB_PAGE_ID", "")
FB_PAGE_TOKEN = os.getenv("FB_PAGE_TOKEN", "")

# 스레드 (재도전 — 새 계정/앱). 자동 게시만.
THREADS_PROMO_TOKEN = os.getenv("THREADS_PROMO_TOKEN", "")
THREADS_PROMO_USER_ID = os.getenv("THREADS_PROMO_USER_ID", "")

# 인스타그램 비즈니스 — Graph API (이미지 필수)
IG_USER_ID = os.getenv("IG_USER_ID", "")
IG_ACCESS_TOKEN = os.getenv("IG_ACCESS_TOKEN", "")

# 어떤 플랫폼에 크로스포스팅할지 (쉼표구분: x,facebook,threads,instagram)
SNS_PLATFORMS = os.getenv("SNS_PLATFORMS", "")

ATTACH_CARD_IMAGE = _bool("ATTACH_CARD_IMAGE", True)
AUTO_REPLY_ENABLED = _bool("AUTO_REPLY_ENABLED", True)
# 검수 모드: true면 생성 후 draft+텔레그램 알림, 사용자 '발행' 응답 시 공개
REVIEW_MODE = _bool("REVIEW_MODE", True)
# 운영자 실제 기록(사진·한 줄 소감)이 붙어야만 발행 (2027-01 구글 유입 대책: AI 일반 정보글만으로는 순위가 안 난다)
OWNER_RECORD_REQUIRED = _bool("OWNER_RECORD_REQUIRED", True)
# 새 글 생성 최소 간격(일). cron 이 더 자주 돌아도 이 간격 안이면 건너뛴다. 0이면 끔.
MIN_DAYS_BETWEEN_POSTS = int(os.getenv("MIN_DAYS_BETWEEN_POSTS", "7") or 0)
DRY_RUN = _bool("DRY_RUN", False)

BRAND_NAME = "슬로우7"
BRAND_SLOGAN = "7분 페이스로 극강의 효율"
LOGO_PATH = ROOT / "assets" / "logo.png"
EXPERIENCES_PATH = ROOT / "assets" / "experiences.md"
DB_PATH = ROOT / "slow7.db"
MEDIA_DIR = ROOT / "posted_media"


def validate(require_threads: bool = True, require_claude: bool = True) -> list[str]:
    """누락된 환경 변수를 리스트로 반환. 빈 리스트면 OK."""
    missing: list[str] = []
    if require_claude and not ANTHROPIC_API_KEY:
        missing.append("ANTHROPIC_API_KEY")
    if require_threads:
        if not THREADS_ACCESS_TOKEN:
            missing.append("THREADS_ACCESS_TOKEN")
        if not THREADS_USER_ID:
            missing.append("THREADS_USER_ID")
    return missing


def validate_wp(require_claude: bool = True) -> list[str]:
    """워드프레스 발행에 필요한 환경 변수 점검."""
    missing: list[str] = []
    if require_claude and not ANTHROPIC_API_KEY:
        missing.append("ANTHROPIC_API_KEY")
    if not WP_SITE_URL:
        missing.append("WP_SITE_URL")
    if not WP_USERNAME:
        missing.append("WP_USERNAME")
    if not WP_APP_PASSWORD:
        missing.append("WP_APP_PASSWORD")
    return missing
