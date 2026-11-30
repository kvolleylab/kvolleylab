# 공통 품질 감사 v2 — 장애 분석

조사일: 2026-11-30 KST. 관련 [Issue #450](https://github.com/kvolleylab/kvolleylab/issues/450).
조사 기준 main: `b0f42c06c6911174d9833ed8c3ca9a1d088786b5`.
상태: **기존 장애 증거 확인 / v2 개발·실행 검증은 별도 / 운영 미반영**.

## 확인한 실행 증거

| 대상 | 실제 검사 commit / base | 감사 시작 → 종료 (KST, 11월 29일) | 감사 경과 | Job 전체 경과 | Runner 지역 |
| --- | --- | --- | ---: | ---: | --- |
| [#446 job 141385311264](https://github.com/kvolleylab/kvolleylab/actions/runs/46270996646/job/141385311264) | `3f71584c1451ed314db277a78003af9fde2f44b8` / `a3d58d25e8e34d1cf7cffa9ce95cd7540cae7221` | 23:54:49.334 → 23:56:15.078 | 85.744초 | 121.389초 | eastus2 |
| [#446 job 141386301758](https://github.com/kvolleylab/kvolleylab/actions/runs/46270996646/job/141386301758) | 위와 동일 | 23:58:16.870 → 23:59:42.430 | 85.560초 | 115.205초 | eastus3 |
| [#449 job 141402623919](https://github.com/kvolleylab/kvolleylab/actions/runs/46280909970/job/141402623919) | `6cf53baee36d7292bec17ae7af6a595e4a274249` / `596700caafa1537daf55cced22066bb34d2129d3` | **11월 30일** 00:53:53.611 → 00:55:22.428 | 88.817초 | 119.275초 | westcentralus |

- 세 Job은 서로 다른 호스팅 Runner에서 실행됐다. Runner 버전은 2.338.2, 이미지 계열은 ubuntu-24.04다.
- 합성 검사, 변경 공개 데이터 export gate, Chromium 설치는 성공했다. `Run read-only audit` 도중 Runner shutdown 메시지와 exit code 143이 기록됐다.
- API의 Job/run 결론은 `failure`다. `cancelled`라는 기록이나 취소 주체의 증거는 확인하지 못했다.
- 종료 뒤 보고서 업로드와 요약 단계는 skipped다. [#446 run](https://github.com/kvolleylab/kvolleylab/actions/runs/46270996646), [#449 run](https://github.com/kvolleylab/kvolleylab/actions/runs/46280909970)의 artifact 조회 결과는 각각 0건이다.
- 두 역사적 base의 실제 workflow에서도 Job timeout은 18분, `cancel-in-progress: false`, concurrency 그룹은 PR 번호 또는 ref별이다. 관측 종료 시각은 설정된 18분 제한과 일치하지 않는다.
- #446의 head는 `0f75efd2d8f3c9e652f13b02d39b5ff737c70f4f`, #449는 `52e7fe8bccd947bb852c2340ba2545b92352f806`이다. 위 검증은 각각 당시 main과의 합성 merge이며 최신 main의 검증으로 재사용할 수 없다.

## 원인 판단의 한계

확인된 직접 현상은 **Runner의 종료 신호 수신**이다. 코드 내부 예외, OOM, 수동 취소, 호스팅 회수, 서비스 수명 제한 중 근본 원인은 확정되지 않았다.

CPU·메모리·디스크·프로세스 사용량의 시계열과 개별 검사 시작/완료 로그가 없다. OOM 또는 Killed 메시지도 없다. Job 전체 경과가 약 2분이라는 패턴은 추가 조사 단서일 뿐, 호스팅 제한의 증거가 아니다. Actions의 Node 20→24 경고 역시 원인으로 연결할 증거가 없다. 외부 종료가 확인됐다는 이유만으로 검사 코드의 자원 사용 문제를 배제하지 않는다.

## v1 구조에서 확인한 문제

1. 정적 검사 → Node CORE_TESTS 26개 순차 실행 → Python 회귀 → UI 72개 → 보고서 생성 순서다. 하위 프로세스 출력은 종료까지 버퍼링돼 중단 당시 마지막 검사도 알 수 없다.
2. 회귀 검사는 `.git`을 포함한 임시 저장소 복사본에서 수행한다. 복사와 모든 회귀·UI 실행이 하나의 Runner에 집중된다. 이것 자체를 OOM 원인이라고 단정할 수는 없다.
3. 완료 시점에만 보고서를 쓴다. `always()` 업로드도 Runner 자체가 사라지면 실행되지 않아, 완료한 검사의 증거까지 잃는다.
4. 최종 gate는 최상위 예외 또는 CONFIRMED P0/P1만 실패시킨다. 개별 P2 FAIL·NOT VERIFIED·NOT RUN이 있어도 gate PASS와 exit 0이 가능하다. **v1 gate PASS는 전체 검사 PASS와 동의어가 아니었다.**

## 최신 main의 제한된 v1 기준 실행

2026-11-30 11:13:51 KST의 읽기 전용 로컬 보고서를 확인했다. 이는 회귀/UI/live가 NOT RUN인 제한된 기준 실행으로, 전체 감사나 운영 검증 증거가 아니다.

| 항목 | 관측 결과 |
| --- | --- |
| 기준 SHA | `b0f42c06c6911174d9833ed8c3ca9a1d088786b5` |
| 결과 합계 | PASS 14 / FAIL 2 / NOT VERIFIED 8 / NOT RUN 5 |
| 기존 gate | `enforced: true`, **PASS** |
| FAIL ID | `workflow-safety`, `security:json` |
| 확인된 결함 종류 | P2 `WORKFLOW_YAML`, P2 `JSON_PARSE` |
| 기타 미검증 | canonical loader, 레거시 공개등급, 공시 검수 후보, Drive 연결, 동기화 시각, 실제 배포 차단 등 |
| 원본 보고서 SHA-256 | `3cbd65d533fceefe940e20f868f10021e19c7a3b976853420fddcb9380af1e11` |
| v1 구현 digest | `f7ac6ca7ae7a4ae44029079237b2a7fcad524636eee06a87a6ed9f07fa545f94` |

보고서의 `security:json` FAIL을 곧바로 개인정보 노출로 해석하지 않는다. 이 실행에서 확인한 결함 종류는 JSON 구문 오류다. 원본 데이터 값이나 민감할 수 있는 finding 내용은 이 문서에 복사하지 않았다. 기존 문제를 감추거나 전체 PASS를 얻기 위해 데이터·검사 범위·합격 기준을 변경해서는 안 된다.

## 증거 구조 개선 기준

아래는 v2의 구현·검증 기준이며, 이 문서만으로 구현 완료를 주장하지 않는다.

| v1 관측 구조 | v2에서 검증할 구조 |
| --- | --- |
| 하나의 Runner에서 전체 순차 처리 | 기존 검사 ID를 보존한 독립 Job/분할 실행, 합계 범위 대조 |
| 최종 단계에만 결과 생성 | 검사별 시작·완료·경과·상태 체크포인트, 완료 Job별 독립 업로드 |
| 종료 후 업로드에 의존 | 이미 종료된 독립 Job의 업로드 유지; 강제 종료 Job은 미검증 |
| P0/P1 중심 gate | 모든 필수 ID 완료·PASS 및 무결성 충족 전에는 배포 게이트 차단 |
| 보고서에 commit 중심 식별 | commit·tree·base·구현 버전/digest·검사 ID·산출물 해시 결합 |
| 장애 당시 사용량 없음 | 제한된 CPU/RAM/disk/process 진단 수치와 단계별 시간, 비밀정보 제외 |

실행 중단·timeout·부분 성공·ID 누락/중복·다른 commit/base/digest 혼합·산출물 손상·최종 보고서 실패를 합성 테스트와 실제 Actions로 검증해야 한다. 보존과 재실행은 전체 PASS를 대신하지 않는다. 실행 시간과 Actions 사용량은 실제 성공/실패 실행에서 측정한 뒤 비교하며 현재 추정치를 실측값으로 기록하지 않는다.

## 배포·보호 범위

### 첫 v2 실행에서 얻은 추가 근거

[run46341321807의 node-05](https://github.com/kvolleylab/kvolleylab/actions/runs/46341321807/job/141593535915)에서
`player-integration.test.mjs` 실행 중 약59초에 Runner shutdown이 재발했다.
다른51개 stage와 최종 BLOCKED 보고서는 독립 업로드되어 보존됐다.
v1과 달리 중단된 검사 파일을 특정했으나 호스트 종료의 직접 원인은 여전히 미확정이다.

로컬 격리 재현에서 첫 case는 현재2013개와 역사적1842개 카탈로그 객체의 불일치로
`assert/strict.deepEqual` 실패 진단을 생성했다. 비교 진입 RSS약416MiB에서
7.854초 후 프로세스그룹 RSS1,508.68MiB까지 증가해 진단 환경의1500MiB
보호 상한으로 실험을 중단했다. 이는 실제 Actions의 OOM 증명이 아니라 로컬
자원 급증을 확인한 실험이다. 같은 Node24.22.3의 deep strict comparator를 사용하고
전체 객체 diff만 생략한 실험은 비교false0.560ms, 전체1.899초/451.83MiB로
FAIL을 유지하며 종료했다. 전체15개 case도 약4~5초에6PASS/9FAIL/skip0으로
종료했다. 검사 실패 자체와 실패를 설명하는 문자열 생성 비용을 구분한다.

따라서 첫 비교의 논리·입력·나머지 assertion을 보존하고 bounded 진단만 적용했다.
동등성 합성 검사로 primitive/nested/container 및 큰 카탈로그의 PASS·FAIL을
검증한다. 정상 종료를 위해 실패를 PASS로 바꾸거나 제한시간을 늘리지 않았다.
살아 있는 자식의 RSS·CPU, host/cgroup 메모리·OOM 수치도5초마다 flush하여
후속 호스트 종료가 발생할 경우 원인 구분에 필요한 증거를 추가한다.

현재 저장소 workflow에서 `deploy-pages`, `upload-pages`, `workflow_run` 기반 감사→Pages 연결은 확인하지 못했다. 저장소 밖 GitHub Pages 설정과 required-check 정책은 별도 증거가 필요하다. v1 코드도 `security:release-enforcement`를 NOT VERIFIED로 기록한다. 따라서 감사 스크립트가 실패하는 것과 GitHub가 실제 운영 배포를 강제로 차단하는 것은 구분해야 한다.

이 조사와 문서는 main, 홈페이지, MASTER, 경기/선수/역사 데이터, Supabase, 기존 운영 자동화 및 ChatGPT 후속 작업을 변경하지 않는다. #445는 보류, #446·#449는 독립 기능 승인 범위를 유지한다. 감사 v2 운영 병합·배포는 실제 검증과 별도 사용자 승인 이후다. 후속 기능 PR의 최신 main 동기화·감사·배포는 각 기존 후속 작업에서 처리한다.
