# 원장 신원 대조·배포 시각 검증 — 2026-12-04 KST

상태: **개발 구현 / 운영 미반영 / 전체 감사 PASS 아님**.
기준 main `7613fd6ccd60c3d5df56a281de56b5eec57ca758`, 선행 검증 head
`e2ff0b8e7e8782002d56d6dda8e7b20b0e6020cd` (PR #455).
복구 PR #455 브랜치 `fix/audit-player-corrections-20261203`의 후속 변경.

## 변경과 범위

기존 v2의 `limitations` 단계에서 고정 결과였던 두 ID를 실제 읽기·대조 함수에
연결했다. ID와 차단 조건을 유지한다. 원장이나 배포 증거가 부족한 실행은 계속
NOT VERIFIED다. v1 역사 실행기는 보존하고 v2의 실제 호출과 회귀를 갱신했다.
공통 UI72개, CORE_TESTS26개, 기존211개 원시 ID를 모두 보존하고 새 Python
회귀 ID1개를 추가했다. **43단계,212개 원시+4개 파생=216개 필수 ID**.

| ID | 구현 | PASS 조건 |
|---|---|---|
| `drive:roster-full` | catalog 입력8종 전체의 원시 ID·한글명·DOB 대조 | 모든 필수 원장 읽기·검수 완료, 각 행의 정확한 ID·이름·DOB 일치, 중복·누락·검수 보류 없음 |
| `sync:timestamps` | 원장 revision,배포 manifest,GitHub Pages build,Git tree,운영4개 JSON byte hash와 시각 대조 | 동일 base/tree,실제 built 완료,모든 export/source 일치,읽기 전후 revision/build/manifest 불변 |

선수 검사의 범위는 신원3필드다. 팀·번호·포지션·등록·대회 소속은 기존 필수 명단·
프로필·공시 검사에서 계속 검증한다. 모든 학교 소속 이력이나 계약·급여·메모를 검사한
것이 아니며, 공개등급 승인이나 다른 필수 검사를 대체하지 않는다. 이름으로 연결하거나
표시 overlay로 원본을 수정하지 않는다.

## 원장 계약과 접근 경계

`KVL_AUDIT_ROSTER_MAP`은 private 환경 설정이다. `common`,`pro-men`,`pro-women`,
`international` 각각의 `id`만 허용하며 URL·임의 range·추가 필드는 거부한다.
현재 PR workflow에는 이 설정이나 credential을 주입하지 않았다. 인증된 connector 수동
읽기와 CI의 인증된 source 읽기를 구분하고, 수동 export를 CI PASS로 재사용하지 않는다.

- 공통 XLSX: 확인된 `선수마스터`4행 header,ID(A)·한글명(C)·DOB(G)·검수상태(P).
  archive/확장 크기,중복,외부 relation,XML entity,신원 수식,row limit를 검사한다.
  ISO 날짜의 정확한 자정 직렬화만 정규화하며 `확정` 이외 상태는 보류한다.
- 프로 native Sheets: metadata와 고정 `선수ID_신원검수!A3:K300`만 읽는다.
  실제 관측된 `YYYY.MM.DD` 표시만 ISO로 변환한다. ID 없음,보류,잘못된 header,
  중복 및 범위 경계까지 가득 찬 응답은 통과하지 않는다. 메모·급여 열은 읽지 않는다.
- 국제 선수는 현행 compat loader의 `KVL-I` namespace를 적용한다. 같은 숫자의
  국내 `KVL-P`와 연결하지 않는다. 국제 원장은 같은 XLSX 신원 계약의 `KVL-I`를
  요구하며 실제 권위 원장 연결은 아직 미검증이다.
- Drive metadata version/modifiedTime을 읽기 전후 대조한다. GET만 사용하고 redirect를
  거부한다. 기존 단기 token 또는 명시적 readonly scope ADC를 사용하며 credential 발급/
  저장,기존 WIF/서비스 계정 변경은 하지 않는다.
- loader의 JSON source 목록이8종 inventory와 달라지면 누락 위험으로 차단한다.
  원본을 catalog처럼 중복 제거하지 않고 모든 발생 행을 검증한다.2,184행은2,184명의
  고유 선수라는 뜻이 아니다. 원장에만 있는 ID는 공개 대상으로 자동 추가하지 않는다.

## 실제 읽기 진단

Drive 원본 변경 없음. 공통 XLSX SHA256은
`fd8ffa4b75369041a148ae8aa3834b436f08d27f09e8d281ed56dac76546150a`이며
1,462개 ID를 읽었다. 검수 보류2건은 유지했다. 남자 프로 신원표127행 중 유효한
확정 ID 형식55행,ID 미연결72행,연결 행 중 검수 보류17행을 확인했다. 검수중 원장을
최신 공식 등록 확정으로 취급하지 않는다.

두 source의 실제 로컬 진단: **2,184발생 행 중1,578일치 /584미대조 /3이름 불일치 /
19검수 보류**. source 자체 미해결 행91건(공통2+프로89)은 다른 계수 단위다.
여자 프로·국제 source,원장에 없는 ID 등이 미대조에 포함된다. 이름3건은 공통 원장과
공개 school 입력의 차이이며 어느 쪽이 맞는지 확정하지 않았다. 자동 수정하지 않는다.
이 진단은 FAIL이고 CI의 인증된 PASS 증거로 주입하지 않는다. raw 행·ID·이름·DOB,
Drive 파일 ID 및 비공개 workbook은 공개 증거에 포함하지 않는다.

사용자가 이미 확정한35건의 승인은 그대로 보존하며 다시 승인 요청하거나 뒤집지 않는다.
새 차이는 별도 source 대조 상태다. 추가 수정 전에 최신 근거와 허용 범위를 확인해야 한다.

## 배포 시각 계약과 미적용 사항

고정 공개 경로 `https://kvolleylab.com/.well-known/kvl-deployment-v2.json`은 실제 GET에서
**404**였다. 증거 소비기는 구현했으나 운영 publisher,Pages 설정,manifest 게시를
변경하지 않았다. Last-Modified,Git commit 시각,data.updatedAt은 배포 시각 증거가 아니다.

| 필수 key | 계약 |
|---|---|
| `schema`,`repository` | `KVL_DEPLOYMENT_V2`,`kvolleylab/kvolleylab` |
| `commit`,`tree` | 실제 공개 build의 base SHA와 Git tree |
| `generated_at` | timezone 포함 ISO 시각 |
| `sources` | `cup`,`league` 각각 `version`,`modified_at`,`observed_at`;private 파일 ID 없음 |
| `exports` | 기존4대회 `data.json` 경로·source alias·SHA256,각각 정확히1회 |

[GitHub Get latest Pages build](https://docs.github.com/en/rest/pages/pages#get-latest-pages-build)의
실제 응답 계약에 따라 `url`에서 build ID를 검증한다. 응답에 없는 top-level `id`를
필수로 가정하지 않는다. provider commit/status/error/created_at/updated_at,공개4개
파일,base Git blob,검사 checkout을 독립 대조한다. 원장수정≤관측≤manifest생성≤build시작≤
완료≤현재시각(시계차이60초) 순서와 읽기 전후 동일성도 필요하다.

현재 legacy Pages consumer다. 향후 Actions Pages 전환에는 해당 deployment API
adapter 검증이 별도로 필요하다. manifest 생산·게시와 신뢰된 실행의 readonly 인증 연결은
별도 운영 준비 사항이다. 문서화만으로 운영 보호나 동기화 활성화를 주장하지 않는다.

## 검증·보안·운영 영향

신규 합성28개 PASS. source/ID/DOB 누락,검수 보류,중복,이름/DOB충돌,국내외 namespace,
읽기 중 source 변경,범위·수식/XML·token 계약 위반,manifest404/손상,commit/tree/base혼합,
산출물 누락·중복·hash차이,미래/역전 시각,실패 build,비공개 증거 제거를 포함한다.
전체 Python **1,103/1,103 PASS**,32.880초 이후 provider 변경과 원장 증거 보존2건을 추가하여 신규28/28 PASS. 최종1,105개 전체 결과는 실제 Actions 고정 head/run에 기록한다.
합성 PASS를 실제 source 접근이나 운영 배포 완료로 해석하지 않는다.

`safe_check`의 별도 출력 schema는 알려진 공개 경로·개수·고정 오류 코드·build SHA/시각만
보존한다. 실제 읽은 각 원장의 version·수정/관측 시각·정규화 전체 SHA256도 보존한다.
raw응답,credential,Drive ID,선수 행은 제거한다. 각 검사 시작/종료 시각 및 완료
결과를 기존 checkpoint에 즉시 보존한다.

새 코드는 Python 표준 라이브러리만 사용한다.6파일 단위 Python 분할에 회귀를 추가하여
43단계가 됐다. browser 설치 증가는 없다. 실제 실행 시간/사용량은 Actions에서 측정한다.
기존 운영 자동화,회원/Supabase,Drive 원본,#445·#446·#449 변경 없음. 롤백은 후속 commit
revert이며 운영 미반영 상태이므로 운영 복원 작업은 없다.


### 증거 보존 보강

읽은 원장의 version·modified_at·observed_at·normalized_sha256만 고정 출력 schema로 남긴다.
알 수 없는 프로 검수 문구는 미검증이며,확인된 명시적 완료 문구만 인정한다. 형식 오류·미래
수정 시각·비공개 값이 provenance 필드에 들어간 경우도 차단/제거하는 추가 회귀를 검증했다.
원장3건 이름 차이에 대한 추가 수정은 사용자 확인 대기이며 이번 commit에 포함하지 않는다.


### 후속: 학교3명 사용자 확인

위 수동 진단의 이름 차이3건은 2026-12-04 사용자가 학교·DOB·번호·포지션과 함께 확정했다. 개발 사본만 정정하며 한송현 OH 확인도 기록했다. 당시 진단/이전 실제 실행 결과는 역사 증거로 보존한다. 최신 원장 전체/CI 인증/운영 PASS로 바꾸지 않는다. [정확한 범위와 재현](V2_CONFIRMED_SCHOOL_CORRECTIONS_20261204.md).
