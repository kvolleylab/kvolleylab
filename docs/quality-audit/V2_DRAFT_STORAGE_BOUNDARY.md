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

2026-11-30 로컬 실행: **9 PASS / 0 FAIL / 0 SKIPPED**, 약 3.97초.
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
허용하지 않는다. 요청의 인증 헤더·본문·전체 query를 증거에 저장하지 않는다.

검증 항목은 남녀 선택, 28개 고유 지명권, 페이지 로드 오류, 문서 가로 넘침,
익명 편집 도구 비노출, 빈 토큰 대화상자 열기·닫기다. 결과·추첨·거래 구역을 스크롤한
뒤 공개 전체 화면 screenshot과 그 SHA256를 저장한다.

페이지 HTML과 page/store/core/render 모듈 **5개 모두** 실제 응답을 수집하고 local review
파일의 SHA256와 비교한다. 하나라도 누락되거나 다르면 화면 관측 성공만으로 PASS를
표시하지 않고 NOT VERIFIED로 기록한다. 운영 입력 브랜치의 JSON은 live source이며
기능 commit의 정적 JSON과 동일하다고 주장하지 않는다. 저장소 실제 읽기 성공과 정적
fallback은 별도 `runtime_read_outcome`으로 구분한다.

2026-11-30 로컬 실행의 여섯 화면은 `net::ERR_EMPTY_RESPONSE`로 완료되지 않았다.
환경 proxy를 이용한 원인 분리 관측에서는 `net::ERR_CERT_AUTHORITY_INVALID`가 발생했다.
인증서 검증을 우회하지 않았으며, 이를 운영 사이트 장애로 확정하지 않는다.
로컬 결과는 **6 NOT VERIFIED**, screenshot 없음, 운영 쓰기 없음이다.
실제 GitHub Actions의 공개 관측 결과와 artifact를 확인하기 전 운영 UI PASS로 보고하지 않는다.

```sh
KVL_PLAYWRIGHT_PATH=/path/to/node_modules/playwright \
node scripts/quality_audit/draft_live_readonly_v2.mjs \
  --root . --output "$RUNNER_TEMP/kvl-draft-readonly"
```

출력은 저장소 밖의 `report.json` 및 관측에 성공한 공개 screenshot이다. 각 화면이 끝날
때 중간 보고서를 기록한다. 로그·보고서에는 공개 UI의 수치·코드 hash·차단 사유만 남기며
실제 토큰·회원 자료·비공개 MASTER를 읽거나 보존하지 않는다.

## 남는 운영 확인

격리 Chromium 검사가 모두 통과하고 운영 공개 UI 관측이 성공해도 실제 관리자
인증→운영 Contents PUT→재조회는 실행되지 않는다. 보조 증거를 원래 필수 ID의 PASS로
치환하거나 전체 배포 차단을 해제해서는 안 된다. 운영 원본 변경 금지 조건을 유지하는
이번 작업에서는 해당 저장 검사를 미실행으로 남긴다. 이 문서 작성 과정에서 서비스
계정·토큰·권한을 만들거나 실제 저장 브랜치·Supabase·회원 데이터를 변경하지 않았다.
