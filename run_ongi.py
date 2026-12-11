"""오늘의 온기(@ongi__today) 훈훈한 소식 자동화 실행기.

python run_ongi.py generate          소식 고르기 → 문구·검수 → 사진 → 카드 3장(JPG) → out_ongi/
python run_ongi.py publish           텔레그램으로 어떻게 올리는지 알린 뒤 인스타그램·스레드에 바로 올린다 (승인 없음)
python run_ongi.py threads           스레드 연결 점검 + 토큰 연장
python run_ongi.py prune DIR HOURS   보관 폴더에서 오래된 이미지 삭제
"""
import json, os, random, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

from ongi import collect, config, photos, publish, render, songs, write

KST = timezone(timedelta(hours=9))
PENDING = os.path.join(config.OUT_DIR, "pending.json")


def load_history():
    try:
        return json.load(open(config.HISTORY, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_history(items):
    cut = (datetime.now(KST) - timedelta(days=config.REPEAT_DAYS)).isoformat()
    items = [h for h in items if h.get("at", "") >= cut]
    os.makedirs(os.path.dirname(config.HISTORY), exist_ok=True)
    json.dump(items, open(config.HISTORY, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def generate(chrome=None):
    now = datetime.now(KST)
    history = load_history()
    posted = [h for h in history if h.get("status") == "posted"]
    if posted and os.environ.get("ONGI_FORCE") != "1":
        gap = now - datetime.fromisoformat(posted[-1]["at"])
        if gap < timedelta(minutes=config.MIN_GAP_MIN):
            print(f"직전 게시 후 {gap} 밖에 안 지나 건너뜁니다.")
            return False
    used_links = {h.get("link_src") for h in history}
    covered = [h.get("topic", "") for h in history if h.get("topic")]
    print("후보 수집")
    cands = [c for c in collect.candidates() if c["link"] not in used_links]
    if not cands:
        raise RuntimeError("후보 소식을 찾지 못했습니다.")
    picks = write.pick(cands, covered, 4)
    print("고른 소식:", [t for _, t, _ in picks])
    rnd = random.Random(now.timestamp())
    for item, topic, words in picks:
        print(f"▶ {topic} | {item['source']} | {item['link'][:80]}")
        n = collect.cross_count(words, item["lang"])
        if n == 0:
            print("   다른 보도를 찾지 못해 건너뜀")
            continue
        mat, imgs = collect.material(item, collect.related_links(item, words, cands))
        if len(mat) < 250:
            print("   기사 본문을 충분히 읽지 못해 건너뜀")
            continue
        d = write.write(item, mat)
        if not d:
            continue
        ph = photos.find(d, item, imgs)
        if not ph:
            print("   쓸 수 있는 사진이 없어 건너뜀")
            continue
        sid = now.strftime("%Y%m%d-%H%M")
        os.makedirs(config.OUT_DIR, exist_ok=True)
        files = [f"{sid}-{i}.jpg" for i in (1, 2, 3)]
        c1, c2 = photos.two_crops(ph["img"])
        render.shoot(render.cards(d, c1, c2), [os.path.join(config.OUT_DIR, f) for f in files], chrome=chrome)
        d.update(id=sid, at=now.isoformat(timespec="seconds"), topic=topic, link_src=item["link"], lang=item["lang"],
                 photo_credit=ph["credit"], photo_kind=ph["kind"], files=files, song=songs.pick(d.get("mood"), history, rnd),
                 cross=n)
        json.dump(d, open(PENDING, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("만듦:", " / ".join(d["cover"]), "|", d["source"], "|", ph["credit"])
        return True
    raise RuntimeError("이번 회차에 올릴 만한 소식을 만들지 못했습니다 (검수·사진 단계에서 모두 탈락).")


def caption(d):
    src = d["source"] + (f" {d['date']}" if d.get("date") else "")
    photo = f"📷 사진: {d['photo_credit']}" + (" · 이해를 돕기 위한 자료사진" if d.get("photo_kind") == "free" else "")
    return (f"{d['title']}\n\n{d['body']}\n\n오늘의 온기 한 줄 ☀ {d['oneliner']}\n\n"
            f"📌 출처: {src} 보도\n{photo}\n※ 보도 내용을 요약·재구성했습니다.\n\n"
            f"{config.HASHTAGS} {' '.join(d.get('tags', []))}")


def threads_text(d):
    src = d["source"] + (f" {d['date']}" if d.get("date") else "")
    tail = f"\n\n출처: {src} 보도\n사진: {d['photo_credit']}\n{config.THREADS_TAG}"
    body = d["body"]
    while len(d["title"]) + len(body) + len(tail) + 4 > 490 and "." in body[:-1]:
        body = body[: body[:-1].rfind(".") + 1]
    return (f"{d['title']}\n\n{body}{tail}")[:490]


def wait_public(urls, limit=150):
    end = time.time() + limit
    for u in urls:
        while True:
            try:
                with urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=20) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
            if time.time() > end:
                raise RuntimeError("사진 주소가 아직 열리지 않습니다: " + u)
            time.sleep(5)


def do_publish():
    if not os.path.exists(PENDING):
        print("올릴 세트가 없습니다.")
        return
    d = json.load(open(PENDING, encoding="utf-8"))
    urls = [config.MEDIA_BASE + f for f in d["files"]]
    history = load_history()
    cap = caption(d)
    try:
        wait_public(urls)
        when = datetime.fromisoformat(d["at"]).strftime("%m/%d %H:%M")
        publish.tg_album(urls, f"☀ 오늘의 온기 · {when} 회차 · 지금 인스타그램·스레드에 올립니다\n\n"
                               f"[표지] {' / '.join(d['cover'])}\n[사진] {d['photo_credit']}\n\n"
                               f"[설명글]\n{cap}\n\n🎵 추천 노래: {d['song']}\n{songs.link(d['song'])}")
        mid, link = publish.post_carousel(urls, cap)
        d.update(status="posted", media_id=mid, link=link)
        done = f"✅ 오늘의 온기 게시 완료 〈{d['title']}〉\n인스타그램: {link}"
        if config.THREADS_TOKEN:
            try:
                tid, tlink = publish.post_threads(urls, threads_text(d))
                d.update(threads_link=tlink)
                done += f"\n스레드: {tlink}"
            except Exception as e:
                d.update(threads_error=str(e)[:300])
                done += f"\n⚠️ 스레드 게시 실패: {e}" + ("\n스레드 토큰이 만료됐다면 ONGI_THREADS_ACCESS_TOKEN 을 새로 넣어 주세요." if "190" in str(e) else "")
        else:
            done += "\n(스레드 토큰 미등록: 스레드는 건너뜀)"
        publish.tg_text(done)
    except Exception as e:
        d.update(status="failed", error=str(e)[:300])
        hint = "\n인스타그램 토큰이 만료됐어요. ONGI_IG_ACCESS_TOKEN 을 새로 넣어 주세요." if "code 190" in str(e) else ""
        try:
            publish.tg_text(f"⚠️ 오늘의 온기 업로드 실패 〈{d.get('title')}〉\n{e}{hint}")
        except Exception as e2:
            print("텔레그램 알림 실패:", e2)
        print("업로드 실패:", e)
    history.append({k: d.get(k) for k in ("id", "at", "topic", "title", "link_src", "source", "song", "status", "link", "threads_link", "threads_error", "photo_credit")})
    save_history(history)
    if d.get("status") != "posted":
        sys.exit(1)


def prune(folder, hours):
    cut = datetime.now(KST) - timedelta(hours=float(hours))
    for f in os.listdir(folder):
        try:
            t = datetime.strptime(f[:13], "%Y%m%d-%H%M").replace(tzinfo=KST)
        except ValueError:
            continue
        if t < cut:
            os.remove(os.path.join(folder, f))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "generate":
        try:
            ok = generate(chrome=os.environ.get("ONGI_CHROME") or None)
        except Exception as e:
            print("생성 실패:", e)
            try:
                publish.tg_text(f"⚠️ 오늘의 온기 이번 회차 건너뜀: {e}")
            except Exception:
                pass
            ok = False
        if os.environ.get("GITHUB_OUTPUT"):
            open(os.environ["GITHUB_OUTPUT"], "a").write(f"made={'1' if ok else '0'}\n")
    elif cmd == "publish":
        do_publish()
    elif cmd == "threads":
        try:
            name, note = publish.threads_check()
            msg = f"🧵 오늘의 온기 스레드 연결 정상: @{name}\n{note}"
        except Exception as e:
            msg = f"⚠️ 오늘의 온기 스레드 점검 실패: {e}"
        print(msg)
        publish.tg_text(msg)
        if msg.startswith("⚠️"):
            sys.exit(1)
    elif cmd == "prune":
        prune(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
