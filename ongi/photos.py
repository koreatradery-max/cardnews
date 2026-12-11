"""배경 사진 찾기 → 자연스러운지 AI 로 고르기 → 4:5 로 두 가지 구도(표지·이야기) 자르기.

기본(free): 위키미디어 공용에서 '비슷한 장면'의 무료 라이선스 사진 (촬영자·라이선스는 설명글에 표기)
article 모드: 기사 대표 사진을 먼저 시도 (저작권 위험, 출처만 표기)
"""
import io, json, re, time, urllib.parse, urllib.request
from PIL import Image
from cardnews.write import llm, parse_json
from . import config

UA = {"User-Agent": "ongi-cardnews/1.0 (https://github.com/koreatradery-max/cardnews)"}
OK_LICENSE = re.compile(r"^(CC0|Public domain|PD|CC BY(-SA)? [0-9.]+|CC BY(-SA)?)", re.I)
BAD_TITLE = re.compile(r"map|logo|diagram|flag|coat of arms|chart|poster|screenshot|document|banknote|seal|emblem|"
                       r"sign\b|signage|text|letter|scan|plan\b|drawing|illustration|painting|svg|icon|cover", re.I)


def _get(url, timeout=40):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except Exception:
            if i == 2:
                raise
            time.sleep(4 * (i + 1))


def commons(query, limit=8):
    q = urllib.parse.urlencode(dict(action="query", format="json", generator="search", gsrnamespace=6,
                                    gsrsearch=query + " filetype:bitmap", gsrlimit=limit, prop="imageinfo",
                                    iiprop="url|extmetadata|size", iiurlwidth=1280))
    d = json.loads(_get("https://commons.wikimedia.org/w/api.php?" + q))
    out = []
    for p in sorted(d.get("query", {}).get("pages", {}).values(), key=lambda x: x.get("index", 0)):
        ii = (p.get("imageinfo") or [{}])[0]
        m = ii.get("extmetadata", {})
        lic = m.get("LicenseShortName", {}).get("value", "")
        title = p.get("title", "")[5:]
        if ii.get("width", 0) < 1000 or ii.get("height", 0) < 700 or not OK_LICENSE.match(lic) or BAD_TITLE.search(title):
            continue
        artist = re.sub(r"<[^>]+>", "", m.get("Artist", {}).get("value", "")).strip()[:40] or "Unknown"
        out.append({"url": ii.get("thumburl") or ii["url"], "credit": f"{artist} ({lic}), Wikimedia Commons",
                    "title": title, "page": ii.get("descriptionurl", "")})
    return out


def _load(url):
    im = Image.open(io.BytesIO(_get(url))).convert("RGB")
    return im if min(im.size) >= 700 else None


def _sheet(imgs):
    """후보 사진을 번호 순서로 한 장에 모아 AI 에게 한 번에 보여 준다."""
    w = 300
    sheet = Image.new("RGB", (w * len(imgs), 375), "white")
    for i, im in enumerate(imgs):
        sheet.paste(crop(im, .5, .45).resize((w, 375)), (i * w, 0))
    buf = io.BytesIO()
    sheet.save(buf, "JPEG", quality=80)
    return buf.getvalue()


PICK_SYS = """인스타그램 감동 소식 카드뉴스의 배경 사진을 고른다. 사진들은 왼쪽부터 0번, 1번… 순서로 한 장에 붙어 있다.
소식 내용과 분위기가 가장 잘 맞고, 실제로 찍은 자연스러운 장면 사진을 고른다.
반드시 제외: 글자(상표·포장 문구·간판·현수막)가 눈에 띄는 사진, 상품 진열·박스 더미 사진, 문서·지폐·지도·로고 사진, 콜라주, 흐릿하거나 어색하게 잘린 사진, 소식과 무관한 사진, 사람이 특정 인물로 오해될 만큼 얼굴이 크게 나온 사진.
맞는 사진이 없으면 -1. JSON만: {"best": 번호 또는 -1, "why": "짧게"}"""


def find(d, item, article_images, log=print):
    """반환 {"img": PIL, "credit": "...", "kind": "free|article"} 또는 None."""
    if config.PHOTO_MODE == "article":
        for url, site in article_images:
            try:
                im = _load(url)
                if im:
                    return {"img": im, "credit": f"{site} 보도 사진", "kind": "article"}
            except Exception:
                pass
    cands = []
    for q in (d.get("photo_queries") or [])[:3]:
        try:
            cands += commons(q)
        except Exception as e:
            log(f"   사진 검색 실패 {q} ({e})")
        time.sleep(1.5)
        if len(cands) >= 10:
            break
    seen, loaded = set(), []
    for c in cands:
        if c["url"] in seen:
            continue
        seen.add(c["url"])
        try:
            im = _load(c["url"])
        except Exception:
            im = None
        if im:
            loaded.append((c, im))
        if len(loaded) >= 6:
            break
        time.sleep(1)
    if not loaded:
        return None
    best = 0
    try:
        r = parse_json(llm(PICK_SYS, f"[소식]\n{d['title']}\n{d['story']}", 300, _sheet([im for _, im in loaded])))
        best = int(r.get("best", 0))
        log(f"   사진 선택 {best}번: {r.get('why', '')}")
    except Exception as e:
        log(f"   사진 선택 판정 실패 → 첫 사진 ({e})")
    if best < 0 or best >= len(loaded):
        if not d.get("_retry"):
            log("   맞는 사진 없음 → 분위기 사진으로 다시 찾기")
            return find(dict(d, _retry=1, photo_queries=["warm sunlight window people", "Seoul street evening people", "hands holding together"]), item, [], log)
        best = 0
    c, im = loaded[best]
    return {"img": im, "credit": c["credit"], "kind": "free", "page": c["page"]}


def crop(im, ax, ay, zoom=1.0):
    """4:5 로 자른다. ax, ay 는 남는 부분 중 어느 쪽을 남길지(0~1), zoom<1 이면 더 가깝게."""
    w, h = im.size
    if w / h > 0.8:
        ch = h * zoom
        cw = ch * 0.8
    else:
        cw = w * zoom
        ch = cw * 1.25
    cw, ch = min(cw, w), min(ch, h)
    if cw / ch > 0.8:
        cw = ch * 0.8
    else:
        ch = cw * 1.25
    l, t = (w - cw) * ax, (h - ch) * ay
    return im.crop((int(l), int(t), int(l + cw), int(t + ch))).resize((1080, 1350), Image.LANCZOS)


def two_crops(im):
    return crop(im, .5, .45), crop(im, .62, .6, .74)
