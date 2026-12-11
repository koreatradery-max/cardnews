"""마음 자막 설정값. 비밀 키는 모두 환경변수(GitHub Secrets)에서 읽는다."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "out_maeum")
HISTORY = os.path.join(ROOT, "data", "maeum_history.json")
TEMPLATES = os.path.join(ROOT, "maeum", "templates")

HANDLE = os.environ.get("MAEUM_HANDLE", "maeum.gallery").lstrip("@")      # 새 인스타그램 아이디 (저장소 변수)
MEDIA_BASE = os.environ.get("MAEUM_MEDIA_BASE",
                            "https://raw.githubusercontent.com/koreatradery-max/cardnews/maeum-media/")

IG_USER_ID = os.environ.get("MAEUM_IG_USER_ID", "")
IG_TOKEN = "".join(os.environ.get("MAEUM_IG_ACCESS_TOKEN", "").split())   # 복사할 때 섞인 공백·줄바꿈 제거
# 통합 로그인/Facebook 로그인 토큰(EAA…)은 graph.facebook.com, 인스타그램 로그인 토큰(IG…)은 graph.instagram.com
IG_HOST = os.environ.get("MAEUM_IG_GRAPH_HOST") or ("graph.facebook.com/v21.0" if IG_TOKEN.startswith("EAA") else "graph.instagram.com")

# 스레드 동시 게시: 토큰을 넣으면 인스타그램 게시 직후 같은 2장을 스레드에도 올린다 (없으면 건너뜀)
THREADS_TOKEN = "".join(os.environ.get("MAEUM_THREADS_ACCESS_TOKEN", "").split())
THREADS_USER_ID = os.environ.get("MAEUM_THREADS_USER_ID", "") or "me"
THREADS_HOST = "graph.threads.net/v1.0"
THREADS_TAG = "#마음갤러리"   # 스레드는 글 하나에 주제 태그 1개만 인식

# 텔레그램 미리보기: 봇 토큰을 넣으면 사진 2장을 앨범으로, 없으면 기존 Worker 로 링크(미리보기)만 보낸다
TG_TOKEN = os.environ.get("MAEUM_TG_BOT_TOKEN", "")
TG_CHAT = os.environ.get("MAEUM_TG_CHAT_ID", "")

REPEAT_DAYS = 45            # 이 기간 안에 쓴 문구·작품명은 다시 쓰지 않는다
MIN_GAP_HOURS = 2           # 직전 게시 후 이 시간이 안 지났으면 건너뜀 (예약·수동 실행 겹침 방지)
MAX_LINE = 16               # 자막 한 줄 최대 글자 수 (58px 기준 액자 폭에 맞춤)

HASHTAGS = "#위로 #위로글귀 #오늘의문장 #감성글귀 #힘내요 #수고했어오늘도 #마음갤러리"

# 1장 액자 바깥 벽 색: 그날 장면 색감에 맞춘다
WALLS = {
    "warm": ("와인 브라운", "radial-gradient(ellipse 75% 45% at 50% 0%, #5A3E36 0%, #36251F 60%, #2C1E1A 100%)"),
    "cool": ("미드나잇 블루", "radial-gradient(ellipse 75% 45% at 50% 0%, #34405A 0%, #1E2536 60%, #181E2C 100%)"),
    "neutral": ("갤러리 차콜", "radial-gradient(ellipse 75% 45% at 50% 0%, #4A4642 0%, #2B2927 60%, #232120 100%)"),
}
