# 감사 진단 보존 및 남은 운영 경계 — 2026-12-07 KST

상태: 개발 구현·로컬 검증 완료 / 새 후보의 Actions 검증 필요 / 운영 반영 안 됨.
최종 기준 main `7811e17026af9c33f043aa17eb903b93ff18c836`, 정정 전 PR #455 head `001769339d0c3dd2ad82b1cdf8f0ea3d5eeab652`.

## 실제 실행에서 발견한 진단 오류

[인증 전체 감사 47721538719](https://github.com/kvolleylab/kvolleylab/actions/runs/47721538719)는 43개 단계를 모두 완료했고, 217개 필수 ID가 210 PASS / 6 NOT VERIFIED / 1 NOT RUN이었다. KOVO컵 24경기와 V-리그 252경기 원장 비교는 같은 실행에서 PASS다. 소요 시간은 4분 45초이며 최종 gate는 BLOCKED였다. 이 실행의 47개 산출물, 단계별 seal과 최종 보고서 무결성을 독립 대조했다. 과거 v1의 Runner 종료는 재발하지 않았으나 이 한 실행으로 외부 종료의 정확한 원인을 확정하지 않는다.

이 실행에서 `KVL_AUDIT_ROSTER_MAP`이 빈 문자열로 전달되어 `json.loads('')`가 실패했다. 공개 입력 2,184회에 대한 로컬 census가 이미 완료됐는데도 최종 `drive:roster-full.count`는 0, 원장별 상태는 빈 객체로 기록됐다. 전체 감사는 적절히 차단됐으나 미검증 범위의 진단이 부정확했다.

수정 후 미설정·빈 문자열·빈 객체는 동일한 미연결 상태다. 입력 2,184회와 네 원장의 미연결 상태를 보존하고, 인증 또는 원장 읽기를 호출하지 않는다. 잘못된 JSON, 중복 키, 중복 파일 ID, 알 수 없는 alias, 과도하게 긴 설정은 계속 차단한다. 잘못된 설정값은 공개 결과에 출력하지 않는다. 설정 오류가 있어도 이미 검증한 로컬 대상 수는 보존한다. 입력의 중복 출현을 합쳐 고유 선수 수로 표시하지 않는다.

## 워크플로 검사 신뢰성

- GitHub의 단일 문자열·배열·객체 이벤트 표현을 모두 읽는다.
- 파일 하나가 비어 있거나 이벤트·Job·권한·step 구조가 잘못돼도 해당 파일을 FAIL로 기록하고 다음 파일과 별도 `paths` 검사를 계속한다. 깨진 파일을 제외하거나 PASS로 바꾸지 않는다.
- 공개 evidence에 워크플로 전체 bytes의 SHA-256과 전체 `run` step 내용·순서·Job의 SHA-256을 추가한다. 기존 첫 줄 요약 hash도 유지한다. 둘째 줄 이후 변경도 새 digest에 반영된다. 명령문 원문은 산출물에 추가하지 않는다.
- 현재 77개 workflow와 41개 `WORKFLOW_WRITE_REVIEW`는 그대로다. 이 변경은 쓰기 권한을 승인하는 allowlist를 만들지 않는다.

## 운영 자동화 영향 검토

이번 추가 구현은 감사 Python 코드·테스트·문서다. 최신 main 동기화에 따른 아래 한 필드와 기존 정정 증거 hash도 함께 보존한다. `.github/workflows`, 서비스 계정, 기존 스케줄·권한·GitHub 설정은 변경하지 않는다.

검수 도중 main이 `f11068b`에서 `7811e170`으로 이동했다. 전체 JSON 비교 결과 변경은 `data/competitions/v-league-men-2026-27/rosters.json`의 `KAL.players[9].sourceNote` 한 필드뿐이었다. 기존 공시 자동화가 이준의 검토대기 안내문을 한 번 더 붙였다. 해당 운영 값을 보존해 동기화했으며 이 자동화 자체는 수정하지 않았다. 이전 후보 `0017693`과의 비교에서도 이 필드 외 모든 값이 같다. 원래 baseline에 최신 안내문만 보존한 사전사본 hash는 `57bda1495caff81e33b9de8add796d2890863e983ae93e0f4a8a08effb0e10ba`, 승인된 정정까지 포함한 후보 명단 hash는 `f6a7732035a3f1335087a05435673321b5feab3da2f67bfd03bc4329cde2aed8`다. 기존 정정 registry·검증기 reference와 이미 검수한 해당 공개 명단의 hash만 갱신한다. 이전 [동기화 기록](V2_SOURCE_SYNC_20261207.md)을 유지하며 공개 검수 범위를 늘리지 않는다.

| 검토 대상 | 확인된 동작 | 운영 반영 전 필요한 처리 |
|---|---|---|
| `build-university-player-master-batch.yml` | 모든 main 대상 PR에서 실행; Contents API로 PR head에 batch 쓰기 시도 | 과거 일회성 등록 작업의 재실행 조건과 쓰기 대상 재검수 |
| `register-kyungil-player-master.yml` | 모든 main 대상 PR에서 실행; 원장 변경 후 PR head로 push 시도 | 같은 검수 및 승인된 제한안 필요 |
| `register-skku-player-master.yml` | 모든 main 대상 PR에서 실행; 원장에 Contents API 쓰기 시도 | 같은 검수 및 승인된 제한안 필요 |
| `materialize-reviewed-batches.yml` | 모든 main 대상 PR에서 실행; seed 생성 후 PR head로 push 시도 | 반복 생성 여부와 승인된 실행 범위 검수 필요 |
| `build-player-timeline-v1.yml`, `connect-vnl-schedules-v1.yml` | 각각 자기 workflow 파일이 main에서 바뀌면 실행하고 main에 push | PR #455의 기존 YAML 복구가 운영 병합 시 이 두 writer를 활성화할 수 있음. merge 전에 영향 및 실행 조건을 별도 검수 |
| V-리그 경기·선수 publisher 및 KOVO 수집기 | 승인 조건 아래 main 쓰기 및 Pages 요청 | 후보 생성 → 같은 후보의 전체 감사 → 검증된 게시 경로로 전환 필요. 기존 스케줄 중단이나 데이터 감사 면제로 해결하지 않음 |

위 동작이 있다는 사실만으로 모든 writer를 보안 결함으로 확정하지 않는다. 현재 필요한 동작인지, branch·경로·권한·시즌 제한이 충분한지 각 구현의 검수가 필요하다. 추가적인 원장/운영 자동화 변경은 이 진단 수정에 포함하지 않는다.

## 원장 재확인과 남은 조건

연결된 Drive를 읽기 전용으로 재확인했다. 여자 검수 시트의 121명 모두 확정 ID가 비어 있다. `KVL_국제대회_선수마스터_v1`의 선수 ID 열 A4:A1000은 예시 ID 하나뿐이며, 실제 공개 국제 입력 221명의 확정 원장으로 사용할 수 없다. 파일별 고정 alias에 임의의 템플릿을 매핑하지 않는다. 여자 확정 ID 자료와 국제 실원장 위치 확인을 요청했다. 파일 ID·원장 원문·비공개 필드·인증정보는 이 문서에 보존하지 않는다.

아래는 **기존 인증 실행에서 남은 7개**이며 이번 진단 수정만으로 해제하지 않는다.

| 필수 검사 | 남은 증거 |
|---|---|
| `notices` | 10건 중 아직 적용 입증되지 않은 9건의 공식 사건·신원·현재 필드 검수 |
| `drive:roster-full` | 네 원장 연결 및 전체 신원 대조. 여자 확정 ID·국제 실원장 미확인 |
| `sync:timestamps` | 실제 export·배포 SHA/tree와 원장 revision을 묶는 배포 manifest |
| `security:release-enforcement` | 모든 실제 main/Pages 게시 경로에 대한 독립 전체 감사 강제 및 실패 차단 시험 |
| `security:legacy-classification` | 기존 객체 5,701개 중 아직 미확정인 4,970개의 출처·공개등급 검수 |
| `workflow-safety` | 41개 쓰기 권한 검수 및 필요한 운영 변경의 승인 |
| `draft:live-admin-storage` | 공개 화면에 연결되는 실제 GitHub Contents 저장·재조회 시험의 별도 승인과 실행 |

새 후보는 구현 digest와 head가 바뀐다. 이전 인증 run의 PASS를 새 결과에 합치지 않는다. 현재 WIF 및 관리자 승인 SHA는 기존 head에 고정되어 있으므로, 새 후보 일반 PR 감사는 인증 없는 전체 검사로 실행한다. 원장 준비까지 완료한 뒤 정확한 새 SHA로 별도 검수된 인증 실행이 필요하다. 인증 제한을 느슨하게 바꾸거나 장기 키를 추가하지 않는다.

## 로컬 검증 및 복구

- 감사 회귀 `test_quality_audit*.py`: **345/345 PASS**. 기존 강제 종료·누락·중복·산출물 손상·다른 SHA/base/구현 혼합·인증 경계 차단 시험 포함.
- 신규 회귀 5개: 빈 secret, 잘못된 secret, 이벤트 축약형, 잘못된 workflow의 격리, 전체 명령 digest/공개 정제.
- 기존 검사 ID 완전 보존: **43개 단계, 원자 ID 213개 + 파생 ID 4개 = 217개**. manifest digest `fef4f424fa9c54a92d1a79fca404b535025c13c00464e34aae008f2c8ab83ee4` 유지.
- 최초 후속 Actions `47755643820`에서 Node 정정 회귀의 별도 고정 reference가 이전 main을 가리키는 오류를 발견하고 로컬에서 재현했다. 같은 `7811e170` 기준으로 갱신했다. sourceNote를 무시하지 않으며 전체 객체 동등성 검사는 유지한다. 해당 실패 run은 성공으로 바꾸거나 새 run과 혼합하지 않는다. 수정 후 선수 정정 Node 회귀 11/11 PASS.
- 실제 GitHub Actions 결과·새 head·산출물 링크는 PR #455에 실행 후 기록한다. 이 문서의 로컬 통과를 전체 감사 PASS로 대체하지 않는다.
- 롤백은 이 진단 변경 commit을 개발 브랜치에서 되돌려 재검증한다. 승인된 선수 정정, 원장 인증 제한, 배포 차단 기준, 기존 기록은 보존한다.

#445/#446/#449, 운영 main/Pages, MASTER·회원·Supabase, 기존 후속 자동화는 이번 변경의 쓰기 대상이 아니다.
