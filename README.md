# STOCK PICK! 카드뉴스 자동화

30분마다(한국 시간 03:00~05:00 제외) 이슈 1개를 골라 썸네일과 본문을 만들고, 승인 없이 바로 인스타그램·스레드에 올립니다. 텔레그램에는 기록용으로 함께 보냅니다. (민감 주제만 승인 대기)

## 흐름

1. **GitHub Actions** (3시간마다): 뉴스 수집 → 이슈 3개 선별(지난 7일간 다룬 이슈 제외) → 본문 작성 → 사진 후보 검색 → 썸네일 제작
   - **2중 검증**을 통과한 세트만 만듭니다.
     - ① 교차 확인: 서로 다른 언론사 2곳 이상이 보도한 이슈만 사용
     - ② AI 검수: 본문·헤드라인의 이름·직함·숫자·날짜를 기사 원문과 대조해 근거 없는 내용을 고치고, 다시 검수해 문제가 0건이어야 통과. 자료에 없는 숫자가 남으면 폐기
2. 썸네일은 이 저장소의 `media` 브랜치에 올라갑니다 (최근 3일치만 유지).
3. **텔레그램**: 기존 Worker(tg-login)의 봇이 관리자 DM으로 세트마다 `사진 + 본문 + [승인] [반려] [다른 사진]` 을 보냅니다.
4. **승인 처리** (Worker)
   - 승인 → 인스타그램 API로 게시 → 완료 알림(게시물 링크)
   - 반려 → 폐기
   - 이전 사진 / 다음 사진 → 같은 문구로 사진 후보를 앞뒤로 넘겨 봄 (출처 표기도 함께 바뀜)
   - 8~12시 회차는 10분 안에 응답이 없으면 자동 승인됩니다. 그 밖의 시간에는 승인한 것만 올라갑니다. (저장소 변수 `CARDNEWS_AUTO_WINDOW`, `CARDNEWS_AUTO_MIN` 으로 변경)

모두 무료 등급으로 동작합니다: GitHub Actions(공개 저장소), Gemini API 무료 등급, 언론사 RSS, Cloudflare Workers, 텔레그램, 인스타그램 API.

## 설정 (한 번만)

### 1. GitHub Secrets (Settings → Secrets and variables → Actions)
| 이름 | 값 |
|---|---|
| `GEMINI_API_KEY` | aistudio.google.com 에서 발급 (결제 수단 등록 없이 무료 등급 사용) |
| `CARDNEWS_KEY` | 직접 정한 긴 임의 문자열 (Worker 에도 같은 값) |
| `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | 선택. 네이버 클라우드 NAVER API HUB 에서 Application 등록(뉴스·이미지 검색) 후 받는 값. 넣으면 관련 기사와 사진 후보가 늘고, 없어도 동작합니다. |

키가 등록되기 전에는 예약 실행이 아무 일도 하지 않고 끝납니다.

### 2. Cloudflare Worker (tg-login)
1. `worker/cardnews-worker.js` 전체를 worker 코드 맨 아래에 붙여 넣고, 파일 머리말의 (1)~(3) 세 군데를 고칩니다.
2. 환경 변수 추가
   - `CARDNEWS_KEY` (Secret): GitHub 의 CARDNEWS_KEY 와 같은 값
   - `CARDNEWS_BASE` (Text): `https://raw.githubusercontent.com/koreatradery-max/cardnews/media/`
   - `IG_USER_ID` (Text), `IG_ACCESS_TOKEN` (Secret)
3. 배포 후 `https://<worker 주소>/setup?key=<WEBHOOK_SECRET>` 을 한 번 엽니다. (버튼 수신을 켜는 단계)

### 3. 인스타그램
- 계정을 **프로페셔널(비즈니스 또는 크리에이터)** 로 전환
- developers.facebook.com 에서 앱 생성 → Instagram 제품 추가 → "Instagram 로그인을 사용한 API 설정"
- 권한 `instagram_business_basic`, `instagram_business_content_publish` 로 액세스 토큰 생성
- 장기 토큰은 60일마다 갱신해야 합니다. 만료되면 텔레그램으로 안내가 옵니다.

## 실행
- 자동: 한국 시간 8시~22시 매 정각 Cloudflare Worker 가 실행을 호출 (Worker 변수 `GH_DISPATCH_TOKEN` 필요. 운영 시간은 `CARDNEWS_START_HOUR`·`CARDNEWS_END_HOUR`, 간격은 `CARDNEWS_EVERY_HOURS` 로 변경)
- 수동: Actions → "카드뉴스 자동화" → Run workflow
- 로컬 테스트(외부 호출 없이): `python -m tests.test_pipeline`, `node tests/test_worker.mjs`

## 바꿀 수 있는 값 (`cardnews/config.py`)
- `AUTO_APPROVE_MIN` 자동 승인까지 기다리는 시간(분, 0이면 자동 승인 끔). 저장소 변수 `CARDNEWS_AUTO_MIN` 으로도 바꿀 수 있습니다.
- `SETS_PER_RUN` 회차당 세트 수, `VARIANTS` 사진 후보 수, `HISTORY_DAYS` 중복 제외 기간
- `RSS_FEEDS` 기사 수집 피드, `TREND_FEEDS` 화제성 참고 피드
- `BRAND`, `CTA` 라벨과 마지막 줄 문구
- 문구 규칙은 `cardnews/write.py` 의 `SELECT_SYS`, `WRITE_SYS`

## 알아둘 점
- 사진은 같은 이슈를 다룬 기사들의 대표 이미지에서 가져오며, 본문 끝에 `📸 출처` 를 붙입니다. 출처를 적어도 저작권·초상권 문제가 될 수 있으니 승인 전에 사진을 확인하세요.
- 쓸 수 있는 사진이 없으면 글자만 있는 기본 배경으로 만듭니다.
- 글꼴은 Pretendard (SIL Open Font License) 입니다.

