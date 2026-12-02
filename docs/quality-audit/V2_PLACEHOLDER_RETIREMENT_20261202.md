# VNL PLACEHOLDER 원문 보관 전환 · 2026-12-02

Status: USER AUTHORIZED DEVELOPMENT / ISOLATED BRANCH / QA PENDING / NOT DEPLOYED.

## 범위와 근거

사용자는 전체 감사 복구 후속 작업 중 정확히 11 bytes인 기존 VNL PLACEHOLDER를
원문 보관으로 전환하는 별도 PR 개발을 승인했다. 운영 병합·배포 승인은 별개다.
기존 준비안은 [기존 데이터 차단 검토 §3](V2_EXISTING_DATA_BLOCKERS_REVIEW.md)에
보존한다. 이전 준비안의 `미적용`은 당시 상태이며 이 문서가 개발 브랜치의 후속
적용 범위를 기록한다. 다른 MASTER, 선수·경기·역사 원본은 변경하지 않는다.

개발 기준: 공통 감사 PR #451 `125cd21a449dc6d0d470982dd7379d4cd0c7cf7f`에
최신 main `d4022cf7071bfc9f6e70c5efaa54114204517739`을 동기화했다.
브랜치 `fix/audit-placeholder-archive-450`은 공통 감사 복구 코드에 의존한다.
main의 경기·공시·명단 자동 갱신은 그대로 보존한다. #452의 데이터 복구 후보는
포함하지 않으며 #445/#446/#449의 원본 브랜치를 변경하거나 병합하지 않는다.

Google Drive의 기존 2026 VNL 남자 일정결과 MASTER를 읽기 전용으로 다시 확인했다.
이 작업은 그 문서 전체의 사실 검수나 78/116경기의 범위 일치 증명이 아니다.
Drive 원본·비공개 링크·파일 ID·원문 경기 행은 공개 감사 증거에 복제하지 않는다.

## 정확한 보존 계약

| 항목 | 고정 근거 |
|---|---|
| 이전 경로 | `data/master/vnl-2026-men-matches-v2.json` |
| 내용 | `PLACEHOLDER`, 11 bytes, 개행 없음 |
| 원문 생성 commit | `3a63e7c10821c011b4367d9274afa12e2fbcd990` |
| 원문 blob | `311c8dd0658759f372c9be9a2065c327fdb1a203` |
| 원문 SHA-256 | `83acce8cff053ecb1dd5f36bf2fad7bc51ee4720e1d17b0c43afa1b029264ec3` |
| 새 보관 경로 | `archive/retired-inputs/vnl-2026-men-matches-v2.placeholder.txt` |
| 이전 정상 commit | `33a0d11281fe41b77f79898bdd00693548fcced3` |
| 이전 정상 blob | `32cfe19a00bca345748c4274b185f9321a9f13cb` |
| 이전 정상 SHA-256 | `ea235c6a58dbcfc4a757280f19fea938f78f0a42a2e57e01656d79df75562ab7` |
| 이전 정상 내용 | 876 bytes, 경기 1건, KVL-COMP-000001 / Asia/Seoul |
| 대체 legacy | `data/matches/vnl-2026-men.json`, 78경기 |
| legacy SHA-256 | `cfc9952cf3973e09273f9ab46271160bfec1dc36ce25009aa325ddd40d753a63` |
| 대체 Engine | `data/competitions/vnl-men-2026/data.json`, 116경기 |
| Engine SHA-256 | `0327a9d855344bf1f47fb3a021326369cdd4b42d6af19e679197cdbe9a912934` |
| 적용 manifest | `config/quality-audit/retired-inputs-v1.json` |
| manifest SHA-256 | `f638260e6cd76fc895b50775587f9947d2f67e9b3ee44cade0b0f7c452382f69` |

원래 경기 1건의 전체 dict가 legacy에 보존되고, 동일 ID의 날짜·시각·양 팀·세트
결과가 Engine에 보존되어야 한다. 두 대체 파일의 모든 bytes는 고정 SHA로 검증한다.
78경기와 116경기가 전체적으로 같은 범위라고 주장하지 않는다.
새 archive는 공개 저장소의 이미 공개된 고정 문자열 11 bytes만 보관한다.
이 경로를 비공개 MASTER나 내부 분석 원본의 보관 장소로 사용하면 안 된다.

## 검사 및 finding 수명주기

- 필수 ID `security:retirement`를 항상 등록한다. manifest가 없다고 검사를 생략하지 않는다.
- manifest는 HEAD의 정규 파일이며 작업 사본과 bytes가 일치해야 한다. 잘못된 JSON,
  중복 키, NaN/Infinity, symlink, PROPOSED, 미추적·누락·변조는 PASS가 아니다.
- 역사 commit의 조상 관계, blob/크기/hash, 원문 정확성, archive의 HEAD 존재 및
  동일 bytes, 원래 경로의 디스크/HEAD 부재, 대체 데이터·이전 행 보존을 검증한다.
