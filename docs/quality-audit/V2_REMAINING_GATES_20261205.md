# 남은 감사 항목 복구 — 2026-12-05 KST

이 문서는 개발 PR #455의 추가 변경과 남은 운영 선행조건을 기록한다. 운영 승인, 원장 변경, Pages 배포를 대신하지 않는다. 이전 보고서·결정 기록은 유지한다. 기준 main은 `6fa024e3d41633a2ca05834cf9c4c0ec6facfd98` (#458)이다.

## 구현한 변경

- 일반 PR/push/schedule 실행은 기존 검사 전부를 자격증명 없이 계속 실행한다.
- 새 `private_sources` 수동 모드는 소유자·재실행자, 저장소, 실행 workflow SHA, 검수 SHA, 별도 관리자 승인 변수, 현재 PR merge ref와 main을 모두 대조한다.
- 체크아웃은 GitHub의 실제 2-parent PR merge commit이며, merge tree가 검수한 head tree와 다르면 토큰 발급 전에 차단한다.
- 43개 단계의 `drive`, `limitations` 두 단계만 별도 인증 Job으로 옮긴다. 다른 실행 결과를 가져오거나 필수 ID를 삭제하지 않는다. 새 테스트 파일은 필수 Python 검사 목록에 자동 추가된다.
- 원장 Job은 전용 감사 서비스 계정과 Drive/Sheets 읽기 전용 OAuth scope를 사용한다. 기존 V-리그 쓰기 계정을 재사용하지 않는다. 토큰은 최대 600초, 자격증명 파일·전역 환경 변수 생성은 비활성화한다.
- 원장 입력 경로는 GitHub secret에 두고 해당 검사 step에만 전달한다. 업로드 대상은 기존 정제된 checkpoint/result/seal 세 파일뿐이다.
- 인증 Job 누락·중단·실패를 전체 판정에 반영한다. 인증 모드를 요청하지 않은 실행에서 원장 인증 Job이 실행되어도 차단한다.
- 독립 배포 증거 검증기는 소유자가 별도로 승인한 수동 원장 실행도 검증할 수 있다. 승인 policy, 실제 Actions run/Jobs/Artifacts, 현재 PR/head/base, merge 부모·tree와 전체 증거를 대조한다. 이 도구 자체는 배포 권한을 부여하지 않는다.
- workflow-safety는 최상위 권한뿐 아니라 각 Job의 유효 쓰기 권한과 저장소 기본 권한 상속도 기록한다. 검수되지 않은 권한은 계속 NOT VERIFIED다.
- 신원 검수 시트에서 확정 ID가 모두 비어 있는 경우, 해당 행 수를 미해결로 보존한다. 빈 ID를 임의 생성하거나 검수 완료로 바꾸지 않는다.

## 원장을 직접 읽어 확인한 사실

아래는 연결 도구를 통한 수동 진단이며, 동일 Actions 실행의 원장 인증 증거를 대체하지 않는다.

| 범위 | 확인 결과 | 남은 조건 |
|---|---|---|
| KOVO컵 경기 원장 | 기존 비교기 기준 24경기 일치 | 감사 전용 계정에 파일별 Viewer 공유와 CI 매핑 |
| V-리그 경기 원장 | 기존 비교기 기준 252경기 일치 | 감사 전용 계정에 파일별 Viewer 공유와 CI 매핑 |
| 여자 선수 신원 검수 | 121행 모두 확정 ID 공란 | 검수된 원장/확정 연결 자료 필요. 원본은 변경하지 않음 |
| 공통·남자 선수 자료 포함 수동 진단 | 공개 입력 2,184회 중 1,581회 일치, 알려진 이름/DOB 충돌 0 | 기존 공통/남자 원장 사본을 사용한 부분 진단; 4개 원장 전체의 최신 CI 검증 필요 |
| 국제대회 선수마스터 검색 | native Sheet의 사용 안내 및 예시 행 확인 | 이 자료가 221건의 실제 확정 원장인지 아직 검증되지 않음 |

학교 이름 3건의 추가 확인은 완료되어 추가 사용자 확인 대상이 아니다. 기존 35건 및 학교 5개 필드 정정을 유지한다. Drive 원본, 선수·경기 원본, Supabase는 변경하지 않았다.

## 아직 해제하지 않은 9개 게이트

| ID | 현재 차단 사유 | 해제에 필요한 실제 증거 |
|---|---|---|
| `notices` | 현재 공시 큐 10건 중 실제 적용 근거 확인 1건 | 나머지 사건의 공식 최신 근거, 동일인·소속·발효일·필드 적용 검수 |
| `drive:cup` | CI 읽기 인증 미연결 | 동일 run/commit/base에서 24경기 원장 대조 완료 |
| `drive:league` | CI 읽기 인증 미연결 | 동일 run/commit/base에서 252경기 원장 대조 완료 |
| `drive:roster-full` | 일부 원장 미연결·확정 ID/검수 미완료 | 4개 원장의 모든 필수 신원 대조 완료 |
| `sync:timestamps` | 배포 출처 manifest 미게시, 실제 생성·배포 경로 미연결 | 원장 revision→export hash→배포 SHA/tree/시각을 증명하는 실제 manifest |
| `security:release-enforcement` | 실제 main/Pages 배포 차단 미활성화 | 보호 설정과 모든 배포 경로의 독립 전체 감사 강제 증거 |
| `security:legacy-classification` | 기존 JSON 객체 5,701개 중 4,970개 분류/검수 미확정 | 각 파일의 원출처·허용 필드·PUBLIC/VERIFIED 근거. 단순 hash 등록은 승인 아님 |
| `workflow-safety` | 기존 writer 및 상속 권한 검수 미완료 | 최신 main 동기화 후 전체 77개 workflow의 권한·트리거·부작용 검수 및 필요한 수정 승인 |
| `draft:live-admin-storage` | 운영 저장·재조회 미실행 | 실제 관리자 GitHub Contents 저장 경로 검증. 기존 격리 시험을 운영 시험으로 대체하지 않음 |

