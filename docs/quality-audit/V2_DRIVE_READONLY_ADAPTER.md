# 기존 Google 읽기 인증 재사용 어댑터

2026-12-01 KST. 구현 및 합성 검증 완료, 실제 감사 CI 인증 연결 미실행.

기존 `vleague-auto-update-v1.yml`의 읽기 전용 접근 진단은 이미
Workload Identity로 짧은 수명의 access token을 받아 Sheets GET에 사용한다.
감사 v1의 Drive 어댑터는 `GOOGLE_APPLICATION_CREDENTIALS`만 지원해,
credential file을 만들지 않는 이 기존 인증 방식과 직접 연결되지 않았다.
새 코드는 `KVL_GOOGLE_ACCESS_TOKEN`을 지원하며 기존 ADC 경로도 유지한다.

## 읽기 및 증거 경계

- 입력은 비공개 설정의 `cup`/`league`별 문서 ID뿐이다. URL·임의 tab·range·추가 키,
  같은 문서를 두 대상으로 연결하는 설정은 거부한다.
- metadata에서 지정한 문서 ID와 유일한 `경기일정_MASTER` tab을 먼저 확인한다.
  그 다음 고정 범위 `'경기일정_MASTER'!A1:S600`만 GET한다.
- 값 응답의 range·ROWS 방향·600행/19열 한도를 검증한다. 기존 header·경기 비교는
  그대로 실행한다. 다른 날짜나 점수는 인증에 성공해도 FAIL이다.
- token·원장 행·문서 ID·예외 원문은 보고서에 넣지 않는다. 접근 실패는 NOT VERIFIED다.
- token 발급과 권한 부여는 이 함수의 역할이 아니다. 신뢰된 호출자가
  `https://www.googleapis.com/auth/spreadsheets.readonly` scope로 발급해야 한다.
  함수가 GET만 수행한다는 사실은 token 자체가 쓰기 권한을 갖지 않는다는 증명이 아니다.

## 아직 연결하지 않은 부분

PR의 변경 가능한 코드에 기존 운영 자격증명을 주지 않는다. 이번 변경은 기존
`vleague-auto-update-v1.yml`, 인증 설정, 정기 자동화, Google 문서 또는 권한을 바꾸지 않는다.
신뢰된 고정 버전의 읽기 검증 실행자, 허용 대상 설정, 동일 commit/tree/base/digest와
연결된 결과 전달 및 비공개 원장 폐기 절차가 갖춰진 후 별도로 실제 연결을 검증한다.
따라서 `drive:cup`, `drive:league`의 CI NOT VERIFIED 상태를 수동 조회로 대체하지 않는다.

검증: `python -B -m unittest discover -s tests -p 'test_quality_audit_drive_token_v2.py' -v`
8개 합성 사례 통과. 기존 `test_quality_audit.py` 57개도 통과했다.
새 Python 파일은 v2 manifest가 자동 등록하므로 실제 CI 필수 검사에 포함된다.
