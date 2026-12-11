"""텔레그램 미리보기 → 인스타그램 캐러셀(2장) 자동 게시 → 완료 알림."""
import json, time, urllib.error, urllib.parse, urllib.request
from . import config


def _req(url, data=None, timeout=60):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={"user-agent": "maeum-bot/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except Exception:
            return {"error": {"message": f"HTTP {e.code}"}}


# ---------- 텔레그램 ----------
def tg_text(text):
    if config.TG_TOKEN and config.TG_CHAT:
        return _req(f"https://api.telegram.org/bot{config.TG_TOKEN}/sendMessage",
                    {"chat_id": config.TG_CHAT, "text": text[:4000], "disable_web_page_preview": "true"})
    from cardnews import telegram           # 봇 토큰이 없으면 기존 Worker(tg-login)로 관리자에게 보낸다
    return telegram.send_text(text)


def tg_preview(item, urls):
    lines = "\n".join(item.get("lines") or [item["line1"], item["line2"]])
    attr = f"\n— {item['attr']}" if item.get("attr") else ""
    head = f"🎬 마음 갤러리 시안 · {item['date']} {item['slot']} · {item.get('kind', '')}\n〈{item['title']}〉 · 벽 {config.WALLS[item['mode']][0]}\n\n" \
           f"{lines}{attr}\n\n"
    if item.get("song"):
        from . import songs
        head += f"🎵 추천 노래: {item['song']}\n{songs.link(item['song'])}\n\n"
    head += "곧 인스타그램에 자동으로 올라갑니다."
    if config.TG_TOKEN and config.TG_CHAT:
        media = [{"type": "photo", "media": u} for u in urls]
        media[0]["caption"] = head
        r = _req(f"https://api.telegram.org/bot{config.TG_TOKEN}/sendMediaGroup",
                 {"chat_id": config.TG_CHAT, "media": json.dumps(media)})
        if r.get("ok"):
            return r
    # 봇 토큰이 없거나 앨범 전송 실패: 링크로 보낸다 (텔레그램이 미리보기로 사진을 보여 줌)
    return tg_text(head + "\n\n1장: " + urls[0] + "\n2장: " + urls[1])


# ---------- 인스타그램 ----------
def ig(path, data=None):
    r = _ig(path, data)
    msg = str(r.get("error", {}).get("message", "")) if isinstance(r, dict) else ""
    if "Cannot parse access token" in msg:          # 토큰 종류와 주소가 안 맞으면 다른 주소로 한 번 더
        config.IG_HOST = "graph.facebook.com/v21.0" if config.IG_HOST.startswith("graph.instagram") else "graph.instagram.com"
        print("토큰 종류에 맞춰 주소 변경 →", config.IG_HOST)
        r = _ig(path, data)
    return r


def _ig(path, data=None):
    q = dict(data or {}, access_token=config.IG_TOKEN)
    if data is None:
        return _req(f"https://{config.IG_HOST}/{path}{'&' if '?' in path else '?'}" + urllib.parse.urlencode(q))
    return _req(f"https://{config.IG_HOST}/{path}", q)


def _wait(cid, tries=20):
    for _ in range(tries):
        st = ig(f"{cid}?fields=status_code").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"컨테이너 {cid} 상태 {st}")
        time.sleep(6)
    raise RuntimeError(f"컨테이너 {cid} 준비 시간 초과")


def _check(r, what):
    if "id" not in r:
        e = r.get("error", {})
        raise RuntimeError(f"{what} 실패: {e.get('message', r)} (code {e.get('code', '?')})")
    return r["id"]


def post_carousel(urls, caption):
    if not (config.IG_USER_ID and config.IG_TOKEN):
        raise RuntimeError("MAEUM_IG_USER_ID / MAEUM_IG_ACCESS_TOKEN 이 아직 등록되지 않았습니다.")
    kids = []
    for u in urls:
        cid = _check(ig(f"{config.IG_USER_ID}/media", {"image_url": u, "is_carousel_item": "true"}), "사진 등록")
        _wait(cid)
        kids.append(cid)
    box = _check(ig(f"{config.IG_USER_ID}/media", {"media_type": "CAROUSEL", "children": ",".join(kids), "caption": caption}),
                 "캐러셀 만들기")
    _wait(box)
    mid = _check(ig(f"{config.IG_USER_ID}/media_publish", {"creation_id": box}), "게시")
    link = ig(f"{mid}?fields=permalink").get("permalink", "")
    return mid, link
