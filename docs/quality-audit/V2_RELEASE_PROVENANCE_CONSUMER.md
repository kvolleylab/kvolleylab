# 감사 v2 GitHub 출처 소비기

2026-12-01 · **IMPLEMENTED / SYNTHETIC VERIFIED / LIVE NEGATIVE VERIFIED / NOT ACTIVATED**.
이 문서는 기존 운영 문서를 대체하지 않는다. 운영 병합·배포·ruleset·Pages·publisher·schedule은 변경하지 않았다. `security:release-enforcement`는 계속 **NOT VERIFIED**다.

## 구현과 독립 신뢰 입력

`python -B -m scripts.quality_audit.release_provenance_v2`는 GET과 임시 로컬 추출만 수행한다. GitHub Actions 실행의 출처를 검증한 뒤 기존 `release_gate_v2.verify_report_directory()`를 호출한다. 성공 출력도 `release_authorized:false`이며 실제 게시 요청을 하지 않는다.

소비기 자체는 승인된 별도 checkout에서 실행해야 한다. PR에서 받은 소비기를 실행하거나 PR/artifact가 제공하는 policy를 그대로 신뢰하면 이 경계가 성립하지 않는다. `--policy`는 운영 소유자가 검토한 controller 설정 또는 그에 준하는 별도 승인 기록에서 제공한다. 구현/manifest/workflow digest를 후보 보고서에서 복사하여 승인 입력으로 사용하는 것은 금지한다.

정책 JSON 계약:

| 필드 | 독립적으로 고정하는 값 |
|---|---|
| `schema_version` | 정수 `1` |
| `repository` | `full_name` (`owner/repo`), 정수 repository `id` |
| `workflow` | 정수 `id`, `.github/workflows/kvl-quality-audit-v1.yml`인 `path`, 검토한 workflow 바이트 `sha256` |
| `run` | 정수 `id`·`attempt`, `event:pull_request`, `head_branch`, 최초 `actor` 및 재실행 `triggering_actor` 각각의 정수 ID와 login |
| `identity` | 기존 소비기의 정확한 `version`, `commit_sha`, `tree_sha`, `head_sha`, `base_sha`, `implementation_digest`, `manifest_digest`, 문자열 `run_id`, `live:true` |
| `pull_request_number` | 승인 검토 대상 PR 번호 |
| `artifact_id` | 해당 run/attempt 최종 보고서 artifact의 정수 ID |
| `check_app_id` | 독립 확인한 GitHub Actions app ID. 관측값은 `15368` |
| `base_ref` | `main` |
| `optional_jobs` | 정확한 부가 job 이름 목록. 현행 `notify`와 `Supplemental draft public UI (no administrator writes)`; required stage를 이 목록으로 대체할 수 없음 |

`implementation_digest`는 승인한 실제 candidate commit의 Git 객체에서 기존 `pipeline_v2.implementation_digest()`와 같은 파일 집합·정렬·SHA256 계약으로 다시 계산한다. working tree 파일이나 Python import로 후보 코드를 실행하지 않는다. `git --no-replace-objects`의 tree/blob을 읽으며 관련 symlink/submodule은 거부한다. GitHub GET으로 확인한 candidate tree와 같아야 한다. 감사 구현 변경의 승인은 해당 exact digest를 외부 정책에 등록하는 별도 검토 행위다. 처음부터 unknown digest를 자동 수락하는 경로는 없다.

## 검증 순서와 거부 조건

