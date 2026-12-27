"""공시 한 장 인스타 자동 게시 (Instagram API, 비즈니스 통합 로그인 + 시스템 사용자 토큰).

토큰은 코드에 넣지 않는다. 실행 환경의 네트워크 비밀값이 graph.facebook.com 요청에
Authorization: Bearer 헤더로 붙는다고 가정한다.

사용: python3 tools/publish.py            # 아직 안 올린 가장 앞 번호 1편 게시
      python3 tools/publish.py --check    # 계정 확인만
      python3 tools/publish.py --dry-run  # 무엇을 올릴지만 출력
폴더 규칙: NNN/01.jpg ~ NN.jpg, NNN/caption.txt. 게시 기록은 posted.txt (NNN media_id 날짜).
"""
import json, os, sys, time, urllib.parse, urllib.request, datetime

API = "https://graph.facebook.com/v23.0"
IG_USER_ID = "17841454778840488"  # gongsi_onepage
RAW = "https://raw.githubusercontent.com/dmlcjs715-ux/gongsi-onepage-images/main"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def call(method, path, **params):
    data = urllib.parse.urlencode(params).encode() if method == "POST" else None
    url = f"{API}/{path}" + ("" if method == "POST" or not params else "?" + urllib.parse.urlencode(params))
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"API 오류 {e.code} {path}: {e.read().decode()[:500]}")

def posted():
    p = os.path.join(ROOT, "posted.txt")
    return {l.split()[0] for l in open(p, encoding="utf-8")} if os.path.exists(p) else set()

def next_folder():
    done = posted()
    for d in sorted(x for x in os.listdir(ROOT) if x.isdigit() and len(x) == 3):
        if d not in done and os.path.exists(os.path.join(ROOT, d, "caption.txt")):
            return d

def wait_ready(cid):
    for _ in range(30):
        s = call("GET", cid, fields="status_code").get("status_code")
        if s == "FINISHED": return
        if s in ("ERROR", "EXPIRED"): sys.exit(f"컨테이너 실패 {cid}: {s}")
        time.sleep(5)
    sys.exit(f"컨테이너 대기 시간 초과 {cid}")

def main():
    me = call("GET", IG_USER_ID, fields="id,username")
    print("계정:", me.get("username"))
    if "--check" in sys.argv: return
    d = next_folder()
    if not d: print("올릴 게시물 없음"); return
    imgs = sorted(f for f in os.listdir(os.path.join(ROOT, d)) if f.endswith(".jpg"))[:10]
    caption = open(os.path.join(ROOT, d, "caption.txt"), encoding="utf-8").read().strip()
    print("게시 대상:", d, len(imgs), "장")
    # 중복 게시 방지: 지난번 posted.txt push가 빠졌어도 같은 글을 두 번 올리지 않는다.
    kst = datetime.timezone(datetime.timedelta(hours=9))
    recent = call("GET", f"{IG_USER_ID}/media", fields="id,timestamp,caption", limit="5").get("data", [])
    for m in recent:
        if (m.get("caption") or "").strip()[:60] == caption[:60]:
            day = datetime.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(kst).date()
            print(f"이미 게시됨: {d} {m['id']} {day} (posted.txt 기록만 추가)")
            if "--dry-run" not in sys.argv:
                with open(os.path.join(ROOT, "posted.txt"), "a", encoding="utf-8") as fp:
                    fp.write(f"{d} {m['id']} {day}\n")
            return
    today = datetime.datetime.now(kst).date()
    if recent and datetime.datetime.strptime(recent[0]["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(kst).date() == today:
        print("오늘 이미 1편 게시됨, 건너뜀"); return
    if "--dry-run" in sys.argv: return
    uid = IG_USER_ID
    kids = []
    for f in imgs:
        c = call("POST", f"{uid}/media", image_url=f"{RAW}/{d}/{f}", is_carousel_item="true")["id"]
        wait_ready(c); kids.append(c)
    car = call("POST", f"{uid}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]
    wait_ready(car)
    try:
        mid = call("POST", f"{uid}/media_publish", creation_id=car)["id"]
    except SystemExit as e:
        # 2026-12-24~27: media_publish가 403(subcode 2207051)을 돌려줘도 실제로는 게시된 일이 반복됨.
        # 재시도하지 않고 계정 최근 게시물에서 같은 캡션을 찾으면 게시된 것으로 기록한다.
        time.sleep(20)
        hit = [m for m in call("GET", f"{IG_USER_ID}/media", fields="id,caption", limit="3").get("data", [])
               if (m.get("caption") or "").strip()[:60] == caption[:60]]
        if not hit:
            raise
        print("media_publish 오류가 났지만 실제로 게시됨:", e)
        mid = hit[0]["id"]
    link = call("GET", mid, fields="permalink").get("permalink", "")
    with open(os.path.join(ROOT, "posted.txt"), "a", encoding="utf-8") as fp:
        fp.write(f"{d} {mid} {datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date()}\n")
    print("게시 완료:", d, link)

if __name__ == "__main__":
    main()
