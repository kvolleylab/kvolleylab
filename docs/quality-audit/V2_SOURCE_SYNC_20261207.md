# 원장 인증 감사 후보 동기화 — 2026-12-07 KST

PR #455의 개발 후보를 현재 main으로 동기화한 기록이다. 이 문서는 전체 감사 PASS, 운영 병합 또는 배포 승인이 아니다. 이전 [12월 4일 정정 기록](V2_CONFIRMED_SCHOOL_CORRECTIONS_20261204.md)과 [12월 5일 남은 게이트](V2_REMAINING_GATES_20261205.md)를 보존한다.

## 고정한 입력과 변경 범위

- 기존 검수 head: `bd28fe202654a5200463bb14eb6dcfb51b169da0`
- 기존 감사 base: `6fa024e3d41633a2ca05834cf9c4c0ec6facfd98`
- 이번 동기화 main: `f11068b02ab02383ba94c9299138b300b1687159`
- main tree: `01a4576f39dad77dbed3d68ed66c53dd4e5c9991`
- 기존 base 이후 main은 35개 commit, 3개 파일만 변경했다. 시작 규칙과 기존 자동화 workflow는 이 구간에서 변경되지 않았다.

| 파일 | 반영 및 검수 |
|---|---|
| `data/competitions/v-league-men-2026-27/data.json` | main의 최신 경기/순위 파일을 바이트 단위로 그대로 보존 |
| `data/competitions/v-league-women-2026-27/data.json` | main의 최신 경기/순위 파일을 바이트 단위로 그대로 보존 |
| `data/competitions/v-league-men-2026-27/rosters.json` | 이준(대한항공 13번)의 `KAL.players[9].sourceNote`만 최신 main 값으로 보존 |

경기 결과를 새로 작성하거나 스포츠 사실 검수를 완료했다고 선언하지 않는다. 기존 자동화의 최신 main 산출물을 복구 후보에 동기화한 것이다.

명단은 `7613fd6ccd60c3d5df56a281de56b5eec57ca758`와 새 main 전체 JSON을 비교했다. 이준의 이름·번호를 확인하고 해당 sourceNote 한 필드만 치환했을 때 두 사본이 완전히 같음을 검증했다. 기존 후보 bd28fe2와 병합 사본도 같은 방식으로 비교했다. 반복된 검토 대기 문구를 임의 정리하지 않았다.

기존 김영태의 MB 및 `lastChangeSource` 공시 157686, 승인된 프로 32개 ID·대학 이름 3개·공개 lookup 64개, 별도 확인된 학교 3명/5개 저장값은 그대로 유지한다. 원본 승인 목록·기존 정정 전 Git baseline·회원 ID 충돌 격리 정책도 유지한다. 이후 sourceNote 변경은 새 고정 reference 검수 없이 허용하지 않는다.

## 바이트 무결성

| 대상 | SHA-256 |
|---|---|
| main 남자 경기 파일 | `f987fa9c542f6691f18feadda070abb9441c6241c7141b2accdcaf8365b0baba` |
| main 여자 경기 파일 | `90eb9253da8fdff4b9df1c5a2ea2280b93ca5c238ebbf40347951c9100c71c80` |
| 기존 bd28fe2 정정 명단 | `1a275e81dd202e549c91f1f54c938d8a7a6f4926ac236b64bb8962397d4b7e9a` |
| 원래 baseline에 이번 sourceNote만 보존한 사전사본 | `e6759b5f83f9f30082cd5bc35fdbab03c3341483686e11042c288a9ca8e01f0f` |
| 승인된 정정과 이번 sourceNote를 보존한 후보 명단 | `3fad5d6e97c18ab5d79972ee28e41ade3f24f6049d77f630fe67974cb9873e7e` |

`apply_player_corrections_v2.py`와 회귀 fixture의 reference commit, 정정 registry의 사전/사후 해시를 함께 고정한다. 공개 검토 manifest는 이미 검토한 해당 명단 한 파일의 이력·해시·근거만 갱신한다. 기존 legacy 분류의 10개 파일/731개 객체 계약이나 미확정 4,970개 객체를 승인 대상으로 늘리지 않는다.

## 원장 읽기 인증 설정 상태

사용자가 제공한 Google Cloud 화면과 조건식에서 감사 전용 pool/provider 생성·사용 설정, 저장소·소유자·실행자·수동 이벤트·브랜치·workflow·head SHA·workflow SHA의 8개 제한을 확인했다. 화면에 생성된 pool과 provider ID에는 각각 맨 앞 하이픈이 있다. 실제 서비스 토큰 발급은 아직 검증하지 않았다.

- 감사 전용 계정은 `kvl-quality-audit-reader@kvl-automation.iam.gserviceaccount.com`이다.
- KOVO컵/V-리그 경기 원장 두 파일에만 reader 공유를 추가하고 권한을 재조회했다. 원장 셀/내용 쓰기는 실행하지 않았다. 파일 내용 불변을 별도 해시 대조한 것으로 주장하지 않는다.
- GitHub의 전용 계정/provider 변수와 경기 원장 매핑 secret은 등록했다. 기존 V-리그 writer 계정과 provider/자동화 설정은 유지했다. 원장 파일 ID와 인증정보는 이 문서에 넣지 않는다.
- 사용자 화면에 서비스 계정 연결 행과 정책 저장 안내가 보인다. 접힌 행의 repository ID 필터는 추가 확인 중이다.
- 기존 승인 SHA 변수와 Cloud의 두 SHA 조건은 bd28fe2에 고정되어 있다. 새 후보 검수 후 정확한 새 SHA로 맞추고, 실행 시점의 main·PR merge ref·tree까지 재검증해야 한다.

