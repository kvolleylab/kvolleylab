# 선수 정정 후보 실제 Actions 검증 — 2026-12-03 KST

상태: **실행 완료 / 품질 BLOCKED / 운영 미반영**. [PR #455](https://github.com/kvolleylab/kvolleylab/pull/455)의 표시 후보를 실제 GitHub Actions에서 검증했다. 원본 ID 정정이나 전체 감사 통과를 의미하지 않는다.

## 정확한 검사 대상

| 항목 | 값 |
|---|---|
| Run | [47043383140](https://github.com/kvolleylab/kvolleylab/actions/runs/47043383140) |
| 실행 시각 | 2026-12-03 14:32:57–14:37:41 KST |
| PR head | `436e052f5b884209795fd7e1919b43a97a33bcec` |
| 실제 PR merge 검사 commit | `488757b1dc1a9ccd02cb1a9cd7ca2afda67b9412` |
| 검사 tree | `ba641741cb3ca53c0e2c25bf95b7d2b083432ee8` |
| base main | `07c24ea273cf6a2d42b268d3e166e27b918cad57` |
| 구현 digest | `cc62cf4142f8a462a0953b96be03c1f1e04de20fbcac033e9b0bc4d757170ff4` |
| manifest digest | `5a5748dac2181a8134867f385abfabbda0eaf6bde2613f12419fffa8d26347f4` |
| 최종 artifact | [15690235823](https://github.com/kvolleylab/kvolleylab/actions/runs/47043383140/artifacts/15690235823) |

## 검증 결과

42개 독립 단계 모두 `execution_status: COMPLETE`, 210개 원시+4개 파생=214개 ID 누락·중복 없음. 최종 결과는 **204 PASS / 1 FAIL / 8 NOT VERIFIED / 1 NOT RUN**이다. 실패·미검증을 포함하므로 GitHub workflow는 정상적으로 `failure`를 반환했다. Runner shutdown 또는 timeout은 이번 실행에서 관측되지 않았다.

| 검사 | 실제 결과 |
|---|---|
| Python 전체 | 1,066 PASS |
| 선수 통합 | 21 PASS |
| 이름/신원 검토 | 7 PASS |
| 신규 정정 경계 | 9 PASS |
| 전체 선수 프로필 | 2,039개 ID, 8개 분할 모두 PASS |
| 기존 공통 UI | 72/72 PASS, 1180·390·360px |
| 정정 후보 Chromium | 45/45 PASS, 1440·390·360px, page error 0 |
| 공개 드래프트 보조 관측 | 6/6 PASS, 운영 쓰기 0; 실제 관리자 저장 검사를 대체하지 않음 |
| 기존 V-League 명단 원장 검사 | 7 PASS / 1 FAIL; 원본 ID 충돌27건 유지 |
| 공개 변경 데이터 export gate | PASS |
| 최종 배포 판정 | BLOCKED |

46개 archive를 다운로드하고 GitHub API의 SHA256, ZIP CRC, 42개 checkpoint/result/seal, 동일 identity, 구현 digest, 전체 필수 ID를 독립 재검증했다. 통합 함수를 다시 실행해 동일 결과와 blocker를 얻었다. 이때 파생4개 결과의 집계 시각만 원래 시각으로 재생하고 원시210개 검사 시각은 그대로 비교했다. 최종 report.json/report.md/state.json 및 report seal도 일치했다. 배포 소비기는 실제 artifact를 `GATE_NOT_PASS`로 거절했다.

실제 evidence 복사본에 단계 누락·중복, 검사 ID 누락·중복, commit/tree/base/구현 digest 혼합, base 변경, 실행 중단, artifact 손상을 각각 주입한11개 사례에서 해당 오류 코드가 추가되는 것을 확인했다. 원래 입력부터 BLOCKED였으므로 이 결과를 정상 PASS 대조군이라고 부르지 않는다. 정상 대조군과 실패 수용 검사는 기존 필수 합성 회귀에 별도로 유지돼 있다.

## 남은 필수 차단10개

| ID | 현재 상태·해결 경계 |
|---|---|
| `regression:vleague-rosters.test.cjs` | FAIL. 서로 다른 선수26개+이름 불일치1개. Drive까지 보면 ID32개·이름3개 후보이며 원본 수정은 별도 검토가 필요하다. |
| `notices` | 미검증. 공시 검수 큐10건. 포지션 사건 적용은 선수 전체 등록 상태 승인이 아니다. |
| `drive:cup` | 미검증. 실제 CI 읽기 인증·허용 원장 연결 없음. |
| `drive:league` | 미검증. 실제 CI 읽기 인증·허용 원장 연결 없음. |
| `drive:roster-full` | 미검증. 원장 전수 비교 미구현/미검수. |
| `sync:timestamps` | 미검증. 배포 manifest 동기화 시각 검증 미설정. |
| `security:legacy-classification` | 미검증. 명시 등급 없는5,701개 중731개 출처/검수 해시 일치,4,970개 미검증. |
| `workflow-safety` | 미검증.75개 workflow 정책 검토에 남은 광범위 write 권한. |
| `security:release-enforcement` | 미검증. main `protected:false`, 실제 Pages 강제 차단 연결 미완료. |
| `draft:live-admin-storage` | 미실행. 운영 Contents PUT 쓰기는 원본 변경 금지 범위 때문에 수행하지 않았다. |

감사의 BLOCKED 판정과 GitHub/Pages의 실제 강제 보호는 구별한다. 운영 설정을 바꾸거나 전체 PASS 없이 배포하지 않는다. 기존 자동 갱신을 유지하면서 강제 보호를 연결하는 운영 결정은 [배포 연결 준비안](V2_RELEASE_ENFORCEMENT_PREPARATION.md)을 따른다.

## 자원·기존 자동화 영향

전체 wall284초, job 경과 합계1,424초(23분44초), 검사 단계 본문 합계318.21초였다. 비용 청구액/분 올림/무료 한도는 추정하지 않는다. 5초 간격 표본의 프로세스 트리 RSS 최고 약999.3MiB, 가용 disk 최저 약83.6GiB, host 가용 RAM 최저 약13.5GiB다. 표본 최고값은 실제 순간 최대치의 보증이 아니며 과거 exit143의 직접 원인은 여전히 확정할 수 없다.

PR 이벤트의 다른 검사23개 중17개 성공,6개 실패(이 전체 감사 포함)였다. KOVO Cup focused와 Player MASTER pilot 실패도 같은 원본 ID27건 assertion이다. 나머지3개는 기존 일회성 SKKU/Kyungil 등록 및 대학 batch writer의 과거 입력 건수/Contents SHA 전제 실패다. 관련 정기 collector/publisher를 바꾸거나 해당 writer를 재실행하지 않았다. main과 PR head가 바뀌지 않은 것을 재조회했다. 이 관측만으로 모든 운영 자동화가 무영향이라고 일반화하지 않는다.

기존 #445·#446·#449는 open/Draft/unmerged이며 head 변경 없음. 원본 MASTER, 역사·경기 원본, Supabase 및 회원자료 쓰기 없음. #455는 누적 복구 후보이며 운영 병합하지 않았다.

## 후속 및 롤백

원본 ID 정정을 허용하려면 [32개 대응표와 이름3개](V2_PLAYER_CORRECTIONS_20261203.md)를 기준으로 원장 예약·참조·allocator를 최신 상태에서 다시 대조해야 한다. 현재 표시 projection만으로 원본 검사 실패를 없애지 않는다. 원본 변경 허용, 실제 관리자 저장 시험, 운영 배포 구조 변경을 하나의 포괄 승인으로 간주하지 않는다.

표시 후보 롤백은 `436e052f5b884209795fd7e1919b43a97a33bcec`의 별도 revert다. 원본 원장과 회원자료는 복원할 변경이 없다. 모든 차단이 실제로 해소되고 정확한 최신 head/base에서 전체 감사가 PASS하기 전에는 READY FOR RELEASE로 표시하지 않는다.