1. `live:true`와 정책 schema를 검사한다. 대상 repository ID/full name, workflow ID/path, run ID/attempt/event/head/branch, actor/triggering actor, run 안의 PR head/base/ref/repository를 일치시킨다. run은 completed/success만 인정한다. 현행 계약에 없는 reusable workflow 참조는 거부한다.
2. GitHub workflow 등록 ID/path/active 상태, 현재 열린 PR의 head/base/merge candidate, 현재 main ref를 조회한다. Git commit API의 정확한 SHA/tree와 `[base, head]` 순서의 부모를 검사한다. PR 합성 merge 후보만 지원하며 이미 merged PR, squash/rebase 결과, push/schedule/merge queue 결과를 대신 승인하지 않는다.
3. 승인된 local Git 객체에서 workflow 및 감사 구현 digest를 계산한다. 보고서에 적힌 digest를 그대로 신뢰하지 않는다.
4. 해당 attempt의 jobs와 해당 run의 artifacts를 `per_page=100`으로 끝까지 읽는다. 전체 개수 불일치·중간 페이지 누락·ID 중복·512개 항목 또는 6페이지 초과는 차단한다. metadata에서 지정한 최종 artifact 이름/ID는 정확히 하나여야 한다.
5. artifact의 run/head/repository, 만료, 크기, GitHub 제공 SHA256을 검사하고 ZIP 바이트와 대조한다. 다섯 파일 외 항목, 경로 순회, 중복 이름, symlink, 암호화, 과도한 크기/압축률을 거부한다. 수신 응답과 파일 크기에 상한을 둔다.
6. 기존 report 소비기가 seal·identity·manifest digest·정확한 atomic/derived ID·모든 PASS/complete·stage·finding/state를 전부 검증한다. 기존 합격 조건을 줄이지 않는다.
7. manifest로 도출한 `plan`·모든 `Audit / {stage}`·최종 gate와 policy의 optional job 집합을 실제 jobs와 정확하게 대조한다. required는 success만, 명시한 optional은 success/skipped만 인정한다. 각각의 Check Run URL을 저장소 내부 경로로 제한하고 check ID/name/head/status/conclusion/app/check suite/job details URL을 비교한다.
8. plan·모든 stage·최종 artifact가 같은 run/attempt 이름으로 각각 존재하고 만료되지 않았는지 검사한다. plan과 모든 stage ZIP도 실제 바이트 hash/size·정확한 파일 집합을 검사한다. `load_bundles()`와 `aggregate()`로 stage result/checkpoint/seal·identity·필수 ID·PASS를 다시 검증한 뒤 final report의 atomic rows와 stage summary가 같은지 비교한다. 전체 테스트 자체를 재실행하지 않는다.
9. 다운로드·검증 뒤 run/attempt/check suite, PR 및 main을 다시 읽는다. 이동하면 차단한다. 이후 writer의 compare-and-swap을 대신하는 잠금은 아니므로 실제 게시 직전 CAS가 별도로 필요하다.

optional 부가 UI가 required 관리자 저장 검증을 대신하지 않는다. 잘못된 run, 부분 성공, 취소, timeout, missing/duplicate job, 다른 workflow의 같은 check 이름, 다른 App/suite, 다른 commit/tree/base, 알려지지 않은 감사 구현, 손상된 ZIP 또는 재봉인한 축소 보고서는 모두 BLOCKED다.

## 실행과 읽기 권한

```bash
python -B -m scripts.quality_audit.release_provenance_v2 \
  --policy /secure/controller/approved-release-policy.json \
  --source-repo /trusted/read-only-git-objects
```

`GH_TOKEN`을 선택적으로 사용한다. 필요 범위는 해당 저장소의 Actions read, Checks read, Contents read, Pull requests read 및 metadata 읽기다. administration/write/Pages 배포 권한은 소비기에 필요하지 않다. token·인증 헤더·다운로드 signed URL·API 원문은 stdout에 출력하지 않는다. API GET은 `api.github.com`에 고정하고 artifact 302의 HTTPS 저장소 호스트를 제한한다. artifact 저장소로 이동할 때 Authorization을 제거한다. 기본 HTTP timeout은 요청마다 20초다.

현재 connector의 generic fetch는 check-runs URL을 지원하지 않았으나 이 실행 환경에서 직접 HTTPS GET은 성공했다. 환경별 네트워크/권한 부족은 `PROVENANCE_MALFORMED_OR_UNAVAILABLE` 또는 고정 거부 코드로 종료한다. 필요하면 위 read 권한으로 조회 가능한 실행 환경에서 동일 CLI를 실행하는 읽기 전용 handoff를 사용한다. 인증정보를 채팅/보고서에 복사하지 않는다.

