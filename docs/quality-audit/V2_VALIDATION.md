# 공통 품질 감사 v2 검증 기록

2026-11-30 KST. [독립 Draft PR #451](https://github.com/kvolleylab/kvolleylab/pull/451).
운영 미반영. **전체 품질 gate는 BLOCKED이며 운영 병합 준비 완료가 아니다.**

기준 main: `b0f42c06c6911174d9833ed8c3ca9a1d088786b5`.
브랜치: `fix/quality-audit-v2-450`. 기존 Node26개 파일, Python 전체 discover,
Chromium UI72개 범위를 유지한다. 실행 정상 종료와 품질 PASS는 별도 판정이다.

## 첫 실제 Actions 실행

| 항목 | 실제 증거 |
|---|---|
| Run | [46341321807](https://github.com/kvolleylab/kvolleylab/actions/runs/46341321807), attempt1 |
| PR head | `c5df30a12beab0ae6958edb89265a1ee612eafe0` |
| 실제 합성 merge commit | `3a15a10409b4957537e2d172b5cc36ce54a9a7e3` |
| Git tree | `6366f6cd74585a82f3aa48699597f192ec87400f` |
| 구현 digest | `45954ef6740b5343e907dcbeb078ecc4ebd853794ded860e2bf0957459e7b71f` |
| Manifest digest | `3b0f34588a0c325f8070e5c9ae03643846ab451671832e74e8d6fb864241dc86` |
| Stage | 52개, 성공34 / 실패18; 그중 node-05 Runner 종료1 |
| 결과 | PASS163 / FAIL3 / NOT VERIFIED25 / NOT RUN1; 관측192 / 필수196 |
| 통합 판정 | execution NOT VERIFIED; gate BLOCKED |
| 차단 사유 | JOB_NOT_SUCCESS, REQUIRED_CHECK_NOT_PASS, STAGE_MISSING, UNRESOLVED_FINDING |
| 최종 보고서 | [artifact15341823506](https://github.com/kvolleylab/kvolleylab/actions/runs/46341321807/artifacts/15341823506) |
| 최종 ZIP SHA256 | `dbda4b6516813b870a7f8324dd0ba5ee6bec7ac0b0bee0bca1da17693cc5a029` |
| 산출물 보존 | plan1 + stage51 + final1 =53개, 총538,724bytes; node-05만 누락 |

node-05의 `player-integration.test.mjs` 실행 중 Runner shutdown이 재발했다.
실행 단계 약59초, Job 약70초 시점이다. 첫 두 파일의 진행 로그와 heartbeat는
남았지만 Runner 종료로 해당 Job 업로드는 skipped였다. 다른51개 stage와 최종
차단 보고서는 보존됐다. 이 실행을 복구 성공이나 전체 PASS로 보고하지 않는다.

프로필8개 분할, Python8개 묶음은 실제 Actions에서 모두 완료됐다.
UI는66/72 PASS, V-리그 남녀 명단6개 화면이 기존 선택자 불일치로 NOT VERIFIED였다.
이후 현재 native renderer에 맞춘 검사에서 선수행 표시뿐 아니라 다른 선수 선택,
선택 상태, 보이는 프로필 이름 일치까지 확인했으며 로컬 Chromium72/72 PASS를
확인했다. 사이트 기능 코드는 바꾸지 않았다. 새 revision의 실제 Actions 검증은
아래 후속 기록으로 구분한다.

첫 run의52개 stage runner시간 합계는1,645초(27.42분), stage wall-clock238초다.
checkout196초, Python설정12초, Node설정119초, pip29초, DOM npm39초,
Chromium준비455초, 실제검사366초, 업로드56초였다. 그 외 시간은 setup/cache/post다.
이는 측정된 실행시간이며 계정의 실제 청구액이나 과금 분 단위를 뜻하지 않는다.

## 로컬 실행과 실패 진단

첫 v2 전체 로컬 실행은52개 stage/196개 필수 ID가 모두 수집되어
execution COMPLETE, gate BLOCKED였다. PASS166 / FAIL4 / NOT VERIFIED25 /
NOT RUN1이다. Python855개 test PASS, UI66/72 PASS였으며 미검증6개는 위 선택자
문제와 동일하다. 기본 프로필 전수검사는2,013명/97.411초 PASS였고,
8개 분할은 각13~20초에 전부 통과했다. 테스트 범위는 그대로다.

`player-integration` 첫 case에서2013개 현재 객체와1842개 역사적 객체가 다르다.
원래 strict deepEqual이 전체 차이 진단을 만드는 구간의 자원 급증을 별도 재현했다.
같은 deep strict comparator의 판정은 false이며, 큰 객체를 출력하지 않는 진단은
실패를 유지하면서 정상 종료한다. 이것은 검사 코드의 자원 사용 문제에 대한
증거이지 GitHub 호스트가 종료된 직접 원인이 OOM이라는 확정 증거는 아니다.

## 기능 PR 호환성 — 로컬 합성 tree만

| 항목 | #449 여자대표팀 | #446 VNL 통합순위 |
|---|---|---|
| 원본 head | `52e7fe8bccd947bb852c2340ba2545b92352f806` | `0f75efd2d8f3c9e652f13b02d39b5ff737c70f4f` |
| 감사 head | `c5df30a12beab0ae6958edb89265a1ee612eafe0` | 동일 |
| 합성 tree | `c78baa8b92f9c033b10d907eaa7af22a7d73fcd3` | `ebe0e14e55d2bde644c775e73418bb8e1eab27f8` |
| 병합 | 자동 병합 가능 | 결정로그 추가부분만 충돌, 양쪽 기록 보존 |
| 기능 검사 | 남녀 모델54/54 PASS | 새 pair 모델4/4 PASS |
| Chromium | 1440/390/360 PASS; 남65·여75건, 전환·필터·상세·홈 연결 | 별도 실제 브라우저 미실행 |
| 보호 검증 | 기능 non-log21/21 blob 동일 | 기능 non-log8/8 blob 동일 |

#446의 추가 VNL DOM 검사는3/4 PASS, 과거 데이터 바이트 고정1건 FAIL이었다.
이는 원본 #446 head에서도 재현했으며 감사가 만든 회귀로 분류하지 않는다.
비교 대상 역사적 commit2791e93의 blob과 현재 data blob이 다르다.
기능 PR의 코드·데이터·ref는 변경하지 않았고 이 로컬 증거는 최신 전체 Actions나
운영 배포를 대체하지 않는다.

## 남아 있는 기존 품질·운영 차단 요인

- 기존 workflow YAML2개, JSON1개 구문 오류. 데이터 값은 이 문서에 복제하지 않는다.
- 기존 V-리그 명단/선수 통합 회귀의 역사적 고정 기대값 불일치.
- 공시 검수 후보10건, 공개등급 근거가 없는 legacy5700건.
- Actions Drive 읽기 인증, 선수 MASTER 전수 비교, 배포시각 비교 미구현/미검증.
- PR 모드에서 공식·운영 외부 읽기를 하지 않으므로 해당 검사는 미검증.
- 운영 관리자 저장 검사는 NOT RUN. 회원정보를 수정하여 검증하지 않는다.
- main branch API는 protected:false, required status enforcement off, rulesets 빈 목록으로
  응답했다. legacy Pages와 기존 직접 main writer에는 이 감사 소비기가 연결되지 않았다.
  따라서 실제 운영 배포가 자동으로 강제 차단된다고 주장하지 않는다.

위 문제를 PASS 처리하거나 기존 운영 자동화를 임의 수정하지 않는다. 전체 품질
PASS와 배포 연결의 검증이 없으므로 운영 승인 요청·병합·배포를 진행하지 않는다.

원인 근거: [사고 조사](V2_INCIDENT_ANALYSIS.md).
검사 범위: [대응표](V2_CHECK_MAPPING.md). 운영: [절차](OPERATIONS_v2.md).
