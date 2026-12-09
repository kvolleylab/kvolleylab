# 공시 157686 포지션 퇴행 복구 — 코드 및 격리 재생성 검증

작성일: 2026-12-01. 상태: **IMPLEMENTED / LOCAL CANDIDATE VERIFIED / NOT PUBLISHED**.

## 기준과 실제 원인

독립 worktree `fix/audit-roster-recovery-20261201`, 기준 commit
`d83a5911e522f4377af4d91ac85fcfa8b2d4d44b`는 감사 v2 `ba357afa`와 운영 main
`342011fdfacbf9c3fca05cd4029522bc10a3269e`를 결합한 검증 기준이다.
최종 읽기 API에서 main은 `aa190583c73d721e2a9ea89dafa49c45d078b0e4`로 이동했다.
해당 commit의 부모는 `342011...`이며 변경은 남녀 V리그 경기 `data.json` 두 개뿐이다.
통합 시 이 정상 운영 갱신을 보존하고 최신 base에서 재검증해야 한다.

현재 명단에는 대한항공/KAL 김영태 #27, `KVL-P-001629`가 OH와 공시155577 출처로 남아 있다.
공시157686-01은 `김영태 (수련선수)`라는 등록 구분을 포함해 high-confidence
OH→MB 사건을 기록한다. 기존 전역 이름 키는 괄호가 없는 등록 이름과 매치하지 못해 사건을
보류했고, 게시자는 과거 1차 등록 projection을 검수된 MB 위에 적용할 수 있었다.

원문 검수 근거는 기존 `docs/validation/vleague-rosters-20261028.md` 및
`data/sources/v-league-2026-27/reviewed-notices-20261028.json`에 남아 있다.
당시 text SHA256은 `e745db302b04b4ee9b2ac134195062ef1a7a8b3fc2ccad6e1b69244014bb8e60`이다.
이번 작업은 저장소의 검수 근거·공시 원장·현재 명단을 읽었다. KOVO 원문 및 Google Drive
선수 MASTER를 새로 재수집·신원 재검수한 것으로 주장하지 않는다. 외부 최신 원문과
실제 운영 적용은 **NOT VERIFIED**이며 로컬 복구 증거와 구분한다.

## 구현 범위와 보수적 차단

- `kovo_verify_roster_contracts.py`: 포지션 사건에서만 정확한 한국어 단일 이름의
  `(수련선수)` 끝접미사를 제한적으로 연결한다. 기존 `normal()`과 등록/해지/이적의 이름
  규칙은 바꾸지 않는다. 복합 이름·다른 괄호·다른 성별/팀·복수 후보는 연결하지 않는다.
- 사건과 부모 공시의 공식 URL/ID/유형/제목/성별/팀/시즌, 단일 event ID 및 이름 후보,
  이전 포지션·공시 순서를 검사한다. 활성 dict에서 중복 행이 축약되는 점을 고려해 모든
  1차 등록 공시의 후보도 확인한다. 제공된 이름 보조값·동일 namespace ID·DOB·번호·position이
  모순되면 보류한다. 실제 사건에 번호가 없으므로 번호 확인을 새로 확보했다고 주장하지 않는다.
- 날짜·출처가 없거나 미래/순서 역전인 사건은 보류한다. `notice_date_fallback`은 그대로
  남기고 `verified_effective_date=null`로 기록한다. 공시일을 확정 효력일로 승격하지 않는다.
- 행의 `position_change_evidence`와 `audit.position_change_updates`에 필드별 근거를 보존한다.
  이후 번호 변경의 최신 출처를 포지션 변경의 증거로 잘못 사용하지 않는다.
- `kovo_team_roster_publish.py`: 더 이전 출처로 돌아가는 projection은 포지션이 같아도
  보류한다. 알려진 포지션을 바꾸려면 적용된 최신 포지션 사건과 해당 필드 근거가 필요하다.
  공시 index가 없거나 새 번호 변경 출처만 있는 경우에는 기존 값을 유지한다. 보류 행은
  번호·출처·상태와의 일관성을 위해 기존 행 전체를 유지하고 보고서에 사유를 남긴다.
- 기존 review-hold 안내문은 이미 끝에 있으면 다시 붙이지 않는다. 과거 문구를 지우거나
  이력을 정리하지 않으며, 재실행의 불필요한 데이터 변경을 막는다.

워크플로·cron·운영 실행 조건·MASTER·원공시·원본 JSON·회원 정보는 변경하지 않았다.
`158486-01`의 `정의영, 김영태(수련선수)` 복합 이름 자유신분 사건은 review 보류 그대로다.

## 격리 검증 결과

원본은 읽기 및 SHA256 대조만 수행하고, project/publish는 저장소 밖 임시 복사본에 실행했다.
현재 Python KOVO 회귀는 **405 PASS**다. 신규 18개 테스트가 기존 387개에 추가됐다.
포지션 projection 25개, publisher 14개, 전체 원장 재생성 4개를 포함한다.

