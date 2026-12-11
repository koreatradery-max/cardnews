#!/usr/bin/env python3
"""카드뉴스 자동화 실행기.
  python run.py generate          이슈 수집 → 문구 작성 → 썸네일 제작 (out/ 에 저장)
  python run.py notify            out/pending.json 의 세트를 텔레그램으로 승인 요청 → 10분 무응답 시 자동 승인
  python run.py prune DIR HOURS   DIR 안의 오래된 세트 파일 삭제 (이미지 보관 브랜치 정리용)
  python run.py request FILE      FILE(JSON: topic, query, category) 주제로 세트 1개 제작
  python run.py admin DIR MODE    DIR(이미지 보관 브랜치) 의 세트 점검. MODE: status | resend | bulk | threads
                                   resend = 텔레그램에 못 간 세트 재전송, bulk = 재전송 후 아직 안 올라간 세트 일괄 업로드
"""
import json, os, re, sys, time, traceback
from datetime import datetime, timedelta
from cardnews import config, collect, write, images, render, telegram

log = lambda *a: print(*a, flush=True)


def load_history():
    try:
        items = json.load(open(config.HISTORY, encoding="utf-8")).get("items", [])
    except Exception:
        items = []
    cut = (datetime.now(config.KST) - timedelta(days=config.HISTORY_DAYS)).isoformat()
    return [x for x in items if x.get("at", "") >= cut]


