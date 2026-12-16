# 오늘 뭐 먹지? 레시피 업데이트 파일

가족용 레시피 앱 "오늘 뭐 먹지? (AI SMART KITCHEN)"이 로그인·인증 없이 내려받는 **레시피 업데이트 파일**입니다.

- `manifest.json` / `manifest.json.sig` : 최신 데이터 버전, 파일 목록(크기·SHA-256)과 전자서명(ECDSA P-256)
- `packs/delta-vN.json.gz` : 이전 버전에서 새로 생기거나 바뀐 레시피만 / `packs/full-vN.json.gz` : 전체
- `status.json` : 마지막 자동 확인 결과
- `.github/workflows/daily-update.yml` : 하루 1회 자동 수집·배포 (GitHub Actions)

## 데이터 출처 · 이용 조건
- 출처: **식품의약품안전처 식품안전나라 「조리식품의 레시피 DB」(COOKRCP01)**
- 공공데이터포털 표시 이용허락범위: **제한 없음** (https://www.data.go.kr/data/15060073/openapi.do)
- 원본 행을 그대로 담았으며(재료·조리 단계가 없는 행과 중복은 제외), 내용을 만들거나 바꾸지 않았습니다.
- 사진은 이 저장소에 올리지 않습니다(원본 제공 주소만 포함).

## 들어 있지 않은 것
인증키, 서명 비밀키, 개인 정보, 가족 데이터(즐겨찾기·냉장고·식단 등)는 이 저장소에 없습니다.
인증키와 자동 배포용 서명키는 GitHub Secrets 에만 있습니다.