- Git 추적/HEAD 파일의 옛 경로 및 basename 정적 문자열 참조를 검사한다.
  docs/archive 안에서도 HTML·JS·Python·셸·CSS 등 실행 가능한 파일을 검사한다.
  역사 문서/보고서 메타데이터와 tests fixture는 실행 참조와 구분한다.
  동적으로 조합한 URL, 외부 서비스 참조 또는 모든 import 흐름까지 증명하는
  전면적 정적 분석은 아니다. 실제 Chromium/기능 검사는 별도로 유지한다.
- 기존 `security:json`은 현재 data의 모든 JSON을 그대로 검사한다. 예외 경로,
  검사 건너뛰기, 빈 JSON 대체, continue-on-error를 추가하지 않는다.
- 완료된 JSON 검사와 HEAD에서 검증된 유일한 retirement PASS가 함께 존재할 때만
  정확한 기존 finding `KVL-QA-CF9992DBB4ABFE4F`를 RESOLVED로 전환한다.
  일반 삭제, 다른 파일/규칙, 중복 결과, 증거 누락, 미완료 검사 또는 재발 finding은
  이 계약으로 해결하지 않는다. 독립 `retirement_check()`의 PASS만으로는 해결하지 않는다.
- manifest bytes는 감사 구현 digest에 포함하며 독립 결과 소비기의 Git 객체 검증도
  같은 범위를 사용한다. 설정 변경은 이 감사 workflow의 push/PR 검사를 실행한다.
- APPLIED는 이 개발 브랜치에 계약이 적용됐다는 뜻이며 운영 배포를 뜻하지 않는다.

## 검증과 운영 경계

기존 CORE_TESTS 26개, 실제 Chromium UI 72개 및 모든 Python 검사 파일을 유지한다.
보관 계약·finding 수명주기·digest 회귀와 실패 사례를 추가한다. 정확한 최종 테스트
수, commit/tree/base, Actions run/artifact, 보고서 및 잔여 차단 사유는 별도 PR에
실제 실행 후 기록한다. 로컬 합성 성공을 전체 품질 감사 PASS로 대체하지 않는다.

기존 데이터 결함·공개 등급 미검증·Drive 인증·관리자 저장 미실행·운영 배포 연결
미검증은 그대로 차단한다. 새 보관 검사 PASS는 전체 감사 PASS가 아니다.
기존 V-리그·KOVO 수집기, ChatGPT 후속 확인 자동화, Supabase·회원 기록은 수정하지
않는다. main의 자동 갱신으로 기준 base가 달라지면 기존 보고서를 새 배포 증거로
재사용하지 않는다.

## 장애 확인 및 복구

1. 독립 security job의 checkpoint/result/seal과 최종 보고서에서
   `security:retirement`의 고정 blocker 코드를 확인한다.
2. 오류를 숨기려고 manifest의 hash만 바꾸지 않는다. 정당한 대체 데이터 변경에는
   새 고정 계약과 이전 행 보존 검토, 정확한 새 commit의 전체 감사가 필요하다.
3. 재실행은 동일 commit/tree/base/구현 digest/검사 목록/증거 무결성 조건을 따른다.
   누락·중단·시간초과 증거는 PASS로 합산하지 않는다.
4. 운영 승인 전 복구는 이 PR을 병합하지 않는 것이다. 추후 승인 적용 후에는
   보관 전환 증분을 revert하여 원문을 이전 경로에 그대로 되돌릴 수 있다.
   이 경우 JSON_PARSE 실패가 다시 발생하므로 배포는 다시 차단되어야 한다.
5. 공통 감사 PR #451의 전체 롤백은 별도 운영 절차를 따른다. 이 보관 전환만으로
   실제 branch protection/Pages 연결의 운영 설정이 바뀌지 않는다.

## 로컬 개발 검증 기록

- 감사 Python 회귀 287/287 PASS (9.201초), Node 실행 안전성 18/18 PASS.
- 이 중 보관 계약 48개와 finding 수명주기 19개 회귀를 포함한다.
- manifest 실제 열거: 40개 단계, 원시 203개 + 파생 4개 = 필수 207개 ID.
- 최초 전체 실행은 287개 중 공시 회귀 1개가 실패했다. 최신 main의 정상 수집으로
  신규 공시 160592-01이 추가돼 기존 고정 건수 10과 실제 11이 달랐다.
  기존 10개 ID 보존과 현재 큐 전체의 정확한 coverage·미해결 집합 대조로 고쳤다.
  현재 11건 중 10건 NOT VERIFIED와 기존 포지션 불일치는 그대로 유지한다.
  수집기나 공시 데이터를 수정하지 않았다.
- 이 기록은 로컬 검증이다. 최종 커밋의 실제 GitHub Actions 결과는 PR에 별도 기록한다.
