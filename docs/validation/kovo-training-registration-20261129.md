# KOVO 수련선수 추가등록 중복 차단 복구 후보

Status: IMPLEMENTED / LOCAL REGRESSION VERIFIED / NOT DEPLOYED.

Base main: `a3d58d25e8e34d1cf7cffa9ce95cd7540cae7221`.
Branch: `fix/kovo-training-registration-20261129`.
새 시즌 준비 PR #447과 분리한 선수 공시 처리 수정이다. 운영 병합·배포는 별도 승인 대상이다.

## 실제 원인과 공식 근거

[실제 collector 실행 46252231814](https://github.com/kvolleylab/kvolleylab/actions/runs/46252231814)은
2026-11-29 19:25 KST 예약 실행이다. 공시 수집은 `COLLECT_OK pages=12 details=115 archived=115 rows=219 events=140 changes=3`,
projection은 `active=290 applied=96 warnings=3 blocked=10`까지 진행했으나
`kovo_team_roster_publish.py`의 `validate_output`에서 `DUPLICATE_TEAM_NUMBER:KBI:22`로 중단됐다.
이후 commit, Pages, 공개 JSON readback은 실행되지 않았다.

2026-11-29 공개 KOVO API GET으로 재확인한 공시:

| 최초 공시 | 후속 공시 | 동일 공개 속성 | 표기 변화 |
|---|---|---|---|
| [158805 · 11/06 신인등록](https://kovo.co.kr/news/official-notices/158805) | [160269 · 11/26 추가등록](https://kovo.co.kr/news/official-notices/160269) | 남자/KB손해보험/22/세터 | 이한샘 (수련선수) → 이한샘 |
| [158324 · 기존 원장 신인등록](https://kovo.co.kr/news/official-notices/158324) | [160137 · 11/24 추가등록](https://kovo.co.kr/news/official-notices/160137) | 남자/한국전력/14/리베로 | 옹민혁(수련선수) → 옹민혁 |

기존 projection은 괄호가 포함된 이름을 별도 키로 보관하고, publisher는 표시 이름에서 괄호를 제거한다.
두 공시를 수정 없이 기존 함수에 넣으면 KB22가 두 행이 되어 같은 오류가 재현된다.
158324는 현재 저장소의 공식 공시 원장으로 대조했으며 이번 세션에 해당 원문을 별도 재조회하지 않았다.

## 수정 경계

- 정확한 `(수련선수)` 접미사가 사라진 `신인선수 등록 → 추가선수 등록`만 연결한다.
- 시즌, 공식 공시 URL/ID, 성별, 팀, 번호, 포지션, 공시/효력일 순서, 현재 날짜, 단일 활성 후보,
  이전·현재 공시의 단일 이름 후보를 모두 확인한다.
- 공시에서 제공된 DOB 또는 같은 namespace의 ID가 충돌하면 연결하지 않는다.
  이름만 같거나 다른 팀/번호/포지션, 미확인 출처, 일반 괄호 표기는 자동 합치지 않는다.
- 최초 등록 출처는 보존하고 최신 공시만 갱신한다. 전환 근거는 projection의
  `audit.training_registration_updates` 및 행의 `training_registration_transition`에 남긴다.
- 게시자는 이 전환 근거와 기존 등록 출처·원문 이름이 일치할 때만 현재의 수련선수 표시를 제거한다.
  Player ID, DOB, 상세 링크를 재할당하지 않는다. 실제 중복 등번호/ID 차단은 그대로다.
- 원공시, 실제 명단 JSON, MASTER, 경기·순위·국제대회·Cup 데이터와 스케줄러는 수정하지 않았다.
  원문 HTML/PDF를 커밋하지 않으며 기존 Drive 원본 보관 규칙을 유지한다.

## 검증 결과

- `python -m unittest discover -s tests -p 'test_kovo*.py'`: **387/387 통과**.
  기존 공시/명단, 경기 수집·파싱·MASTER 계획·게시 회귀를 포함한다.
- 신규 회귀: 정확한 공식 공시 전환, 원본 불변, 최초/최신 출처 보존, 역순 입력,
  다른 팀/성별/이름/번호/포지션, 허용하지 않은 표기/공시 유형, 출처·날짜 누락/충돌,
  이전/현재 공시 복수 후보, DOB/ID 충돌, 별개 ID namespace, 실제 중복 번호 차단,
  기존 ID·DOB·링크 보존 및 근거 없는 수련표기 제거 금지.
- 현재 공식 원장에 160269만 메모리로 추가한 `publish(write=False)` 후보:
  게시 288명 유지, 이한샘 번호22/Player ID `null` 유지, 최초158805/최신160269,
  수련표기 제거. 기존 선수 ID·번호·구성 변경 **0건**.
- 최신 공시160137/160269/160339를 메모리로 추가한 후보:
  수련등록 전환 2건, 11/27 [우리카드 비예나 등록](https://kovo.co.kr/news/official-notices/160339) 1명 추가,
  게시 후보289명. 기존 선수 ID/번호 변경 **0건**. 새 선수 ID는 생성하지 않는다.
- 기존 이준 검토 보존 행의 `sourceNote` 반복문구 변경은 현재 publisher의 기존 동작이다.
  이번 수정은 해당 일반 보존 처리에 손대지 않는다.
- `git diff --check`: 통과.

실제 명단 파일 쓰기·Google MASTER 쓰기·강제 실행·Pages 배포는 하지 않았다.
독립 Google 선수 MASTER 신원 검증은 **NOT VERIFIED**이며 이번 검증으로 대체하지 않는다.
공식 공시를 메모리에 읽은 게시 후보와 회귀 검증이며 실제 자동 게시 성공은 아니다.

## 승인 후 확인 / 복구

승인 병합 후 첫 자연 collector에서 위 두 전환의 audit, 기존 ID/번호 보호,
남녀 JSON commit, Pages, 공개 JSON exact readback 및 PC·모바일 명단 표시를 확인한다.
새 충돌은 차단 상태와 원공시를 보존하고 별도 검토한다.
문제 시 본 코드 PR을 revert한다. 원공시 원장이나 MASTER를 지우거나 ID를 재사용하지 않는다.
