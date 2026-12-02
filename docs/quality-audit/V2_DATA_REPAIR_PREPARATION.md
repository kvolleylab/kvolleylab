# 품질 감사 v2 — 실제 데이터·표시 결함 복구 준비

작성일: 2026-11-30. 상태: **원인 확인 / 복구 설계 / 운영 코드·원본 미변경**.

이 문서는 감사 시스템 자체의 복구와, 복구된 검사에서 발견한 운영 데이터·표시 결함을 구분한다. 아래 제안은 구현·운영 승인을 대신하지 않는다. 선수 MASTER, 공식 공시 원본, 역사 기록, Supabase 및 회원 자료는 이번 작업에서 변경하지 않았다. 기존 자동 게시기를 임의로 수정하거나 실행하지 않는다.

## 1. 조사 기준과 확인한 결과

- 운영 main 기준: `b0f42c06c6911174d9833ed8c3ca9a1d088786b5`.
- 감사 PR #451 조사 시작 head: `b482f5d` — 후속 테스트 수정은 이 버전 위의 미병합 작업이다. 최종 구현 SHA와 실제 Actions는 PR 및 `V2_VALIDATION.md`를 따른다.
- 이름 정정 전/후의 역사 기준: `8c4327c9669f2c251be16c8d0fe596168159bf6b` → `9e91dade1efa8086627c345e76c7151a2ee7f087`(#157).
- 252명 명단에 프로 Player ID를 연결한 역사 기준: `41210ae334c100eaa59018c24f010e5f80fd9ba7`(#286).
- 승인된 신인 브리지·문맥별 충돌 보호: `be7d39dee62abb8b02cb510930757a7e0a0bfb64`(#355).
- 승인된 공통 프로필·회원 화면: `a1de2a4f9fee48e01faeea2cd4660fd3604a2542`(#442).

복구한 세 Node 검사 파일의 로컬 결과는 **33개: PASS 28 / FAIL 5 / skip 0 / cancel 0**이다. 통상적인 테스트 종료 코드 1이며 Runner 중단이나 하네스 오류로 취급하지 않는다. 다섯 실패는 다음 세 원인으로 묶인다.

| 원인 | 현재 실패 조건 | 영향 검사 |
|---|---|---|
| 기존 DOB가 신인 프로 overlay에서 공란이 됨 | `KVL-P-001527`의 기존 `birthDate` 보존 실패; 유효 드래프트 연결 105→104; 남자 검토 필요 1→2 | `player-integration.test.mjs` 3개 |
| 검수된 포지션 변경이 과거 등록 값으로 퇴행 | `KVL-P-001629`, 공시157686의 MB 대신 과거155577의 OH | `vleague-rosters.test.cjs` 1개 |
| 여러 원장의 동일 ID에 상이한 신원 필드 존재 | 엄격한 원장 통합 검사에서 27개 차이 | `vleague-rosters.test.cjs` 1개 |

27개 차이는 **서로 다른 프로·대표팀 선수 26개 충돌**과 **기존 검수 이름 별칭 1개(`KVL-P-000009`)**를 합친 수다. 27명을 모두 서로 다른 사람이라고 판정한 것이 아니다. 어느 경우도 현재 전역 무충돌 검사의 PASS로 바꾸지 않았다.

근거는 저장소 코드·공개 원장·역사 commit 및 로컬 실행이다. 공식 사이트/Google Drive 원본을 이번 문서 작성 중 새로 재수집·재검증한 것으로 표시하지 않는다. 외부 최신 근거 및 운영 계정 확인이 필요한 부분은 별도 검증이다.

## 2. DOB 손실 — 원본을 수정하지 않는 코드 복구 후보

### 확인된 경로

1. `data/national/player_id_links_v1.json`에는 대상 ID의 검수된 전체 DOB가 있다. `data/draft-applicants/2026-27/player-links.json`은 같은 ID에 `matched`, `profile_verified=true`인 기존 신청자 연결을 보존한다.
2. `data/kovo/official-notices/2026-27/draft_registration_bridge.json`의 대상은 등록 사건 `158550-02`와 공시158550에 연결돼 있다. 프로 profile overlay의 DOB는 비어 있다.
3. `assets/js/player-search-v2.js::loadCatalog()`는 `orig=groups.flat()`만 `activeProfiles()`에 넘긴다. 대표팀 연결 전용 레코드는 이 배열에 없고, national fallback은 overlay를 적용한 뒤에 생성한다.
4. `assets/js/kvl-vleague-draft-bridge-v1.js::activeProfiles()`는 `existing`에 있던 DOB만 보존한다. 대상의 원래 national-only 레코드는 입력에 없으므로 보존 분기에 도달하지 않는다.
5. 생성된 프로 레코드가 같은 ID를 선점하므로 뒤의 national fallback이 제외된다. 검색 코드가 프로 선수에게 national alias를 적용하지 않는 보호 장치도 그대로 작동하여 DOB를 되살리지 않는다.
6. `assets/js/player-detail-v2.js`도 `masterPlayers`에 신인 overlay를 먼저 적용하고 national fallback을 나중에 만드는 동일 순서를 가진다. 이 경로는 수정 후보에 포함하되 상세 화면의 실제 개선 완료는 별도로 검증해야 한다.
7. `assets/js/draft-history-v1.mjs::validateAgainstCatalog()`는 DOB가 없는 프로필을 검토 필요로 되돌린다. 이것은 올바른 차단이며 완화할 대상이 아니다.

### 수정 후보와 보호 조건

| 구분 | 파일 | 제안 |
|---|---|---|
| 공통 표시 로직 | `assets/js/kvl-vleague-draft-bridge-v1.js` | 검수된 national-only 기존 신원도 제한적으로 전달받아, 원래 존재하던 DOB와 출처만 overlay의 공란에 보존하는 순수 함수 경로 검토 |
| 호출부 | `assets/js/player-search-v2.js`, `assets/js/player-detail-v2.js` | 검색과 상세가 같은 신원 보존 함수를 사용하도록 입력 순서/명시적 인자를 정리 |
| 회귀 | `tests/vleague-roster-profile-integration.test.cjs`, `tests/player-integration.test.mjs`, 관련 profile Chromium QA | 정상 사례와 잘못된 ID·이름·성별·출생연도·공시·소속·중복 사례 검증 |
| 읽기 전용 근거 | national ID links, draft links/bridge, 남녀 `rosters.json` | 원본 바이트·Player ID·회원 참조 변경 없이 사용 |

이름만으로 national 원장의 DOB를 프로 선수에게 복사해서는 안 된다. 검수된 신청자→Player ID 연결, 같은 이름·성별·출생연도, 현재 구단·번호·등록 공시의 유일한 일치가 필요하다. 기존 DOB가 둘 다 존재하면서 충돌하면 연결을 보류한다. 26개 충돌 ID에는 이 보완을 적용하지 않는다. 기존 프로 MASTER 값이 있는 경우를 national 값으로 덮어쓰지 않는다. 미확인 DOB 생성, 생년을 임의 날짜로 확장, 신청 기록 수정은 금지한다.

**코드만으로 가능한 범위:** 원본에 이미 검수된 값을 인메모리 표시 모델에서 보존하는 복구는 검토 가능하다. 이번 PR에서는 구현하지 않았다. 실제 복구 시 공용 JS와 HTML cache 참조 변경 여부까지 별도 기능 PR에서 검토한다. MASTER·bridge 원본을 테스트가 통과하도록 편집하는 방식은 필요하지도, 허용되지도 않는다.

**합격 기준:** 대상의 기존 DOB·ID·출처·과거 소속 보존, 원본 전체 해시 불변, 검색/상세/팀 경로의 동일 결과, 전체 catalog ID 집합·유일성 유지, 기존 105개 연결/남자53개/검토 필요1개 회복. 여자부 취소1건은 기존 독립 overlay 그대로 보존한다. 동일하지 않은 신원과 26개 충돌 ID의 연결 차단, 비인증 개인 기록 쓰기 차단, PC1440/모바일390·360 검증도 통과해야 한다. 다른 두 원인이 남아 있으면 전체 감사는 계속 BLOCKED이다.

## 3. 포지션 퇴행 — 공시 해석과 게시 방어를 함께 복구

### 확인된 근거

- 원래 승인된 생성기 `scripts/build-vleague-rosters-2026-27.py`는 공시157686의 OH→MB 변경을 명시적으로 검증하고 적용한다. #189 및 위 #286 역사 snapshot 모두 MB와 `lastChangeSource=/157686`을 가진다.
- 퇴행을 처음 확인한 저장소 commit은 `4e708823222e33bbc13c0f8035d1895e609ea478`이다. 현재 남자 명단은 OH와 과거 등록 공시155577을 가진다.
- 현재 `index.json`과 `change_events.csv`의 사건 `157686-01`은 high confidence `position_change`, `previous_position=아웃사이드히터`, `new_position=미들블로커`다. 이벤트 이름에 등록 구분 괄호가 있고 기준 명단의 이름과 문자열이 다르다.
- `scripts/kovo_verify_roster_contracts.py::normal()`은 공백·대소문자만 정리한다. `project()`의 대상 검색은 `(gender, team, normal(name))`로 수행되어 이 사건이 `change_target_not_found`로 보류된다. `roster_review_queue.json`이 그 보류를 기록한다.
- `scripts/kovo_team_roster_publish.py::updated_player()`는 projection의 position/source를 현재 검수값 위에 적용한다. 현재 `review-hold` 보호는 projection과 매치하지 못한 기존 행에 적용되므로, 이처럼 매치된 행의 특정 필드 퇴행을 막지 못했다.

### 수정 후보와 승인 경계

| 구분 | 파일 | 필요한 작업 |
|---|---|---|
| 사건 해석 | `scripts/kovo_verify_roster_contracts.py` | `position_change`에 한정한 검수 가능한 등록 구분 alias 연결. 기존 성별·팀·유일성·이전 포지션·공식 사건/근거를 함께 확인 |
| 게시 방어 | `scripts/kovo_team_roster_publish.py` | 보류된 최신 사건 또는 더 최신의 검수된 필드 출처가 있을 때 과거 projection으로 해당 필드/출처를 되돌리지 않도록 방어 |
| 회귀 | `tests/test_kovo_verify_roster_contracts.py`, `tests/test_kovo_team_roster_publish.py`, `tests/vleague-rosters.test.cjs` | 실제 사건의 복사본과 합성 모호성/순서 역전/재실행 테스트 |
| 재생성 후보 산출물 | `data/kovo/official-notices/2026-27/roster_projection.json`, `roster_review_queue.json`, 남자 `rosters.json` | 승인 후 결정론적 재생성 결과를 검토할 파일. 현재 원본에서 직접 고치지 않음 |

모든 괄호를 무조건 제거하는 전역 이름 정규화는 금지한다. 다른 선수·다른 팀·중복 후보를 합칠 위험이 있다. 사건에는 확인된 번호가 없으므로 번호 일치를 확보했다고 주장하지 않는다. `effective_date_basis=notice_date_fallback`은 공시일 기반 처리임을 뜻하며 실제 효력일 확인으로 승격하지 않는다. 현재의 제한된 trainee 등록 전환 로직을 일반 포지션 변경에 무검증 확장하지 않는다.

**운영 쓰기 없이 가능한 범위:** 기존 index/이벤트/현재 명단을 임시 디렉터리로 복사해 순수 `project()`와 게시 계획 함수를 실행하고 예상 diff를 만드는 코드 검증은 가능하다. 자동화 스크립트·일정 변경, 실제 명단 게시, 원본 재생성 파일 반영은 현재 작업에서 수행하지 않는다. 이는 감사 하네스 수정이 아닌 기존 운영 자동화 변경이므로 별도 명시적 범위와 운영 승인이 필요하다.

**합격 기준:** 해당 사건이 정확히 한 선수에게 적용되고 MB·157686 출처가 유지되어 기존 실패 검사가 PASS할 것. 14팀 모든 행·ID·이름·DOB·국적·신장·정규리그 경기·기존 해지/검토보존 처리를 보존할 것. 모호한 이름, 다른 성별/팀, 둘 이상의 후보, 이전 포지션 불일치, 근거 누락, 과거 사건 재입력은 보류 또는 게시 차단할 것. 재생성을 반복해도 차이가 없어야 하고, 다음 정상 갱신에서도 MB가 OH로 돌아가지 않아야 한다. 실제 공개 JSON 검증은 승인된 게시 이후 별도 단계다.

## 4. 전역 ID 충돌 — 코드만으로 무충돌 PASS를 만들 수 없음

`tests/vleague-rosters.test.cjs`는 national links → 대학 MASTER → 학교 MASTER → 프로 MASTER 순서로 동일 ID의 이름/DOB를 엄격히 비교한다. 현재 결과는 27개 차이다. `KVL-P-001620`~`KVL-P-001645`의 서로 다른 사람 26개는 #355의 문맥별 보호 대상이며 영구 ID 이관은 Issue #334로 남아 있다. `KVL-P-000009`는 같은 ID의 검수된 이름 별칭 사례로 별도 분류해야 한다.

읽기 전용으로 검토할 파일:

- `data/national/player_id_links_v1.json`
- `data/master/player_master_229_v2.json`, `player_master_school_v1.json`, `player_master_pro_vleague_2026_27_v1.json`
- `assets/js/player-id-collision-quarantine-v1.js`, `player-canonical-identity-v1.js`, `player-search-v2.js`, `player-detail-v2.js`
- 프로필·드래프트·대표팀 이력·비교함·회원 메모에서 Player ID를 소비하는 코드와 기존 #334 이관 기록

현재의 `scope=pro|national` 선택과 개인 메모/비교/즐겨찾기 연결 보류는 피해 방지 장치다. 이것을 전역 원장의 무충돌과 동일하게 취급하지 않는다. 26개 또는 별칭1개를 예외 목록에 넣어 `conflicts=[]` 검사를 PASS시키지 않는다.

**후속 준비 순서:** 26건의 서로 다른 신원과 별칭1건을 분리한 검수표 → 원본 출처 및 영구 ID 발급 이력 확인 → 모든 참조의 읽기 전용 영향 조사 → 새 원장/이관 버전·이전 ID 접근·역사 출처·되돌림 설계 → 사용자 범위 승인. 회원 자료는 조회 권한·최소 범위 승인부터 필요하며 공개 산출물에는 행·개인 메모·토큰을 포함하지 않는다. 자동으로 회원 참조를 바꾸거나 이전 ID를 삭제·재사용하지 않는다.

현재 사용자는 MASTER/raw/history 변경을 명시적으로 보호했다. 따라서 이 문서에는 실행 가능한 원장 수정이나 ID 재발급 지시를 포함하지 않는다. 코드만 수정해서 현행 원장 비교의 무충돌 PASS를 달성하는 것은 불가능하다. 향후 별도 승인된 이관이 원장 계약을 바꾸는 경우에도 역사 원본은 유지하고, 신규 계약·이관 검증을 명시적으로 검토해야 한다. 과거 검사 기준을 조용히 바꾸는 방식은 허용되지 않는다.

**합격 기준:** 별도 승인된 canonical 계약의 ID 유일성, 서로 다른 사람의 이력/회원 자료 비혼합, 모든 기존 경로·프로필·신청자·명단 참조의 보존, 잘못된 재사용 0, 미검수 자동 연결 0, 원본/역사/회원 보호 및 되돌림 검증. 승인 또는 검수되지 않은 차이는 FAIL/NOT VERIFIED로 남긴다.

## 5. 역사 검사 전환에 대한 범위 검토

다음은 테스트 수정 전후의 의미 대응이다. historical PASS와 current PASS를 합쳐 현재 결함이 없는 것으로 해석하지 않는다.

| 기존 조건 | 역사 검사에서 보존한 범위 | 현재 별도 검증 |
|---|---|---|
| 1842명·원래 renderer·전체 normalized 필드 동일 | 검수된 이름 정정 release의 코드/데이터와 원래 renderer를 사용해 동일 필드·ID 수·105개 연결 검사 | 역사 ID와 승인 프로 MASTER ID의 정확한 합집합, 중복/삭제/임의 추가 금지, 기존 신원 필드 보존. DOB 손실은 실제 FAIL |
| 이름6개 외 필드/원본/신청자 연결 불변 | 8c4327c→9e91dade의 원본 필드 전체 비교, 6개 ID와 99+6/12 유지 | 현재 원본 필드 검사 유지. 현재 학교/프로 전환은 검증된 등록·현재 명단으로 판단하고 기존 대학 이력 보존 확인 |
| 변경 허용 파일 밖 전체 바이트 동일 | 당시 `before.json` 전체 목록을 당시 release의 **바이너리 바이트**로 SHA-256 대조 | 현재 모든 파일을 10월 상태로 동결하는 의미로 사용하지 않음. 현재 원본6개+프로 MASTER 불변, 공통 감사의 구조/보안/데이터/export 검사와 현재 기능 회귀를 별도 수행 |
| 대학 학교·학년 필터7명, modal/profile URL | 역사7명·iframe·URL·학년/레이아웃 보존 | 검수된 등록1명만 현재 프로 전환으로 제외; 현재 선택된 ID 집합·공통 modal·canonical URL을 대조 |
| 252명·구단별 수·외국28·DOB보류6·ID252 | 41210ae3의 전체14팀과 필드/출처/ID/경기 검사 그대로 | projection289명+근거 있는 검토보존1명, 현재14팀 module 원본 보존, 미연결39명 신원 미추정, 명시적 해지 근거. 숫자를 현재 출력값으로 단순 교체하지 않음 |
| 포지션 MB·원장 무충돌 | 역사 MB 확인 | 현재 MB 퇴행과 전역27개 차이 모두 FAIL 유지 |
| 비회원 prototype 차단 | 당시 UI의 저장 불가·가짜계정 차단 그대로 | 현재 익명 세션에서 가짜계정/사적 데이터 미노출 및 메모·관심선수 쓰기 요청 부재. 실제 Supabase/RLS 확인을 주장하지 않음 |
| VM 모듈 연결 | 검사 코드·데이터 범위 변경 없음 | query는 캐시 정체성에 유지하고 파일 읽기는 pathname으로 분리. 외부 모듈/경로 이탈 차단 합성검사 추가 |

**검토 결론:** 당시 변경의 불변성 조건과 현재 기능/데이터 검사를 분리했으며, 확인된 현재 결함을 역사 PASS로 덮지 않았다. 세 파일의 필수 실행은 유지하고 기존 25개 case에서 33개 case로 확대했다. 다만 “HEAD의 모든 파일이 10월 이후 한 바이트도 바뀌지 않았다”는 주장은 하지 않는다. 승인된 후속 기능·자동 갱신을 포함하는 현재 저장소에 그 주장을 적용할 수 없으며, 현재 변경의 적합성은 최신 base·공통 감사·독립 기능 회귀로 판단한다. 이 범위 구분과 남은 FAIL은 PR 검토에서 함께 확인해야 한다.

## 6. 재현·증거·승인 순서

테스트 명령(격리 checkout, 고정된 jsdom 의존성 경로):

```bash
KVL_JSDOM_PATH=/path/to/audit-deps/node_modules/jsdom \
node --experimental-vm-modules --test --test-reporter=tap \
  tests/player-integration.test.mjs \
  tests/player-reviewed-identities.test.mjs \
  tests/vleague-rosters.test.cjs
```

로컬 TAP `player-audit-restored-final.tap`는 이번 조사 당시 33/28/5를 기록한다. 로컬 실행을 실제 GitHub Actions의 증거로 대신하지 않으며 최종 Actions의 동일 SHA 산출물과 통합 보고서를 별도로 확인한다. 감사에 보존하는 실패 식별자는 TAP 번호·검사 ID이며 원본 선수 행·DOB·회원 데이터는 산출물에 넣지 않는다.

조사 입력의 SHA-256(후속 main 자동 갱신 시 다시 확인):

| 파일 | SHA-256 |
|---|---|
| `data/national/player_id_links_v1.json` | `716d6fcd2e5cc9b9916a922a657d0fa9560b60f7b456b724da7f19761a3ec8e3` |
| `data/kovo/official-notices/2026-27/draft_registration_bridge.json` | `00174e9b007701e6aed2a09ec9ba2e63a9b6584551c5911d610a12513a78e84b` |
| `data/kovo/official-notices/2026-27/index.json` | `85ec0b27dc62669f1867efde5f94367ba1e7558657dfb56a9fae6e2ec8de11be` |
| `data/kovo/official-notices/2026-27/roster_projection.json` | `e67d21c2ab3ece7c09c08ba81a9fc5d48af5b602f9af0e56b1480012740aa59d` |
| `data/kovo/official-notices/2026-27/roster_review_queue.json` | `0da36dc580d4c8864687d24373fc80957af6804cd112568657869efb36ad89b4` |
| `data/competitions/v-league-men-2026-27/rosters.json` | `8fce9fbd2ae0fd1df5442f6cafee7399c2e58e2ad63318741373f0d79f9b0893` |
| `data/master/player_master_pro_vleague_2026_27_v1.json` | `d9134311c88dfc20f2b05353614f90e8f6dafa66521e51309e8a9de561ee73f4` |

후속 작업은 DOB 표시 보존 코드, 공시/게시기 복구, 원장 이관을 각각 별도 범위로 진행한다. 먼저 격리 fixture와 실패·모호성 검증 및 실제 Actions 증거를 준비한다. 변경의 성격에 맞는 운영 승인 전에는 main 병합·홈페이지 배포·공시 자동화 수정·원장/회원 쓰기를 실행하지 않는다. 복구 PR 하나가 통과해도 남은 감사 FAIL/NOT VERIFIED가 있으면 운영 배포는 계속 차단한다.
