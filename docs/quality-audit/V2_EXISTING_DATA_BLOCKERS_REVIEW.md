# 기존 데이터 차단 항목의 증거 재검토 · 2026-11-30

검토 기준: audit PR #451의 `b482f5d86c47694687a837af22214031b6b6ae03` 및 해당 작업 공간의 검수 어댑터 변경. 이 문서는 전체 감사 PASS나 운영 반영 승인을 뜻하지 않는다. 원본 선수·경기·MASTER·Supabase 데이터는 수정하지 않았다.

## 1. 공개 등급 누락: 기존 승인만 재사용

전체 42,806 JSON 객체를 계속 검사하며, 명시적 access_level 없는 선수 관련 객체 5,700개/82개 파일을 모두 계수한다. 중복 참조·스키마 예시도 포함되어 있어 고유 선수 수가 아니다. 기존 파일 단위 PUBLIC/VERIFIED 검수 중 고정된 기존 승인 계약의 SHA-256·출처 ID·검수일·근거 경로·근거 문서 SHA-256이 모두 일치하는 9개 파일/614개 객체만 기존 승인을 재사용한다. 나머지 **73개 파일/5,086개 객체는 NOT VERIFIED**다. 명시적 비공개·검수 전 상태·인증정보 검사는 파일 승인보다 먼저 적용한다. 신규 공개 export의 필수 메타데이터 기준은 바꾸지 않는다. 새로운 manifest 자기 선언은 승인으로 인정하지 않으며, 신규 승인 또는 근거 문서 변경에는 별도 검수와 고정 계약 갱신이 필요하다.

누락된 bridge 근거 경로는 `scripts/quality_audit/public-review-manifest.json`에서만 정정했다. 데이터 SHA·PUBLIC·VERIFIED·검수일·출처 목록은 불변이다.

