# KVL Quality Audit v2 검사 대응표

기준 main: `b0f42c06c6911174d9833ed8c3ca9a1d088786b5`.

기존 `runner.py` 규칙과 Node 26개 파일의 검증 의미를 유지한다. 프로필 전수검사는 기본 호출 시 원래 전체 순회를 유지하고, v2에서만 정확히 8개 modulo 분할을 사용한다. 각 분할에서 전체 카탈로그 최소 건수·ID 유일성을 검사하고 원래 렌더·신원 검증을 해당 부분집합에 그대로 적용한다. 8개 모두 완료·PASS, 같은 전체 카탈로그 해시·건수, 중복 없는 분할 번호와 전체 선택 건수 합산이 있어야 기존 프로필 전수검사를 통과 처리한다.

기존 Python `test_*.py` 전체 discover는 파일별 실행으로 분할한다. 최상위 파일을 모두 열거하며 중첩 테스트 파일이 추가되면 명시적인 discover 대응 없이는 manifest 생성부터 실패한다. 새 최상위 Python 파일은 최종 manifest 생성 시 자동 편입된다.

Python `regression:python` 결과는 아래 모든 Python 파일 검사 및 통합 결과로 1:N 대응한다. UI 72개 원래 ID는 1:1 유지하며 `ui:runner`가 완전성과 실행 완료를 통합 검증한다.

공식/운영 읽기를 끈 v1의 `official:live`·`deployed:live`는 실행 모드 안내였다. v2는 실제 원래 검사 ID를 미검증 상태로 모두 기록한다. `official:identity-coverage`는 기존 조건부 결과를 항상 기록해 미실행과 상충 없음을 구분하며 공식 읽기 실패 시 PASS가 되지 않는다.

모든 아래 항목은 필수다. 상시 NOT VERIFIED/NOT RUN이던 항목도 보존하고 전체 PASS를 차단한다. 실행 완료와 배포 허용은 서로 다른 판정이다.

2026-12-03 PR #455 검증 생성 시점: 42개 독립 단계, 210개 원시 검사 ID, 파생 4개를 포함한 214개 필수 ID. #454의 209개 원시 ID를 모두 보존하고 선수 정정 projection Node 검사1개를 추가했다. 실제 run `47043383140`의 고정 manifest와 전체 ID를 대조했다. 실행별 고정 manifest가 최종 권위 있는 목록이다.

2026-12-03 사용자 원장 사본 정정 허용 후: 기존210개 원시 ID를 모두 보존하고 `regression:python:test_player_source_corrections_v2.py`를 추가하여 **42단계·211개 원시+4개 파생=215개 필수 ID**로 확장했다. 현재 기준 main은 `7613fd6ccd60c3d5df56a281de56b5eec57ca758`이다. 아래 표는 확장된 manifest와 일치하며 이전 run은 위 역사 기록으로 유지한다.

선수 통합 검사는 단독 Job에서 실행한다. 당시 전체 객체·바이트 비교는 정확한 역사 commit에서 재현하고 현재 승인된 후속 자료를 별도 대조한다. 실제 현재 신원·DOB·포지션 결함은 실패로 유지한다. 큰 실패 diff 출력만 제한하여 실패 진단의 메모리 급증을 방지한다. UI는 실제 24화면 실행이 각 약11초로 측정되어 viewport별 3개 Job으로 묶으며 모든72개 ID와 개별 체크포인트를 유지한다.

2026-12-04 후속: 기존215개 필수 ID를 모두 보존하고 `regression:python:test_quality_audit_source_contracts_v2.py`를 추가했다. **43단계·212개 원시+4개 파생=216개 필수 ID**. `drive:roster-full`과 `sync:timestamps`는 같은 ID/단계에서 [실제 source·배포 증거 대조](V2_SOURCE_VERIFIERS_20261204.md)를 호출한다. 접근/증거가 부족하면 계속 차단한다.

2026-12-05 후속: 기존216개 필수 ID 전부 보존, 원장 실행 경계 Python 검사1개 추가. **43단계·213개 원시+4개 파생=217개 필수 ID**. 인증 모드에서도 `drive`와 `limitations`의 동일 ID를 다른 Job에서 실행하며 다른 run 결과를 재사용하지 않는다.

