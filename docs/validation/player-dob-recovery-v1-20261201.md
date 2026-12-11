# 대표팀 연결 전용 선수의 기존 DOB 보존 복구

2026-12-01. 상태: **격리 개발 / 로컬 회귀 검증 완료 / 운영 미반영**.

## 기준과 범위

- 검증 기준 commit: `d83a5911e522f4377af4d91ac85fcfa8b2d4d44b`.
- 독립 개발 branch: `fix/audit-dob-recovery-20261201`.
- 이 기록의 로컬 실행은 위 기준 위의 미커밋 기능 diff를 대상으로 한다. 최종 commit과 실제 Actions 결과는 통합 PR에서 별도로 연결한다.
- 선수 MASTER, 대표팀 연결 원장, 신청자/등록 원본, 경기·역사 데이터 및 회원 자료는 변경하지 않는다.
- #445·#446·#449의 기능 코드/원본 branch, 운영 main·Pages·Supabase·기존 자동화는 변경하거나 실행하지 않는다.

## 확인된 원인과 수정

`KVL-P-001527`은 기존 검색/상세의 MASTER 배열에는 없고, 검수된 대표팀 연결 원장에만 완전 DOB가 있다. 기존 로더는 대표팀 fallback을 만들기 전에 프로 등록 overlay를 적용했다. 빈 DOB를 가진 프로 overlay가 ID를 선점하여 원래 대표팀 fallback이 제외되었다. 원본 DOB가 삭제된 문제가 아니라 표시 모델의 입력 순서와 보존 근거 누락이다.

`activeProfiles()`에 선택적인 검수 근거 인자를 추가했다. 해당 ID가 기존 MASTER에 없고 대표팀 연결에는 있을 때만 다음 조건을 모두 만족해야 프로 overlay에 기존 DOB를 보존한다.

1. 대표팀 ID, 공식 신청자 ID 및 `matched`/`profile_verified=true`인 검수 연결이 각각 유일하다.
2. 기존 이름, 신청자 이름, 프로 profile/등록 이름이 일치하며 성별과 출생연도가 일치한다. 현재 남자 대표팀 fallback 계약에만 적용하고 여자 신원을 추정하지 않는다.
3. 신청자가 기존 2026-27 KOVO 공식 출처의 `PUBLIC`/`VERIFIED`/`confirmed` 기록이며, 연결 근거가 해당 공식 출처의 `name_birth_date` 검수다.
4. 완전 DOB가 실제 달력 날짜이며, 이미 존재하는 profile/현재 명단의 DOB와 충돌하지 않는다. 생년을 임의 월일로 확대하지 않는다.
5. 현재 구단·번호·이름·등록공시의 단일 대응, profile 구단·번호·출처, 등록공시 ID/사건 형식이 일치한다.
6. 고정된 26개 프로/대표팀 충돌 ID는 연결 대상에서 제외한다. 기존 전역 무충돌 검사를 PASS로 바꾸지 않는다.

검수 근거가 없거나 불일치하면 해당 프로 overlay를 적용하지 않아 기존 대표팀 fallback을 유지한다. 기존 MASTER가 이미 가진 DOB를 대표팀 값으로 덮어쓰지 않는다. `nationalFallbackCanonical` 전체를 이전 소속으로 넣지 않고 DOB와 출처만 보존하므로 가상의 대표팀 재적 이력을 만들지 않는다.

검색·상세는 동일 helper와 검수 입력을 사용한다. Team Finder는 기존 공통 검색 catalog를 통해 같은 보존 결과를 소비한다. `source_ids`에 기존 대표팀 연결 출처를 유지하고 `source_ref.identity_preservation`에 사용한 공개 입력 경로·신청자 ID·검수 규칙만 기록한다.

## 변경 파일

| 분류 | 파일 | 변경 |
|---|---|---|
| 표시 모델 | `assets/js/kvl-vleague-draft-bridge-v1.js` | 제한된 DOB/출처 보존, 불일치·중복·26개 충돌 거절, 검수 입력 읽기 |
| 호출부 | `assets/js/player-search-v2.js`, `assets/js/player-detail-v2.js` | 공통 helper에 기존 대표팀 원장과 검수 근거 전달 |
| cache 참조 | `players.html`, `player.html`, `teams.html`, `draft-hub.html`, `admin-player-workspace.html`, `competition-engine.html` | 변경된 JS의 query version만 갱신. 화면 구조·기능·인증·스타일 변경 없음 |
| 단위 회귀 | `tests/player-dob-recovery.test.cjs` | 정상·부정·원본 불변 검증 |
| 소비 경로 회귀 | `tests/player-integration.test.mjs` | 기존 검사/기대값 유지, 실제 검색/상세 및 근거 부재 fallback 3개 추가 |
| Chromium | `tests/player-dob-recovery-browser-v1.cjs` | PC1440·모바일390/360, 검색/상세/팀 및 충돌 문맥 검사 |

추가 읽기는 `applicants.json`과 `player-links.json` 두 개의 공개 검수 입력이다. 페이지 내 Promise를 공유하고 실패를 영구 cache하지 않는다. 기존 bounded reader를 재사용하여 각 요청은 최대 6초·2회이며 병렬 처리한다. 개인정보/MASTER 쓰기, 임의 ID 발급, 새 운영 자동화는 없다.

## 로컬 검증

최종 코드의 관련 Node 5개 파일을 `--test-concurrency=1`로 실행했다. **85/85 PASS**, FAIL·cancel·skip·todo 모두 0, 실행 시간 27.227초다.