def save_history(items):
    os.makedirs(os.path.dirname(config.HISTORY), exist_ok=True)
    json.dump({"items": items}, open(config.HISTORY, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def bigrams(s):
    s = re.sub(r"[^0-9A-Za-z가-힣]", "", s)
    return {s[i:i + 2] for i in range(len(s) - 1)}


def is_duplicate(issue, history):
    """LLM 이 놓친 중복을 한 번 더 거른다: 주제 문장이 비슷하거나 검색어가 사실상 같으면 중복."""
    a, qa = bigrams(issue["topic"]), set(issue["query"].split())
    for h in history:
        b, qb = bigrams(h.get("topic", "")), set(h.get("query", "").split())
        if a and b and len(a & b) / len(a | b) >= 0.5:
            return True
        if qa and qb and (qa <= qb or qb <= qa) and len(qa & qb) >= 2:
            return True
    return False


def generate():
    now = datetime.now(config.KST)
    os.makedirs(config.OUT_DIR, exist_ok=True)
    history = load_history()
    log("1) 이슈 후보 수집")
    cands, trends = collect.collect_candidates(log)
    if len(cands) < 10:
        raise RuntimeError(f"뉴스 후보가 너무 적습니다 ({len(cands)}건). 수집 채널을 확인하세요.")
    log(f"   후보 {len(cands)}건")
    log("2) 이슈 선별")
    picks, why = None, ""
    for attempt in range(3):             # Gemini 가 잠깐 오류를 내거나 응답 형식이 깨져도 회차 전체가 멈추지 않게
        try:
            picks = write.select_issues(cands, trends, [h["topic"] for h in history], config.SETS_PER_RUN + 5)
            break
        except Exception as e:
            why = str(e)[:300]
            log(f"   이슈 선별 실패 ({attempt + 1}/3): {why}")
            if attempt < 2:
                time.sleep(30)
    if picks is None:                    # 세 번 다 실패: 이번 회차만 건너뛰고 텔레그램으로 알린다 (실행은 실패로 남기지 않음)
        json.dump({"at": now.isoformat(), "ids": [], "auto_min": 0, "reason": f"카드뉴스: 이슈 선별(AI)이 3번 실패해 이번 회차를 건너뜁니다.\n{why}"},
                  open(os.path.join(config.OUT_DIR, "pending.json"), "w", encoding="utf-8"), ensure_ascii=False)
        save_history(history)
        log("완료: 0세트 (이슈 선별 실패로 건너뜀)")
        return []
    made = []
    for issue in picks:
        if len(made) >= config.SETS_PER_RUN:
            break
        if is_duplicate(issue, history):
            log(f"   건너뜀(중복): {issue['topic']}")
            continue
        try:
            item = build_set(issue, f"{now:%y%m%dT%H%M}-{len(made) + 1}", cands)
        except Exception as e:
            log(f"   실패: {issue['topic']} ({e})")
            continue
        if item:
            made.append(item)
            history.append({"at": now.isoformat(), "topic": issue["topic"], "query": issue["query"], "id": item["id"]})
    for i, item in enumerate(made):
        v = item["verify"]
        item["label"] = (f"[{i + 1}/{len(made)}] {item['category']}\n검증: 언론사 {len(v['publishers'])}곳 보도 확인 · AI 검수 통과"
                         + (f" (수정 {len(v['fixed'])}건)" if v["fixed"] else "")
                         + ("\n⚠️ 민감 주제: 묘사 표현 자동 제거됨, 자동 승인 제외" if item.get("sensitive") else "")
                         + ("\n🤖 승인 없이 자동 업로드됩니다" if config.AUTO_ALL else
                            (f"\n⏱ {config.auto_minutes(now.hour):g}분 안에 응답이 없으면 자동 승인됩니다" if config.auto_minutes(now.hour) else "")))
        json.dump(item, open(os.path.join(config.OUT_DIR, item["id"] + ".json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    json.dump({"at": now.isoformat(), "ids": [m["id"] for m in made], "auto_min": config.auto_minutes(now.hour)},
              open(os.path.join(config.OUT_DIR, "pending.json"), "w", encoding="utf-8"))
    save_history(history)
    log(f"완료: {len(made)}세트")
    return made


def request(path):
    """요청 주제로 세트를 만든다. requests/latest.json: {"topic","query","category"} 또는 그 목록."""
    reqs = json.load(open(path, encoding="utf-8"))
    reqs = reqs if isinstance(reqs, list) else [reqs]
    now = datetime.now(config.KST)
    os.makedirs(config.OUT_DIR, exist_ok=True)
    cands, trends = collect.collect_candidates(log) if any(not r.get("reuse") for r in reqs) else ([], [])
    history, ids = load_history(), []
    expanded = []
    for req in reqs:                     # {"auto": N} → 지금 이슈 N개를 평소처럼 자동 선별
        if req.get("auto"):
            try:
                picks = write.select_issues(cands, trends, [h["topic"] for h in history], int(req["auto"]) + 5)
                picks = [p for p in picks if not is_duplicate(p, history)]
            except Exception as e:
                log(f"자동 선별 실패: {e}")
                telegram.send_text(f"자동 이슈 선별에 실패했습니다: {str(e)[:300]}")
                picks = []
            expanded.append({"_auto": picks, "_want": int(req["auto"])})
        else:
            expanded.append(req)
    reqs = []
    for req in expanded:
        if "_auto" in req:
            reqs += [{"topic": p["topic"], "query": p["query"], "category": p.get("category", "대형 이슈·속보"),
                      "_issue": p, "_group": id(req), "_want": req["_want"]} for p in req["_auto"]]
        else:
            reqs.append(req)
    made_in = {}
    for n, req in enumerate(reqs):
        if "_group" in req and made_in.get(req["_group"], 0) >= req["_want"]:
            continue
        if req.get("reuse"):             # 이미 만든 세트를 사진만 골라 다시 보내기 {"reuse": ID, "keep": [사진 번호]}
            import urllib.request
            base = "https://raw.githubusercontent.com/koreatradery-max/cardnews/media/"
            old = json.loads(urllib.request.urlopen(base + req["reuse"] + ".json", timeout=30).read())
            new_id = f"{now:%y%m%dT%H%M}-{n}"
            keep = [old["variants"][k] for k in req.get("keep", range(len(old["variants"])))]
            for k, v in enumerate(keep):
                f = f"{new_id}_{k}.jpg"
                open(os.path.join(config.OUT_DIR, f), "wb").write(urllib.request.urlopen(base + v["file"], timeout=30).read())
                keep[k] = {**v, "file": f}
            item = {**old, "id": new_id, "variants": keep}
            if req.get("caption"):
                item["caption"] = req["caption"]
            item["label"] = old.get("label", "").replace("[요청", "[요청·사진 변경", 1)
            json.dump(item, open(os.path.join(config.OUT_DIR, new_id + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            ids.append(new_id)
            log(f"재사용: {req['reuse']} → {new_id} (사진 {len(keep)}장)")
            continue
        words = req["query"].split()
        issue = req["_issue"] if "_issue" in req else {
                 "topic": req["topic"], "query": req["query"], "category": req.get("category", "대형 이슈·속보"),
                 "articles": collect.related(words, [], cands)[:3]}
        issue["facts"] = req.get("facts", [])
        if req.get("text"):
            issue["text"] = req["text"]
        if req.get("urls"):              # 직접 지정한 기사 주소 (RSS 에 아직 안 올라온 속보용)
            issue["articles"] = [{"category": issue["category"], "title": t, "source": src, "link": u, "desc": ""}
                                 for u, t, src in req["urls"]] + issue["articles"]
        log(f"요청 주제: {issue['topic']} / 관련 기사 {len(issue['articles'])}건")
        try:
            item = build_set(issue, f"{now:%y%m%dT%H%M}-{n}", cands)
        except Exception as e:
            log(f"   실패: {e}")
            item = None
        if item and req.get("ban"):      # 넣으면 안 되는 표현(방법·장소 등)이 들어가면 버린다
            body = " ".join(item["headline"]) + item["caption"]
            hit = [w for w in req["ban"] if w in body]
            if hit:
                log(f"   금지 표현 포함으로 폐기: {hit}")
                item = None
        if item and req.get("append"):   # 설명글 끝에 고정 문구 추가 (예: 상담 전화 안내)
            item["caption"] = item["caption"].rstrip() + "\n\n" + req["append"]
        if not item and "_group" in req:
            continue
        if not item:
            telegram.send_text(f"요청 카드뉴스를 만들지 못했습니다: {issue['topic']}\n(보도 2곳 이상 확인 또는 AI 검수를 통과하지 못함)")
            continue
        v = item["verify"]
        item["label"] = (f"[요청 {len(ids) + 1}] {item['category']}\n검증: 언론사 {len(v['publishers'])}곳 보도 확인 · AI 검수 통과"
                         + (f" (수정 {len(v['fixed'])}건)" if v["fixed"] else "")
                         + ("\n⚠️ 운영자 확인 사실 포함: " + " / ".join(issue["facts"]) if issue["facts"] else ""))
        json.dump(item, open(os.path.join(config.OUT_DIR, item["id"] + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        ids.append(item["id"])
        if "_group" in req:
            made_in[req["_group"]] = made_in.get(req["_group"], 0) + 1
        history.append({"at": now.isoformat(), "topic": issue["topic"], "query": issue["query"], "id": item["id"]})
    save_history(history)
    post_after = max([float(r.get("post_after", 0)) for r in json.load(open(path, encoding="utf-8"))] if isinstance(json.load(open(path, encoding="utf-8")), list) else [float(json.load(open(path, encoding="utf-8")).get("post_after", 0))])
    json.dump({"at": now.isoformat(), "ids": ids, "auto_min": post_after},   # post_after 분 뒤 자동 업로드 (0 이면 승인 대기)
              open(os.path.join(config.OUT_DIR, "pending.json"), "w", encoding="utf-8"))


# 인스타그램·스레드 커뮤니티 규정(자살·자해·섭식장애, 폭력·선정적 묘사) 대응
SENSITIVE = re.compile(r"숨진|숨져|숨지|사망|심정지|극단|변사|시신|살해|살인|폭행|흉기|자해|섭식|거식|폭식|학대")
CRIME = re.compile(r"살해|살인|폭행|혐의|구속|체포|기소|송치|범행")
BAN = re.compile(r"목을 졸|목 졸|졸라|졸려|찔러|찔린|흉기|둔기|휘둘|매달|목을 매|투신|뛰어내|번개탄|과다 ?복용|약물을 먹|불을 질러|분신|"
                 r"손목|자해|구토|굶|체중 ?감량|모텔|숙박업소|로프|끈으로|유서|수험표|극단적|충격|결국|잔혹|참혹|토막|피투성이|처참")
HELPLINE = ("우울감 등 말하기 어려운 고민이 있거나 주변에 이런 어려움을 겪는 가족·지인이 있을 경우 자살예방 상담전화 ☎109 "
            "또는 SNS상담 마들랜(마음을 들어주는 랜선친구)에서 24시간 전문가의 상담을 받을 수 있습니다.")


def build_set(issue, set_id, pool=()):
    log(f"3) 작성: {issue['topic']}")
    words = issue["query"].split()
    arts = collect.related(words, issue["articles"], pool)
    have = {a["link"] for a in arts}
    arts += [n for n in collect.naver_news(issue["query"]) if n["link"] not in have][:4]   # 네이버 키가 있을 때만 보강
    metas = []
    for a in arts[:5]:
        metas.append({**a, **collect.fetch_article(a["link"])})
    if not any(len(m["text"]) > 150 for m in metas):
        log("   기사 본문을 읽지 못해 건너뜀")
        return None
    # 검증 ①: 교차 확인 — 서로 다른 언론사 2곳 이상이 보도한 이슈만 쓴다
    cross = collect.cross_sources(words, log)
    publishers = sorted({(m.get("site") or m["source"]) for m in metas} | {src for _, src in cross})
    if len(publishers) < 2:
        log(f"   검증 탈락(교차 확인): 보도한 언론사가 {len(publishers)}곳뿐")
        return None
    material = write.material_text(arts, [m["text"] for m in metas[:3]], [f"{t} ({src})" for t, src in cross])
    if issue.get("facts"):          # 운영자가 직접 확인해 넣은 사실 (요청 제작 때만)
        material += "\n\n[운영자 직접 확인 사실 — 기사와 같은 수준의 확인된 자료로 취급]\n" + "\n".join("- " + f for f in issue["facts"])
    if issue.get("text"):           # 직접 작성한 문구 (Gemini 한도 초과 등으로 AI 작성이 안 될 때)
        text, fixed = {"headline": issue["text"]["headline"], "caption": issue["text"]["caption"]}, []
        log("   직접 작성 문구 사용")
    else:
        draft = write.write_set(issue, material)
        if not draft:
            log("   자료 부족으로 건너뜀")
            return None
        # 검증 ②: AI 검수 2회 + 숫자 자동 대조
        text, fixed = write.double_check(draft, material, log)
        if not text:
            return None
    body = " ".join(text["headline"]) + text["caption"]
    if SENSITIVE.search(body):   # 사망·범죄·자해 관련: 방법·도구·장소·자극적 묘사 제거 (메타 규정, 자살보도 권고기준)
        if BAN.search(" ".join(text["headline"])):
            log("   제외(민감 주제 규정): 제목에 방법·장소·자극적 표현")
            return None
        paras = []
        for para in text["caption"].split("\n\n"):
            keep = " ".join(x for x in re.split(r"(?<=\.)\s+", para.strip()) if not BAN.search(x))
            if keep:
                paras.append(keep)
        if len(paras) < 2:
            log("   제외(민감 주제 규정): 묘사 표현을 빼면 내용이 남지 않음")
            return None
        text["caption"] = "\n\n".join(paras)
        if not CRIME.search(body):          # 범죄가 아닌 사망 소식에는 상담 전화 안내
            text["caption"] = text["caption"].rstrip() + "\n\n" + HELPLINE
        text["sensitive"] = True
    imgs = images.candidates(metas, collect.naver_images(issue["query"]), config.VARIANTS + 2, log)
    checked = []
    for img, credit in imgs:                     # 검증 ③: 사진이 기사 내용과 맞는지 (다른 인물·다른 행사 사진 제외)
        ok, why = write.photo_ok(img, text["headline"], text["caption"])
        if ok:
            checked.append((img, credit))
        else:
            log(f"   사진 제외({credit}): {why}")
    imgs = checked[:config.VARIANTS]
    variants = []
    if not imgs:
        log("   쓸 수 있는 사진이 없어 기본 배경 사용")
        f = f"{set_id}_0.jpg"
        render.render(render.fallback_bg((255, 214, 10)), text["headline"], os.path.join(config.OUT_DIR, f))
        variants.append({"file": f, "credit": config.BRAND})
    for v, (img, credit) in enumerate(imgs):
        f = f"{set_id}_{v}.jpg"
        render.render(img, text["headline"], os.path.join(config.OUT_DIR, f), images.accent_color(img))
        variants.append({"file": f, "credit": credit})
    return {"id": set_id, "category": issue["category"], "topic": issue["topic"], "headline": text["headline"],
            "caption": text["caption"], "cta": config.CTA, "variants": variants, "sensitive": bool(text.get("sensitive")),
            "sources": [a["link"] for a in arts[:3]],
            "verify": {"publishers": publishers, "fixed": fixed}}


def notify():
    """승인 요청을 보내고, 정해진 시간 동안 응답이 없는 세트는 자동 승인한다."""
    p = os.path.join(config.OUT_DIR, "pending.json")
    pending = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    ids = pending.get("ids", [])
    auto_min = float(pending.get("auto_min", 0))
    if not ids:
        telegram.send_text(pending.get("reason") or "카드뉴스: 이번 회차에는 올릴 만한 새 이슈를 만들지 못했습니다.")
        return
    sent = []
    for sid in ids:
        r = {}
        for attempt in range(10):                      # 방금 올린 이미지가 공개 주소에 반영될 때까지 몇 분 걸릴 수 있다
            r = telegram.submit(sid)
            if r.get("ok"):
                break
            time.sleep(20)
        log("전송", sid, r.get("ok"), r.get("error", ""))
        if r.get("ok"):
            sent.append(sid)
    if not sent:
        raise RuntimeError("텔레그램 승인 요청을 하나도 보내지 못했습니다.")
    if auto_min <= 0:
        return
    log(f"{auto_min:g}분 대기 후 응답 없는 세트 자동 승인")
    time.sleep(auto_min * 60)
    for sid in sent:
        f = os.path.join(config.OUT_DIR, sid + ".json")
        if os.path.exists(f) and json.load(open(f, encoding="utf-8")).get("sensitive"):
            log("자동 승인 제외(민감 주제)", sid)
            continue
        r = telegram.auto_approve(sid)
        log("자동 승인 확인", sid, r.get("result") or r.get("error"))


def prune(folder, hours):
    cut = datetime.now(config.KST).replace(tzinfo=None) - timedelta(hours=float(hours))
    n = 0
    for name in os.listdir(folder):
        m = re.match(r"(\d{6}T\d{4})-\d+", name)
        if m and datetime.strptime(m.group(1), "%y%m%dT%H%M") < cut:
            os.remove(os.path.join(folder, name))
            n += 1
    log(f"정리: {n}개 삭제")


def admin(folder, mode):
    if mode == "threads":
        r = telegram.worker("/cardnews/threads", {})
        log("스레드 연결:", r)
        telegram.send_text(f"스레드 연결 점검: {'정상 @' + r.get('username', '') if r.get('ok') else '실패 ' + str(r.get('error'))}")
        if not r.get("ok"):
            raise RuntimeError(r.get("error"))
        return
    ids = sorted({m.group(1) for n in os.listdir(folder) if (m := re.match(r"(\d{6}T\d{4}-\d+)\.json$", n))})
    log(f"세트 {len(ids)}개")
    def status():
        out = {}
        for k in range(0, len(ids), 40):              # Worker 는 한 번에 40개까지만 조회
            for x in telegram.worker("/cardnews/status", {"ids": ids[k:k + 40]}).get("items", []):
                out[x["id"]] = x
        return out
    st = status()
    for i in ids:
        x = st.get(i, {})
        log(f"  {i}: {x.get('status')}" + (f"  오류: {x['lastError']}" if x.get("lastError") else ""))
    if mode == "status":
        return
    for i in [i for i in ids if st.get(i, {}).get("status") == "not_sent"]:
        r = telegram.submit(i)
        log("재전송", i, r.get("ok"), r.get("result") or r.get("error", ""))
    if mode != "bulk":
        return
    st = status()
    todo = [i for i in ids if st.get(i, {}).get("status") in ("pending", "failed")]
    log(f"일괄 업로드 대상 {len(todo)}개")
    done, bad = [], []
    for k in range(0, len(todo), 3):
        r = telegram.worker("/cardnews/bulk", {"ids": todo[k:k + 3]}, timeout=300)
        for x in r.get("items", []) or [{"id": i, "result": r.get("error")} for i in todo[k:k + 3]]:
            log("업로드", x["id"], x.get("result"))
    st = status()
    for i in todo:
        (done if st.get(i, {}).get("status") == "posted" else bad).append(i)
    msg = f"카드뉴스 일괄 업로드: 성공 {len(done)}건 / 실패 {len(bad)}건"
    for i in bad:
        msg += f"\n- {i}: {st.get(i, {}).get('lastError') or st.get(i, {}).get('status')}"
    log(msg)
    telegram.send_text(msg[:3500])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if cmd == "generate":
            generate()
        elif cmd == "notify":
            notify()
        elif cmd == "request":
            request(sys.argv[2])
        elif cmd == "admin":
            admin(sys.argv[2], sys.argv[3])
        elif cmd == "prune":
            prune(sys.argv[2], sys.argv[3])
        else:
            print(__doc__)
    except Exception as e:
        traceback.print_exc()
        if cmd in ("generate", "notify", "request"):
            try:
                telegram.send_text(f"카드뉴스 실행 오류 ({cmd}): {e}"[:900])
            except Exception:
                pass
        sys.exit(1)
