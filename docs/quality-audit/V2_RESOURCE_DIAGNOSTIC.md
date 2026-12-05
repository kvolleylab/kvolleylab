# Player integration 실패 진단 계측

2026-11-30, 원본 commit `c5df30a12beab0ae6958edb89265a1ee612eafe0`, Node v24.22.3, jsdom 26.1.0. 원본 파일 SHA-256 `56def315892fb4f9a41bac0e3c418e8fc3c4c4ee813c9636ea8e83db0a414846`. 측정은 격리 복사본에서 수행했고 저장소 파일은 수정하지 않았다.

첫 case의 전체 카탈로그 엄격 비교는 현재 2,013개와 역사 기준 1,842개의 불일치다. 원본 `assert/strict.deepEqual`은 진입시 자식 RSS 약416MiB에서 프로세스그룹 표본 RSS 1,508.68MiB까지 증가해 진단용 1,500MiB 상한으로 7.854초에 SIGKILL했다. 이 원본 실행은 NOT VERIFIED이며 PASS나 정상 FAIL로 표기하지 않는다.

같은 입력을 `util.isDeepStrictEqual`로 완전히 비교하고 `assert.ok(false, bounded message)`로 실패를 기록한 진단 실험은 비교0.560ms, 전체1.899초, 표본 RSS451.83MiB에 FAIL로 종료했다. 나머지14case에는 이런 자원 폭증이 없었다.

| # | 실행 | 결과 | 초 | 표본 RSS MiB |
|---|---|---|---:|---:|
| 1 | 원본 deepEqual | 진단 상한으로 중단 | 7.854 | 1508.68 |
| 1 | 동일 비교·제한 진단 | FAIL | 1.899 | 451.83 |
| 2 | 이름별 독립 실행 | FAIL | 0.827 | 149.25 |
| 3 | 이름별 독립 실행 | FAIL | 0.583 | 148.48 |
| 4 | 이름별 독립 실행 | FAIL | 0.558 | 149.57 |
| 5 | 이름별 독립 실행 | FAIL | 0.744 | 153.88 |
| 6 | 이름별 독립 실행 | FAIL | 0.703 | 175.4 |
| 7 | 이름별 독립 실행 | PASS | 0.69 | 193.5 |
| 8 | 이름별 독립 실행 | PASS | 0.686 | 150.36 |
| 9 | 이름별 독립 실행 | PASS | 0.447 | 123.42 |
| 10 | 이름별 독립 실행 | PASS | 0.353 | 113.54 |
| 11 | 이름별 독립 실행 | PASS | 0.355 | 113.56 |
| 12 | 이름별 독립 실행 | FAIL | 0.32 | 114.88 |
| 13 | 이름별 독립 실행 | FAIL | 0.595 | 149.89 |
| 14 | 이름별 독립 실행 | FAIL | 0.736 | 199.27 |
| 15 | 이름별 독립 실행 | PASS | 0.717 | 193.02 |

`assert/strict.deepEqual === assert.deepStrictEqual`이며 로컬 Node 내장 구현은 `util.isDeepStrictEqual`과 같은 `internal/util/comparisons.isDeepStrictEqual`을 사용한다. prototype 검사를 생략하지 않으며 기존 두 인자 호출의 equality 판정은 동일하다. 원래 실패 조건을 유지하고 오류 출력만 제한할 수 있다. 작은 반례18개(프로토타입, 배열 순서·빈칸·길이, NaN, -0, Date, RegExp, Map, Set, Buffer, 순환 참조, Symbol 포함)의 원본/대체 판정18개가 일치했다. 단, 오류 operator/actual/expected 메타데이터는 달라진다. 원본 deepEqual에 짧은 세 번째 메시지만 붙여도 Node24는 createErrDiff를 계속 호출하므로 diff 생성 비용이 해결되지 않는다.

전체15case도 첫 deepEqual만 일시적으로 바꾼 런타임 실험에서4.375초,6PASS/9FAIL/skip0으로 완료됐다. 이 중5개 실패는 현재 모듈URL의 `?v=...`를 테스트의 간이 VM loader가 파일명 일부로 취급해 ENOENT가 난 것이다. 기능 코드 결함으로 단정할 수 없고 수정 없는 완료 증거로 기록한다.

`player-reviewed-identities` 원본은0.914초,6tests/4PASS/2FAIL/skip0으로 완료됐다. 역사 commit 객체는 존재한다. 이후 추가된 V-리그 공개 MASTER/rosters3경로가 그 과거 tree에 없어 git show fatal:path가 출력되고 fetch404로 catalog 생성이 실패했다. 다른 실패1개는 위 VM loader query ENOENT다. 현재 전체 stderr의 fatal:path marker를 dependency_error로 처리하는 NOT VERIFIED 상태는 fail-closed이지만, '과거 commit 접근 실패'라고 특정하면 부정확하다. '의존성·과거 기준 파일·테스트 하네스 접근 실패'로 일반화하고 세부 원인은 별도 근거에 남기는 편이 정확하다.

진단 실행 명령, 전체 test 이름, 출력 digest와 시간·RSS·CPU 표본은 [v2-resource-diagnostic.json](v2-resource-diagnostic.json)에 보관했다. RSS는 /proc 약40ms 표본의 프로세스그룹 합계이므로 실제 순간 최대치의 하한이며, CPU는 종료된 자식 때문에 과소 집계될 수 있다. 원본 첫 검사에는30초/1,500MiB 진단 보호 상한을 적용했다. 이 상한은 CI 합격 기준이 아니다.

GitHub Runner 외부 종료의 직접 원인은 여전히 미확정이다. 로컬에서 실패 diff 생성 경로의 큰 메모리 증가를 재현했지만 이것만으로 GitHub OOM을 확정하지 않는다. 원본 카탈로그 내용이나 회원·인증 자료는 저장하지 않았다.
