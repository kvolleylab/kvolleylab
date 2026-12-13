# 드래프트 관리자 저장 경계와 추가 검증

상태: 독립 개발 브랜치의 추가 검증. 운영 저장·병합·배포는 수행하지 않았다.
기준 운영 main은 `b0f42c06c6911174d9833ed8c3ca9a1d088786b5`이며,
이번 추가 작업의 출발점은 PR #451 head `b482f5d86c47694687a837af22214031b6b6ae03`이다.

## 원래 필수 검사의 의미

기존 `draft:live-admin-storage`는 PR #199의 모델·신청자·지명권 회귀와 별도로
**운영 관리자 저장 및 드래프트 화면의 시각 검수**가 실행되지 않았음을 기록한다.
`docs/DRAFT_BOARD_v1.md`와 `docs/validation/draft-board-ui-20261029.md`는 실제
사용자 토큰을 브라우저에 입력하는 인증→저장→재조회 경로를 별도 미검증으로 명시한다.
이번 읽기·격리 검증은 해당 필수 검사를 대체하지 않는다. 원래 ID는 **NOT RUN**을 유지한다.

| 동작 | 실제 경계 |
|---|---|
| `v-league-draft.html` 관리자 연결 | GitHub 저장소 push 권한과 사용자 login 조회 |
| 관리자 저장 | GitHub Contents API `PUT`, repository `kvolleylab/kvolleylab` |
| 운영 저장 브랜치 | `data/drafts/index.json`의 `data/draft-board` |
| 운영 대상 파일 | `data/drafts/2026-27/men.json`, `women.json` |
| 저장 내용 | 새 revision, 변경 상태, actor·사유·전후 기록을 포함한 audit |
| 충돌 보호 | 현재 content SHA를 PUT에 포함; 충돌·권한 실패·응답 유실 시 성공 표시 금지 |
| 토큰 | 탭 private 메모리만 사용, 새로고침하면 인증 해제 |
| 기존 localStorage 관리자 표시 | 저장 권한을 부여하지 않음 |
| 신청자 CSV | `draft-hub-v2.mjs`의 Blob 다운로드; 관리자 영구 저장과 별개 |
| Supabase | 이 드래프트 저장 경로에서 사용하지 않음 |

공개 페이지는 운영 입력 브랜치를 먼저 읽고, 실패하면 배포된 정적 자료와 연결 지연 안내를
사용한다. 따라서 main이 아닌 브랜치라는 이유로 `data/draft-board`를 테스트 저장소로
사용해서는 안 된다. 공개 이용자가 바로 읽는 실제 운영 데이터다.

## 신규 격리 Chromium 회귀

파일: `tests/draft-audit-isolated-v2.test.mjs`.

기존 store/JSDOM 테스트에서 이미 검증하는 모든 모델 경우를 중복 작성하지 않고,
실제 Chromium에서 실제 페이지 HTML과 모듈을 실행하는 저장 경계에 집중한다.

- fresh context와 loopback 전용 정적 서버를 사용한다. 서비스 워커와 WebSocket은 차단한다.
- 실제 페이지·모듈·설정은 수정하지 않는다. GitHub API 요청은 모두 가로채 fixture로 응답한다.
- 인증에는 서비스에서 유효하지 않은 fake token만 사용한다. 외부 요청은 전송하지 않는다.
- PUT은 임시 디렉터리의 fixture JSON만 갱신한다. 완료 후 임시 디렉터리를 삭제한다.
- 실제 폼 저장→revision/audit 증가→새로고침 재조회→인증 해제를 확인한다.
- localStorage 표시만으로 편집 불가, 409 충돌과 403 권한 실패 시 입력 보존·성공 표시 금지,
  저장 응답 유실 후 무조건 재시도 차단·단 한 번의 fixture 변경을 확인한다.
- 별도 브라우저 안전 검사에서 POST/PUT/PATCH/DELETE가 loopback 서버에도 도달하지
  않았음을 서버 수신 카운터로 확인한다.
- 공개 UI의 코드 증거 검사에서 필수 asset 누락·hash 불일치를 PASS로 처리하지 않는다.