## 검증 및 남은 조건

이번 후보의 로컬 회귀/차단 검증 결과는 다음과 같다.

| 검증 | 결과 |
|---|---|
| `python3 -B -m unittest discover -s tests -p 'test_quality_audit*.py' -v` | 340/340 PASS; 강제 종료, 산출물 누락/손상, ID 누락/중복, 다른 SHA/base/구현 혼합 및 인증 실행 경계의 기존 synthetic acceptance 포함 |
| `python3 -B -m unittest discover -s tests -p 'test_player_source_corrections_v2.py' -v` | 15/15 PASS; 전체 승인 정정·학교 1,164행·무관 필드 변경 차단 포함 |
| Node 정정/감사 UI 분할/profile 분할/제한된 오류 출력 회귀 4개 파일 | 29/29 PASS, skipped/cancelled 0 |
| 선수·학교 정정 스크립트와 생성된 공개 reader의 `--check` | PASS; 새 데이터 쓰기 없음 |
| 최신 main 대비 변경 공개 JSON의 export 검증 | PASS |
| 기존/신규 stage manifest 전체 비교 | 완전 동일: 43개 단계, 원자 ID 213개 및 파생 ID 4개, 총 217개 고유 필수 ID |
| manifest digest | `fef4f424fa9c54a92d1a79fca404b535025c13c00464e34aae008f2c8ab83ee4` 유지 |
| 이전 head 대비 보호 데이터·workflow·공개 reader 변경 여부 | 변경 없음 |

실제 Actions와 PC/모바일 Chromium의 새 후보 검증은 아직 실행 전이다. 이전 실행 `47367406417`의 208 PASS / 8 NOT VERIFIED / 1 NOT RUN은 이전 head/base의 결과이며 새 후보의 통과 증거로 재사용하지 않는다. 위 로컬 테스트 PASS를 전체 운영 감사 PASS로 보고하지 않는다.

서비스 계정 연결만으로 9개 게이트가 모두 해제되지 않는다. 경기 원장 두 비교를 실제 동일 Actions 실행에서 완료한 뒤에도 선수 원장, 공시, 출처 시각, legacy 분류, workflow 권한, 실제 배포 차단 및 운영 draft 저장 검증은 해당 증거가 필요하다. 최종 통합 판정은 계속 fail closed다.

현재 단계에서 #445/#446/#449, 운영 main/Pages, MASTER/Drive 원본, Supabase/회원, 기존 자동화와 ChatGPT 후속 작업은 수정하지 않는다. 복구 후보 되돌리기는 이번 개발 동기화 commit을 대상으로 검수 PR을 작성한다. 승인 SHA를 비우면 인증 실행만 중단되며 미검증 결과를 PASS로 바꾸지 않는다.

## 2026-12-08 · 최신 남자 명단의 기존 검수 근거 재대조

기준 main `da8fe71395b94a9a73eb99750bf211fffb4807ae`과 동기화 커밋 `1f9931cecad1f9f795429d6d25c4a4600b9d8ae0`을 대조했다. 직전 검수본 `bb08e122a3be96ceebbf3b307d9c1b9364973b7b`에서 달라진 명단 값은 대한항공 13번 이준의 `sourceNote` 하나다. 운영 안내 문장이 두 번 더 붙었고 다른 필드와 배열 순서는 보존됐다. 최신 main과 개발 명단 사이에는 기존 32개 ID 정정과 legacy ID 32개, 앞서 승인된 세 필드 차이만 있다.

- 기존 검수 해시 `355d9833c1c1543fc87380a479929e0f5a93a72eaca8d82848bd58ba9c770ede`
- 새 검수 해시 `ea1d48a72be23c7f19d1dc54f36ea172f90469c055e059452828373184afd5b9`
- 변경 근거는 위 한 파일의 기존 PUBLIC/VERIFIED 항목에 한정한다. [첫 동기화 실행](https://github.com/kvolleylab/kvolleylab/actions/runs/48077278897)의 미검증 파일 4개 중 이 파일의 지문만 갱신한다. 여자 아시안게임 및 두 VNL 보관 파일은 공개 승인 대기다.

## 2026-12-09 운영 명단 대조

기준 main `6eecc1ee215c090f8a3d356cadfde5ba1daf6b18`과 직전 운영본, 동기화 명단과 PR 직전 명단을 각각 전체 비교했다. 두 쌍 모두 대한항공 이준의 기존 검토 대기 안내 문장이 1회 추가된 한 필드만 달랐다. 해당 운영 문구와 기존 검수된 ID 정정을 함께 보존한 명단 SHA-256은 `7a4d9ffbc5258f37fd884d492226ede514301a79e338619ee1f38f12ffae4314`이다.
