"""오늘의 온기(@ongi__today) 훈훈한 소식 카드뉴스 설정값. 비밀 키는 모두 환경변수(GitHub Secrets)에서 읽는다."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "out_ongi")
HISTORY = os.path.join(ROOT, "data", "ongi_history.json")
TEMPLATES = os.path.join(ROOT, "ongi", "templates")

HANDLE = os.environ.get("ONGI_HANDLE", "ongi__today").lstrip("@")
MEDIA_BASE = os.environ.get("ONGI_MEDIA_BASE",
                            "https://raw.githubusercontent.com/koreatradery-max/cardnews/ongi-media/")

IG_USER_ID = os.environ.get("ONGI_IG_USER_ID", "")
IG_TOKEN = "".join(os.environ.get("ONGI_IG_ACCESS_TOKEN", "").split())
IG_HOST = os.environ.get("ONGI_IG_GRAPH_HOST") or ("graph.facebook.com/v21.0" if IG_TOKEN.startswith("EAA") else "graph.instagram.com")

THREADS_TOKEN = "".join(os.environ.get("ONGI_THREADS_ACCESS_TOKEN", "").split())
THREADS_USER_ID = os.environ.get("ONGI_THREADS_USER_ID", "") or "me"
THREADS_HOST = "graph.threads.net/v1.0"
THREADS_TAG = "#오늘의온기"

# 텔레그램: 전용 봇이 없으면 마음 갤러리 봇, 그것도 없으면 기존 Worker 로 보낸다
TG_TOKEN = os.environ.get("ONGI_TG_BOT_TOKEN") or os.environ.get("MAEUM_TG_BOT_TOKEN", "")
TG_CHAT = os.environ.get("ONGI_TG_CHAT_ID") or os.environ.get("MAEUM_TG_CHAT_ID", "")

# 사진: free = 무료 라이선스 비슷한 사진(위키미디어 공용, 기본) / article = 기사 대표 사진 먼저 (저작권 위험, 출처 표기)
PHOTO_MODE = os.environ.get("ONGI_PHOTO", "free")

MAX_AGE_DAYS = 30           # 이보다 오래된 소식은 쓰지 않는다
REPEAT_DAYS = 45            # 이 기간 안에 다룬 소식은 다시 쓰지 않는다
MIN_GAP_MIN = 50            # 직전 게시 후 이 시간(분)이 안 지났으면 건너뜀 (예약·수동 실행 겹침 방지)

HASHTAGS = "#오늘의온기 #훈훈한소식 #따뜻한뉴스 #미담 #감동"

# 훈훈한 소식 검색어 (국내: 한국어 뉴스 검색, 해외: 영어 좋은 소식)
KO_QUERIES = ["기부", "선행", "미담", "의인", "시민 구조", "익명 기부", "감사장 시민", "훈훈", "나눔 실천",
              "장학금 기탁", "폐지 기부", "얼굴 없는 천사", "따뜻한 손길", "생명 구한"]
EN_QUERIES = ["heartwarming", "good samaritan", "kindness stranger", "rescued neighbors", "donates community"]
EN_FEEDS = ["https://www.goodnewsnetwork.org/feed/", "https://www.positive.news/feed/"]