초기 2026-11-30 로컬 실행은 **9 PASS / 0 FAIL / 0 SKIPPED**, 약 3.97초였다.
공개 표시 계약 회귀를 추가한 수정본은 **16 PASS / 0 FAIL / 0 SKIPPED**, 약 5.85초다.
Node 24, Playwright 1.56.1, Chromium build 1194를 사용했다.
이 결과는 실제 운영 GitHub 권한과 저장 성공을 증명하지 않는다.

```sh
KVL_PLAYWRIGHT_PATH=/path/to/node_modules/playwright \
node --experimental-vm-modules --test --test-reporter=tap \
  tests/draft-audit-isolated-v2.test.mjs
```

## 운영 공개 UI의 읽기 전용 관측

파일: `scripts/quality_audit/draft_live_readonly_v2.mjs`.

남녀 각각 1440·390·360px의 여섯 fresh context에서 공개 페이지를 관측한다.
로그인 상태·쿠키·토큰을 제공하지 않으며 관리자 인증 대화상자는 빈 입력 상태로 열고 닫는다.
모든 GET/HEAD 이외 요청과 WebSocket을 차단하고, 허용 origin은 공식 사이트 및 공개
드래프트 JSON을 읽는 GitHub API로 제한한다. GitHub Authorization 헤더가 있는 요청도
허용하지 않는다. 실제 페이지에서 관측된 `https://cdn.jsdelivr.net`의
`/gh/orioncactus/pretendard/dist/web/static/pretendard.css`와 해당 경로의 정해진
Pretendard `woff/woff2` 파일만 **GET** 예외로 허용한다. 실제 CSS가 참조하는
`/gh/orioncactus/pretendard/packages/pretendard/dist/web/static/` prefix도 같은 정확한
파일명·weight·extension 규칙으로만 허용한다. 다른 CDN 경로·스크립트·query·
인증정보 URL·메서드는 허용하지 않는다. 차단된 쓰기 시도도 0이 아니면 검사를 FAIL로 한다.
차단된 읽기 요청이나 WebSocket도 하나라도 남으면 **NOT VERIFIED**이며, 외부 추적 요청도
예외로 PASS 처리하지 않는다. origin/path/차단 사유를 보고서에 남긴다. context를 닫아
네트워크 증거를 확정한 뒤 최종 판정한다.
요청의 인증 헤더·본문·전체 query를 증거에 저장하지 않는다.

검증 항목은 남녀 선택, **원본 모델의 28개 고유 지명권과 실제 공개 표시 대상 ID 집합의 일치**,
페이지 로드 오류, 문서 가로 넘침, 익명 편집 도구 비노출, 빈 토큰 대화상자 열기·닫기다.
기존 공개 화면은 4라운드 일곱 권리가 모두 `passed`인 경우에만 해당 행을 숨긴다.
따라서 21개로 고정하거나 최소 개수만 통과시키지 않는다. 원본 모델에서 표시 대상 ID를
계산한 뒤 DOM ID 전체와 비교하므로 누락·중복·엉뚱한 ID는 실패한다. 진행 중 4라운드는
28개 모두를 검증한다. 기존 `.db-edit` 클래스의 `right-detail`/`trade-detail`은 읽기 전용
상세로 구분하고, 실제 상세창에 편집 폼이 없는지도 확인한다. 기타 편집 action과 관리자
도구 노출은 계속 실패한다. 결과·추첨·거래 구역을 스크롤한
뒤 공개 전체 화면 screenshot과 그 SHA256를 저장한다.

페이지 HTML과 page/store/core/render 모듈 **5개 모두** 실제 응답을 수집하고 local review
파일의 SHA256와 비교한다. 하나라도 누락되거나 다르면 화면 관측 성공만으로 PASS를
표시하지 않고 NOT VERIFIED로 기록한다. 운영 입력 브랜치의 JSON은 live source이며
기능 commit의 정적 JSON과 동일하다고 주장하지 않는다. 저장소 실제 읽기 성공과 정적
fallback은 별도 `runtime_read_outcome`으로 구분한다. 실제 응답으로 받은 운영 설정의
저장소·브랜치·경로와 모델의 시즌·성별을 검증한다. GitHub Contents 응답은 decoded content의
Git blob SHA1을 응답 SHA와 대조하고 모델 SHA256·revision·공개 ID를 기록한다. 화면의
저장소 읽기/fallback 표시로 사용된 모델을 선택하고, runtime revision도 대조한다.
전체 JSON 및 모델 내부 audit 기록은 메모리에서만 다루며 증거 파일에 저장하지 않는다.

