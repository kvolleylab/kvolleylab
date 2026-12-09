# 진행 경기 관측 비교 정정 — 2026-12-01

상태: 독립 감사 코드 수정 / 로컬 회귀 검증 / 운영 미반영. 이 문서는 원본 경기 수정이나 운영 반영 승인이 아니다.

## 확인된 현상

[실제 Actions 46633416875](https://github.com/kvolleylab/kvolleylab/actions/runs/46633416875)의
`official:full-season`은 2026-12-01 20:08:23 KST에 두 `SOURCE_SCORE`를 기록했다.
검사 head는 `4dc0733d7939ca047735366e39973b9cba837d0b`, base는
`f79e9de178ca0d222cd24ab2dcd51d8d8476e254`였다. 보고서의 `actual=null`은 공식 API가 아니라
**로컬 정규화 값**이다. 공식 비교 함수는 `actual=local`, `expected=official`을 사용한다.

| 경기 | 커밋의 실제 진행 관측 | 공식 감사 관측 | 공식 완료 세트 점수 |
|---|---|---|---|
| VL2627-M-027 | 19:59:40 KST, 0:1 | 20:08:23 KST, 0:2 | 1세트 15:25만 존재 |
| VL2627-W-027 | 19:59:48 KST, 1:0 | 20:08:23 KST, 1:1 | 1세트 25:17만 존재 |

기존 `checks.normalized_local()`는 확정 결과 `score`만 읽고 수집기가 보존한
`liveScore`·`liveSets`를 누락했다. 따라서 null 불일치에는 감사 구현 결함이 있다.
동시에 두 관측 시각의 승수는 실제로 다르므로 정규화 수정만으로 PASS가 되지 않는다.
공식 schedule의 승수 합은 2인데 완료 세트 점수는 1개뿐이므로 전체 완료 세트 대조도 미검증이다.

20:14:50 KST의 별도 공개 GET에서도 동일한 승수와 1세트만 관측했다. 다음 공개 경로를 사용했다.

- [남자 전체 일정](https://user-api.kovo.co.kr/stat/game-schedule?gcode=001&seasonCode=023&leagueCode=201&gender=1&page=0&size=200)
- [여자 전체 일정](https://user-api.kovo.co.kr/stat/game-schedule?gcode=001&seasonCode=023&leagueCode=201&gender=2&page=0&size=200)

이는 API 내 승수/점수의 비동시 제공을 직접 확인한 것이며, 지연 원인이나 허용 가능한 지연 시간은
확정하지 않았다. 기존 수집기의 `verified_live_sets()`는 합법적인 완료 prefix만 인정하고,
필요하면 `/stat/real-time`의 독립 경기 신원·승수와 교차 검증하여 보충한다.
이번 감사 변경은 수집기나 실시간 API 접근 범위를 변경하지 않는다.

## 수정 계약과 차단

- `liveScore`의 승수와 `liveSets`의 완료 점수를 감사 입력에 보존한다. 원본은 변경하지 않는다.
- 공식 source key·URL, 시간대가 있는 관측 시각, 동일 경기 일자, 개별 완료 세트의 상태/시각을 검증한다.
- 관측 시각이 달라도 알려진 승수 또는 공통 완료 세트 점수의 차이는 CONFIRMED/FAIL이다.
  자동 freshness 면제나 임의 허용 오차를 두지 않는다.
- 공식 또는 로컬의 완료 세트 증거 부족, provenance 부족, 3승 이후 종료 확정 미비는
  별도 NOT VERIFIED finding으로 남긴다. 하나라도 있으면 `complete=false`이다.
- 승수 차이와 증거 부족이 동시에 있으면 전체 `FAIL`, `complete=false`로 두 사실을 보존한다.
  알려지지 않은 점수를 0 또는 추정 점수로 채우지 않는다.
- 현재 진행 rally는 완료 세트가 아니다. 완료 prefix와 현재 rally를 구분하고,
  다음 세트가 이미 종료 점수인데 승수가 아직 반영되지 않았거나 불가능한 초과 점수인 경우도 미검증으로 차단한다.
- 종료 경기의 확정 `score`와 전체 세트 대조 계약, 276경기/8공식경로의 범위는 유지한다.
- 불완전 비교는 이전 finding을 자동 해결하지 않는다. 최종 gate는 FAIL과 NOT VERIFIED 모두 차단한다.

입력 숫자/상태/배열 형태는 기존 공식 정규화에서 먼저 검증한다. 새 비교 함수는 이후의 검증된
공식 행만 받고 로컬 진행 관측을 별도로 검증한다. 공식 계약 위반은 기존 전수 검사 예외 경로에서
NOT VERIFIED로 보존한다. 다른 상태의 로컬 경기에는 존재하지 않는 live 필드를 요구하지 않으며,
기존 상태 비교가 상태 불일치를 기록한다.

## 검증 및 남은 범위

새 회귀 15개는 정규화 보존, 사건 형태 재현, 정상 전체 비교, 관측 시각/provenance,
완료 prefix 누락, 잘못된 승수/점수, 현재 rally, 확정 전 3승, 종료 계약 보존,
이전 finding 미해결 및 공식 digest의 진행 승수 포함을 검증한다.
저장된 실제 run의 공개 두 finding을 로컬에서 재생한 결과는 각 경기 모두
`SOURCE_LIVE_WINS=CONFIRMED`와 `SOURCE_LIVE_SET_POINTS_INCOMPLETE=NOT VERIFIED`,
전체 FAIL·complete=false였다. 이 재생은 새로운 실제 Actions 성공 증거가 아니다.

통합 이후 최신 main과 정확한 새 head에서 실제 전체 Actions 검증이 필요하다.
진행 중 원본은 이후 자동 갱신될 수 있으므로 서로 다른 관측 시각을 같은 snapshot으로 간주하지 않는다.
이번 변경은 운영 main, 경기 원본, MASTER, 수집기, 회원정보, Supabase 또는 기존 자동화에 쓰지 않는다.
롤백은 감사의 이번 세 파일과 문서를 되돌리는 독립 PR이며 운영 승인/전체 gate를 우회하지 않는다.
