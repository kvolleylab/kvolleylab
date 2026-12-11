# KVL Quality Audit v2 운영·복구 인계

작성: 2026-11-30 KST. 관련 이슈: [#450](https://github.com/kvolleylab/kvolleylab/issues/450). 기준 main: `b0f42c06c6911174d9833ed8c3ca9a1d088786b5`.

상태: 독립 브랜치 구현·검증 진행. 이 문서는 운영 병합, 전체 품질 PASS 또는 실제 배포 차단 설정 완료를 증명하지 않는다. 실제 실행의 대상 SHA·base·결과·산출물은 해당 Actions run과 PR의 최종 증거를 기준으로 판단한다. 기존 v1 명세·시범·활성화 기록은 삭제하지 않는다.

운영 원칙 MASTER v19는 권한 있는 환경에서 읽어 확인했다. 비공개 문서 원문, 파일 ID, 접근 URL 또는 인증정보를 이 공개 인계문서에 복제하지 않는다.

## 1. 구조와 판정

기존 `runner.py`의 순수 검사 규칙, Node 핵심 회귀, Python 회귀, Chromium 화면 검사를 독립 작업으로 나눈다. 구현은 `pipeline_v2.py`, 검사 구성·호출은 `stages_v2.py`, 실제 화면 검사는 기존 `ui.cjs`를 사용한다. workflow 파일 경로는 호환성을 위해 `kvl-quality-audit-v1.yml`을 유지하고 표시 이름을 `KVL Quality Audit v2`로 바꾼다.

| 계층 | 역할 | 필수 증거 |
|---|---|---|
| `plan` | 합성 수용검사 후 검사 commit·tree·feature head·기준 main·구현 digest·검사 manifest·run ID·live 모드 고정 | `plan.json` |
| 구조·데이터·공개 export·보안 | 기존 규칙을 호출하고 원래 검사별 결과 보존 | 독립 stage 결과와 체크포인트 |
| Node·Python | 원래 테스트 파일을 격리 checkout에서 실행 | 파일별 ID, 실제 테스트 수, 종료 코드, 출력 digest |
| UI | 기존 1180/390/360px × 4대회 × 6화면의 72개 ID를 분할 실행 | 실제 Chromium 검사별 결과·시간 |
| 공식·Drive·운영 비교·미구현 범위 | 접근 실패와 기존 한계를 그대로 기록 | PASS·FAIL·NOT VERIFIED·NOT RUN 구분 |
| `audit` 최종 통합 | 누락·중복·신원·산출물·현재 main·job 결과 확인, 정제 보고서 생성 | 최종 보고서·state·seal·gate |
| `notify` | 기존 승인된 main 운영 조건에서 오류 이력·중복 방지 처리 | 기존 Issue ledger; PR에는 쓰기 권한 없음 |

초기 2026-11-30 구현의 manifest는 **38개 독립 stage, 193개 원시 검사 ID**였다. Node 26개 파일, Python 49개 파일, UI 72개 화면을 포함했다. 이후 필수 회귀가 추가되므로 실행마다 고정된 `plan.json`이 권위 있는 목록이다. 원래 CORE_TESTS 26개와 UI 72개는 유지한다. 상세 대응은 [V2_CHECK_MAPPING.md](V2_CHECK_MAPPING.md), 기존 종료 사건과 한계는 [V2_INCIDENT_ANALYSIS.md](V2_INCIDENT_ANALYSIS.md)를 본다.

`execution_status=COMPLETE`는 모든 검사 증거가 정상 수집됐다는 뜻이다. 검사 대상이 모두 적합하다는 뜻이 아니다. 최종 `gate.outcome=PASS`는 다음 조건이 모두 충족돼야 한다.

- 모든 필수 ID가 정확히 한 번 존재하고 PASS이며 완료 상태다.
- commit SHA, Git tree, feature head, base SHA, 구현 버전·digest, manifest digest, run ID, live 모드가 일치한다.
- 통합 시 다시 읽은 main이 plan의 base와 일치한다.
- 필수 job이 성공했고 모든 필수 산출물이 존재하며 hash·스키마·시간 정보가 유효하다.
- 해결되지 않은 finding이 없고 최종 보고서 생성과 무결성 확인까지 완료됐다.

이전 감사 state에서 넘어온 미해결 finding도 포함한다. 현재 manifest에서 그 범위가
사라졌다는 이유로 자동 해결하지 않는다. 보고서·인증서·최종 CLI 종료 코드와
배포 후보 소비기가 같은 최종 판정을 사용한다.

그 외는 `BLOCKED`다. FAIL, ERROR, NOT VERIFIED, NOT RUN, 일부 성공, 취소·강제 종료·시간 초과를 전체 PASS로 승격하지 않는다. 이전의 P0/P1 위주 gate보다 엄격한 판정이며 기존 실패 항목을 숨기지 않는다.

## 2. 실행 조건과 권한 경계

- PR: 기존 경로 제한에 해당하면 읽기 전용 검사를 실행한다. 현재 workflow는 비밀정보가 필요 없는 공식·운영 공개 URL의 GET 검증도 `live=true`로 실행한다. Drive나 실제 관리자 저장 등 별도 인증·권한이 필요한 검사는 이 공개 조회로 대체하지 않는다. 접근 불가와 미실행은 미검증·미실행으로 남는다.
- main의 감사 전용 파일 변경, 기존 매일 09:00 KST 예약, 수동 실행: 기존 승인 변수와 조건을 유지한다. `KVL_QUALITY_AUDIT_APPROVED`가 비어 있거나 `true`일 때 기존 운영 실행·알림 조건이 활성이다. 이 문서는 해당 변수를 새로 설정하지 않는다.
- `browser` 수동 입력은 호환용으로 남아 있으나 v2의 UI 72개는 항상 필수다. `false`로 전체 PASS 조건을 축소할 수 없다.
- 감사 job은 기본 `contents: read`, 필요한 main 이력 조회만 `issues: read`다. `issues: write`는 기존 조건을 만족하는 별도 notify job에 한정한다. 감사 코드에는 main push나 Pages 배포가 없다.
- 인증 토큰, 회원정보, 비공개 MASTER, 내부 전술 데이터를 공개 workflow 입력·로그·artifact에 넣지 않는다. 회귀 하위 프로세스에는 허용한 실행환경 변수만 전달한다.
- 격리된 회귀 자식 환경에서만 Git 자동 maintenance/gc를 끈다. 임시 저장소의 비동기 잠금 파일이 읽기 전용 snapshot 검사를 흔드는 경합을 방지하며, 운영 저장소 설정·검사 assertion·명시적 Git 쓰기 동작은 변경하지 않는다.
- Drive 인증은 현재 workflow에 새로 연결하지 않았다. 인증 또는 자료가 없으면 NOT VERIFIED로 남긴다. 예제 자료를 실제 MASTER 대신 넣어 PASS로 만들지 않는다. 권한 있는 로컬 입력이 필요한 경우 저장소 밖의 비공개 경로만 사용한다.

## 3. 실행·재현 명령

필요 환경은 Python 3.12, Node 24, 전체 Git 이력, `requirements.txt`의 고정 Python 의존성, jsdom 26.1.0, Playwright 1.56.1 및 Chromium이다. 출력과 임시 의존성은 checkout 밖에 둔다. plan은 수정·미추적 파일이 없는 **커밋된 checkout**만 허용한다. PR 검증에서는 최신 base와 feature head가 함께 포함된 실제 검증 tree를 준비해야 한다.

아래 변수는 실행자가 실제 확인한 값과 새 작업 경로로 설정한다. 예시 문자열, 옛 실행 값 또는 보고서 안의 값을 그대로 복사하여 검증 기대값으로 삼지 않는다.

```bash
python -m pip install -r scripts/quality_audit/requirements.txt
npm install --prefix "$KVL_AUDIT_DEPS_DIR" --no-audit --no-fund jsdom@26.1.0 playwright@1.56.1
node "$KVL_AUDIT_DEPS_DIR/node_modules/playwright/cli.js" install --with-deps chromium

python -B -m unittest discover -s tests -p 'test_quality_audit*.py' -v
node --test tests/quality-audit-ui-shards.test.cjs tests/quality-audit-profile-shards.test.cjs tests/quality-audit-bounded-assert.test.cjs

python -B -m scripts.quality_audit.pipeline_v2 plan \
  --root . --output "$KVL_AUDIT_OUTPUT_DIR/plan" \
  --base "$KVL_AUDIT_BASE_SHA" --head "$KVL_AUDIT_HEAD_SHA" \
  --run-id "$KVL_AUDIT_RUN_ID"
```

실제 공식·운영 읽기를 포함하는 승인된 실행은 plan 명령에 `--live`를 추가한다. live 선택도 identity에 포함된다. 로컬 재현 결과는 GitHub Actions 실행 증거를 대신하지 않는다.

개별 stage 이름은 생성된 plan의 `stages[].id`에서 선택한다. 다음은 한 stage의 실행 형식이다. 모든 stage를 독립 출력 디렉터리로 실행해야 통합할 수 있다. 실패한 stage도 종료 코드와 산출물을 보존하며 후속 검사를 빠뜨리지 않는다.

```bash
KVL_JSDOM_PATH="$KVL_AUDIT_DEPS_DIR/node_modules/jsdom" \
KVL_PLAYWRIGHT_PATH="$KVL_AUDIT_DEPS_DIR/node_modules/playwright" \
python -B -m scripts.quality_audit.pipeline_v2 stage \
  --root . --plan "$KVL_AUDIT_OUTPUT_DIR/plan/plan.json" \
  --stage "$KVL_AUDIT_STAGE_ID" \
  --output "$KVL_AUDIT_OUTPUT_DIR/stages/$KVL_AUDIT_STAGE_ID"
```

통합 직전에 현재 원격 main을 다시 확인한다. `KVL_AUDIT_JOB_RESULTS_JSON`은 실제 plan/checks job 상태를 기록한 JSON 문자열이어야 한다. 실패·취소된 job을 `success`로 입력하지 않는다.

```bash
python -B -m scripts.quality_audit.pipeline_v2 aggregate \
  --root . --plan "$KVL_AUDIT_OUTPUT_DIR/plan/plan.json" \
  --artifacts "$KVL_AUDIT_OUTPUT_DIR/stages" \
  --current-base "$KVL_AUDIT_CURRENT_MAIN_SHA" \
  --job-results "$KVL_AUDIT_JOB_RESULTS_JSON" \
  --output "$KVL_AUDIT_OUTPUT_DIR/final"
```

기존 정제 state를 이어받는 경우에만 `--state`로 그 파일을 지정한다. 원문 MASTER나 임의 수정된 결과를 state로 전달하지 않는다. stage 종료 코드 0은 해당 stage의 필수 결과 PASS, 1은 FAIL·NOT VERIFIED·NOT RUN 등 비통과 결과, 2는 stage 예외·필수 결과 누락을 의미한다. 개별 테스트의 실행 실패가 NOT VERIFIED 행으로 정상 기록된 경우도 1이므로 원인 구분은 결과 행을 함께 읽는다. 최종 통합도 비정상 종료를 성공으로 무시하면 안 된다.

## 4. 보고서 소비와 실제 배포 연결의 한계

`release_gate_v2.py`는 다운로드한 최종 산출물을 읽기만 하는 검증기다. 별도로 확인한 배포 대상 신원과 일치하는지, report·state·Markdown·seal·gate가 모두 완전한지 재확인한다.

```bash
python -B -m scripts.quality_audit.release_gate_v2 \
  --report-dir "$KVL_AUDIT_OUTPUT_DIR/final" \
  --commit "$KVL_AUDIT_COMMIT_SHA" --tree "$KVL_AUDIT_TREE_SHA" \
  --head "$KVL_AUDIT_HEAD_SHA" --base "$KVL_AUDIT_BASE_SHA" \
  --implementation-digest "$KVL_AUDIT_IMPLEMENTATION_DIGEST" \
  --manifest-digest "$KVL_AUDIT_MANIFEST_DIGEST" \
  --run-id "$KVL_AUDIT_RUN_ID"
```

대상 plan이 live 모드이면 소비 명령에도 `--live`를 사용한다. 기대값은 신뢰할 workflow/run, 검토한 코드와 독립 확인한 배포 대상에서 가져와야 한다. 검사하려는 artifact가 스스로 제시한 값만 받아서 검증하면 출처 확인이 되지 않는다. hash는 손상 검출 수단이며 서명이나 저장소 접근 통제를 대신하지 않는다.

**현재 이 검증기는 기존 배포 경로에 연결되지 않았다.** 2026-11-30 읽기 조회의 main branch API는 protected:false, required status enforcement off였고 rulesets는 빈 목록이었다. 별도 관리 권한 endpoint와 현재 Pages 설정은 독립 검증되지 않았다. 보호 설정은 이 작업에서 변경하지 않았다. 기존 운영 코드는 legacy Pages의 `main:/` 게시를 기대하고, V-리그·KOVO 공시 publisher는 별도 검사를 거쳐 main을 직접 갱신하고 Pages build를 요청한다. 공통 감사 실패가 이 경로 전체를 강제로 차단한다고 주장하지 않는다.

실제 강제 배포 차단은 사용자 승인 후 보호 설정·게시 경로·기존 writer 예외 정책을 함께 검토하고, 실패 증거로 실제 차단을 확인해야 한다. 이를 해결하기 위해 기존 자동화를 임의로 끄거나 우회 권한을 부여하지 않는다. `security:release-enforcement`는 증거가 갖춰질 때까지 NOT VERIFIED다.

## 5. 증거 보존과 장애 확인

| 산출물 | 내용·확인 방법 |
|---|---|
| plan artifact | 실행별 필수 ID와 동일성 기준. run ID와 attempt가 이름에 포함됨 |
| stage `checkpoint.json` | 시작·완료 이벤트, 완료된 검사 결과, 숫자형 자원 관측값. 검사 완료와 주기적 heartbeat마다 원자적으로 기록 |
| stage `result.json` | stage 최종 실행 상태, 검사 결과·시간, 실패 분류 |
| stage `seal.json` | result/checkpoint의 SHA-256 검증값 |
| `report.json`·`report.md` | 전체 결과, 미검증 범위, workflow inventory, 최종 BLOCKED 사유 |
| `state.json` | 원문을 제거한 기존 finding·운영 이력 |
| `report-seal.json`·`release-gate.json` | 최종 보고서 무결성과 배포 후보 판정. 보고서 작성 실패 시 PASS 증명으로 사용할 수 없음 |

모든 Actions 산출물 보관기간은 **14일**이다. 감사별 로그에는 원문 출력 대신 검사 ID·상태·시간·출력 digest를 남긴다. CPU 시간, 최대 RSS, 사용 가능한 디스크, process 수, cgroup 메모리 등 숫자형 자원 관측값을5초마다 로그에도 flush하며 환경변수 값·프로세스 명령행·인증자료를 수집하지 않는다.

회귀 실패의 정적 Python module/class/method ID 또는 Node TAP 번호만 제한적으로
보존한다. 동적 subTest 인수, 선수명일 수 있는 TAP 이름, 원문 오류 메시지·stack은
복사하지 않는다. 목록 상한 또는 출력 tail 제한으로 식별이 불완전하면 그 상태를
명시하며, 식별자 미확보가 검사PASS를 뜻하지 않는다.

각 독립 job은 자기 산출물을 업로드하므로 다른 job이 종료돼도 이미 업로드된 증거는 남는다. 다만 Runner 자체 강제 종료나 업로드 서비스 실패에서는 **해당 job의 마지막 로컬 체크포인트가 원격에 보존되지 않을 수 있다**. `if: always()`도 종료된 Runner를 되살리지 못한다. 이때 누락된 stage는 실패 또는 미검증으로 남기고 최종 gate를 차단한다.

확인 순서:

1. run의 head/base와 현재 main, plan identity가 기대 대상인지 확인한다.
2. Final gate의 `blockers`, `coverage.nonpass_ids`, 각 stage 실행 상태를 확인한다.
3. 해당 `Audit / <stage>` job에서 마지막 완료 ID·heartbeat·종료 코드·시간을 확인한다.
4. stage artifact의 seal을 검증하고 완료된 검사와 누락 검사를 구분한다.
5. 자료 오류, 검증기 오류, 의존성/접근 문제, Runner 종료를 구분한다. 메모리 관측 없이 OOM으로 단정하지 않는다.

## 6. 중단된 감사의 재실행

첫 v2에서는 **서로 다른 attempt의 결과 재사용을 허용하지 않는다**. artifact 이름과 다운로드 패턴에 현재 attempt를 넣으므로 GitHub의 `Re-run failed jobs`만으로 이전 성공 stage를 새 attempt에 혼합할 수 없다. 재실행은 전체 workflow를 새 attempt 또는 새 run으로 수행한다.

API로 재실행할 때도 plan부터 모든 의존 Job이 새 attempt에 실제 생성됐는지 확인한다.
GitHub의 [job 재실행 API](https://docs.github.com/en/rest/actions/workflow-runs#re-run-a-job-from-a-workflow-run)는
해당 Job과 의존 Job을 재실행한다. 완료된 과거 artifact를 새 attempt 이름으로 복사하지 않는다.

- code/tree/base/digest가 바뀌면 기존 plan과 증거는 새 대상의 합격 증거가 아니다. 최신 기준을 조정한 독립 브랜치에서 전체 검사를 다시 수행한다.
- 단순한 동일 실패 반복 재실행은 복구가 아니다. 마지막 완료 ID·자원 관측·오류 분류로 원인을 좁힌 뒤 변경 또는 환경 복구 근거를 남긴다.
- 일부 stage를 로컬에서 재현하는 것은 원인 조사에 사용할 수 있다. 부분 성공을 최종 배포 승인 자료로 승격하지 않는다.
- artifact가 만료·누락·손상되면 그 run은 배포 증거로 사용할 수 없다. 검증기를 우회하지 말고 새 전체 실행을 확보한다.
- plan 자체가 생성되지 않았거나 최종 보고서 쓰기가 실패하면 gate는 차단 상태다. 실패 보고서조차 저장되지 않았으면 그 사실도 NOT VERIFIED로 기록한다.

향후 안전한 재사용을 도입할 때는 동일 commit/tree/base/구현·manifest digest/live 모드, 신뢰할 실행 출처, 완전한 산출물 무결성 및 재사용 정책을 별도 합성·실제 실행으로 검증해야 한다. 현재 구현이 지원한다고 안내하지 않는다.

## 7. 기존 미해결 사항과 운영 영향

기준 main의 workflow YAML 구문 오류 2개는 독립 복구 브랜치에서 들여쓰기를 수정했다. 두 과거 main writer의 재활성화 영향은 운영 승인 전에 검토한다. 공식 276경기 전수 대조는 읽기 전용으로 구현했고, 기존 MASTER JSON 파싱 오류·선수 데이터 결함·레거시 5,086객체 공개등급 미검증은 남아 있다. Drive 선수 MASTER 확정·전수 대조, CI Drive 인증, 배포 시각, 관리자 실제 저장 및 실제 배포 강제 차단도 미완료다. 이 작업의 허용 범위 밖 원본이나 운영 자동화를 수정하여 녹색으로 만들지 않는다. [후속 조치](V2_CONTINUATION_20261130.md)에 현재 구현과 미적용 준비안을 구분한다.

감사 전용 변경은 기존 V-리그·KOVO 공시 운영 workflow의 경로 제한과 스케줄을 바꾸지 않는다. 공통 순수 함수는 기존 publisher에서도 사용하므로 `checks.py`·`export_gate.py`의 계약 변경은 별도 영향 검토 대상이다. Supabase 운영 데이터·회원정보, MASTER 원본, 경기·선수·역사 데이터는 이 복구의 변경 대상이 아니다.

다음 기존 writer 4개는 경로 필터 없이 **모든 main 대상 PR**에서 실행된다. Draft PR도 예외가 아니다.

| 기존 workflow | 확인해야 할 영향 |
|---|---|
| `build-university-player-master-batch.yml` | 생성 batch의 PR head 쓰기 시도 |
| `materialize-reviewed-batches.yml` | seed 생성 후 PR head push 가능 |
| `register-skku-player-master.yml` | 과거 고정 인원 계약과 MASTER 쓰기 단계 |
| `register-kyungil-player-master.yml` | 과거 고정 인원 계약과 MASTER 쓰기 단계 |

이 네 작업의 자동 실행은 감사 v2가 새로 만든 트리거가 아니다. PR 생성·동기화 뒤 head와 변경 파일을 다시 읽어 원본에 뜻밖의 변경이 없는지 확인한다. 과거 실행의 실패/no-op을 이번 실행의 안전성 증거로 대체하지 않는다. 이 작업에서 자동으로 해당 workflow를 수정·비활성화·재실행하지 않는다.

## 8. 검사 추가와 신규 시즌·기능 확장

1. 검사 ID와 의미·입력·공개 가능 증거를 먼저 정의한다. 기존 ID는 다른 의미로 재사용하지 않는다.
2. 기존 순수 규칙을 재사용하고 `stages_v2.manifest()`에 새 필수 ID와 stage를 추가한다. 대응표도 함께 갱신한다.
3. 정상 사례뿐 아니라 누락·중복·잘못된 신원·실행 중단·손상·비공개 출력 차단을 합성 검사로 추가한다.
4. Python은 현재 `tests/test_*.py`를 파일별로 자동 편입한다. 하위 package의 테스트는 기존 discover와 동등하게 대응하기 전까지 조용히 누락하지 않고 manifest 생성을 차단한다. Node의 새 공통 필수 테스트는 검토 후 명시 목록에 추가한다.
5. UI는 원래 72개 ID를 유지한다. 새 화면이나 폭은 추가 범위이며 기존 화면을 삭제하거나 개수만 맞춰 교체하지 않는다.
6. digest가 달라지므로 새 commit의 전체 Actions·Chromium·통합 보고서를 확보한다. 옛 부분 결과를 섞지 않는다.

현재 데이터 대상 `SLUGS`는 기존 KOVO컵 남녀·2026-27 V-리그 남녀를 보존한다. 모든 국제·대학·중고·드래프트·회원 기능의 전수 검증이 이미 제공된다고 해석하지 않는다. 신규 시즌에는 시즌 운영 기준·공식 입력·보관 정책을 먼저 확인하고 별도 승인된 시즌 adapter 및 ID를 추가한다. 과거 시즌 Snapshot과 Player ID는 그대로 보존한다. 공통 실행·증거·최종 gate를 재사용하되 검사 대상 확장은 별도 코드·데이터 검증으로 관리한다.

## 9. 사용량·유지관리

초기 구성은 stage 38개였으며 현재 단계 수는 run별 plan으로 확인한다. plan·최종 통합 job과 추가 공개 화면 검증이 별도 실행되고, 기존 main 알림 조건이 충족되면 notify가 추가된다. stage의 최대 동시 실행은 8개, `fail-fast: false`로 다른 검사의 증거 수집을 유지한다. 제한시간은 plan·통합 각각 5분, stage 8분, notify 4분이다. 실제 사용량은 제한시간의 합이 아니라 각 job의 실제 실행시간과 GitHub 계정 사용량으로 확인한다.

분할은 단일 Runner 집중과 증거 소실 위험을 줄이는 대신 checkout·언어 준비·의존성 설치·artifact 업로드 비용을 늘린다. UI는 3개 job에서 브라우저 준비가 발생한다. 고정 버전별 cache를 사용하지만 최초 cache 미스, 병렬 cache 저장 경쟁, OS 의존성 설치는 남는다. 이 버전의 총 소요시간·runner분·저장량·반복 실행 안정성은 실제 run 측정 후 PR 검증 기록에 남긴다. 첫 52개 stage 실행의 측정값과 38개로 줄인 후속 실행은 [검증 기록](V2_VALIDATION.md)에서 구분한다. 검사 범위를 줄이지 않고 viewport당24개 화면으로 묶어 설치 중복을 줄였다.

측정 항목은 wall-clock 시작~종료, job별 실행초 합계, checkout/설치/검사/업로드 시간, cache hit/miss, artifact 총 크기, timeout·중단 횟수다. 비용을 줄이기 위해 필수 검사를 빼거나 기준을 완화하지 않는다. 유료 runner·요금제 변경은 별도 결정이며 이 구현은 새 유료 서비스나 OpenAI API를 요구하지 않는다.

## 10. 승인·배포·복구 절차

운영 반영 전에는 최신 main 충돌, 보호 PR과의 범위 충돌, 실제 전체 Actions 및 Chromium 결과, gate 차단 합성 검사, 반복 실행 증거, 산출물 존재, 기존 자동화 영향과 남은 미검증 항목을 함께 보고한다. 현재 미해결 항목이 남아 전체 gate가 BLOCKED라면 운영 가능 상태로 보고하지 않는다.

공통 감사 변경의 운영 병합·배포에는 **별도 사용자 승인**이 필요하다. #446·#449의 기존 기능 승인을 이 변경의 승인으로 확대하지 않는다. #445는 계속 보류한다. 공통 감사 복구 작업에서 #445·#446·#449를 임의로 수정·병합하거나 ChatGPT 후속 확인 자동화를 변경하지 않는다.

승인 후에도 실제 반영된 SHA의 main 감사와 운영 영향을 확인한 뒤 상태를 갱신한다. #449와 #446의 최신 main 동기화·전체 감사·독립 병합 검증·Pages 및 실제 홈페이지 확인은 각각의 기존 후속 작업에서 처리한다. 이전 run의 성공이나 기능별 검수는 새 base의 전체 감사 증거를 대신하지 않는다.

복구가 필요하면 먼저 실패 run·artifact·PR을 보존하고, **감사 전용 파일만** 직전 승인 버전으로 되돌리는 독립 PR을 준비한다. 다른 운영 commit, MASTER, 서비스 데이터, 기능 PR을 함께 되돌리지 않는다. 운영 rollback도 사용자 승인과 검증 기록을 따른다. v1로 돌아가면 과거 P0/P1 gate 한계도 돌아오므로 rollback을 전체 품질 PASS 또는 배포 허용 근거로 사용하지 않는다.

운영 긴급 중지는 기존 승인 변수·workflow 비활성화 절차의 별도 운영 결정이다. 이 인계문서 작성이나 독립 브랜치 검증만으로 자동화 설정을 바꾸지 않는다. 기존 운영 문서와 실패 이력은 그대로 보존하고 변경 이유·승인·commit·복구 결과를 결정 로그 및 PR에 남긴다.

## 11. 2026-12-01 보완 기록

- 독립 [Actions 출처 소비기](V2_RELEASE_PROVENANCE_CONSUMER.md)는 승인 정책과 실제 GitHub run·workflow·check·commit/tree·base·구현 digest 및 모든 단계 artifact를 함께 검증한다. offline replay는 운영 승인 근거가 아니며 소비기는 게시 권한을 행사하지 않는다.
- [기존 읽기 인증 어댑터](V2_DRIVE_READONLY_ADAPTER.md)는 고정된 경기일정 범위의 GET만 지원한다. PR에 운영 자격증명을 전달하거나 운영 인증 설정을 변경하지 않았다.
- [공개 근거 복원](V2_EVIDENCE_RECOVERY_20261201.md)은 기존 승인 바이트와 연결된 범위에만 적용했다. 나머지 역사 데이터의 공개 등급을 일괄 승격하지 않는다.
- 실제 `46633416875` 실행은 40단계·204개 ID의 증거를 모두 보존했다. 191 PASS / 4 FAIL / 8 NOT VERIFIED / 1 NOT RUN으로 gate는 BLOCKED다. wall 206초, 전체 job 실행초 합 1,094초였으며 성공 배포 비용이나 미래 실행의 상한은 아니다.
- 이후 구현 변경은 새 commit의 전체 실행으로 검증한다. 과거 완료 보고서는 반복 안정성의 근거이며 새 head/base의 운영 배포 증거로 재사용하지 않는다.


## 2026-12-04 원장·배포 시각 검사 후속

`drive:roster-full`과 `sync:timestamps`는 [실제 source 계약 소비기](V2_SOURCE_VERIFIERS_20261204.md)를
호출한다. source 변경·검수 보류·missing manifest·실제 provider 접근 실패를 구분해 checkpoint에
남긴다. 새 source용 readonly 인증이나 deployment manifest producer는 아직 활성화하지 않았다.
수동 connector 진단을 CI 인증으로 대체하지 않으며 운영 source ID나 credential을 PR에 넣지 않는다.
기존75개 workflow 및 배포 경로를 이 후속 변경에서 수정하지 않았다.