`draft:live-admin-storage`는 Supabase 관심선수/메모 검사가 아니다. 실제 쓰기 대상은 `data/draft-board` 브랜치의 남녀 draft JSON이며 공개 화면이 이 값을 읽는다. 운영 시험은 사용자 승인 없이 실행하지 않는다.

## 원장 인증 실행의 정확한 준비 조건

1. 별도 감사 서비스 계정을 만들고, 필요한 원장에만 **Viewer** 권한을 부여한다. 기존 운영 계정 권한과 자동화 설정은 그대로 둔다.
2. 전용 Workload Identity 연동은 해당 저장소·감사 workflow·승인된 개발 브랜치·수동 실행·소유자·승인 SHA로 제한한다. 실제 provider의 claim mapping/condition을 검증하기 전 활성화하지 않는다.
3. 관리자 설정에 `KVL_AUDIT_GOOGLE_WORKLOAD_IDENTITY_PROVIDER`, `KVL_AUDIT_GOOGLE_SERVICE_ACCOUNT`를 등록한다. 장기 서비스 계정 키는 만들지 않는다.
4. `KVL_AUDIT_DRIVE_MAP` secret은 cup/league의 실제 파일 ID, `KVL_AUDIT_ROSTER_MAP` secret은 common/pro-men/pro-women/international의 검증된 파일 ID를 넣는다. 원장 내용이나 개인 자료를 넣지 않는다. 현재 국제 원장 매핑은 미확정이다.
5. 최종 검수 head를 `KVL_AUDIT_SOURCE_APPROVED_SHA` 관리자 변수에 등록한다. 코드나 입력값의 자기 선언만으로 승인할 수 없다.
6. 그 브랜치에서 `live=true`, `private_sources=true`, `reviewed_sha=<승인 SHA>`, `audit_pr=455`, `notify=false`로 전체 감사 실행을 시작한다.
7. 모든 Job을 새 run에서 수행한다. main/head/tree가 바뀌면 동기화·재검수 후 새로운 승인 SHA와 전체 증거가 필요하다. 과거 수동 대조 결과를 PASS로 이식하지 않는다.
8. 실제 전체 보고서와 원장 단계 산출물·무결성을 확인한다. 여자/국제 원장 검수가 미완료라면 인증 성공 후에도 전체 게이트는 차단된다.

## 배포 전환에서 먼저 결정해야 할 조건

현재 자동화는 일부 결과를 main에 직접 쓰고 Pages 배포를 요청한다. main 보호만 먼저 켜면 경기 자동 갱신을 중단시킬 수 있다. 사용자의 모든 배포에 전체 감사 PASS가 필요하다는 기준은 유지한다.

이를 만족하려면 기존 자동 게시자를 후보 생성→동일 후보 전체 감사→승인된 배포 경로로 전환해야 한다. 이 전환은 기존 운영 자동화를 건드리는 별도 검수·승인 대상이며 이 변경에서 활성화하지 않았다. 데이터 갱신만 감사를 면제하는 경로는 만들지 않는다.

`sync:timestamps`의 manifest에 배포 commit을 기록해야 하므로, 자기 자신의 commit을 담은 정적 파일을 같은 commit으로 넣는 방식은 사용할 수 없다. 실제 Pages artifact 생성 단계에서 고정 SHA와 source revision을 묶는 경로가 필요하다. 이 경로와 배포 차단을 함께 검증해야 한다.

## 검증·유지보수·롤백

- 필수 기존 ID를 삭제하지 않는다. 원장 Job 분할 전후 ID 집합이 같고 중복이 없는 synthetic acceptance test를 추가했다.
- 미승인 actor/event/SHA, 기준 main 이동, merge ref 변경, dirty checkout, 다른 merge tree, 인증 Job 실패/취소/누락, 인증 미요청 시 예외 실행을 차단한다.
- 자동 PR 실행 비용은 원장 인증용 OS Job을 추가로 실행하지 않는 구조다. 인증 실행은 기존 두 Job을 교체하므로 필수 stage 수가 늘지 않는다. 새 Python 테스트 파일 1개는 기존 Python shard에 편입된다. 실제 시간·사용량은 최신 run에서 측정한다.
- 새 인증 기능만 중지할 때는 승인 SHA 변수를 비우고 수동 인증 실행을 사용하지 않는다. 일반 감사는 계속 실행되어 원장 미검증을 정직하게 보고한다.
- 운영 반영 후 코드 롤백은 승인된 이전 감사 커밋을 기준으로 별도 PR과 전체 감사를 거친다. 배포 강제 규칙 해제나 미검증 배포를 롤백으로 사용하지 않는다.
- #445/#446/#449, 기존 후속 확인 자동화, MASTER/Supabase/회원 정보는 이 변경의 쓰기 대상이 아니다.