| 검사 파일 | 결과 |
|---|---:|
| `player-dob-recovery.test.cjs` | 47/47 PASS |
| `player-integration.test.mjs` | 21/21 PASS |
| `player-national-pro-identity-collision.test.mjs` | 2/2 PASS |
| `player-reviewed-identities.test.mjs` | 7/7 PASS |
| `vleague-roster-profile-integration.test.cjs` | 8/8 PASS |

기존 integration의 DOB 손실 관련 3개 실패는 수정된 실제 로더로 해소했다. 원래 역사 1,842명, 현행 catalog의 정확한 ID 집합/중복 금지, 기존 신원 보존, 전체 유효 연결 105개, 남자 연결 53개/검토 필요 1개 및 여자 취소 처리의 기대값을 낮추지 않았다.

추가 부정 사례는 중복 ID/신청자/연결/현행 등록, 이름·성별·생년·DOB·구단·등번호·공시 불일치, 미검수/비공개/철회 신청자, 근거 누락/손상, 연도만 있는 날짜/존재하지 않는 날짜, 26개 충돌 ID 전부를 포함한다. 각 경우 원본 객체도 불변이다. 실제 검색과 상세의 근거 파일 부재에서도 기존 DOB가 있는 대표팀 fallback이 유지되는 것을 검증했다.

Node 실행은 원본 stdout/stderr를 산출물로 보존하지 않고 개수·종료 코드·실행 시간·SHA-256만 남겼다. stdout SHA-256은 `462e6db6e3f32ab727e7544f627e1a9f2a61419232d16afcc1f25f337a085ae7`다.

Chromium 1440·390·360px에서 검색 대화상자, 단독 상세, OKF 팀 상세, 충돌 ID의 선택 화면과 pro/national 문맥을 각각 검사하여 **18/18 PASS**했다. 전체 목록을 읽는 6개 화면에서 원본의 독립 ID 합집합 2,013개와 실제 catalog ID 집합이 정확히 일치하며 중복이 없다. 각 화면에서 학교 압축 입력 4개를 모두 읽었고 가로 넘침 0이다.

초기 브라우저 하네스가 `.b64` 입력을 차단해 학교 목록이 줄어든 문제를 발견하여 정상 로컬 입력을 허용하고 정확한 ID 집합/입력 완결성 검사를 추가했다. 축소된 catalog의 화면 성공을 최종 검증으로 사용하지 않았다. 마지막 코드의 유일성 보강 이후 Node와 Chromium을 다시 실행한 결과만 최종 수치로 기록한다.

브라우저는 운영 도메인 모양의 URL 요청을 모두 로컬 checkout 바이트로만 응답했다. 로컬 GET 1,301회, 외부 GET 18회 차단, 비GET·beacon·WebSocket·사적 쓰기 시도·로컬 누락·페이지 오류 모두 0이다. 36회 읽기 기능 호출은 메모리 인증 stub에서만 처리했으며 운영 회원 자료를 조회하지 않았다. 스크린샷·선수명·DOB 원문·오류 stack은 보존하지 않고 공개 ID·숫자·boolean만 보고한다.

[기계 판독 검증 기록](player-dob-recovery-v1-20261201.json)에 구현/검사 SHA-256과 위 Node·Chromium 증거를 함께 보존했다. 이 로컬 성공은 실제 GitHub Actions, 운영 홈페이지 또는 실계정 저장 성공을 대신하지 않는다.

## 원본 불변과 남은 경계

작업 tree의 tracked `data/` **412개 파일 전부**를 기준 Git blob과 비교하여 변경 0을 확인했다. 기준 data tree는 `7635c8b48bdc6f934537514f16c194aab74d035f`다. 정렬된 파일 경로/SHA-256 목록의 digest는 `933c72ae7da9dba02295f73bc7bab80dee862299696b62705f116bdd26d8e29f`다. 해당 원본 행·DOB·회원 자료를 이 보고서에 복사하지 않는다.

이번 복구는 저장소의 기존 검수 근거 보존이며 새로운 공식 개인정보를 추가 수집한 것이 아니다. Google Drive MASTER의 독립 최신 재대조, 실제 Supabase/RLS/회원 레코드 검증, 운영 홈페이지 검증 및 실제 Actions 실행은 이 로컬 기능 작업에서 **NOT VERIFIED**다. 브라우저의 격리 인증 stub은 실계정 검증으로 사용하지 않는다.

나머지 ID 충돌/공개 등급/원본 JSON/배포 강제 차단 등의 공통 감사 결함을 해소하거나 면제하지 않는다. 이 기능 회귀가 통과해도 전체 감사는 각 필수 검사 결과를 독립적으로 판단한다. 필수 FAIL·NOT VERIFIED·NOT RUN이 남으면 운영 병합·배포를 허용하지 않는다.

## 복구와 후속 절차

최종 기능 diff를 독립 검토하고 실제 Actions 및 전체 감사 증거를 연결한 뒤 별도 운영 승인을 받는다. 운영 반영 전에는 이 기능 diff를 폐기하거나 후속 commit을 revert할 수 있다. 데이터 원본을 이전 시즌으로 덮어쓰거나 MASTER·회원 참조를 되돌리는 절차는 필요하지 않으며 허용하지 않는다. 운영 반영 후 복구가 필요하면 같은 기능 commit과 cache 참조를 함께 revert하고 검색·상세·팀 회귀 및 전체 감사를 다시 수행한다.