main 보호 상세는 기존 connector에서 403이었고 Pages 설정 URL은 도구 미지원이었다. 실제 보호 설정의 readback·변경 및 거부 시험에는 관리자가 필요한 정확한 대상 설정을 검토하고 별도 운영 승인 후 수행해야 한다. 이 CLI가 그 권한을 보유하거나 설정을 활성화했다고 해석하지 않는다.

## 소비기 전체 자원 예산

개별 ZIP 제한만으로 반복 다운로드·압축 해제 비용을 무제한 허용하지 않는다. 다음 예산은 final·plan·모든 stage를 합쳐 적용하며 초과하면 검사 생략 없이 BLOCKED다. 새로운 감사 규모가 이를 초과하면 독립 검토로 예산을 조정해야 한다.

| 자원 | 전체 한도 및 차단 시점 |
|---|---|
| 필수 stage / artifact | 128 stage / 130 artifact. manifest 확인 후 추가 stage 다운로드 전 차단 |
| 압축 ZIP 바이트 | 합계 16,000,000 bytes. 인증된 metadata 합계를 먼저 확인하고 각 다운로드 직전 누적 예약 |
| 압축 해제 바이트 | 합계 32,000,000 bytes. 각 ZIP 전체 central-directory 크기를 예약한 뒤 첫 member를 해제 |
| JSON API metadata | 모든 GET 합계 16,000,000 bytes, 응답 하나 최대 8,000,000 bytes. 수신 자체를 제한 |
| API 목록 | jobs/artifacts 각각 최대 512개, 최대 6페이지. 다른 attempt 항목도 전체 목록 비용에 포함 |
| Git 객체 | stdout 하나 최대 16,000,000 bytes, 구현 blob 합계 64,000,000 bytes. 제한된 read와 30초 watchdog으로 과대·정지 subprocess 종료 |
| 개별 추출 파일 | 최대 12,000,000 bytes, 압축률 최대 200배. symlink·암호화·중복/추가 파일 거부 |

실제 기존 attempt 2의 필수 artifact 41개는 API 선언 ZIP 합계 571315 bytes다. 전체 41개 ZIP의 압축 해제 합계를 실제 측정한 것은 아니므로 그 값을 추정하여 PASS로 기록하지 않는다. 테스트는 큰 메모리 할당 없이 예산을 작게 고정해 누적 초과 시 plan/stage 추가 다운로드 또는 member 추출이 시작되지 않음을 확인한다. 필수 파일명 symlink·암호화 flag·압축률·개별 파일 크기 거부도 직접 검사한다.

## 재현과 테스트

```bash
python -B -m unittest discover -s tests -p 'test_quality_audit_provenance_v2.py' -v
```

20개 synthetic test method가 정상 전체 PASS 계약과 잘못된 workflow/repository/actor/attempt/PR/merge/tree/base, 실패·취소·timeout·누락·중복 job, App/suite 위조, artifact 누락·중복·만료·혼합·손상, 재봉인 실패 보고서, ZIP 공격, pagination 누락, plan/stage ZIP 손상·checkpoint 불일치·재봉인 결과 변경·source digest, GET 전용/redirect token 분리, 출력 정제를 검증한다. 다수의 adversarial 변형을 각 method에서 반복한다. 정상 synthetic 결과는 운영 승인이 아니다.

저장한 metadata는 다음 형태로 replay할 수 있다. `responses`의 key는 CLI가 GET하는 `/repos/...` path와 pagination query의 정확한 문자열이다. `--archive`는 실패 진단용 final ZIP 한 개 또는 전체 replay용 `{artifact_id}.zip` 파일들이 있는 디렉터리를 받는다. 원격 응답을 저장했다는 사실만으로 로컬 파일의 진위를 인증할 수 없으므로 replay는 항상 exit 1, `outcome:BLOCKED`, `OFFLINE_REPLAY_NOT_AUTHORITATIVE`를 반환하고 내부 계약 결과만 `replay_outcome`으로 제공한다.

