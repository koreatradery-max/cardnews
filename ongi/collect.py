"""훈훈한 소식 후보 수집. 모두 무료·키 불필요.

- 국내: Bing 뉴스 RSS(한국어 검색어) + 기존 언론사 RSS 중 미담 단어가 들어간 기사
- 해외: Good News Network·Positive News 피드 + Bing 뉴스 영어 검색
- 교차 확인: 구글 뉴스 검색에서 같은 소식을 다룬 언론사 수
"""
import html, re, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from cardnews import collect as base
from cardnews import config as base_config
from . import config

NS_STRIP = re.compile(r"\{[^}]+\}")


def _date(s):
    try:
        d = parsedate_to_datetime(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _bing_link(link):
    """Bing 뉴스 링크(apiclick.aspx?...&url=원문)에서 원문 주소를 꺼낸다."""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
    return q.get("url", [link])[0]


def rss(url, lang, limit=30):
    raw, _ = base.http_get(url, timeout=20)
    root = ET.fromstring(raw)
    out = []
    for it in root.iter("item"):
        fields = {NS_STRIP.sub("", c.tag).lower(): (c.text or "") for c in it}
        title = base.clean(fields.get("title"))
        link = (fields.get("link") or "").strip()
        if not title or not link:
            continue
        if "bing.com" in link:
            link = _bing_link(link)
        src = base.clean(fields.get("source")) or urllib.parse.urlparse(link).netloc.replace("www.", "")
        if src and title.endswith(" - " + src):
            title = title[: -len(" - " + src)]
        out.append({"title": title, "link": link, "source": src, "lang": lang,
                    "date": _date(fields.get("pubdate", "")), "desc": base.clean(fields.get("description"))[:220]})
        if len(out) >= limit:
            break
    return out


def bing(q, lang):
    if lang == "ko":
        p = {"q": q, "format": "rss", "setlang": "ko", "cc": "KR", "qft": 'interval="8"'}
    else:
        p = {"q": q, "format": "rss", "setlang": "en", "cc": "US", "qft": 'interval="8"'}
    return rss("https://www.bing.com/news/search?" + urllib.parse.urlencode(p), lang, 20)


def candidates(log=print):
    items = []
    for q in config.KO_QUERIES:
        try:
            got = bing(q, "ko")
            items += got
            log(f"  Bing(ko) {q} {len(got)}건")
        except Exception as e:
            log(f"  Bing(ko) 실패 {q} ({e})")
    for cat, url in base_config.RSS_FEEDS:                  # 기존 언론사 피드 중 미담 단어가 있는 기사
        try:
            got = [g for g in base.fetch_rss(cat, url, 40) if any(w in g["title"] for w in base_config.GOOD_NEWS_WORDS)]
            for g in got:
                g.update(lang="ko", date=None, source=g["source"] or urllib.parse.urlparse(g["link"]).netloc.replace("www.", ""))
            items += got
        except Exception as e:
            log(f"  RSS 실패 {url[:50]} ({e})")
    for url in config.EN_FEEDS:
        try:
            got = rss(url, "en", 25)
            items += got
            log(f"  해외 피드 {len(got)}건 {url[:45]}")
        except Exception as e:
            log(f"  해외 피드 실패 {url[:45]} ({e})")
    for q in config.EN_QUERIES:
        try:
            items += bing(q, "en")
        except Exception as e:
            log(f"  Bing(en) 실패 {q} ({e})")

    cut = datetime.now(timezone.utc) - timedelta(days=config.MAX_AGE_DAYS)
    seen, uniq = set(), []
    for it in items:
        if it.get("date") and it["date"] < cut:
            continue
        key = re.sub(r"[^0-9A-Za-z가-힣]", "", it["title"]).lower()[:22]
        if not key or key in seen or not it["link"].startswith("http"):
            continue
        if re.search(r"\[(부고|인사|포토|게시판|사진)\]|광고|이벤트|할인", it["title"]):
            continue
        seen.add(key)
        uniq.append(it)
    log(f"  후보 {len(uniq)}건 (1개월 이내, 중복 제외)")
    return uniq[:260]


def cross_count(words, lang):
    """구글 뉴스 검색에서 같은 소식을 다룬 서로 다른 언론사 수."""
    words = [w for w in words if len(w) >= 2][:4]
    if not words:
        return 0
    hl = {"hl": "ko", "gl": "KR", "ceid": "KR:ko"} if lang == "ko" else {"hl": "en-US", "gl": "US", "ceid": "US:en"}
    q = urllib.parse.urlencode({"q": " ".join(words) + " when:30d", **hl})
    try:
        got = base.fetch_rss("", "https://news.google.com/rss/search?" + q, 30)
    except Exception:
        return -1                                            # 확인 불가 (실패를 이유로 버리지 않음)
    need = 2 if len(words) >= 3 else 1
    return len({g["source"] for g in got if g["source"] and sum(1 for w in words if w.lower() in g["title"].lower()) >= need})


def material(item, extra_links=()):
    """고른 기사(+같은 소식 기사)의 본문과 대표 이미지."""
    texts, images = [], []
    for link in [item["link"], *extra_links][:3]:
        a = base.fetch_article(link)
        if a["text"]:
            texts.append(f"[{a['site'] or urllib.parse.urlparse(link).netloc}] {a['text']}")
        if a["image"]:
            images.append((html.unescape(a["image"]), a["site"] or urllib.parse.urlparse(link).netloc.replace("www.", "")))
    return "\n\n".join(texts)[:5000], images


def related_links(item, words, pool):
    """후보 중 같은 소식을 다룬 다른 기사 링크 (제목 핵심 단어 2개 이상 겹침)."""
    words = [w.lower() for w in words if len(w) >= 2]
    out = []
    for it in pool:
        if it["link"] != item["link"] and sum(1 for w in words if w in it["title"].lower()) >= 2:
            out.append(it["link"])
    return out[:2]