---

# 마음 갤러리(@maeum.gallery) 위로 카드뉴스 자동화

하루 3번(아침 07:47 · 점심 11:47 · 저녁 18:47, 한국 시간) 문구·장면·벽 색을 직접 골라 카드 2장(1장 액자 메인 + 2장 팔로우)을 만들고, 텔레그램으로 시안을 알린 뒤 **승인 없이 바로** 인스타그램에 캐러셀로 올립니다.

- 문구: Gemini(기존 `GEMINI_API_KEY`)로 매번 새로 지은 2줄 문구 + 작품명 + 캡션. 실패하면 `maeum/quotes.py` 문구 모음에서 고름. 45일 안에 쓴 문구·작품명은 다시 안 씀 (`data/maeum_history.json`)
- 장면: 비 오는 밤 창밖 보케를 매번 새로 그림. 색감(따뜻/차가움/중간)에 맞춰 1장 벽 색을 와인 브라운 / 미드나잇 블루 / 갤러리 차콜 중 자동 선택 (직전 회차와 다른 색감)
- 디자인 원본: `maeum/templates/card1.html`, `card2.html`
- 이미지는 `maeum-media` 브랜치에 7일치 보관 (인스타그램이 가져가는 주소)

## 설정 (한 번만)
| 종류 | 이름 | 값 |
|---|---|---|
| Secret | `MAEUM_IG_USER_ID` | 새 인스타그램 계정의 사용자 ID (숫자) |
| Secret | `MAEUM_IG_ACCESS_TOKEN` | 새 계정의 장기 액세스 토큰 (`instagram_business_basic`, `instagram_business_content_publish`) — 60일마다 갱신 |
| Variable | `MAEUM_HANDLE` | 새 계정 아이디 (기본 `maeum.gallery`, @ 없이) — 2장에 표시됨 |
| Secret (선택) | `MAEUM_THREADS_ACCESS_TOKEN` | @maeum.gallery 스레드 장기 토큰 (`threads_basic`, `threads_content_publish`). 넣으면 인스타그램 게시 직후 같은 2장을 스레드에도 올림. 매일 저녁 회차에 자동 연장 시도 |
| Secret (선택) | `MAEUM_THREADS_USER_ID` | 스레드 사용자 ID. 비우면 토큰 주인 계정(`me`) |
| Secret (선택) | `MAEUM_TG_BOT_TOKEN`, `MAEUM_TG_CHAT_ID` | 넣으면 시안 2장을 사진 앨범으로 받음. 없으면 기존 Worker 로 사진 링크가 옴 |

인스타그램 키 두 개가 등록되기 전에는 예약 실행이 아무 일도 하지 않고 끝납니다. 첫 테스트: Actions → "마음 자막 자동화" → Run workflow.
스레드 연결만 확인: Run workflow 에서 "게시 없이 스레드 연결만 점검" 체크 → 텔레그램으로 결과가 옴. 스레드 게시가 실패해도 인스타그램 게시는 그대로 유지됨.

---

# 오늘의 온기(@ongi__today) 훈훈한 소식 자동화

하루 10번(한국 시간 07:27 · 08:57 · 10:27 · 11:57 · 13:27 · 14:57 · 16:27 · 17:57 · 19:27 · 20:57) 1개월 이내의 국내·해외 훈훈한 소식을 하나 골라 카드 3장(표지 → 이야기 → 결말)을 만들고, **승인 없이** 인스타그램과 스레드에 캐러셀로 올립니다. 텔레그램에는 어떤 사진·글을 올리는지와 추천 노래가 갑니다.

- 수집: Bing 뉴스(한국어 미담 검색어) + 기존 언론사 RSS 미담 기사 + Good News Network·Positive News + Bing 영어 검색 (`ongi/collect.py`)
- 고르기·문구: Gemini(기존 `GEMINI_API_KEY`) — 이미 다룬 소식 제외(45일), 구글 뉴스에서 다른 보도 확인, 팩트체크 2회, 자료에 없는 숫자가 있으면 폐기 (`ongi/write.py`)
- 사진: 위키미디어 공용의 무료 라이선스 '비슷한 장면' 사진 6장 중 AI 가 가장 자연스러운 것 선택. 촬영자·라이선스는 설명글에 표기. 저장소 변수 `ONGI_PHOTO=article` 이면 기사 대표 사진을 먼저 씀(저작권 위험)
- 디자인 원본: `ongi/templates/cover.html`, `story.html`, `end.html`
- 이미지는 `ongi-media` 브랜치에 3일치 보관

| 종류 | 이름 | 값 |
|---|---|---|
| Secret | `ONGI_IG_USER_ID` | @ongi__today 인스타그램 사용자 ID (숫자) |
| Secret | `ONGI_IG_ACCESS_TOKEN` | @ongi__today 장기 토큰 (`instagram_business_basic`, `instagram_business_content_publish`) — 60일마다 갱신 |
| Secret | `ONGI_THREADS_ACCESS_TOKEN` | @ongi__today 스레드 장기 토큰 (`threads_basic`, `threads_content_publish`). 하루 한 번 자동 연장 |
| Secret (선택) | `ONGI_THREADS_USER_ID` | 비우면 토큰 주인 계정 |
| Secret (선택) | `ONGI_TG_BOT_TOKEN`, `ONGI_TG_CHAT_ID` | 없으면 마음 갤러리 봇(`MAEUM_TG_*`) → 기존 Worker 순으로 보냄 |

첫 테스트: Actions → "오늘의 온기 자동화" → Run workflow (force 체크).