2026-11-30 로컬 실행의 여섯 화면은 `net::ERR_EMPTY_RESPONSE`로 완료되지 않았다.
환경 proxy를 이용한 원인 분리 관측에서는 `net::ERR_CERT_AUTHORITY_INVALID`가 발생했다.
인증서 검증을 우회하지 않았으며, 이를 운영 사이트 장애로 확정하지 않는다.
로컬 결과는 **6 NOT VERIFIED**, screenshot 없음, 운영 쓰기 없음이다.
실제 GitHub Actions의 공개 관측 결과와 artifact를 확인하기 전 운영 UI PASS로 보고하지 않는다.

### 실제 Actions에서 발견한 보조 검사 결함과 정정

head `6428ab5ec8777e29ed87816b8ffce7c9e4354762`의
[run 46361640327 attempt 1](https://github.com/kvolleylab/kvolleylab/actions/runs/46361640327/attempts/1)에서
보조 job `141658059444`는 여섯 화면 모두 고정 `DOM 28개` 대기로 20초 timeout을 기록했다.
운영 남녀 모델은 원본 28개를 보존하지만 4R이 전부 passed이므로 공개 DOM은 21개다.
이는 기존 `draft-board-render.mjs`와 `tests/draft-women.test.mjs`가 명시한 승인된 표시 계약이며,
새 보조 검사의 가정 오류다. 제품 회귀나 운영 데이터 손상으로 분류하지 않는다.
여성 공개 거래 상세 버튼의 `.db-edit` 클래스도 실제 편집 권한과 동일하지 않다.

| attempt 1 증거 | 관측 결과 |
|---|---|
| 공개 UI | 6 NOT VERIFIED, 각 TimeoutError |
| 배포 코드 | 여섯 화면 모두 필수 5개 asset hash 일치 |
| 요청 경계 | GET/HEAD 외 요청 0, 운영 쓰기 0 |
| 차단된 읽기 | 화면마다 원래 Pretendard CSS GET 1개 |
| artifact | `kvl-draft-public-46361640327-1`, 1,329 bytes, `report.json` 보존 |
| artifact SHA256 | `df513526785d87c276e43dd57eb90d6f0a220a2747e3c879f6b0255cbca6eede` |
| 당시 screenshot | 검사 대기 중단으로 없음 |

[원본 artifact 15350213423](https://github.com/kvolleylab/kvolleylab/actions/runs/46361640327/artifacts/15350213423)를
다운로드하여 ZIP hash를 API digest와 대조했다. 이 실패 기록은 정정 후 성공으로 덮어쓰지 않는다.

정정본은 완료/진행 중 남녀 모델, 공개 상세 버튼, 실제 편집 action 삽입, 지명권 누락·중복,
잘못된 소스 branch/division/blob SHA, 좁은 폰트 GET 예외를 격리 회귀로 검증한다.
실패 때도 가능한 경우 공개 screenshot과 수치 진단을 저장한다. 운영 페이지·모듈·데이터는
수정하지 않았다. 정정본의 실제 Actions 공개 6화면 결과는 새 commit 실행의 별도 증거로 확인해야 한다.

```sh
KVL_PLAYWRIGHT_PATH=/path/to/node_modules/playwright \
node scripts/quality_audit/draft_live_readonly_v2.mjs \
  --root . --output "$RUNNER_TEMP/kvl-draft-readonly"
```

출력은 저장소 밖의 `report.json` 및 관측에 성공한 공개 screenshot이다. 각 화면이 끝날
때 중간 보고서를 기록한다. 로그·보고서에는 공개 UI의 수치·코드 hash·차단 사유만 남기며
실제 토큰·회원 자료·비공개 MASTER를 읽거나 보존하지 않는다.

### 폰트 fallback을 놓친 보조 검사 판정의 정정

[run 46363575194](https://github.com/kvolleylab/kvolleylab/actions/runs/46363575194)의
head `bd68e5eb9aea26fc005a40e2b8e6b927c003abc8` 보조 보고서는 여섯 공개 화면을 PASS로
기록했으나, 네트워크 증거에는 각 화면마다 위 `packages/pretendard` 경로의 폰트 GET
12건 차단이 있었다. 원래 폰트가 아닌 fallback 화면이므로 이 기록만으로 원래 시각 상태가
검증되었다고 인정하지 않는다. 기존 보고서·screenshot은 당시 관측 증거로 보존한다.
운영 요청 쓰기는 0이었으며, 이는 폰트 자원 허용 경계와 PASS 판정의 검사 결함이다.

수정본은 `document.fonts.status === "loaded"`만 보지 않는다. 이 값은 로드가 실패한
font face가 있어도 loaded가 될 수 있다. 공개 화면에 실제 사용된 Pretendard weight를
계산하고, 브라우저의 `document.fonts.load`가 선택한 face가 **실제로 존재하며 loaded인지**
확인한다. 기본 family, 정의된 face 목록, weight별 확인 결과와 status를 보고서에 남긴다.
실패/error/loading 상태, 정의 누락, 빈 선택 결과, 15초 내 확인 미완료는 NOT VERIFIED다.
실제 공개 글자 내용은 보존하지 않고 고정 검증 문자열과 weight/status만 사용한다.

추가 회귀는 두 허용 prefix의 정확한 파일·GET만 허용, 경로/host/query/인증정보/확장자
변형 차단, 외부 추적 읽기·WebSocket·쓰기에 대한 실패 판정, 실제 Chromium에서 정의 없는
폰트 및 손상된 폰트의 silent fallback 차단을 검증한다. 로컬 font alias를 쓴 정상 예시는
FontFace 관측 코드의 합성 검증이며 운영 Pretendard 로드 증거로 사용하지 않는다.
기존 16개 검사를 보존하고 3개를 추가했다. 2026-11-30 최종 로컬 결과는
**19 PASS / 0 FAIL / 0 SKIPPED**, 약 6.17초이며 syntax 및 diff 검사를 통과했다.
실제 Actions 재검증은 별도로 확인하며, 이전 실행의 PASS를 새 판정의 통과로 재사용하지 않는다.

## 남는 운영 확인

격리 Chromium 검사가 모두 통과하고 운영 공개 UI 관측이 성공해도 실제 관리자
인증→운영 Contents PUT→재조회는 실행되지 않는다. 보조 증거를 원래 필수 ID의 PASS로
치환하거나 전체 배포 차단을 해제해서는 안 된다. 운영 원본 변경 금지 조건을 유지하는
이번 작업에서는 해당 저장 검사를 미실행으로 남긴다. 이 문서 작성 과정에서 서비스
계정·토큰·권한을 만들거나 실제 저장 브랜치·Supabase·회원 데이터를 변경하지 않았다.

## 2026-12-14 · 첫 실제 수정의 증거 대조

운영 기준 `1ca50abb34819142ee401f647640a1940162aba7`, 개발 기준 #467 `ea149e1e8399f96040f724707f7bd29a72efcf91`. 기존 격리 검증과 공개 검증의 역할을 유지한다. 기존 v2의 상수 결과를 변경 이력과 독립 검수 기록으로 판정하는 방식으로 바꿨다. 아직 인정된 운영 관리자 저장 기록은 없다. 기존 #455, 운영 페이지, 저장 모듈과 자료를 변경하지 않았다.

### 운영자가 실제로 수정하는 날

평소처럼 2026-27 해당 부문을 열고 실제 업무가 있을 때만 관리자 인증 후 수정한다. 저장 완료가 표시되면 **최신 저장 불러오기**로 같은 버전이 표시되는지 확인한다. 증거는 인증 완료 버전, 저장 완료 버전과 커밋 표시, 재조회 버전이다. 인증 입력란, 이름, 수정 사유, 개인 메모, 토큰, 네트워크 원문은 전달하거나 저장하지 않는다. 저장이 불확실하면 다시 제출하지 않는다. 일반 Git 작업이나 예약 처리만으로 인증된 관리자 저장이 증명되지 않는다.

### 읽기 전용 확인 순서

1. GitHub에서 신뢰할 수 있는 최신 운영 자료 브랜치를 원격 추적 참조로 확보한다. 명령은 로컬 원격 추적 참조만 갱신한다. 기존 운영 저장, 새 테스트 저장, 원복은 하지 않는다.

   ```sh
   git fetch --no-tags origin refs/heads/data/draft-board:refs/remotes/origin/data/draft-board
   node scripts/quality_audit/draft_storage_v2.mjs
   ```

2. 기준 `76f596a4d8a6e082a85083b2ccae8427d4df1de5` 이후 해당 시즌 남녀 파일의 첫 실질 변경을 찾는다. 변경이 없으면 명령은 아무것도 출력하지 않는다. 분기 이력이 끊어졌거나 버전·기존 감사 기록·저장 전후 값이 다르면 보류한다. 이후 원복이 있더라도 첫 변경을 소급해 숨기지 않는다.
3. 별도로 관찰할 수 있는 실제 운영자 세션이 있는 경우에만 최초 화면 로드 후 인증 전에 `draft_admin_observer_v2.mjs`의 `observeOperator(page)`를 연결한다. 운영자가 평소 업무를 진행한 후 재조회 상태가 표시되면 반환된 함수를 호출해 최소 정보만 얻는다. 관찰기는 인증, 클릭, 요청 전송, 화면 이동을 하지 않는다. 이미 끝난 세션을 복원할 수 없으며 예약 검사는 운영자 브라우저에 연결되지 않는다. 증거가 없으면 보완 대상으로 유지한다.
4. 해당 실제 변경이 확인됐을 때만 기존 `draft_live_readonly_v2.mjs`로 남녀 1440·390·360px를 각각 관찰한다. 배포 모듈, 네트워크 보호, 표시된 버전, 실제 Git 파일 및 화면의 모델 해시가 맞아야 한다. 정적 대체 화면은 제외한다. 관찰 결과는 저장소 밖에서 비공개로 검토한다.
5. 위 두 결과를 각각 `ui`와 `publicReport`로 담은 객체를 표준입력으로 `node scripts/quality_audit/draft_storage_v2.mjs --compare`에 제공한다. 입력은 신뢰하지 않는다. 결과가 MATCH_REQUIRES_REVIEW여도 자동으로 감사에 통과하지 않는다. 원본 증거를 독립적으로 확인하고 실제 운영자 작업이 맞는지 검토한다. 합성 자료, 일반 Git 커밋, self-report, 공개 화면만으로 승인하지 않는다.
6. 독립 검수가 끝난 경우에만 정식 검수 변경으로 `config/quality-audit/draft-storage-observation-v2.json`에 대조한 변경 요약(change), 두 증거 해시(ui_sha256, public_sha256), 검토 구분(review)을 기록하고 그 검수 파일의 정확한 해시를 `draft_storage_v2.py`에 고정한다. 이번 개발에는 실제 승인값 또는 검수 파일이 없다. 원본 증거·개인정보는 Git에 넣지 않는다. 공개 저장소에 입력 파일만 올리거나 환경변수를 주입해서 통과시킬 수 없다.

### 검증 범위와 취소

격리된 Chromium에서 저장·재조회, 충돌, 권한 거절, 응답 유실과 외부 쓰기 차단을 검사했다. 임시 Git 저장소에서 무관한 변경, 원복, 이력 변조, 같은 값 저장을 구분했다. 확인 명령은 다음과 같다.

```sh
node --test tests/draft-audit-isolated-v2.test.mjs
python -B -m unittest discover -s tests -p 'test_quality_audit*.py'
```

실제 저장, 실제 UI 증거 검수, 운영 배포는 이 시험의 범위 밖이다. 기존 배포 차단 확인, 원장, 권한, 공개 등급, 최신성 검사는 각각 별도 필수 항목이다. 개발 초안을 닫으면 운영 복구 없이 철회된다.
