# 2026-12-14 개발 통합 검수

운영 기준은 `1ca50abb34819142ee401f647640a1940162aba7`, 개발 기준은 `a6ba296910f60b68843eb642714e723b2a14a606`이다. #465의 대학 검수와 #464의 VNL 공식 자료 대조를 두 이력을 보존해 합쳤다. 이 기록의 범위는 개발본이다. 운영 반영과 전체 품질 감사 판정은 별도다.

## 경기 기록과 선수 명단

- #464의 [공식 자료 대조](../validation/vnl-source-replay-20261209.md)를 통합본에서 실행했다. 공식 보관 자료의 남녀 232경기, 남자 달력과 상세 116경기가 일치했다. 1366px와 390px의 로컬 Chromium에서 VNL → 달력 → 일본 → 8월 2일 → 3위 결정전을 열었다. 두 화면 모두 경기 115번, 일본 1–3 슬로베니아로 연결됐다.
- 남자부 파일의 이전 SHA-256은 `0327a9d855344bf1f47fb3a021326369cdd4b42d6af19e679197cdbe9a912934`, 이번 SHA-256은 `94ae2407656360ed48e7d71f9ea144765b634282f375541b3b9d24877a998f18`이다. 경기와 순위표 두 항목만 달라졌다. 나머지 내용의 정렬된 UTF-8 JSON 해시는 양쪽 모두 `15b4c9c640eb908e7492348ae3c7c1ca2d5ad8a466d05f006d224ec630fbdf3a`다.
- 소유자는 12월 14일 이번 파일에 한해 기존 18개국 284명의 명단 검수 연결을 승인했다. 공개 검수 파일 10개와 검사 대상 731건은 유지했다. 출처, 검수 문서, 파일 중 하나라도 바뀌면 연결이 끊긴다. 검수 문서의 12월 9일은 기존 경기 대조일이다.
- 경기 대체 자료의 고정값도 같은 파일로 갱신했다. 보관 원문과 과거 Git 기록, 기존 78경기와 대회 116경기, 이전 유효 경기 1건의 보존 검사를 통과했다. 보관 원문과 과거 경기 파일은 수정하지 않았다.

## 기존 공개 정보의 출처 확인

- KOVO 2026-12-13 명단 사본 14개 구단을 기준으로 기존 구단 표시 파일을 재구성했다. [대한항공](https://user-api.kovo.co.kr/teams/1001/players) 20개, [우리카드](https://user-api.kovo.co.kr/teams/1009/players) 22개, [KB손해보험](https://user-api.kovo.co.kr/teams/1004/players) 24개, [삼성화재](https://user-api.kovo.co.kr/teams/1002/players) 23개의 등번호가 각각 일치했다. [공시 158242](https://kovo.co.kr/news/official-notices/158242)도 재조회 결과가 보관본과 일치했다. 구단 표시 파일은 시즌, 기준일, 구단별 등번호와 명단 해시, 공시 번호와 날짜만 갖는다. 기존 시즌 명단은 보존했다.
- 기존 국가별 색인 생성기로 재생성한 결과 89개 중 여자 아시안게임 14개국의 설명만 달랐다. 원본에 없는 구체적 검수 문구를 ‘대회 명단 게시’로 낮췄다. 이전 색인의 해당 문구 14개만 교체한 결과와 생성 결과가 동일했다. 14개국 각 12명과 원본 경로, 국가 및 선수 식별자, 이외 75개 항목이 유지됐다.
- 공개 파일 검수 근거는 위 두 파일의 정확한 해시에 한한다. 비공개 선수 연결, 연봉 공개, 원장 수정 권한을 포함하지 않는다.

## 자동화의 영향과 남은 일

과거 이력 생성기를 격리된 사본에서 실행하면 대학 선수 229명의 포지션과 국제 선수 221명의 이력 문구가 바뀌었다. 예전 VNL 페이지 연결기는 현재 구조에서 중단됐다. 두 작업은 운영 파일 쓰기와 push를 없애고 450개 이력과 116개 경기 연결을 읽기 전용으로 검사한다. 대학 표기 차이는 목포대 원본 코드가 일치하는 경우에만 인정한다.

77개 작업 중 쓰기 권한 검토 대상이 39개에서 37개로 줄었다. 27개는 자기 설정 파일이 main에서 바뀌어야 실행되며 이번 변경에 포함되지 않았다. 대학 등록 4개는 수동 변경을 분리했다. 나머지 6개는 공시 수집, 국가 색인, 감사, V리그 갱신과 시즌 준비·활성화다. 품질 감사의 비공개 원본 접근은 수동 승인 조건을 유지한다. 공시 수집은 운영 반영 시 실행될 수 있다. 로컬 명단 산출 시험에서 변경 파일 0개, 검토 보류 1건을 확인했다. 미래 공시의 무변경을 보장하지 않는다. 국가 색인은 검토용 브랜치만 갱신한다.

전체 감사의 공시 검토 6건 중 5건에 추가 근거가 필요하다. 원장 대조, 기존 공개 파일 분류, 운영 최신성·배포 차단 확인, 쓰기 권한 및 실제 관리자 저장 검증은 별도다. 기존 감사 결과를 이 버전의 통과로 간주하지 않는다. 개발 통합을 취소하려면 초안만 닫는다. 운영과 원본에는 복구 작업이 필요하지 않다.

## 재현 방법

저장소 최상위에서 실행한다. 공식 ZIP은 기존 검수 보관 자료를 사용한다.

```sh
python -I -B scripts/check_historical_links.py timeline
python -I -B scripts/check_historical_links.py schedule
python -B scripts/check-vnl-2026-archive.py "$VNL_SOURCE_ZIP"
python -B -m unittest discover -s tests -p 'test_historical_links.py'
python -B -m unittest discover -s tests -p 'test_quality_audit_legacy_v2.py'
python -B -m unittest discover -s tests -p 'test_quality_audit_retirement*v2.py'
node scripts/build-international-country-index-v1.cjs --check
node --test tests/international-country-history-v1.test.cjs tests/vnl-international-production.test.cjs
PYTHONPATH=scripts python -B -m quality_audit.export_gate --base 1ca50abb34819142ee401f647640a1940162aba7
```
