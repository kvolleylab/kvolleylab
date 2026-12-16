# KVL 새 시즌 준비·승인·운영 v1

2026-11-29 · IMPLEMENTED ON FEATURE BRANCH / NOT DEPLOYED

## 목표와 경계

공식 다음 시즌을 찾아 설정·경기 페이지·새 MASTER 탭의 연결안을 준비한다.
준비·실제 실행·실제 홈페이지 점수 표시를 별도 상태로 기록한다.
준비안은 활성화 권한이 아니다. 소유자가 검수가 끝난 정확한 패키지 해시를
한 번 승인하면 새 탭을 초기화·재조회하고, 시즌 설정과 페이지를 게시한다.
이후 기존 GitHub publisher와 승인된 Worker가 기간 안에서 갱신한다.
현재 2026–27의 데이터·경기 ID·선수/팀 MASTER·명단·국제대회·Cup은 수정하지 않는다.

현재 공식 목록에는 2026–27(023)까지만 있다. 2027–28 코드·일정·규칙은
미확정이며 이 변경으로 실제 다음 시즌을 생성하거나 활성화하지 않았다.

## 현재 기능의 실제 상태

| 구분 | 2026-11-29 확인 상태 |
|---|---|
| 경기 결과 | GitHub/Cloudflare가 실행. KOVO 일정·문자중계 대조, 세트 검증, MASTER readback, JSON/Pages 검증 |
| 선수 공시·팀명단 | 예약 수집·명단 publisher 구현. run46252231814에서 수집/후보 생성 성공 후 DUPLICATE_TEAM_NUMBER:KBI:22로 게시 차단 |
| 선수 Google MASTER | 제한 writer 구현과 팀명단 JSON 게시를 구분. 계획 파일은 runtime/readback NOT_CONNECTED, 전체 writeback 미활성 |
| 신인 신청자 | 공식 PDF 추출/해시/행수/신원 검증 및 기존 ID 연결. 117명(남59/여58), bridge32/프로필28 |
| 신인 지명 결과 | 검수된 제공 기록/공식 결과 import. 정기 자동 수집 workflow는 없음 |
| VNL | 공통 검증·재시도·승인·게시 구조 재사용 가능. 별도 공식 수집기/규칙/ID/MASTER 연결 검증 필요 |
| 대학·중고 | Excel·텍스트 PDF 자동 수집/추출 가능. 스캔 PDF는 OCR 후보와 검토 필요. 모든 첨부를 무검수 자동 게시하는 기능은 없음 |

공시 게시 차단은 신원/등번호를 임의 수정하여 우회하지 않는다. 이 PR은 그
충돌을 해결하거나 선수 MASTER/드래프트를 새로 활성화하지 않는다.

## 실행 구조

- `kvl_season_discovery.py`: 공식 `/matches/001/seasons` 목록에서 실제 시즌 코드 조회.
  양 성별의 전체 일정, 7팀·6라운드·126경기, 날짜, 중복 신원, 1~5세트 점수 검사.
  숫자 코드를 +1로 추측하지 않는다. 일시적 GET 오류만 제한 재시도한다.
- `kvl_season_prepare.py`: 이전 ID를 보존하고 새 시즌 경기를 독립 namespace로 준비.
  공식 provider team code가 기존 팀 ID와 정확히 연결될 때만 재사용한다.
  새 팀/규칙 변경은 검토 차단 사유다. 과거 점수/순위/명단을 복사하지 않는다.
- `vleague-season-preparation.yml`: 월요일09:37 KST와 수동 실행. Google 인증 없이
  artifact 준비. 다음 시즌 없음/일정 대기는 정상 상태이며 알림 없음.
- `kvl_season_activate.py`: owner/main 승인, 정확한 패키지/검토/정책 해시,
  새 공식 재조회, 이전 시즌 실제 archive, 페이지 QA, MASTER 신원 검사.
- `vleague-season-activation.yml`: 소유자의 workflow_dispatch 한 번으로 연결.
  일반 수집/PR 이벤트로 실행되지 않는다. 기존 publisher와 concurrency 공유.
- `kvl_vleague_runtime.py`: 프로세스 시작 때 승인된 설정을 한 번 읽고 고정.
  pointer 없으면 현재 2026–27 그대로. 잘못된 pointer는 과거 시즌으로 조용히
  돌아가지 않고 차단한다. 정책을 바꾸려면 다시 검토·승인이 필요하다.
- Worker와 홈 진입은 승인된 `config/automation/vleague-active-public.json` 사용.
  Worker는 별도 코드 배포가 필요하다. 기존 cron/secret 자체는 이번 작업에서 변경하지 않았다.

## 준비안과 한 번 승인

1. 주간 artifact를 확인한다. `NO_NEXT_SEASON`이면 할 일이 없다.
2. 새 시즌 준비안이 있으면 `data/automation/season-proposals/YYYY-YY/`에 검토한다.
   artifact는 아직 main에 자동 게시하지 않는다. 검토된 준비안의 저장과 승인 실행은
   구분되며, 운영 중인 점수 파일을 바꾸는 작업은 승인 실행만 수행한다.