| v2 검사 ID | 기존 검사/호출 | 독립 단계 |
|---|---|---|
| `workflow-safety` | `workflow-safety` | `structure` |
| `paths` | `paths` | `structure` |
| `matches:kovo-cup-men-2026` | `matches:kovo-cup-men-2026` | `data` |
| `standings:kovo-cup-men-2026` | `standings:kovo-cup-men-2026` | `data` |
| `matches:kovo-cup-women-2026` | `matches:kovo-cup-women-2026` | `data` |
| `standings:kovo-cup-women-2026` | `standings:kovo-cup-women-2026` | `data` |
| `matches:v-league-men-2026-27` | `matches:v-league-men-2026-27` | `data` |
| `standings:v-league-men-2026-27` | `standings:v-league-men-2026-27` | `data` |
| `matches:v-league-women-2026-27` | `matches:v-league-women-2026-27` | `data` |
| `standings:v-league-women-2026-27` | `standings:v-league-women-2026-27` | `data` |
| `competition-links` | `competition-links` | `data` |
| `players:canonical` | `players:canonical` | `data` |
| `rosters:kovo-cup-men-2026` | `rosters:kovo-cup-men-2026` | `data` |
| `rosters:kovo-cup-women-2026` | `rosters:kovo-cup-women-2026` | `data` |
| `rosters:v-league-men-2026-27` | `rosters:v-league-men-2026-27` | `data` |
| `rosters:v-league-women-2026-27` | `rosters:v-league-women-2026-27` | `data` |
| `players:data/master/player_master_229_v2.json` | `players:data/master/player_master_229_v2.json` | `data` |
| `players:data/master/player_master_school_v1.json` | `players:data/master/player_master_school_v1.json` | `data` |
| `players:data/master/player_master_international_v1.json` | `players:data/master/player_master_international_v1.json` | `data` |
| `notices` | `notices` | `data` |
| `security:json` | `security:json` | `security` |
| `security:legacy-classification` | `security:legacy-classification` | `security` |
| `security:retirement` | 신규: 고정 PLACEHOLDER 원문 보관 계약 | `security` |
| `drive:cup` | `drive:cup` | `drive` |
| `drive:league` | `drive:league` | `drive` |
| `official:main` | `official:main` | `official` |
| `official:female` | `official:female` | `official` |
| `official:ended` | `official:ended` | `official` |
| `official:observed` | `official:observed` | `official` |
| `official:identity-coverage` | `동일 ID (기존 조건부 결과의 명시화)` | `official` |
| `official:full-season` | `official:full-season` | `official` |
| `drive:roster-full` | `drive:roster-full` | `limitations` |
| `sync:timestamps` | `sync:timestamps` | `limitations` |
| `draft:live-admin-storage` | `draft:live-admin-storage` | `limitations` |
| `security:release-enforcement` | `security:release-enforcement` | `limitations` |
| `PUBLIC_VERIFIED_CHANGED_EXPORT` | `기존 workflow export_gate.py 단계` | `exports` |
| `deployed:kovo-cup-men-2026` | `deployed:kovo-cup-men-2026` | `deployed-kovo-cup-men-2026` |
| `deployed:kovo-cup-women-2026` | `deployed:kovo-cup-women-2026` | `deployed-kovo-cup-women-2026` |
| `deployed:v-league-men-2026-27` | `deployed:v-league-men-2026-27` | `deployed-v-league-men-2026-27` |
| `deployed:v-league-women-2026-27` | `deployed:v-league-women-2026-27` | `deployed-v-league-women-2026-27` |
| `regression:home-gender-matches.test.cjs` | `regression:home-gender-matches.test.cjs` | `node-01` |
| `regression:today-match-summary.test.cjs` | `regression:today-match-summary.test.cjs` | `node-01` |
| `regression:competition-v2-config.test.cjs` | `regression:competition-v2-config.test.cjs` | `node-01` |
| `regression:competition-v2-data-contract.test.cjs` | `regression:competition-v2-data-contract.test.cjs` | `node-01` |
| `regression:competition-v2-production-starter.test.cjs` | `regression:competition-v2-production-starter.test.cjs` | `node-02` |
| `regression:competition-calendar-gender.test.cjs` | `regression:competition-calendar-gender.test.cjs` | `node-02` |
| `regression:kovo-cup-production-template-20261027.test.cjs` | `regression:kovo-cup-production-template-20261027.test.cjs` | `node-02` |
| `regression:competition-v2-pro-cup-pool-columns.test.cjs` | `regression:competition-v2-pro-cup-pool-columns.test.cjs` | `node-02` |
| `regression:kovo-cup-desktop-matchup-alignment.test.cjs` | `regression:kovo-cup-desktop-matchup-alignment.test.cjs` | `node-03` |
| `regression:kovo-cup-rosters.test.cjs` | `regression:kovo-cup-rosters.test.cjs` | `node-03` |
| `regression:vleague-rosters.test.cjs` | `regression:vleague-rosters.test.cjs` | `node-03` |
| `regression:vleague-match-summary.test.cjs` | `regression:vleague-match-summary.test.cjs` | `node-03` |
| `regression:vleague-postseason.test.cjs` | `regression:vleague-postseason.test.cjs` | `node-04` |
| `regression:domestic-home-v2.test.cjs` | `regression:domestic-home-v2.test.cjs` | `node-04` |
| `regression:draft-applicants.test.mjs` | `regression:draft-applicants.test.mjs` | `node-04` |
| `regression:draft-lottery.test.mjs` | `regression:draft-lottery.test.mjs` | `node-04` |
| `regression:draft-profile-routing.test.mjs` | `regression:draft-profile-routing.test.mjs` | `node-05` |
| `regression:player-reviewed-identities.test.mjs` | `regression:player-reviewed-identities.test.mjs` | `node-05` |
| `regression:draft-board.test.mjs` | `regression:draft-board.test.mjs` | `node-05` |
| `regression:draft-board-store.test.mjs` | `regression:draft-board-store.test.mjs` | `node-05` |
| `regression:draft-board-ui.test.mjs` | `regression:draft-board-ui.test.mjs` | `node-06` |
| `regression:draft-board-observed.test.mjs` | `regression:draft-board-observed.test.mjs` | `node-06` |
| `regression:draft-applicant-list.test.mjs` | `regression:draft-applicant-list.test.mjs` | `node-06` |
| `regression:draft-women.test.mjs` | `regression:draft-women.test.mjs` | `node-06` |
| `regression:player-integration.test.mjs` | `regression:player-integration.test.mjs` | `node-integration` |
| `regression:draft-audit-isolated-v2.test.mjs` | `신규 격리 Chromium 저장·차단 회귀; 운영 저장 대체 아님` | `node-audit-safety` |
| `regression:player-source-corrections-v2.test.cjs` | 신규: 원본 해시·32개 ID/3개 이름 projection·HTTP 경계·잘못된 정정 거부 | `node-player-recovery` |
| `regression:player-dob-recovery.test.cjs` | `신규 필수 회귀 (player-dob-recovery.test.cjs)` | `node-player-recovery` |
| `regression:player-national-pro-identity-collision.test.mjs` | `신규 필수 회귀 (player-national-pro-identity-collision.test.mjs)` | `node-player-recovery` |
| `regression:vleague-roster-profile-integration.test.cjs` | `신규 필수 회귀 (vleague-roster-profile-integration.test.cjs)` | `node-player-recovery` |
| `regression:player-dob-recovery-browser-v1.cjs` | `신규 필수 회귀 (player-dob-recovery-browser-v1.cjs)` | `node-player-recovery-browser` |
| `regression:player-profile-coverage.test.mjs:shard:0` | `regression:player-profile-coverage.test.mjs → 8개 전체 분할 필수` | `node-profile-0` |
| `regression:player-profile-coverage.test.mjs:shard:1` | `regression:player-profile-coverage.test.mjs → 8개 전체 분할 필수` | `node-profile-1` |
| `regression:player-profile-coverage.test.mjs:shard:2` | `regression:player-profile-coverage.test.mjs → 8개 전체 분할 필수` | `node-profile-2` |
| `regression:player-profile-coverage.test.mjs:shard:3` | `regression:player-profile-coverage.test.mjs → 8개 전체 분할 필수` | `node-profile-3` |
| `regression:player-profile-coverage.test.mjs:shard:4` | `regression:player-profile-coverage.test.mjs → 8개 전체 분할 필수` | `node-profile-4` |
| `regression:player-profile-coverage.test.mjs:shard:5` | `regression:player-profile-coverage.test.mjs → 8개 전체 분할 필수` | `node-profile-5` |
| `regression:player-profile-coverage.test.mjs:shard:6` | `regression:player-profile-coverage.test.mjs → 8개 전체 분할 필수` | `node-profile-6` |
| `regression:player-profile-coverage.test.mjs:shard:7` | `regression:player-profile-coverage.test.mjs → 8개 전체 분할 필수` | `node-profile-7` |
| `regression:python:test_draft_applicants.py` | `regression:python → unittest discover (test_draft_applicants.py)` | `python-01` |
| `regression:python:test_goseong_local_preview_v2.py` | `regression:python → unittest discover (test_goseong_local_preview_v2.py)` | `python-01` |
| `regression:python:test_kovo_cup_final_20261018_monitor.py` | `regression:python → unittest discover (test_kovo_cup_final_20261018_monitor.py)` | `python-01` |
| `regression:python:test_kovo_live_source_probe.py` | `regression:python → unittest discover (test_kovo_live_source_probe.py)` | `python-01` |
| `regression:python:test_kovo_match_collector.py` | `regression:python → unittest discover (test_kovo_match_collector.py)` | `python-01` |
| `regression:python:test_kovo_match_feed.py` | `regression:python → unittest discover (test_kovo_match_feed.py)` | `python-01` |
| `regression:python:test_kovo_match_schedule_bridge.py` | `regression:python → unittest discover (test_kovo_match_schedule_bridge.py)` | `python-02` |
| `regression:python:test_kovo_official_notices.py` | `regression:python → unittest discover (test_kovo_official_notices.py)` | `python-02` |
| `regression:python:test_kovo_public_match_detail_probe.py` | `regression:python → unittest discover (test_kovo_public_match_detail_probe.py)` | `python-02` |
| `regression:python:test_kovo_public_schedule_probe.py` | `regression:python → unittest discover (test_kovo_public_schedule_probe.py)` | `python-02` |
| `regression:python:test_kovo_roster_recovery_replay.py` | `신규 필수 회귀 (test_kovo_roster_recovery_replay.py)` | `python-02` |
| `regression:python:test_kovo_team_roster_publish.py` | `regression:python → unittest discover (test_kovo_team_roster_publish.py)` | `python-02` |
| `regression:python:test_kovo_verify_roster_contracts.py` | `regression:python → unittest discover (test_kovo_verify_roster_contracts.py)` | `python-03` |
| `regression:python:test_kovo_vleague_final_attribution.py` | `regression:python → unittest discover (test_kovo_vleague_final_attribution.py)` | `python-03` |
| `regression:python:test_kovo_vleague_final_supplement.py` | `regression:python → unittest discover (test_kovo_vleague_final_supplement.py)` | `python-03` |
| `regression:python:test_kovo_vleague_live_points.py` | `regression:python → unittest discover (test_kovo_vleague_live_points.py)` | `python-03` |
| `regression:python:test_kovo_vleague_master.py` | `regression:python → unittest discover (test_kovo_vleague_master.py)` | `python-03` |
| `regression:python:test_kovo_vleague_ops.py` | `regression:python → unittest discover (test_kovo_vleague_ops.py)` | `python-03` |
| `regression:python:test_kovo_vleague_pending_standings.py` | `regression:python → unittest discover (test_kovo_vleague_pending_standings.py)` | `python-04` |
| `regression:python:test_kovo_vleague_resilience.py` | `regression:python → unittest discover (test_kovo_vleague_resilience.py)` | `python-04` |
| `regression:python:test_kovo_vleague_resilience_workflow.py` | `regression:python → unittest discover (test_kovo_vleague_resilience_workflow.py)` | `python-04` |
| `regression:python:test_kovo_vleague_set_transition.py` | `regression:python → unittest discover (test_kovo_vleague_set_transition.py)` | `python-04` |
| `regression:python:test_kovo_vleague_source.py` | `regression:python → unittest discover (test_kovo_vleague_source.py)` | `python-04` |
| `regression:python:test_kovo_vleague_source_resilience.py` | `regression:python → unittest discover (test_kovo_vleague_source_resilience.py)` | `python-04` |
| `regression:python:test_kovo_vleague_standings.py` | `regression:python → unittest discover (test_kovo_vleague_standings.py)` | `python-05` |
| `regression:python:test_kovo_vleague_update.py` | `regression:python → unittest discover (test_kovo_vleague_update.py)` | `python-05` |
| `regression:python:test_kvl_competition_lifecycle.py` | `regression:python → unittest discover (test_kvl_competition_lifecycle.py)` | `python-05` |
| `regression:python:test_kvl_player_current_value.py` | `regression:python → unittest discover (test_kvl_player_current_value.py)` | `python-05` |
| `regression:python:test_kvl_player_current_value_pilot.py` | `regression:python → unittest discover (test_kvl_player_current_value_pilot.py)` | `python-05` |
| `regression:python:test_kvl_player_current_value_sources.py` | `regression:python → unittest discover (test_kvl_player_current_value_sources.py)` | `python-05` |
| `regression:python:test_kvl_player_current_value_workflow.py` | `regression:python → unittest discover (test_kvl_player_current_value_workflow.py)` | `python-06` |
| `regression:python:test_kvl_player_master_access_check.py` | `regression:python → unittest discover (test_kvl_player_master_access_check.py)` | `python-06` |
| `regression:python:test_kvl_player_master_apply.py` | `regression:python → unittest discover (test_kvl_player_master_apply.py)` | `python-06` |
| `regression:python:test_kvl_player_master_export.py` | `regression:python → unittest discover (test_kvl_player_master_export.py)` | `python-06` |
| `regression:python:test_kvl_player_master_pilot.py` | `regression:python → unittest discover (test_kvl_player_master_pilot.py)` | `python-06` |
| `regression:python:test_kvl_player_master_plan.py` | `regression:python → unittest discover (test_kvl_player_master_plan.py)` | `python-06` |
| `regression:python:test_kvl_player_master_publish.py` | `regression:python → unittest discover (test_kvl_player_master_publish.py)` | `python-07` |
| `regression:python:test_kvl_player_updates.py` | `regression:python → unittest discover (test_kvl_player_updates.py)` | `python-07` |
| `regression:python:test_kvl_season_activate.py` | `regression:python → unittest discover (test_kvl_season_activate.py)` | `python-07` |
| `regression:python:test_kvl_season_discovery.py` | `regression:python → unittest discover (test_kvl_season_discovery.py)` | `python-07` |
| `regression:python:test_kvl_season_prepare.py` | `regression:python → unittest discover (test_kvl_season_prepare.py)` | `python-07` |
| `regression:python:test_kvl_season_quality.py` | `regression:python → unittest discover (test_kvl_season_quality.py)` | `python-07` |
| `regression:python:test_kvl_season_regression.py` | `regression:python → unittest discover (test_kvl_season_regression.py)` | `python-08` |
| `regression:python:test_kvl_season_workflows.py` | `regression:python → unittest discover (test_kvl_season_workflows.py)` | `python-08` |
| `regression:python:test_kvl_vleague_job_isolation.py` | `regression:python → unittest discover (test_kvl_vleague_job_isolation.py)` | `python-08` |
| `regression:python:test_kvl_vleague_runtime.py` | `regression:python → unittest discover (test_kvl_vleague_runtime.py)` | `python-08` |
| `regression:python:test_player_source_corrections_v2.py` | 신규: 승인35건의 정확한 적용·중단·변조·ID 충돌 차단 | `python-08` |
| `regression:python:test_quality_audit.py` | `regression:python → unittest discover (test_quality_audit.py)` | `python-08` |
| `regression:python:test_quality_audit_drive_token_v2.py` | `신규 필수 회귀; unittest discover (test_quality_audit_drive_token_v2.py)` | `python-09` |
| `regression:python:test_quality_audit_fullseason_v2.py` | `신규 안정성·원본 대조 회귀 (전체 Python discover에 추가)` | `python-09` |
| `regression:python:test_quality_audit_legacy_v2.py` | `신규 안정성·원본 대조 회귀 (전체 Python discover에 추가)` | `python-09` |
| `regression:python:test_quality_audit_live_v2.py` | `신규 필수 회귀; unittest discover (test_quality_audit_live_v2.py)` | `python-09` |
| `regression:python:test_quality_audit_missing_v2.py` | `regression:python → test_quality_audit_missing_v2.py` | `python-09` |
| `regression:python:test_quality_audit_notices_v2.py` | `신규 안정성·원본 대조 회귀 (전체 Python discover에 추가)` | `python-09` |
| `regression:python:test_quality_audit_provenance_v2.py` | `신규 필수 회귀; unittest discover (test_quality_audit_provenance_v2.py)` | `python-10` |
| `regression:python:test_quality_audit_reconciliation_v2.py` | 읽기 전용 후보·불완전 증거·개인정보 보호 추가 회귀 | `python-10` |
| `regression:python:test_quality_audit_release_v2.py` | `regression:python → unittest discover (test_quality_audit_release_v2.py)` | `python-10` |
| `regression:python:test_quality_audit_retirement_lifecycle_v2.py` | 신규: 정확한 과거 JSON_PARSE finding 보관 전환 회귀 | `python-10` |
| `regression:python:test_quality_audit_retirement_v2.py` | `신규 안정성·원본 대조 회귀 (전체 Python discover에 추가)` | `python-10` |
| `regression:python:test_quality_audit_v2.py` | `regression:python → unittest discover (test_quality_audit_v2.py)` | `python-11` |
| `regression:python:test_quality_audit_source_contracts_v2.py` | 신규 원장·배포 증거 실패 수용 검사 | `python-10` |
| `regression:python:test_quality_audit_source_execution_v2.py` | 신규: 인증 실행 경계·완전성 | `python-11` |
| `ui:kovo-cup-men-2026:overview:1180` | `ui:kovo-cup-men-2026:overview:1180` | `ui-1180` |
| `ui:kovo-cup-men-2026:schedule:1180` | `ui:kovo-cup-men-2026:schedule:1180` | `ui-1180` |
| `ui:kovo-cup-men-2026:groups:1180` | `ui:kovo-cup-men-2026:groups:1180` | `ui-1180` |
| `ui:kovo-cup-men-2026:knockout:1180` | `ui:kovo-cup-men-2026:knockout:1180` | `ui-1180` |
| `ui:kovo-cup-men-2026:rosters:1180` | `ui:kovo-cup-men-2026:rosters:1180` | `ui-1180` |
| `ui:kovo-cup-men-2026:resources:1180` | `ui:kovo-cup-men-2026:resources:1180` | `ui-1180` |
| `ui:kovo-cup-women-2026:overview:1180` | `ui:kovo-cup-women-2026:overview:1180` | `ui-1180` |
| `ui:kovo-cup-women-2026:schedule:1180` | `ui:kovo-cup-women-2026:schedule:1180` | `ui-1180` |
| `ui:kovo-cup-women-2026:groups:1180` | `ui:kovo-cup-women-2026:groups:1180` | `ui-1180` |
| `ui:kovo-cup-women-2026:knockout:1180` | `ui:kovo-cup-women-2026:knockout:1180` | `ui-1180` |
| `ui:kovo-cup-women-2026:rosters:1180` | `ui:kovo-cup-women-2026:rosters:1180` | `ui-1180` |
| `ui:kovo-cup-women-2026:resources:1180` | `ui:kovo-cup-women-2026:resources:1180` | `ui-1180` |
| `ui:v-league-men-2026-27:overview:1180` | `ui:v-league-men-2026-27:overview:1180` | `ui-1180` |
| `ui:v-league-men-2026-27:schedule:1180` | `ui:v-league-men-2026-27:schedule:1180` | `ui-1180` |
| `ui:v-league-men-2026-27:groups:1180` | `ui:v-league-men-2026-27:groups:1180` | `ui-1180` |
| `ui:v-league-men-2026-27:knockout:1180` | `ui:v-league-men-2026-27:knockout:1180` | `ui-1180` |
| `ui:v-league-men-2026-27:rosters:1180` | `ui:v-league-men-2026-27:rosters:1180` | `ui-1180` |
| `ui:v-league-men-2026-27:resources:1180` | `ui:v-league-men-2026-27:resources:1180` | `ui-1180` |
| `ui:v-league-women-2026-27:overview:1180` | `ui:v-league-women-2026-27:overview:1180` | `ui-1180` |
| `ui:v-league-women-2026-27:schedule:1180` | `ui:v-league-women-2026-27:schedule:1180` | `ui-1180` |
| `ui:v-league-women-2026-27:groups:1180` | `ui:v-league-women-2026-27:groups:1180` | `ui-1180` |
| `ui:v-league-women-2026-27:knockout:1180` | `ui:v-league-women-2026-27:knockout:1180` | `ui-1180` |
| `ui:v-league-women-2026-27:rosters:1180` | `ui:v-league-women-2026-27:rosters:1180` | `ui-1180` |
| `ui:v-league-women-2026-27:resources:1180` | `ui:v-league-women-2026-27:resources:1180` | `ui-1180` |
| `ui:kovo-cup-men-2026:overview:390` | `ui:kovo-cup-men-2026:overview:390` | `ui-390` |
| `ui:kovo-cup-men-2026:schedule:390` | `ui:kovo-cup-men-2026:schedule:390` | `ui-390` |
| `ui:kovo-cup-men-2026:groups:390` | `ui:kovo-cup-men-2026:groups:390` | `ui-390` |
| `ui:kovo-cup-men-2026:knockout:390` | `ui:kovo-cup-men-2026:knockout:390` | `ui-390` |
| `ui:kovo-cup-men-2026:rosters:390` | `ui:kovo-cup-men-2026:rosters:390` | `ui-390` |
| `ui:kovo-cup-men-2026:resources:390` | `ui:kovo-cup-men-2026:resources:390` | `ui-390` |
| `ui:kovo-cup-women-2026:overview:390` | `ui:kovo-cup-women-2026:overview:390` | `ui-390` |
| `ui:kovo-cup-women-2026:schedule:390` | `ui:kovo-cup-women-2026:schedule:390` | `ui-390` |
| `ui:kovo-cup-women-2026:groups:390` | `ui:kovo-cup-women-2026:groups:390` | `ui-390` |
| `ui:kovo-cup-women-2026:knockout:390` | `ui:kovo-cup-women-2026:knockout:390` | `ui-390` |
| `ui:kovo-cup-women-2026:rosters:390` | `ui:kovo-cup-women-2026:rosters:390` | `ui-390` |
| `ui:kovo-cup-women-2026:resources:390` | `ui:kovo-cup-women-2026:resources:390` | `ui-390` |
| `ui:v-league-men-2026-27:overview:390` | `ui:v-league-men-2026-27:overview:390` | `ui-390` |
| `ui:v-league-men-2026-27:schedule:390` | `ui:v-league-men-2026-27:schedule:390` | `ui-390` |
| `ui:v-league-men-2026-27:groups:390` | `ui:v-league-men-2026-27:groups:390` | `ui-390` |
| `ui:v-league-men-2026-27:knockout:390` | `ui:v-league-men-2026-27:knockout:390` | `ui-390` |
| `ui:v-league-men-2026-27:rosters:390` | `ui:v-league-men-2026-27:rosters:390` | `ui-390` |
| `ui:v-league-men-2026-27:resources:390` | `ui:v-league-men-2026-27:resources:390` | `ui-390` |
| `ui:v-league-women-2026-27:overview:390` | `ui:v-league-women-2026-27:overview:390` | `ui-390` |
| `ui:v-league-women-2026-27:schedule:390` | `ui:v-league-women-2026-27:schedule:390` | `ui-390` |
| `ui:v-league-women-2026-27:groups:390` | `ui:v-league-women-2026-27:groups:390` | `ui-390` |
| `ui:v-league-women-2026-27:knockout:390` | `ui:v-league-women-2026-27:knockout:390` | `ui-390` |
| `ui:v-league-women-2026-27:rosters:390` | `ui:v-league-women-2026-27:rosters:390` | `ui-390` |
| `ui:v-league-women-2026-27:resources:390` | `ui:v-league-women-2026-27:resources:390` | `ui-390` |
| `ui:kovo-cup-men-2026:overview:360` | `ui:kovo-cup-men-2026:overview:360` | `ui-360` |
| `ui:kovo-cup-men-2026:schedule:360` | `ui:kovo-cup-men-2026:schedule:360` | `ui-360` |
| `ui:kovo-cup-men-2026:groups:360` | `ui:kovo-cup-men-2026:groups:360` | `ui-360` |
| `ui:kovo-cup-men-2026:knockout:360` | `ui:kovo-cup-men-2026:knockout:360` | `ui-360` |
| `ui:kovo-cup-men-2026:rosters:360` | `ui:kovo-cup-men-2026:rosters:360` | `ui-360` |
| `ui:kovo-cup-men-2026:resources:360` | `ui:kovo-cup-men-2026:resources:360` | `ui-360` |
| `ui:kovo-cup-women-2026:overview:360` | `ui:kovo-cup-women-2026:overview:360` | `ui-360` |
| `ui:kovo-cup-women-2026:schedule:360` | `ui:kovo-cup-women-2026:schedule:360` | `ui-360` |
| `ui:kovo-cup-women-2026:groups:360` | `ui:kovo-cup-women-2026:groups:360` | `ui-360` |
| `ui:kovo-cup-women-2026:knockout:360` | `ui:kovo-cup-women-2026:knockout:360` | `ui-360` |
| `ui:kovo-cup-women-2026:rosters:360` | `ui:kovo-cup-women-2026:rosters:360` | `ui-360` |
| `ui:kovo-cup-women-2026:resources:360` | `ui:kovo-cup-women-2026:resources:360` | `ui-360` |
| `ui:v-league-men-2026-27:overview:360` | `ui:v-league-men-2026-27:overview:360` | `ui-360` |
| `ui:v-league-men-2026-27:schedule:360` | `ui:v-league-men-2026-27:schedule:360` | `ui-360` |
| `ui:v-league-men-2026-27:groups:360` | `ui:v-league-men-2026-27:groups:360` | `ui-360` |
| `ui:v-league-men-2026-27:knockout:360` | `ui:v-league-men-2026-27:knockout:360` | `ui-360` |
| `ui:v-league-men-2026-27:rosters:360` | `ui:v-league-men-2026-27:rosters:360` | `ui-360` |
| `ui:v-league-men-2026-27:resources:360` | `ui:v-league-men-2026-27:resources:360` | `ui-360` |
| `ui:v-league-women-2026-27:overview:360` | `ui:v-league-women-2026-27:overview:360` | `ui-360` |
| `ui:v-league-women-2026-27:schedule:360` | `ui:v-league-women-2026-27:schedule:360` | `ui-360` |
| `ui:v-league-women-2026-27:groups:360` | `ui:v-league-women-2026-27:groups:360` | `ui-360` |
| `ui:v-league-women-2026-27:knockout:360` | `ui:v-league-women-2026-27:knockout:360` | `ui-360` |
| `ui:v-league-women-2026-27:rosters:360` | `ui:v-league-women-2026-27:rosters:360` | `ui-360` |
| `ui:v-league-women-2026-27:resources:360` | `ui:v-league-women-2026-27:resources:360` | `ui-360` |

통합 파생 검사(원시 체크포인트와 구분):

| v2 통합 ID | 기존 의미 | 통과 조건 |
|---|---|---|
| `regression:python` | 기존 Python 전체 묶음 | 선언한 모든 Python 파일 검사 완료·PASS |
| `regression:player-profile-coverage.test.mjs` | 기존 모든 현재 선수 프로필 순회 | 8개 동일 카탈로그 분할 전체 완료·PASS 및 전체 선택 건수 일치 |
| `ui:runner` | 기존 72개 화면 실행 상태 | 72개 원래 ID 중복·누락 없이 완료; 개별 화면 판정과 구분 |
| `audit:execution` | 감사 실행 상태 | 단계·증거 완전성, 해시·SHA·base 일치; 개별 검사 통과와 구분 |

분할 선택 합성 검사는 전체·부분 누락/중복 없음, 미지원 selector 거부, 정렬/ID 변경 시 해시 변경을 검증한다. 기존 실패·미검증을 해결 처리하거나 기능 코드를 수정하여 통과시키지 않는다. 검사 확장 시 manifest와 이 대응표를 갱신하고 합성 누락·중복·변조·부분 실행 테스트를 실행한다.
