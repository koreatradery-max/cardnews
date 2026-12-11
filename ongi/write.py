"""소식 고르기 · 카드 3장 문구 쓰기 · 사실 검수 (Gemini 무료 등급, 기존 cardnews.write.llm 재사용)."""
import json, re
from cardnews.write import llm, parse_json

SELECT_SYS = """너는 인스타그램 '오늘의 온기' 계정 에디터다. 국내·해외의 훈훈하고 감동적인 실제 소식만 소개한다.
뉴스 후보 목록에서 지금 올리기 가장 좋은 소식을 고른다.
좋은 소식: 기부, 선행, 시민의 구조·의로운 행동, 이웃 돕기, 꾸준한 나눔, 미담(연예인 미담 포함), 동물 구조, 역경을 이긴 이야기.
제외: 기업·기관 홍보성 기부 행사 사진 기사, 정치인 홍보, 광고, 사건의 잔혹한 묘사가 중심인 기사, 미성년자 신상이 드러나는 기사, 근거 없는 루머, 수상·시상식 나열.
- 사람들이 "와 이건 감동이다" 하고 공유하고 싶을 만한, 이야기(사연)가 있는 소식일수록 좋다.
- '이미 다룬 소식'과 같은 사건·인물은 절대 고르지 않는다.
- 국내 소식을 우선하되, 해외 소식이 훨씬 감동적이면 골라도 된다.
JSON 배열만 출력: 좋은 순서로 최대 {n}개. 각 원소 {{"no": 후보 번호, "topic": "한 문장 요약", "words": ["고유명사·핵심 단어 2~4개 (기사 제목 언어 그대로)"]}}"""

WRITE_SYS = """너는 인스타그램 '오늘의 온기' 카드뉴스 에디터다. 주어진 기사 자료만 근거로, 3장짜리 캐러셀과 설명글을 한국어로 쓴다.
말투와 디자인은 '굿뉴스코리아' 같은 감동 소식 계정처럼 자연스럽게. AI 같은 표현(여러분, ~해보세요, 감동 그 자체 등)과 이모지 금지.

[1장 표지] cover: 3줄. 각 줄 공백 포함 7~13자. 마침표 없음.
 - 결말(누가, 정체, 반전, 결과)을 반드시 숨겨 다음 장을 넘기고 싶게 만든다. 마지막 줄은 "알고 보니 그녀도…", "그가 남긴 한마디…", "주인공은 바로…" 처럼 '…'로 끊는다.
 - 1~2줄에는 상황의 가장 놀라운 장면(숫자·행동)을 넣는다. 예: ["폐지 팔아 모은 30만원","통째로 내놓은 70대","알고 보니 그녀도…"]
 - 자극적이되 사실과 다르면 안 된다. 과장·낚시 왜곡 금지.
[2장 이야기] story: 무슨 일이 있었는지 '언제·어디서·누가·무엇을' 2~3문장, 80~120자(절대 130자 넘지 않게), "~습니다"체. 결말(3장 내용)은 여기 쓰지 않는다.
[3장 결말] quote: 당사자 한마디를 자료에 있는 그대로 “ ”로, 35자 이내로 핵심만 (없으면 결말을 한 문장, 25자 이내, 따옴표 없이).
          ending: 결말·후속 1~2문장, 60자 이내, "~습니다"체.
[설명글] title: 카드 제목을 한 줄로(30자 이내). body: 4~6문장 "~습니다"체로 사연 전체를 차분히. oneliner: 짧은 소감 한 문장(20자 이내).
 tags: 주제 해시태그 3~5개(# 포함, 띄어쓰기 없이).
[출처] source: 언론사 이름(해외 원문이면 그 매체명), date: 보도일 YYYY.MM.DD (자료에 없으면 빈 문자열).
[사진] photo_queries: 위키미디어 공용에서 '비슷한 장면' 사진을 찾을 영어 검색어 3개. 실존 인물 이름 금지, 장소·사물·상황 위주 (예: "Seoul subway train interior", "community service center Korea", "fire truck street").
[노래 분위기] mood: 따뜻 / 뭉클 / 밝음 / 잔잔 중 하나.
규칙: 사람 이름·나이·숫자·날짜·직함은 자료에 적힌 그대로만 쓴다. 해외 자료는 한국어로 옮기되 사실을 바꾸지 않는다. 사망·자해 방법, 피해자 신상은 쓰지 않는다.
JSON 객체만 출력: {"cover":["","",""],"story":"","quote":"","ending":"","title":"","body":"","oneliner":"","tags":[],"source":"","date":"","photo_queries":["","",""],"mood":"","ok":true}
자료가 부실해 사실 확인이 안 되면 {"ok": false} 만 출력한다."""

