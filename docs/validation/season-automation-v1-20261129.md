# 새 시즌 자동화 검증 v1 — 2026-11-29

상태: feature branch 검증 / 운영 미배포. 기준 main `a3d58d25e8e34d1cf7cffa9ce95cd7540cae7221`.
아래 초기 결과 이후의 실제 Chromium 및 최종 GitHub 검사 결과는 [PR #447](https://github.com/kvolleylab/kvolleylab/pull/447)에 누적한다.

## 실제 자료 확인

- 23:17 KST 공식 `/matches/001/seasons` 최신 항목 023/2026–27. 다음 시즌 없음.
- 이전 시즌을 비교 기준으로 같은 공식 목록을 읽는 발견 계약 검사에서 실제 2026–27 남녀 각126경기/7팀/6라운드 및 공식2026-10-31~2027-04-22 확인. 미래시즌 증거 아님.
- 23:30:29/23:30:58 KST 수정 브랜치의 실제 공식 수집: 남녀126경기씩, 각종료26, 변경경기0, 양 성별순위대조통과, held division0.
- 해당 실제 후보 JSON의 기존 Engine V2 DOM 검증 PASS(28개). `SOURCE_AND_SITE_VERIFIED_MASTER_NOT_CHECKED`, STAGING_ONLY. 이번 브랜치 점검에서 독립 MASTER 재조회/쓰기·배포는 하지 않음.
- 11/29 운영 점수 전체 경로의 별도 읽기 증거는 [PR262 댓글7256904207](https://github.com/kvolleylab/kvolleylab/pull/262#issuecomment-7256904207). 이 브랜치의 배포 증거로 사용하지 않음.

## 회귀 및 안전 검사

- 기존 KOVO 경기306개, lifecycle53개, quality audit56개 통과.
- 새 시즌 discovery/prepare/activation/workflow/quality/regression 격리76개 및 runtime8개 통과(최종 PR CI 별도).
- 합성 새 시즌 전체252경기 source→기존 prepare_update→정확한 새 MASTER 계획→JSON 후보→반복 실행 동일성 검증. 실제 미래자료가 아님.
- 승인 해시에는 최종 정책·검수 문서 포함. 경로 이탈/중복ID/잘못된시즌/다른actor/기존탭 충돌/기존파일 변경/승인후변경 차단.
- 신규 MASTER addSheet+updateCells 단일 batch 및 FORMULA readback mock 검증. 응답불명확시 재조회, POST 중복금지. 실제Google API 쓰기 미실시.
- 실제 이전 정책의 공백/직렬화 차이에도 raw byte SHA를 사용. archive 정책 복사본의 수정범위는 archive pointer뿐.
- 동일승인·실행의 Pages실패 재개는 Google재인증/MASTER쓰기/기존경기 덮어쓰기 없이 수행. 다른실행/해시 재사용 차단.
- Node 홈/라이브/Worker 주요53개, 준비페이지/명단/포스트시즌46개 통과. 이 중 새 준비페이지8개는 합성자료/DOM 크기1440·390·360 검사.
- Wrangler4.158.0 실제로컬Workerd에서 정상mock 및 redirect실패2사례 통과. Cloudflare운영실행증거 아님.
- `git diff --check` 통과. 기존 data/config2026-27/선수/순위/Cup/국제대회파일 변경 없음.

## 남은 운영 확인

1. 이 PR 병합·Pages 및 Worker 재배포는 사용자승인 후 별도 수행.
2. 새코드의 PC1440/모바일390/360 실제브라우저 픽셀검증은 미실시. DOM검사로 대체통과하지 않음.
3. 실제 다음 시즌 공식 일정·운영요강·새 MASTER/bootstrap/권한/Pages/최소두연속라이브 갱신은 미래실자료로 확인해야 함.
4. 주간 준비 workflow와 activation workflow는 아직실행하지 않음. 현재 정상점수 publisher와 구분.
5. 선수명단 `DUPLICATE_TEAM_NUMBER:KBI:22` 차단, 선수MASTER미활성, 드래프트주기수집미구현은 이번PR에서 해결/활성화하지 않음.
6. Worker180일자격증명갱신, 외부Worker감시, Cloudflare실패알림, 실제메일/푸시수신 별도미검증.

## 복구

운영반영 전이라 현재복구조치 없음. 배포후문제는 이 코드PR revert와 이전승인Worker버전 재배포로복구하되, 새시즌 활성화receipt/MASTER탭/기존경기값을 삭제하거나 이전시즌에덮어쓰지 않는다. 활성화도중Pages실패는 동일실행재시도로 먼저배포검증만재개한다.

## 후속 검토와 보완

- 승인 검사와 실제 publisher의 정책 조건 차이를 재현했다. 대회 ID·성별·slug·경로·126경기 및 지원 형식, 운영 기간, archive 정책 복사본 위치를 공통 검증으로 통일해 Google 탭 생성 전에 차단한다.
- 동일 승인 SHA의 Pages 실패가 재실행 때도 계속 차단되던 경로를 보완했다. 한 번의 재빌드와 읽기 재확인만 수행하며, 이미 queued/building인 작업은 중복 생성하지 않는다. 응답이 불명확한 POST를 반복하거나 MASTER를 다시 쓰지 않는다.
- 준비 알림의 시즌 단위 영구 중복 차단을 마지막 정상 준비 실행을 기준으로 변경했다. 연속 장애는 한 번, 정상 준비 실행 이후 재발은 새 알림이며 성공 자체에는 알리지 않는다. PR 계약 검사 성공은 운영 준비 복구로 인정하지 않는다.
- 후속 로컬 새 시즌 회귀 **91개**, runtime **9개**, lifecycle **53개** 통과. 이 중 activation **30개**, workflow **14개**이며 합성 Google/Pages 검사는 실운영 증거가 아니다.
- PR 전용 Chromium workflow를 추가해 1440/390/360 실제 브라우저에서 총39개 화면을 확인한다. 현재 체크인된 실제 경기 스냅샷18개와 합성 다음 시즌21개를 구분하며, 실시간 운영·미래 시즌 완료 증거로 사용하지 않는다.
- 첫 Chromium 실행46275151092는 브라우저 시작 전 합성 준비안의 잘못된 임시 경로가 보호 검사에 차단돼 실패했다. 허용된 준비안 경로로 수정했고 비브라우저 준비 단계의 실제 파일114개 로딩을 확인했다. 실제 화면 검사는 다음 PR CI 결과로 판정한다.
