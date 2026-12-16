# -*- coding: utf-8 -*-
"""
GitHub Actions 하루 1회 실행: 식품안전나라 COOKRCP01 수집 → 바뀐 레시피만 새 업데이트 파일 생성 → 서명.

필요한 환경 변수 (GitHub Secrets, 로그에 출력하지 않음)
  FSK_API_KEY        식품안전나라 인증키
  AISK_SIGNING_KEY   이 자동 배포 전용 ECDSA P-256 서명 비밀키(PEM)

공개 저장소에 올라가는 것은 공공 레시피 원본 행(이용허락범위 제한 없음)과 서명·해시뿐이다.
인증키·서명 비밀키·개인 정보는 파일에 쓰지 않는다. 마지막에 결과물에 인증키가 없는지 검사한다.
"""
import base64
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.request

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://openapi.foodsafetykorea.go.kr/api/{key}/COOKRCP01/json/{start}/{end}"
FORMAT = 1
KEEP_DELTAS = 60
SOURCE = "식품의약품안전처 식품안전나라 조리식품의 레시피 DB (COOKRCP01)"


def fail(msg):
    print("[중단]", msg)
    sys.exit(1)


def call(key, start, end):
    url = API.format(key=key, start=start, end=end)
    req = urllib.request.Request(url, headers={"User-Agent": "AISmartKitchen-Updater/1.0"})
    last = ""
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                body = json.loads(r.read().decode("utf-8"))
            if "COOKRCP01" not in body:
                fail("API 오류 응답: " + json.dumps(body.get("RESULT", {}), ensure_ascii=False)[:200])
            res = body["COOKRCP01"].get("RESULT", {})
            if res.get("CODE") not in ("INFO-000", None):
                fail(f"API 결과 코드 {res.get('CODE')} {res.get('MSG')}")
            return body["COOKRCP01"]
        except SystemExit:
            raise
        except Exception as e:  # 네트워크 일시 오류 재시도 (메시지에서 키 제거)
            last = f"{type(e).__name__}: {str(e).replace(key, '***')}"
            print(f"  재시도 {attempt + 1}: {last}")
            time.sleep(5 * (attempt + 1))
    fail("네트워크 오류 " + last)


def gz(obj):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    return buf.getvalue()


def write_pack(name, version, kind, rows, frm):
    data = gz({"format": FORMAT, "dataset": "COOKRCP01", "version": version, "kind": kind, "from": frm, "source": SOURCE, "rows": rows})
    with open(os.path.join(ROOT, "packs", name), "wb") as f:
        f.write(data)
    return {"file": f"packs/{name}", "from": frm, "to": version, "rows": len(rows), "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def row_hash(r):
    return hashlib.sha256(json.dumps(r, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def norm(t):
    return re.sub(r"[\s\W_]+", "", t or "").lower()


def main():
    key = os.environ.get("FSK_API_KEY", "").strip()
    pem = os.environ.get("AISK_SIGNING_KEY", "").strip()
    if not key or not pem:
        fail("Secrets(FSK_API_KEY, AISK_SIGNING_KEY)가 설정되지 않았습니다.")
    signer = serialization.load_pem_private_key(pem.encode(), None)
    del pem
    fields = json.load(open(os.path.join(ROOT, "scripts", "fields.json"), encoding="utf-8"))
    m = json.load(open(os.path.join(ROOT, "manifest.json"), encoding="utf-8"))
    with open(os.path.join(ROOT, m["full"]["file"]), "rb") as f:
        prev = {r["RCP_SEQ"]: r for r in json.loads(gzip.decompress(f.read()).decode("utf-8"))["rows"]}

    first = call(key, 1, 1)
    total = int(first.get("total_count", "0"))
    src, start = [], 1
    while start <= total:
        end = min(start + 999, total)
        src += call(key, start, end).get("row", [])
        start = end + 1
        time.sleep(1)
    del key
    print(f"식품안전나라 API: total_count {total}, 받은 행 {len(src)}")

    # 앱 내장 데이터와 같은 기준: 재료·조리 단계가 없는 행, 같은 메뉴명+재료의 다른 번호 중복 제외
    seen = {norm(r["RCP_NM"]) + "|" + norm(r["RCP_PARTS_DTLS"]): s for s, r in prev.items()}
    new, skipped = {}, 0
    for r in src:
        c = {k: (r.get(k) or "") for k in fields}
        steps = [c.get(f"MANUAL{i:02d}", "").strip() for i in range(1, 21)]
        ck = norm(c["RCP_NM"]) + "|" + norm(c["RCP_PARTS_DTLS"])
        if not c["RCP_SEQ"] or not c["RCP_NM"].strip() or not re.search(r"[가-힣A-Za-z]", c["RCP_PARTS_DTLS"]) \
                or not any(steps) or seen.get(ck, c["RCP_SEQ"]) != c["RCP_SEQ"]:
            skipped += 1
            continue
        seen[ck] = c["RCP_SEQ"]
        new[c["RCP_SEQ"]] = c
    print(f"제외(재료·단계 없음 또는 중복): {skipped}행")
    if len(new) < 0.5 * len(prev):
        fail(f"받은 레시피({len(new)})가 이전({len(prev)})의 절반 미만 → API 이상으로 보고 배포하지 않음")

    changed = [r for s, r in sorted(new.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0)
               if s not in prev or row_hash(prev[s]) != row_hash(r)]
    status = {"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "api_total": total,
              "recipes": len(prev), "version": m["version"], "changed": len(changed)}
    if changed:
        v = m["version"] + 1
        delta = write_pack(f"delta-v{v}.json.gz", v, "delta", changed, v - 1)
        merged = dict(prev)
        merged.update({r["RCP_SEQ"]: r for r in changed})
        full = write_pack(f"full-v{v}.json.gz", v, "full", list(merged.values()), 0)
        old_full = m["full"]["file"]
        m.update({"version": v, "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                  "recipes": len(merged), "full": full, "signer": "github-actions"})
        m["deltas"] = (m.get("deltas", []) + [delta])[-KEEP_DELTAS:]
        body = json.dumps(m, ensure_ascii=False, indent=1).encode("utf-8")
        sig = signer.sign(body, ec.ECDSA(hashes.SHA256()))
        open(os.path.join(ROOT, "manifest.json"), "wb").write(body)
        open(os.path.join(ROOT, "manifest.json.sig"), "w", encoding="ascii").write(base64.b64encode(sig).decode())
        if old_full != full["file"]:
            os.remove(os.path.join(ROOT, old_full))
        keep = {d["file"] for d in m["deltas"]}
        for fn in os.listdir(os.path.join(ROOT, "packs")):
            if fn.startswith("delta-") and f"packs/{fn}" not in keep:
                os.remove(os.path.join(ROOT, "packs", fn))
        added = sum(1 for r in changed if r["RCP_SEQ"] not in prev)
        status.update({"version": v, "recipes": len(merged), "added": added})
        print(f"v{v} 배포: 새 레시피 {added}개, 바뀐 레시피 {len(changed) - added}개")
    else:
        print(f"변경 없음: v{m['version']} 유지")
    json.dump(status, open(os.path.join(ROOT, "status.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # 결과물에 인증키가 섞이지 않았는지 검사
    k = os.environ.get("FSK_API_KEY", "").strip().encode()
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d != ".git"]
        for fn in files:
            b = open(os.path.join(base, fn), "rb").read()
            if k and (k in b or (fn.endswith(".gz") and k in gzip.decompress(b))):
                fail(f"인증키가 {fn} 에 포함되어 배포를 중단합니다")
    print("인증키 포함 검사: 없음")


if __name__ == "__main__":
    main()