검사 범위: 정상 별칭·단일 대상, 전체 1차 공시 중복, 이름/성별/팀/이전 position/번호/출처
모순, 미래·역순·과거 사건 재입력, fallback 효력일 보존, 동일 포지션의 출처 퇴행,
번호 변경과 포지션 근거 분리, 최신 보류 사건, 반복 실행 원본 불변 및 byte idempotence.

| 원래 Node 검사 8개 | 통과 | 실패 | 의미 |
|---|---:|---:|---|
| 원본 데이터 | 6 | 2 | 포지션 퇴행 + 전역 ID 충돌 |
| 임시 재생성 후보 | 7 | 1 | 포지션 조건만 회복, 전역 ID 충돌은 계속 차단 |

Node 테스트 파일은 수정하지 않았다. 실패를 제외하거나 합격 기준을 낮추지 않았다.
두 실행 모두 원래 8개를 끝까지 실행했으며 후보의 exit code는 **1**이다.
새 Python replay 검사도 원래 Node 파일을 그대로 실행하고 읽기 입력 세 파일만 임시 후보로
연결하여 7 PASS/1 ID FAIL·취소0·누락0·exit1을 단언한다. 이 검사가 실제 Actions의
기존 Python 검사 범위에 포함되며, 원본 Node 검사 실패를 숨기거나 대체하지 않는다.
후보가 전체 감사 PASS 또는 운영 배포 가능 상태라는 뜻이 아니다.

## 예상 데이터 차이 — 실제 원본에는 미반영

남자152명/여자139명, 총 **14팀291명**을 보존했다. 모든 Player ID·이름·DOB·국적·신장·
상세 링크·팀 metadata·정규리그 경기·현재 검토 보존 행은 동일하다.

유일한 공개 명단 값 차이는 `/KAL/players/19`의 다음 세 필드다.

| 필드 | 현재 | 후보 |
|---|---|---|
| `position` | `OH` | `MB` |
| `lastChangeSource` | 공시155577 | 공시157686 |
| `currentProjectionStatus` | `first_registration` | `position_change` |

기존 `registrationSource`, `registrationDate`, 번호27과 Player ID는 유지한다.
여자 명단은 바이트 단위로 동일하다. projection은 사건157686의 적용과 네 기존 포지션
사건의 필드별 근거를 기록하고, review queue는157686 보류만 제거한다.

| 후보 파일 | SHA256 |
|---|---|
| `data/kovo/official-notices/2026-27/roster_projection.json` | `7a984a3d5f6b331105ad87fda814fd963afbdb38c3bc69d1236fbe259b558c9a` |
| `data/kovo/official-notices/2026-27/roster_review_queue.json` | `45cff39821444c116df0c9097dd4a8355201d6a2510dfa4a1d7dbff7dbb619e9` |
| `data/competitions/v-league-men-2026-27/rosters.json` | `cdd413c625dda122a0e61b20c7418e2326b790e52506d0a13763fc721be72f60` |
| `data/competitions/v-league-women-2026-27/rosters.json` | `76ab0c81a0638171b9aac4aa812a3bab7275f353e523029ca8d98f54f3bfb081` |

입력 공시 순서를 뒤집어도 같은 projection을 생성한다. 두 번째 재생성/게시 후 네 산출물
바이트가 모두 동일하며 `changed_files=[]`이다. 원본 data 412개 파일 및 MASTER 파일의 SHA256는
변하지 않았다. 원본 행·DOB·회원 자료·토큰을 검증 보고서에 복사하지 않는다.

## 인수인계와 운영 경계

변경 파일은 두 Python 코드, 기존 두 회귀 파일, 새
`tests/test_kovo_roster_recovery_replay.py`, 이 문서다. 별도 제품 복구 PR에서 검토하고,
감사 v2와 결합한 검증 브랜치의 실제 Actions·PC/모바일 검증을 추가해야 한다.
임시 후보를 검증했다는 이유로 원본 JSON을 바로 반영하거나 기존 운영 publisher를
수동 실행하지 않는다. 운영 병합·재생성 파일 반영·배포는 별도 승인과 최신 전체 감사가 필요하다. 이번 인수인계는 코드·테스트만 검증 브랜치에 통합하며 파생 후보
세 파일은 별도 증거 ZIP으로만 보존한다.
#445·#446·#449 및 후속 자동화는 변경하지 않았다.

운영 적용 전 문제가 있으면 코드 후보만 폐기하면 된다. 이후 승인을 받아 적용한 뒤의
롤백은 해당 코드와 게시 commit을 별도로 되돌리고 이전 검증 명단을 복원하는 방식이다.
원공시·역사·MASTER·Player ID를 삭제하거나 재할당하지 않는다. 전역 ID 충돌은 별도 검수된
이관 문제로 남아 있으며 본 수정으로 우회하지 않는다.
