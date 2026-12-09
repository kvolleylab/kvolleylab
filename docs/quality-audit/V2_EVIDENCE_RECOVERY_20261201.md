# 기존 공개 승인 근거 복구 · 2026-12-01

기준 commit: `d83a5911e522f4377af4d91ac85fcfa8b2d4d44b`. 상태: 기존 승인 근거 복구 / 원본 불변 / 운영 미반영. 이 문서는 새로운 공개 승인을 부여하지 않는다. 과거 승인 범위와 정확히 같은 파일에만 검수 증거를 다시 연결한다.

## 확정한 범위: 드래프트 신청자 연결표 1개

대상은 `data/draft-applicants/2026-27/player-links.json`의 117개 연결 상태 객체다. 이는 117명의 신원이 모두 검증됐다는 뜻이 아니다. **105개 연결은 기존 검수 완료 상태, 나머지 12개는 11 unmatched + 1 needs_review이며 player_id=null/profile_verified=false를 그대로 보존한다.** 파일의 공개 가능 여부와 각 신원 연결의 확정 여부는 다른 판단이다. 단순히 공개 중이거나 PR이 병합됐다는 사실로 승인하지 않았다.

| 근거 | 확인한 범위 |
|---|---|
| [PR #152](https://github.com/kvolleylab/kvolleylab/pull/152) | 사용자 요청이 PR/검증 후 운영 반영을 명시적으로 승인했음을 기록. 공식 신청 117건과 검증된 연결 99건, 미연결/충돌 18건을 분리하고 공개 JSON에 개인 메모를 저장하지 않음 |
| [#152 운영 확인 댓글](https://github.com/kvolleylab/kvolleylab/pull/152#issuecomment-6361537308) | 같은 입력의 공개 홈페이지 반영·응답 bytes 확인, 99개 연결과 18개 보류 유지, 후보 ID 자동 공개/추가 연결 금지, 회원 비공개 저장 미활성화 |
| [기존 통합 문서](../PLAYER_DRAFT_INTEGRATION_v1.md) | `player-links.json`은 공식 신청 ID→검증된 기존 ID의 공개 연결표이고 미연결은 null, 후보 ID는 운영 UI에 공개하지 않는 계약. 원문 재수집·해시·연결표 대조 및 개인정보 제외 기록 |
| [PR #157](https://github.com/kvolleylab/kvolleylab/pull/157) | 사용자가 6개 정정·기존 ID 연결을 명시적으로 확인. 기존 99개 연결을 유지하며 승인된 6개만 추가, 105 연결/12 보류. 공식 신청 원본·새 ID·회원 기능 변경 없음 |
| [#157 최종 검수 댓글](https://github.com/kvolleylab/kvolleylab/pull/157#issuecomment-6381942405), [운영 확인 댓글](https://github.com/kvolleylab/kvolleylab/pull/157#issuecomment-6381993499) | 위 승인 범위의 CI 및 병합·Pages·공개 화면 확인. 보류 12명과 회원 기능은 완료로 처리하지 않음 |
| [기존 이름 검수 문서](../PLAYER_NAME_REVIEW_20261024.md) | 사용자의 6명 명시 검수, 기존 99개 연결과 공식 117건 보존, 변경 이력·공식 근거를 기록 |

원문 출처는 기존 `KOVO-2026-27-M-157978`, `KOVO-2026-27-W-157977`이며 각각 [남자 공식 공시](https://kovo.co.kr/news/kovo/press/157978), [여자 공식 공시](https://kovo.co.kr/news/kovo/press/157977)에 대응한다. 이번 복구는 기존 검수된 공개 상태표의 재사용이며 원문 PDF·Drive 원본의 새로운 전수 실사 또는 신원 보류 해소를 주장하지 않는다.

### Git bytes와 승인 범위 연결

| 대상 | 고정 근거 |
|---|---|
| 최초 공개 통합 commit | `add97ace88746f7af0ecb3df5295226fa85b60f9` (#152) |
| 최초 파일 blob / SHA-256 | `db9320557348814d307677ef43997bc0ccbe5655` / `4f03e81d73dff89f09289f1a50fae21f8e1aa0d55d89c205f9edac802e453d56` |
| 최종 승인 정정 commit | `9e91dade1efa8086627c345e76c7151a2ee7f087` (#157) |
| 현재=최종 승인 blob / SHA-256 | `bc6ab68366a7e102addcb3f16d9edc98ab66ee7f` / `55cf2901eb763dba3b4545c4016ef9972cf845d06df98f81627a8e90ca883c10` |
| 기존 통합 문서 SHA-256 | `78472bb7edcd8eabd6139ca0feed4b8e350d4551653ce708b8e9cdf7e411f6a4` |
| 기존 이름 검수 문서 SHA-256 | `63d77c18ae865666e55ce84d3a947b2adec35ba5b2184ac6cf9e59f6109613e3` |

현재 파일 전체 bytes는 #157 승인 병합 시점과 같다. 두 역사 파일의 applicant_id 집합은 같은 117개이며 #152의 검증 연결 99개는 전체 dict가 그대로다. 변경된 행은 정확히 6개이고 모두 #157의 승인된 정정 근거를 가진다. 나머지 12개 보류는 null ID를 유지한다. 이 파일을 변경하고 manifest hash만 새로 맞추거나 증거 문서 bytes를 바꾸면 고정 계약이 일치하지 않아 NOT VERIFIED다. 신규 필드·새 행·새로운 공개 등급 승인은 별도 검수 없이 인정하지 않는다.

## 미확정 범위와 추가로 필요한 근거

- `data/changelog/player_corrections_v1.json` 9개 중 후속 6개는 #157의 명시 승인 근거가 있다. 처음 3개는 `f12877c71a4867de003877798119cfb8947faa6c`의 bot sync, `docs/UNIVERSITY_V7_SITE_SYNC.md`, 공식 KUSF GUIDE BOOK/대학 v7 출처 표기로 연결된다. 그러나 해당 3개 전체의 명시적 공개 승인 기록을 독립적으로 찾지 못했다. GitHub 검색/commit·PR 조회에서 연결 PR이 없었고 Issue #129는 그중 1건의 사실 정정을 뒷받침할 뿐 나머지 승인까지 확장하지 못한다. **이 파일은 전부 NV를 유지**한다.
- 대학 seed/mapping 문서는 정식 등록 보류·needs_review를 명시한다. 준비된 ID와 공개 승인/완료를 혼동하지 않는다.
- 기존 국제 명단 관련 문서의 CI/운영 NOT VERIFIED는 공개 검수 완료 증거가 아니다. 원장·역사 파일은 정확한 버전과 허용 필드의 승인 근거가 필요하다.
- 공시 큐는 이 worktree에서 기존 10건 중 1건 사건 반영 확인/9건 미해결을 유지한다. 기존 미해결을 이번 공개등급 근거 복구로 해결 처리하지 않는다. 원본·공시 게시기 수정은 없다.
- 최신 운영 정책은 PUBLIC+VERIFIED를 요구하며 “이미 공개됨”은 승인 근거가 아니다. 대학 v7 전체 승인에 관한 추가 단서는 확인되지 않았다. 모든 과거 PR/Drive 문서를 전수 탐색 완료했다고 주장하지 않는다.

기준 main의 후속 공개 roster 갱신으로 남자 V-리그 해당 객체가 151→152가 되어 전체 legacy는 5,700→5,701이다. 최신 82파일 전수 계수에서 기존 614 + 복구 117 = **731개/10파일**만 기존 승인 재사용, **4,970개/72파일 NOT VERIFIED**다. JSON 전체 스캔 범위 42,813개 및 기존 malformed JSON FAIL은 유지한다. 원래 데이터 파일을 줄이거나 새 공개 등급 필드를 넣지 않았다.

[파일별 전수 부속표](v2-evidence-recovery-20261201.json)에 82개 파일 각각의 객체 수·현재 SHA·최종 파일 commit·문서 후보·남은 검수 근거를 기록했다. 후보 문서 검색 결과는 승인이 아니다. 미검증 72개 목록이 다음 읽기/소유자 검수 대상이며 새 승인 없이 공개 계약에 추가하지 않는다.

## 구현·검증 및 복구

수정 범위는 공개 검수 manifest의 1개 기존 승인 복구 entry, `legacy_publication_v2.py`의 고정 계약, 관련 회귀와 이 증거 문서/부속표다. 파일 내 105/12 상태, 이름·DOB·원본·MASTER·역사·회원 정보는 변경하지 않았다. 정책 판단이나 원본 내용을 소급 변경하지 않는다.

회귀는 정확한 승인 Git bytes·문서 hash, 기존99행 보존+승인6행,105연결/12보류/nullID, 새파일/hash자기선언거부, 증거누락·손상, 명시적비공개 차단, 복구 후에도 남은 NV 유지, 모든 원본 data/bytes 불변을 검증한다. 로컬 결과는 legacy 회귀 **16/16 PASS**, 감사 Python 합성 검사 전체 **205/205 PASS**(9.432초), `git diff --check` PASS다. 실제 읽기 검사에서는 security:json FAIL(42,813객체), legacy NOT VERIFIED(5,701 중 731 근거 재사용/4,970 미검증), 공시 10건 중 9건 미해결을 유지했다. 실제 전체 Actions·운영 병합·배포는 이 로컬 근거 복구와 별도다.

원복은 추가한 1개 manifest/고정 계약 entry와 대응 회귀·문서만 revert한다. 원본 JSON이나 MASTER를 과거로 되돌리지 않는다. 원복하면 해당 117객체는 다시 공개 근거 미검증으로 남는다.