3. `policy-proposed.json`의 공식 운영요강·모든 가능한 포스트시즌 기간·규칙을
   공식 자료로 확인해 `policy-reviewed.json`을 만든다. 전년도 운영요강의 SHA나
   날짜를 새 시즌 증거로 재사용하면 안 된다. 달라진 경기 형식은 자동 활성화하지 않는다.
4. 이전 시즌은 기존 `prepare-archive` 절차로 마지막 실제 MASTER/Pages와 공식
   완료 증거를 보관한다. 활성 정책은 불변으로 유지하고, archive namespace에
   `policy_v1.json` 복사본을 두어 archive pointer만 추가할 수 있다.
5. `review.json`은 준비안의 기본 해시, 검토 정책 해시, 검토자 `kvolleylab`,
   `READY_FOR_APPROVAL`, 실제 PC1440/모바일390/360 QA 근거를 포함한다.
   필요하면 `previous_archive_policy_path`에 위 정책 복사본 경로를 지정한다.
6. 준비안 `seal` 명령으로 정책·검토 문서까지 포함한 최종 승인 해시를 만든다.
   검토 내용이 바뀌면 기존 승인 해시는 무효다.
7. 소유자가 activation workflow에 준비안 경로와 최종 해시를 입력해 한 번 실행한다.
   검증을 통과한 뒤에만 Google 인증을 받고 새 탭을 만든다. 현재 MASTER 문서 안에
   `경기일정_MASTER_YYYY_YY`/해당 시즌 sheetId를 사용한다.
8. 신규 탭 생성과 일정 seed 입력은 하나의 batchUpdate다. 기존 탭이 같은 이름/ID로
   있으면 정확한 seed readback만 허용하며 덮어쓰지 않는다. 요청 응답이 끊기면
   먼저 재조회하고 POST를 무조건 반복하지 않는다. 점수 seed는 비워 둔다.
9. 정확히 허용한 새 시즌 10개 파일만 commit한다. Pages 성공 및 남녀 공개 JSON과
   공개 활성 설정 일치를 확인한다. 이것은 개막 전 준비 배포 증거이며 라이브 성공이 아니다.
10. 첫 경기의 최소 두 연속 실제 publisher→공식 API→MASTER→JSON→Pages→화면을
    확인한다. 약20분 갱신 허용, 30분 이상 미관측은 지연 표시·장애 알림 기준 유지.

실행은 GitHub Actions·Cloudflare가 담당하며 ChatGPT 또는 특정 요금제를 호출하지 않는다.
사용자가 매년 소스 코드를 고치는 일을 줄이는 구조다. 공식 형식/팀 신원/권한이
달라진 경우의 검토, 인증 만료, 원본 사이트 장애까지 영구 무인으로 해결한다고 보장하지 않는다.
현재 Worker의 180일 GitHub 토큰은 그대로이며 GitHub App 전환은 이 변경에 포함되지 않는다.

## 조용한 운영과 복구

- Worker의 일시적 오류는 두 자연 tick 연속 확인 후 한 번 알림.
- 30분 stale/gap/stuck은 이미 갱신 조건 위반이므로 즉시 알림.
- 중복 장애 알림 차단, 정상·복구 후 상태는 조용히 갱신.
- 준비 workflow는 재시도 후 실패만 시즌별 marker로 Issue257 기록.
- Workflow 실패에 대한 GitHub 기본 이메일 설정은 별도다. 외부 Worker 자체 감시,
  Cloudflare 실패 알림, 이메일/푸시 실제 수신은 여전히 별도 미검증이다.
- 새 시즌 승인 중 MASTER 새 탭까지만 성공하고 commit이 실패해도 이전 탭은 유지된다.
  동일 seed 재조회 뒤 재실행하며, 수동으로 기존 경기 데이터에 합치지 않는다.
- 활성화 이후 수정은 버전된 승인/복구 PR로 진행한다. 승인 receipt가 가리키는
  정책 파일을 제자리에서 고쳐 해시 검증을 우회하지 않는다.

## 첨부파일 확장 기준

XLSX는 시트명·병합 셀·수식/실제 값·날짜·숨김 행과 원본 해시를 검사한다.
텍스트 PDF는 페이지/행 근거와 합계를 검증하고 스캔은 OCR 후보로 구분한다.
동명이인·선수 ID·연락처 등은 자동 추정/공개하지 않는다. 공식 첨부 변경 발견→
Drive 원본 보관→추출 후보→검수→MASTER→홈페이지 경로를 대회별로 검증한다.
원문 파일은 기존 Google Drive archive 원칙을 따르며 이 PR은 새 원본 저장소를 만들지 않는다.

참고: Google Sheets batch requests는 요청 배열 전체를 원자적으로 적용한다.
https://developers.google.com/workspace/sheets/api/guides/batch