- 기존 경로 `docs/validation/kovo-draft-roster-automation-20261114.md`는 미병합 PR #332 브랜치에만 존재했다. 기존 경로는 `evidence_history`에 남겼다.
- [PR #355 병합 commit](https://github.com/kvolleylab/kvolleylab/commit/be7d39dee62abb8b02cb510930757a7e0a0bfb64)의 승인 원장에 현재 bridge와 같은 SHA `00174e9b007701e6aed2a09ec9ba2e63a9b6584551c5911d610a12513a78e84b`가 있다.
- 대체 근거 `docs/validation/vleague-roster-profile-v2-20261118.md`는 승인된 bridge/education의 JSON SHA-256 원장 보존 및 등록 32명 검증을 명시한다. [운영 검증 문서 commit](https://github.com/kvolleylab/kvolleylab/commit/b3d97b603172120c1f9c8aa02e26e73394ceff81)이 main 이력에 있다.
- 회귀 검사는 기존 승인 hash, unchanged 상태·날짜, 이전 경로·관련 commit 이력, 해당 문장의 존재, 실제 파일 hash 일치를 검증한다. 이 정정은 새로운 공개 승인이 아니다.

### 기존 승인 재사용 집합

| 파일 | 객체 수 | 기존 근거 |
|---|---:|---|
| `data/competitions/vnl-men-2026/data.json` | 284 | `docs/validation/international-current-club-vnl-batch6-v1-20261124.md` |
| `data/drafts/2026-27/men.json` | 42 | `docs/validation/draft-women-20261030.md` |
| `data/drafts/2026-27/women.json` | 34 | `docs/validation/draft-women-draws-20261030.md` |
| `data/kovo/official-notices/2026-27/draft_registration_bridge.json` | 60 | `docs/validation/vleague-roster-profile-v2-20261118.md` |
| `data/player-updates/current_value_pilot.json` | 1 | `docs/validation/player-current-value-20261103.md` |
| `data/player-updates/current_value_verification.json` | 3 | `docs/validation/player-current-value-20261103.md` |
| `data/player-updates/pilot.json` | 1 | `docs/validation/player-master-access-20261102.md` |
| `data/player-updates/pilot_verification.json` | 1 | `docs/validation/player-master-pilot-20261102.md` |
| `data/team-rosters/v-league/profile-enrichment-2026-27-v1.json` | 188 | `docs/validation/vleague-player-profile-enrichment-v1-20261126.json` |

### 잔여 전수 검수 목록

아래 문서는 해당 **파일 경로가 언급된 검토 후보**일 뿐 공개 승인의 증명이 아니다. 미기재는 경로를 정확히 언급하는 기존 docs 문서를 찾지 못했다는 뜻이다. 검수 담당자는 원본 소유권/공개 허용 범위, 해당 버전 hash, 공개 필드 목록, 실제 승인 근거를 대조해야 한다. 기존 manifest가 없는 파일에 일괄 PUBLIC을 부여하지 않는다. MASTER·신원·역사 원본은 각 원장 담당자, 대회 snapshot은 대회 데이터 담당자, seed/schema는 기능 담당자가 검토한다.

| 미검증 파일 | 객체 수 | 기존 문서 후보(승인 아님) |
|---|---:|---|
| `data/changelog/player_corrections_v1.json` | 9 | `docs/PLAYER_NAME_REVIEW_20261024.md` |
| `data/competitions/asian-games-men-2026/rosters.json` | 191 | `docs/validation/international-club-league-vb-v1-20261119.md` |
| `data/competitions/asian-games-women-2026/rosters.json` | 168 | `docs/validation/international-club-league-vb-v1-20261119.md` |
| `data/competitions/kovo-cup-men-2026/rosters.json` | 130 | 정확한 경로 언급 없음 |
| `data/competitions/kovo-cup-women-2026/rosters.json` | 121 | 정확한 경로 언급 없음 |
| `data/competitions/national-sports-festival-men-u18-2026/data.json` | 1 | 정확한 경로 언급 없음 |
| `data/competitions/national-sports-festival-men-university-2026/data.json` | 122 | 정확한 경로 언급 없음 |
| `data/competitions/national-sports-festival-women-general-2026/data.json` | 31 | 정확한 경로 언급 없음 |
| `data/competitions/university-league-men-2026/rosters.json` | 229 | 정확한 경로 언급 없음 |
| `data/competitions/university-league-women-2026/rosters.json` | 75 | 정확한 경로 언급 없음 |
| `data/competitions/v-league-men-2026-27/rosters.json` | 151 | `docs/KVL_TEAM_ROSTER_AUTOMATION_v1.md`<br>`docs/validation/player-effective-date-review-20261102.md` |
| `data/competitions/v-league-women-2026-27/rosters.json` | 139 | `docs/KVL_TEAM_ROSTER_AUTOMATION_v1.md` |
| `data/competitions/west-japan-university-select-2026.json` | 14 | 정확한 경로 언급 없음 |
| `data/domestic/inha_roster_2026.json` | 16 | 정확한 경로 언급 없음 |
| `data/domestic/university-women-roster-delta-2026.json` | 20 | 정확한 경로 언급 없음 |
| `data/domestic_entries_seed_univ_inha_2026_v1.json` | 16 | 정확한 경로 언급 없음 |
| `data/domestic_growth_history.json` | 2 | 정확한 경로 언급 없음 |
| `data/domestic_players.json` | 3 | 정확한 경로 언급 없음 |
| `data/draft-applicants/2026-27/player-links.json` | 117 | 정확한 경로 언급 없음 |
| `data/master/player_link_index_v1.json` | 939 | 정확한 경로 언급 없음 |
| `data/master/player_master.json` | 127 | `docs/DATABASE_STANDARD_v1.md`<br>`docs/PLAYER_STANDARD.md`<br>`docs/validation/kyunghee_player_master_batch_manifest_v1.md` (추가 후보는 inventory) |
| `data/master/player_master_229_v1.json` | 127 | 정확한 경로 언급 없음 |
| `data/master/player_master_229_v2.json` | 229 | `docs/quality-audit/pilot-report.md`<br>`docs/quality-audit/V2_CHECK_MAPPING.md`<br>`docs/quality-audit/final-report.md` (추가 후보는 inventory) |
| `data/master/player_master_international_v1.json` | 221 | `docs/quality-audit/pilot-report.md`<br>`docs/quality-audit/V2_CHECK_MAPPING.md`<br>`docs/quality-audit/final-report.md` (추가 후보는 inventory) |
| `data/master/player_master_pro_vleague_2026_27_v1.json` | 252 | `docs/validation/member-player-team-foundation-v1.md` |
| `data/master/player_master_school_v1.json` | 6 | `docs/quality-audit/pilot-report.md`<br>`docs/quality-audit/V2_CHECK_MAPPING.md`<br>`docs/quality-audit/final-report.md` (추가 후보는 inventory) |
| `data/national/national_team_history_1986_1987.json` | 12 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_1988_1989.json` | 12 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_2000_2001.json` | 3 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_2002_2003.json` | 12 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_2004_2005.json` | 48 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_2006_2007.json` | 42 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_2008_2009.json` | 12 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_2010_2011.json` | 34 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_2012_2013.json` | 24 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_2014_2015.json` | 36 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_2016_2017.json` | 36 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_2018_2019.json` | 36 | 정확한 경로 언급 없음 |
| `data/national/national_team_history_v1.json` | 48 | 정확한 경로 언급 없음 |
| `data/national/national_team_research_1977_1985_volleybox.json` | 2 | 정확한 경로 언급 없음 |
| `data/national/national_team_research_2012_u18.json` | 9 | 정확한 경로 언급 없음 |
| `data/national/national_team_roster_2010_u18.json` | 12 | 정확한 경로 언급 없음 |
| `data/national/national_team_roster_2012_u20.json` | 12 | 정확한 경로 언급 없음 |
| `data/national/national_team_roster_2014_u18.json` | 12 | 정확한 경로 언급 없음 |
| `data/national/national_team_roster_2019_u19.json` | 12 | 정확한 경로 언급 없음 |
| `data/national/national_team_world_u23_2015.json` | 12 | 정확한 경로 언급 없음 |
| `data/national/player_id_links_v1.json` | 158 | `docs/validation/KOVO_VLEAGUE_2026_27_ROSTER_CONTRACT_QA.md`<br>`docs/validation/KOVO_VLEAGUE_2026_27_STAFF_ID_QA_20261016_AFTERNOON.md`<br>`docs/validation/KOVO_VLEAGUE_2026_27_FINAL_QA_CONTINUATION_20261016_NIGHT.md` (추가 후보는 inventory) |
| `data/player_master.json` | 3 | 정확한 경로 언급 없음 |
| `data/player_master_sample.json` | 2 | 정확한 경로 언급 없음 |
| `data/player_master_seed_domestic_univ_inha_2026_v1.json` | 16 | 정확한 경로 언급 없음 |
| `data/player_master_template.json` | 1 | 정확한 경로 언급 없음 |
| `data/sample/player_master_sample.json` | 2 | 정확한 경로 언급 없음 |
| `data/schema/player_master_schema_v1.json` | 1 | 정확한 경로 언급 없음 |
| `data/schema/player_master_schema_v3.json` | 2 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_chosun_2026_v1.json` | 14 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_chungnam_2026_v1.json` | 15 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_gyeongsang_2026_v1.json` | 13 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_hanyang_2026_v1.json` | 17 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_honam_2026_v1.json` | 10 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_hongik_2026_v1.json` | 16 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_joongbu_2026_v1.json` | 22 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_kyonggi_2026_v1.json` | 18 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_kyunghee_2026_v1.json` | 15 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_kyungil_2026_v1.json` | 17 | `docs/validation/kyungil_player_batch_validation_v1.md` |
| `data/seed/player_master_registration_batch_mokpo_2026_v1.json` | 14 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_myongji_2026_v1.json` | 15 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_skku_2026_v1.json` | 16 | 정확한 경로 언급 없음 |
| `data/seed/player_master_registration_batch_univ_2026_v1.json` | 207 | `docs/validation/2026_university_player_master_batch_trigger_v2.md`<br>`docs/validation/2026_university_player_master_batch_run_request_v1.md`<br>`docs/validation/skku_player_master_registration_review_v1.md` |
| `data/seed/player_master_registration_batch_woosuk_2026_v1.json` | 11 | 정확한 경로 언급 없음 |
| `data/seed/player_master_seed_domestic_univ_skku_2026_v1.json` | 16 | 정확한 경로 언급 없음 |
| `data/timeline/player_timeline_v1.json` | 450 | 정확한 경로 언급 없음 |
| `data/vnl/v25_argentina_belgium.json` | 34 | 정확한 경로 언급 없음 |
| `data/vnl/v25_usa_iran_slovenia_germany_serbia_turkiye.json` | 99 | 정확한 경로 언급 없음 |

## 2. 공시 후보: 원문과 게시 상태를 분리

2026-11-30 05:29 UTC에 공식 KOVO 공개 API의 10개 원문을 읽기 전용 조회했다. 아래 HTML body SHA-256은 모두 기존 `index.json`의 html_sha256과 일치한다. 원문 본문·금액·인증정보는 저장소에 보존하지 않는다. 전역일은 원문에 명시된 날짜이며 현재 선수등록 전체 효력이나 경기 엔트리를 자동 확정하는 기준으로 확대하지 않는다.

대조한 현재 로컬 남자 roster SHA-256: `8fce9fbd2ae0fd1df5442f6cafee7399c2e58e2ad63318741373f0d79f9b0893`. 기존 검수기록 `data/sources/v-league-2026-27/roster-audit.json` SHA-256: `e85e2e89617dde2a023a30ecfb7086b251ded6eaaf0e00b689cf10a5ba2f6f17`. 이름·팀 후보 대조만으로 새로운 영구 ID를 연결하지 않았다. 실제 공개 사이트 및 최신 MASTER의 별도 대조가 필요하다. 감사 notices()는 이제 queue ID·원문 index·검수 sourceId·구단·선수 표기·원문 URL·사건 종류·날짜·등번호·포지션을 함께 확인하며 누락·중복·불일치는 미해결 상태로 유지한다.

기존 큐 10건에서 supplementalChanges의 noticeId만 보고 2건을 제외하던 v1 로직은 충분하지 않다. **157686은 MB 변경 검수 기록과 현재 OH 표기가 달라 재검토가 필요하다.** 158242만 현재 해당 팀·선수·등번호·포지션이 기존 해결 기록과 일치한다. 따라서 현재 증거로 8건 전부 해소 또는 기존 2건 전부 해소라고 주장할 수 없다.

| 공식 공시 | 본문 공시일 | 효력 관련 원문 근거 | 현재 로컬 검토 |
|---|---|---|---|
| [158318](https://kovo.co.kr/news/official-notices/158318) | 2026-10-30 | 별도 효력일 없음; 공시일만 명시 | 동일 팀·이름 후보 2명 현재 파일 잔존; 미해결 |
| [158323](https://kovo.co.kr/news/official-notices/158323) | 2026-10-30 | 별도 효력일 없음; 공시일만 명시 | 동일 팀·이름 후보 2명 부재; 신원·후속 변동 검수 미완료 |
| [158486](https://kovo.co.kr/news/official-notices/158486) | 2026-11-02 | 별도 효력일 없음; 공시일만 명시 | 동일 팀·이름 후보 2명 현재 파일 잔존; 미해결 |
| [158551](https://kovo.co.kr/news/official-notices/158551) | 2026-11-03 | 별도 효력일 없음; 공시일만 명시 | 동일 팀·이름 후보 2명 부재; 신원·후속 변동 검수 미완료 |
| [159303](https://kovo.co.kr/news/official-notices/159303) | 2026-11-12 | 전역일 2026-11-12 | 해당 팀·이름 후보 부재; 미해결 |
| [159395](https://kovo.co.kr/news/official-notices/159395) | 2026-11-13 | 전역일 2026-10-27 | 해당 팀·이름 후보 부재; 게시일을 전역일로 대체 불가 |
| [159741](https://kovo.co.kr/news/official-notices/159741) | 2026-11-18 | 전역일 2026-11-18 | 해당 팀·이름 후보 부재; 미해결 |
| [159851](https://kovo.co.kr/news/official-notices/159851) | 2026-11-20 | 전역일 2026-11-18 | 해당 팀·이름 후보 부재; 게시일을 전역일로 대체 불가 |
| [157686](https://kovo.co.kr/news/official-notices/157686) | 2026-10-17 | 본문은 공시일; 기존 검수는 같은 날 효력으로 기록 | 기존 해결 기록 MB와 현재 roster OH 불일치; 재검토 |
| [158242](https://kovo.co.kr/news/official-notices/158242) | 2026-10-27 | 전역일 2026-10-27 | 기존 해결 기록 및 현재 팀·선수·13번·OH 일치 |

| 원문 API | HTML body SHA-256 |
|---|---|
| [158318](https://user-api.kovo.co.kr/contents/news/official-notices/158318) | `71868e064354c7e4e82057ac51a10006b026891152f7cc2f650b6c602a2ab2e0` |
| [158323](https://user-api.kovo.co.kr/contents/news/official-notices/158323) | `2d5119a29e73251ae39477e523830e2f02d7812bf93cb6df2c8a0ae4028ae473` |
| [158486](https://user-api.kovo.co.kr/contents/news/official-notices/158486) | `e3f2f2b063b98c20837566ccb8d79d6966403e864b45f3283df21271b2cd2fd7` |
| [158551](https://user-api.kovo.co.kr/contents/news/official-notices/158551) | `7cdfe80a29d0e999e606599b499491701bee2aac5540376280dd3d40e95cab0a` |
| [159303](https://user-api.kovo.co.kr/contents/news/official-notices/159303) | `e697730f0a3a52ba3d15ef3d6f664044352707de7fae51d0f369fac869459dbc` |
| [159395](https://user-api.kovo.co.kr/contents/news/official-notices/159395) | `f4f230c396a4ec5c2703b3b9025b70972d51b4eabb0ee845976e374276dc4183` |
| [159741](https://user-api.kovo.co.kr/contents/news/official-notices/159741) | `33773aaf4cb2b4f6246813049260408185aff00903677c51e90679db2d1e9eb7` |
| [159851](https://user-api.kovo.co.kr/contents/news/official-notices/159851) | `48f0ba6ef0a74fe9e69a333f1ba27b12228ecaf62ff6d916f606923103635ff1` |
| [157686](https://user-api.kovo.co.kr/contents/news/official-notices/157686) | `23baf6661184bbc3697b2a56d1b863c5d2b67ec6f8724431a0cd24811cfe04e7` |
| [158242](https://user-api.kovo.co.kr/contents/news/official-notices/158242) | `ddf5b573756128c4e4f8bc7aa930ed2d0c3b3ace93cffb5c806aa96499954a54` |

## 3. 잘못된 JSON: 원본 보존을 전제로 한 미적용 제안

`data/master/vnl-2026-men-matches-v2.json`은 중간에 잘린 JSON이 아니라 정확히 11 bytes의 PLACEHOLDER다. 2026-07-14의 [3a63e7c1](https://github.com/kvolleylab/kvolleylab/commit/3a63e7c10821c011b4367d9274afa12e2fbcd990)에서 생겼으며 blob은 `311c8dd0658759f372c9be9a2065c327fdb1a203`, SHA-256은 `83acce8cff053ecb1dd5f36bf2fad7bc51ee4720e1d17b0c43afa1b029264ec3`이다. 바로 전 [33a0d112](https://github.com/kvolleylab/kvolleylab/commit/33a0d11281fe41b77f79898bdd00693548fcced3)의 유효 JSON은 876 bytes/경기 1건이었다. 그 경기 전체 dict는 현재 `data/matches/vnl-2026-men.json`의 해당 행과 정확히 같다. 현재 Engine에도 같은 경기의 날짜·시각·팀·세트 결과가 보존되어 있다. 기존 78경기 파일과 Engine 116경기는 서로 전체 범위가 같다는 주장을 하지 않는다.

아직 원본 이동·삭제·값 변경은 하지 않았다. 승인 후 가능한 제안은 원문 11 bytes를 `archive/retired-inputs/vnl-2026-men-matches-v2.placeholder.txt`로 그대로 보관하고, versioned retirement manifest로 원래 path/blob/hash/역사 commit/이전 1행 전체 보존/현재 대체 데이터 exact SHA를 검증하는 것이다. JSON scanner의 예외 목록을 추가하지 않는다. archive는 Git commit에 존재해야 하며 원래 경로는 디스크와 HEAD 양쪽에서 사라져야 한다. 원본 보호 원칙에 관한 별도 승인이 있어야 적용할 수 있다.

준비된 `scripts/quality_audit/retirement_v2.py`는 `candidate_manifest()`를 PROPOSED 상태로만 반환한다. `validate_retirement()`는 이 고정 대상의 역사 객체, archive bytes와 blob, prior 전체 행, 대체 데이터 hash/건수/ID 유일성, HEAD 정규 파일/동일 bytes, runtime 참조 부재를 검증한다. 제안은 NOT VERIFIED이며 현재 데이터에 APPLIED를 주장하면 ORIGINAL_STILL_PRESENT로 FAIL이다. 독립 adapter는 기존 security:json finding을 자동 해결하지 않는다. 원문에 따옴표를 붙이거나 가짜 빈 경기 JSON으로 바꾸는 방식은 사용하지 않는다.

## 4. 검사 결과와 남은 경계

- Legacy evidence 회귀 12/12 PASS: 변경 hash, 다른 파일, 누락/손상 근거, 비공개/검수 전 상태, symlink, 혼합 미검증을 차단한다.
- 공시 적용 검증 회귀 12/12 PASS: ID만 있는 근거, 누락/중복 provenance, 다른 팀·선수, 잘못된 날짜·포지션·등번호, 알 수 없는 사건을 차단한다. 실제 큐 10건 중 9건을 NOT VERIFIED로 유지한다.
- Retirement synthetic 29/29 PASS. 이는 미적용 계약 검증기의 시험이며 실제 retirement 성공이 아니다.
- 실제 공개 등급 스캔은 614개 기존 승인 재사용 후에도 5,086개 NOT VERIFIED를 유지한다.
- invalid JSON 원본, 미해결 공시·기존 표시 불일치, 나머지 공개 등급 검수는 전체 배포 차단 사유로 남는다. 운영 main, 원본 데이터, 기존 자동화, 기능 PR #445/#446/#449를 변경하지 않았다.
