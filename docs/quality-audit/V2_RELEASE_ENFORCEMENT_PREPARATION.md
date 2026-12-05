# 품질 감사 v2 실제 병합·배포 차단 연결 준비안

2026-11-30. 상태: **PROPOSED / NOT ACTIVATED / security:release-enforcement NOT VERIFIED**.
이 문서와 JSON 예시는 운영 설정을 변경하지 않는다. 운영 병합, Pages 전환,
기존 publisher 변경, 예외 권한 부여는 모두 미실행이다.

## 1. 기준과 실제 관측

읽기 조사 기준 main은 `b0f42c06c6911174d9833ed8c3ca9a1d088786b5`,
main tree는 `66fa0ac5aa3d40b4078123e1a2d7da4886f78c2b`다.
감사 v2 검토 head는 PR #451의 `b482f5d86c47694687a837af22214031b6b6ae03`다.
설정과 main은 변할 수 있으므로 실제 적용 직전 다시 조회해야 한다.

| 관측 대상 | 확인된 사실 | 한계 |
|---|---|---|
| [main branch](https://api.github.com/repos/kvolleylab/kvolleylab/branches/main) | `protected:false`, required status enforcement `off`, contexts/checks 빈 목록 | 읽기 시점의 응답이며 미래 상태 보증이 아님 |
| [Repository rulesets](https://api.github.com/repos/kvolleylab/kvolleylab/rulesets) | 빈 목록 | 실제 활성화나 차단 시험을 수행한 증거가 아님 |
| main protection 상세 | 연결된 integration에서 HTTP 403 `Resource not accessible by integration` | 관리 권한을 보유했다고 판단할 수 없음 |
| Pages 직접 API | 현재 연결 도구가 해당 URL을 허용하지 않아 HTTP 400 거절 | GitHub Pages 자체의 403 또는 설정 부재로 해석하지 않음 |
| 기존 publisher의 Pages 조회 | [run 46348724952](https://github.com/kvolleylab/kvolleylab/actions/runs/46348724952), [check job 141617120500](https://github.com/kvolleylab/kvolleylab/actions/runs/46348724952/job/141617120500)의 2026-11-30 03:43:10 UTC 로그에서 `PAGES_CONFIG_VERIFIED`, `build_type:legacy`, `source:{branch:main,path:/}`, `https://kvolleylab.com` 확인 | 이미 실행된 trusted main job의 간접 증거. 이 조사를 위해 publisher를 실행하지 않았으며 지금 설정의 독립 GET을 대체하지 않음 |
| 실제 final check | [check job 141603839350](https://github.com/kvolleylab/kvolleylab/actions/runs/46343873058/job/141603839350), 이름 `KVL Quality Audit / Final gate`, app `github-actions` ID `15368`, head 위 PR head, conclusion `failure` | 검사 이름과 발행 앱을 확인한 것이며 강제 보호 연결은 없음 |

`release_gate_v2.py`는 보고서 무결성과 대상 신원을 검증하는 읽기 전용 소비기다.
소비기를 호출하지 않는 기존 main push/Pages build는 이 코드로 차단되지 않는다.
따라서 감사 실행이 정상 종료되거나 이 준비안이 완성돼도 실제 배포 차단은 PASS가 아니다.

## 2. 설정만 켜서는 충족할 수 없는 조건

현재 배포 코드는 개발 코드와 자동 갱신 데이터를 같은 `main`에 기록한다.
다음 경로를 코드에서 직접 확인했다. 이는 중요 경로 목록이며 전체 writer 전수 목록은 아니다.

| 경로 | 현재 동작 | strict full gate 활성화/Pages 변경의 영향 |
|---|---|---|
| `.github/workflows/vleague-auto-update-v1.yml` publish | 기존 15분 간격 창과 일일 reconciliation, 검증된 현재 시즌 데이터를 `GITHUB_TOKEN`으로 `HEAD:main` push, 명시적 Pages build와 공개 결과 확인 | 새로운 데이터 commit에 전체 감사가 없으므로 main 보호에 막힘 |
| 같은 workflow의 `player_master_pilot` | 현재 남녀 roster와 적용 provenance만 검증 후 main push, exact roster/Pages 검증 | 별도 job이어도 같은 direct push 경계에 걸림 |
| `.github/workflows/kovo-official-notices-collector.yml` | 매시 공시·선수명단 결과를 main push하고 `/pages/builds` 요청 | 같은 제약. `[skip ci]` commit을 전체 감사 PASS로 볼 수 없음 |
| `scripts/kovo_vleague_ops.py`의 `inspect_pages`/`preflight` | `legacy`, `main:/`, 고정 도메인을 요구 | Pages를 custom Actions로 바꾸면 `PAGES_NOT_BRANCH_MAIN`으로 기존 게시 차단 |
| `scripts/kvl_player_master_publish.py` | 같은 Pages 구성 검사와 build 경로 사용 | Pages 전환과 함께 호환성 수정·검증 필요 |
| `build-player-timeline-v1.yml` | 자기 workflow 경로에 대한 main push로 시작, `contents:write`, timeline JSON/audit/schema 생성 후 main push | 문법 오류 수정이 운영에 병합되면 그 병합 자체로 writer가 재활성화될 수 있음 |
| `connect-vnl-schedules-v1.yml` | 자기 workflow 경로에 대한 main push로 시작, `contents:write`, `vnl.html`/`schedules.html` 수정 후 main push | 문법 수정은 동작을 바꾸지 않아도 기존 역사 writer의 실행 가능성을 되살림 |

모든 현재 writer를 그대로 두고, 모든 새 main commit에 전체 감사 PASS를 요구하며,
15~20분 운영 갱신도 그대로 유지하는 세 조건을 **설정 변경만으로 동시에 보장할 수 없다**.
GitHub Actions 전체를 bypass actor로 등록하면 역사 writer와 다른 workflow까지 통과하므로
해결책으로 사용하지 않는다. 운영자·팀에 광범위한 bypass를 부여하는 것도 준비 범위에 없다.

legacy Pages에서는 main 병합 후 게시가 시작될 수 있다. 그 뒤 실행되는 별도
`workflow_run` 감사가 이미 시작된 게시를 소급 차단하지 못한다. 강제 차단은
main에 들어가기 전의 병합 경계와 게시 권한 경계를 함께 다뤄야 한다.
`GITHUB_TOKEN` push가 Pages build를 자동 시작하지 않더라도 현재 publisher가
명시적으로 build를 요청하므로 이를 안전장치로 취급하지 않는다.

## 3. 사용자 결정이 필요한 운영 방식

아래 두 안은 모두 **제안**이다. 기존 자동화·배포 정책을 변경하는 선택이므로
이번 읽기 조사에서 어느 것도 채택하거나 활성화하지 않았다.

| 선택안 | 개발 변경의 경계 | 자동 갱신의 경계 | 필요한 변경과 비용 |
|---|---|---|---|
| A. 개발 전체 감사 + 별도 검증 데이터 게시 | 개발 PR은 전체 감사의 정확한 commit/tree/base/digest 결과와 승인 이후에만 병합·게시 | 전용 신원으로 승인된 현재 시즌 데이터만 출처·스키마·변경 경로·신원/ID·공개등급·현재 base를 검증해 게시 | 코드 배포와 데이터 갱신 정책을 명시적으로 분리하는 승인 필요. 별도 publisher/데이터 채널 구축, 최소 권한 신원, 통합 시험과 유지보수 비용 발생. 기존 갱신 주기를 유지할 가능성은 있으나 아직 입증되지 않음 |
| B. 데이터 commit도 전체 감사 | 개발·데이터 변경 모두 같은 full gate | 각 데이터 변경을 임시 ref/PR에 먼저 만들고 전체 검사 후 현재 base에 대해 병합·게시 | 기존 direct writer 수정, 정확한 base 재검사/경합 처리와 실행량 증가. 새 데이터가 검사 중 생기면 재검증/대기. 15~20분 내 갱신을 현재 증거로 보장할 수 없음 |

A는 데이터 변경을 기존 전체 감사와 동등한 PASS로 바꾸는 안이 아니다.
원래 요구된 모든 배포의 전체 감사를 완화하는 효과가 있을 수 있으므로 명시적인
운영 정책 결정 없이는 허용할 수 없다. 가장 분명한 분리는 감사된 개발 산출물을
불변으로 게시하고 별도 검증 데이터 채널을 사용하는 것이다. 같은 main을 유지하며
전용 신원에 예외를 주려면 그 예외 자체의 범위와 위험을 별도 승인받아야 한다.
GitHub branch ruleset은 App bypass에 파일별 허용 목록을 붙이는 통제 수단이 아니다.
따라서 일반 GitHub Actions 토큰의 이름만 바꾸거나 workflow 내부 경로 검사만 추가해
신뢰 경계가 완성됐다고 판단하지 않는다.

전용 data publisher를 검토한다면 최소한 다음이 필요하다.

- 전용 App 또는 격리 서비스만 게시 자격증명에 접근. 임의 PR 코드·일반 workflow는
  해당 자격증명을 획득하거나 임의 commit을 게시하게 할 수 없어야 한다.
- 신뢰된 버전의 publisher가 정확한 허용 파일, 현재 시즌, 데이터 스키마/출처,
  선수/경기 ID, 기존 값 보호, 공개등급을 검증. 코드·workflow·과거시즌·MASTER·회원 정보는 거부.
- 게시 대상 parent가 조회한 main인지 다시 확인하고 원자적 compare-and-swap으로 갱신.
  base가 바뀌면 오래된 승인을 재사용하지 않고 새 후보를 검증.
- 승인된 코드 release 식별자와 데이터 batch/provenance를 따로 기록하고 공개된 실제
  바이트까지 확인. 오류 시 마지막 검증본을 유지하며 개발 full gate 상태를 위조하지 않음.
- 별도 서비스/데이터 저장소가 필요하면 CORS·캐시·장애 시 표시·롤백까지 사전 검증.
  현재 저장 위치나 운영 MASTER를 이 준비안으로 이동시키지 않음.

비용 비교 기준은 [V2_VALIDATION.md](V2_VALIDATION.md)의 실제 두 번째 실행이다.
38 stage의 runner 합계는 944초, plan·최종 포함 987초, 전체 Job wall은 216초였다.
이 실행은 품질 BLOCKED였으므로 성공 실행의 비용이나 상한으로 취급하지 않는다.
예를 들어 12시간 동안 15분마다 매번 실제 변경이 생기는 48회에 동일 시간이 든다면
약 789.6 runner분/일(48 × 16.45분)이다. 이는 조건부 산술 예시이며 청구액·무료 한도·
최대 지연 추정이 아니다. no-change, cache, queue, base 변경 재실행, 다른 publisher는
별도다. A는 개발 full audit 횟수를 유지할 수 있지만 별도 게시 서비스의 운영 비용이 생긴다.

## 4. 적용하지 않은 설정 예시

[V2_RELEASE_RULESET_DISABLED.example.json](V2_RELEASE_RULESET_DISABLED.example.json)은
GitHub REST request의 검토용 모양을 나타낸다. API에 제출하지 않았다.

- `enforcement:disabled`이고 대상은 실제 main이 아닌 예시 ref다. main은 명시적으로 제외한다.
- 필수 check는 관측된 `KVL Quality Audit / Final gate`, app ID `15368`이며 strict base를 요구한다.
- bypass actor는 없다. force push·삭제를 막고 PR을 요구하는 후보 규칙을 담는다.
- review count `0`은 사용자 운영 승인 구현이 완료됐다는 뜻이 아니다. 승인 주체,
  GitHub의 실제 권한/리뷰 가능 인원, protected environment 또는 별도 승인 수단을 정한 뒤
  정책을 완성해야 한다. 예시를 active/main으로 바꾸는 두 줄 수정만으로 적용 완료가 아니다.
- `update` 제한 규칙은 넣지 않았다. bypass가 없는 update restriction은 정상 검증된
  변경까지 모두 막을 수 있다. merge queue도 사용 가능 플랜·트리거·base 동작 검증 전에는 켜지 않는다.

필수 check의 이름/app만으로는 신뢰된 감사 구현을 강제하지 못한다.
같은 GitHub Actions 앱이 다른 workflow에서 같은 이름을 만들거나 PR이 감사 코드를 바꾸는
상황을 별도로 차단해야 한다. 검토된 trusted base의 검증기, 고정된 허용 workflow
ID/path/ref, 실행 출처와 정확한 digest를 독립 확인하는 release controller가 필요하다.
감사 artifact 자신이 제시한 expected 값만 사용해서 비교하면 안 된다.

## 5. 독립 게시 workflow를 준비할 때의 필수 계약

현재 `.github/workflows`에 새 활성 workflow를 추가하지 않았다.
아래 계약이 확정된 후 별도 PR에서 구현·검증한다.

1. **입력 신뢰:** 저장소, PR/head/base, 검사 commit/tree, run ID/attempt,
   workflow ID/path/ref, implementation/manifest digest, 운영 승인 기록을 독립 조회한다.
   임의 외부 run/artifact와 PR에서 제공한 검증 코드를 운영 권한으로 실행하지 않는다.
2. **정확한 결과:** trusted verifier가 최종 보고서 seal·전체 manifest·필수 atomic/derived
   ID 집합·모든 PASS/complete·누락 없음·해결되지 않은 finding 없음과 identity를 확인한다.
   실패·누락·취소·timeout·skipped/neutral·오래된 base는 release 승인으로 인정하지 않는다.
3. **병합/게시 경합:** 검사 중 main이 바뀌면 재검증한다. PR synthetic merge commit,
   실제 merge/squash commit, 배포 tree의 관계를 명시적으로 검증한다. tree가 같다는 이유로
   서로 다른 commit/base 보고서를 그대로 동일 신원으로 소비하지 않는다. 현재 소비기는 정확 일치이므로
   merge 정책과 최종 배포 commit을 확정한 후 필요한 검증 절차를 추가해야 한다.
4. **권한 분리:** 감사 job은 read-only. 검증 이후 job만 pages/id-token 또는 최소한의
   병합 권한을 받는다. 사용자 승인 및 environment/ref 제한을 별도 적용하며 직접 게시 권한을
   가진 기존 경로가 남지 않았는지 전수 조사한다. Pages source만 Actions로 전환하면 특정
   workflow가 자동으로 유일한 publisher가 되는 것은 아니다.
5. **게시/증거:** 공개 허용 목록으로 패키징한 정확한 산출물을 게시하고 live readback을 검증한다.
   보고서 쓰기·다운로드·검증 실패는 배포 요청 이전에 종료한다. main/Pages 설정 증거와
   허용 publisher 목록, negative test 결과, 마지막 검증 release를 함께 보존한다.

현재 감사 workflow의 PR path filter는 모든 `.github` 설정/문서 경로를 포괄하지 않는다.
필수 check 활성화 전에 모든 개발 PR에 판정이 생기는 정책을 정의해야 한다.
반대로 모든 main 데이터 push에 무조건 full audit를 추가해서 기존 live 갱신마다
불필요한 실행을 만드는 변경은 하지 않는다. 이 트리거 조정은 선택한 A/B 정책과 함께 검증한다.

## 6. 권한, 적용 순서와 실제 합격 기준

필요 권한은 repository rules 설정에 대한 administration write 또는 동등한 관리자 권한,
Pages source 설정 권한, 선택안에 따라 environment/App 설치·권한 관리다.
현재 연결에서 main protection 상세는 403이며 Pages 직접 조회 URL은 도구가 지원하지 않는다.
읽기 조회 성공을 설정 쓰기 권한의 증거로 사용하지 않는다.

| 단계 | 다음 승인에서 검토할 구체적인 대상 | 완료 증거 |
|---|---|---|
| 1. 정책 결정 | A/B, 현재 데이터 갱신 허용 범위, 지연 한도, 승인 주체, exact SHA 병합 정책 | 승인된 정책 문서와 변경 범위 |
| 2. 격리 구현 | 전체 writer 목록, 전용 publisher 또는 데이터 PR 경로, 신뢰된 controller, 트리거, 권한 | 운영 자격증명 없는 테스트 저장소/격리 branch에서 구현 결과 |
| 3. 차단 시험 | 아래 실패 시나리오, source app/workflow 검증, base 경합, write 범위 | 실제 API 거부/무게시 및 report 증거 |
| 4. 운영 전환 준비 | 현재 rules/Pages/env/variables의 비밀 없는 백업, 기존 publisher 호환 패치, 재활성 역사 writer 처리 | 정확한 설정 diff, 파일 diff, 예상 실행, 복구 순서 |
| 5. 별도 승인 | 적용할 규칙 ID/내용, 실제 대상 main, Pages source, publisher 권한과 모든 코드 변경 | 사용자의 명시적 운영 승인 |
| 6. 승인 후 적용 | 선택한 경계만 순차 전환, main 현재성 재확인, 실제 보호 readback | 보호 상태 + 차단 증거 + 정상 게시/live 검증 |

운영 적용 전 별도 승인된 격리 대상에서 다음을 확인한다. 미실행 항목은 NOT VERIFIED다.

- 정상 전체 PASS만 허용. 일부 PASS, 필수 job 미실행/취소/강제 종료/timeout/실패,
  final check skipped/neutral, final report 생성 실패는 병합·게시 둘 다 차단.
- artifact 누락/손상, 재봉인된 축소 manifest, 중복 ID, 다른 commit/tree/base/digest/run,
  오래된 base, 동일 이름의 다른 workflow/app, 공개 금지 데이터가 모두 차단됨.
- 정상 개발자와 일반 workflow 신원으로 direct main push, 우회 merge, 직접 Pages 게시가
  거부됨. 관리자 권한만으로 성공한 시험을 일반 경계의 증거로 쓰지 않음.
- A의 전용 publisher는 허용 데이터만 처리하고 HTML/JS/workflow/과거시즌/MASTER/회원 자료
  변경은 거부. B는 데이터도 전체 감사 전 게시 불가. 일반 GitHub Actions bypass는 없음.
- base가 검증 직후 바뀌는 경합, 중복 요청, 재실행, 서비스 장애에서 마지막 검증본 유지.
  기존 V-리그·공시·선수명단의 연속 실제 갱신이 합의한 지연 내 완료되고 불필요한 full audit 없음.
- 두 역사 writer의 문법 수정 병합 시 예상되는 main write/트리거를 별도 검토한다.
  보호 또는 격리 전환 없이 자동 재활성화해도 안전하다고 추정하지 않음.
- #445는 계속 보류. #446/#449는 각 독립 후속 검증·승인 절차를 유지하고 여기서 병합하지 않음.

## 7. 롤백 경계

현재는 실제 설정 변경이 없으므로 문서/예시 삭제 또는 수정만으로 준비안을 철회할 수 있다.
승인 후 전환은 마지막 검증된 게시물·Pages 설정·ruleset/env 설정·publisher 버전을
먼저 기록해야 한다. 장애 발생 시 새 게시를 차단한 상태로 마지막 검증본을 유지하고,
진행 중인 게시 요청과 main SHA를 확인한 후 승인된 복구 절차만 실행한다.

Pages source 복구와 publisher 코드 복구는 서로 호환되는 순서로 묶어야 한다.
ruleset을 끄거나 광범위 bypass를 주는 것은 fail-closed 롤백이 아니므로 자동 복구로 사용하지 않는다.
엄격한 감사 경계를 유지한 채 이전 publisher가 작동할 수 없다면 운영 정책 충돌로 보고하고
별도 승인 없이 보호를 해제하지 않는다. main reset/force push, MASTER/Supabase 원복,
회원 데이터 변경은 이 롤백의 대상이 아니다.

## 근거와 변경 이력

- 2026-11-30: 실제 branch/ruleset/check-run 조회, 기존 publisher 로그 및 현재 코드에 근거해
  설정 단독 적용의 충돌을 기록. 문서와 비활성 예시만 작성. 운영 설정/API mutation 없음.
- [기존 운영 문서](OPERATIONS_v2.md), [실행 증거](V2_VALIDATION.md)는 유지한다.
- [GitHub rules REST API](https://docs.github.com/en/rest/repos/rules?apiVersion=2026-03-10):
  ruleset 요청 필드, administration write, disabled/active, required status source/strict 설정.
- [GitHub ruleset rules](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets):
  병합/상태 검사와 bypass의 권한 경계.
- [GitHub Pages publishing source](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site):
  branch/Actions 게시 방식, GITHUB_TOKEN push 및 특정 workflow 미지정 동작.