CHECK_SYS = """너는 팩트체커다. [초안]의 모든 문장(cover, story, quote, ending, title, body)을 [자료]와 대조한다.
자료에 근거가 없는 이름·숫자·날짜·직함·장소·인용·사실은 자료에 맞게 고치거나 지운다. 표지의 극적 표현은 사실과 어긋나지 않으면 그대로 둔다.
고친 뒤에도 근거 없는 내용이 남거나, 소식 자체가 자료와 다르면 ok=false.
JSON 객체만 출력: 초안과 같은 키 전체 + "fixes": 고친 내용 목록 + "ok": true/false"""


def pick(cands, covered, n=3):
    lines = []
    for i, c in enumerate(cands):
        d = c["date"].strftime("%m/%d") if c.get("date") else "--/--"
        lines.append(f"{i}. [{c['lang']}|{d}|{c['source'][:14]}] {c['title'][:110]}")
    user = "[후보]\n" + "\n".join(lines) + "\n\n[이미 다룬 소식]\n" + ("\n".join(covered[-80:]) or "(없음)")
    r = parse_json(llm(SELECT_SYS.format(n=n), user, 1500))
    out = []
    for x in r if isinstance(r, list) else []:
        try:
            i = int(x["no"])
        except (KeyError, ValueError, TypeError):
            continue
        if 0 <= i < len(cands):
            out.append((cands[i], x.get("topic", ""), [str(w) for w in x.get("words", [])]))
    return out


def _len_ok(d):
    cov = d.get("cover") or []
    return (len(cov) == 3 and all(3 <= len(x) <= 15 for x in cov) and 50 <= len(d.get("story", "")) <= 135
            and 2 <= len(d.get("quote", "")) <= 40 and len(d.get("ending", "")) <= 90 and d.get("body"))


def numbers_missing(d, material):
    """초안 숫자 중 자료에 없는 것 (한국어 자료일 때만 엄격히 본다)."""
    norm = lambda t: re.sub(r"(?<=\d),(?=\d)", "", t)
    src = norm(material)
    text = norm(" ".join([*d["cover"], d["story"], d["quote"], d["ending"], d["title"], d["body"]]))
    return sorted({n for n in re.findall(r"\d+(?:\.\d+)?", text) if n not in src})


def write(item, material, log=print):
    user = f"[소식]\n{item['title']} ({item['source']})\n\n[자료]\n{material}"
    d = parse_json(llm(WRITE_SYS, user, 2500))
    if not d.get("ok", True) or not d.get("cover"):
        log("   문구: 자료 부실로 포기")
        return None
    for attempt in range(2):
        c = parse_json(llm(CHECK_SYS, f"[자료]\n{material}\n\n[초안]\n{json.dumps(d, ensure_ascii=False)}", 2500))
        if c.get("fixes"):
            log("   검수 수정: " + " / ".join(map(str, c["fixes"]))[:300])
        if not c.get("ok"):
            log("   검수 불합격")
            return None
        d.update({k: v for k, v in c.items() if k in d})
        if not c.get("fixes"):
            break
    if item.get("lang") == "ko":
        miss = numbers_missing(d, material)
        if miss:
            log(f"   자료에 없는 숫자 {miss} → 폐기")
            return None
    if not _len_ok(d):
        log("   길이 규칙 불합격: " + json.dumps(d.get("cover"), ensure_ascii=False))
        return None
    d["tags"] = [t if t.startswith("#") else "#" + t for t in (d.get("tags") or [])][:5]
    return d