```bash
python -B -m scripts.quality_audit.release_provenance_v2 \
  --policy /evidence/diagnostic-policy.json \
  --source-repo /trusted/read-only-git-objects \
  --metadata-snapshot /evidence/http-snapshot.json \
  --archive /evidence/final.zip
```

## 실제 읽기 검증 — 2026-12-01

[run 46364430432 attempt 2](https://github.com/kvolleylab/kvolleylab/actions/runs/46364430432/attempts/2)의 실제 실패 결과를 변경 없이 읽었다.

| 대상 | 실제 결과 |
|---|---|
| workflow/run | workflow `400814894`, run `46364430432`, attempt `2`, `completed/failure`; 소비기 `RUN_NOT_SUCCESS`로 BLOCKED |
| final check | `141669840322`, app `15368`, suite `125409582617`, 실제 job URL·head·failure 확인 |
| artifact | `15351299876`, `kvl-quality-audit-46364430432-2`, 49,781 bytes, 정확한 다섯 파일 |
| ZIP 무결성 | GitHub API digest와 실제 다운로드 SHA256 `b51c768095e4cdc9b721e0a56de7509e7c8b5baa78be2bc2ac6a30c0610ba0ae` 일치 |
| 추가 required ZIP 표본 | plan `15352016572` 2,520 bytes와 node-06 `15352825651` 3,525 bytes의 API digest/ZIP 안전 검증 PASS; stage checkpoint/seal 일치, 4검사 PASS; 각각 1바이트 변조를 `ARTIFACT_DIGEST_MISMATCH`로 거부 |
| 기존 report 소비기 | `GATE_NOT_PASS`로 BLOCKED |
| 현재 main과 과거 base 비교 | `BASE_MOVED`로 BLOCKED |

원시 API 응답·ZIP은 독립 로컬 증거 폴더에 있으며 정제 요약은 `provenance-real-negative.json`이다. 이 실패 재현용 policy는 artifact identity 일부를 사용하므로 **진단 전용이며 승인 정책이 아니다**. 실제 정상 GitHub 전체 PASS를 새로 확보한 것은 아니며, 실제 보호 branch의 push/merge/Pages 차단 시험도 수행하지 않았다.

## 남은 운영 연결과 한계

- 원래 원칙 B를 유지한다. 개발 코드와 모든 공개 데이터 후보가 전체 감사를 통과해야 게시 가능하다. 기존 publisher/schedule/main writer를 변경하거나 우회시키지 않았다.
- 외부 승인 policy와 소비기 executable 자체를 보호하는 controller가 아직 운영 연결되지 않았다. 이 코드를 PR checkout에서 직접 실행하는 것만으로 신뢰를 확보할 수 없다.
- existing Actions 태그와 외부 패키지의 공급망 무결성/실행 환경 attestation을 이 metadata 검사로 증명하지 않는다. immutable source·의존성 통제는 controller 활성화 전 별도 검증 범위다.
- 모든 PR에 판정이 생기는 trigger 계약, 전체 writer의 후보 게시 경계, 사용자 운영 승인, 정확한 merge 방식과 CAS, main/Pages 보호 거부 시험이 필요하다. 이 소비기는 설정을 만들거나 활성화하지 않는다.
- 정책 검사와 실제 게시 사이 경합, 오래된 base 재감사, 15~20분 갱신 지연, 과금 및 GitHub queue 상한은 보장하지 않는다. 별도 실제 정상 실행·격리 통합 시험으로 확인해야 한다.
- 롤백은 미연결 신규 소비기 호출을 철회하는 범위다. 운영 보호를 끄거나 main/MASTER/Supabase를 원복하는 동작을 포함하지 않는다.

공식 API 계약: [workflow runs](https://docs.github.com/en/rest/actions/workflow-runs), [attempt jobs](https://docs.github.com/en/rest/actions/workflow-jobs), [artifacts](https://docs.github.com/en/rest/actions/artifacts), [artifact digest](https://docs.github.com/en/actions/tutorials/store-and-share-data). 기존 [운영 연결 준비안](V2_RELEASE_ENFORCEMENT_PREPARATION.md)과 writer 전수 목록의 미검증 경계는 유지한다.
