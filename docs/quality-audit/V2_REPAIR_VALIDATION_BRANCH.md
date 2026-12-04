# 감사 v2와 선수 정보 복구 결합 검증

2026-12-01 KST. **검증 전용 / 운영 미반영 / 전체 감사 PASS 아님**.
공통 감사 PR #451의 `4dc0733d7939ca047735366e39973b9cba837d0b` 위에
독립적인 DOB/포지션 복구 코드를 결합했다. 동기화한 main은
`f79e9de178ca0d222cd24ab2dcd51d8d8476e254`다.

## 코드와 데이터 경계

- 검색·상세·팀 공통 프로필은 기존 검수된 national-only DOB가 프로 신인 overlay에서
  사라지지 않도록 검수 연결·공식 신청·등록 공시·현재 구단·번호를 함께 확인한다.
  중복 후보·신원 충돌·근거 부족이면 기존 fallback을 보존한다. 원본 값을 채우지 않는다.
- 공시 포지션 parser는 명시적인 `(수련선수)` 주석만 좁게 처리하고 기존 포지션,
  단일 신원, 성별/팀, 공식 source 및 사건 순서를 검증한다. 게시 코드는 과거 projection이나
  번호 변경만의 출처로 검수된 포지션을 덮어쓰지 않는다.
- MASTER, 공식 공시 원문, 파생 roster/projection/queue, 경기 데이터, 회원 데이터는
  이 복구 diff에 포함하지 않는다. 자동화 schedule·인증·운영 활성화 설정도 바꾸지 않는다.
- 김영태 선수의 파생 후보는 저장소 밖 임시 디렉터리에서만 재생성한다. 공개 roster의
  position/source/status 3필드만 달라지며 14팀 291명과 다른 필드를 보존한다.
  후보 내부에서 기존 Node 8개를 그대로 실행해 7 PASS/1 전역 ID 충돌 FAIL을 확인한다.
  원본 roster는 그대로이므로 원본 전체 회귀의 포지션 실패도 아직 남는다.

## 검사 등록

CORE_TESTS 26개, 기존 UI 72개, Python 자동 발견 계약과 strict full gate는 보존한다.
신규 node-player-recovery에서 DOB 47개·기존 충돌 2개·명단 프로필 8개를 호출한다.
기존 node-integration은 기존 18개와 새 3개를 함께 실행하고 기존 검수 신원 7개도 유지한다.
새 node-player-recovery-browser는 Chromium 1440/390/360 × 6개 동작을 수행한다.
최초 결합 manifest는 **42 stage / 205 atomic + 4 derived = 209 required IDs**였다.
진행 경기 비교 회귀가 추가된 후속 구성은 **42 stage / 206 atomic + 4 derived = 210 required IDs**다.
추가 브라우저 JSON은 독립 artifact로 보존하고 필수 업로드 누락을 오류로 처리한다.

브라우저는 로컬 원본을 라우팅하고 읽기 전용 인증 대체 모듈을 쓴다. 실제 Supabase 회원
로그인·저장 시험이 아니며 외부 요청은 차단된다. 운영 글꼴이나 실제 배포 화면의 검수를
대신하지 않는다. 기존 `draft:live-admin-storage` NOT RUN을 이 시험으로 해결하지 않는다.

## 로컬 근거 및 다음 판단

개별 최종 코드: Node 85/85, Chromium 18/18, KOVO Python 405/405 PASS.
최신 main을 보존한 결합 checkout: 감사 Python 233/233 및 임시 재생성 replay 4/4 PASS.
실제 Actions 전체 결과는 별도 run/head/attempt/artifact를 확인한 후 PR에 기록한다.
검증되지 않은 원본 ID 충돌·JSON 오류·공개 등급·Drive/운영 연결을 PASS로 바꾸지 않는다.

최초 결합 Actions `46634045679`에서는 추가 Chromium 검사 자체는 PASS였으나 추가
보고서 업로드가 실패했다. 격리 회귀 환경은 `RUNNER_TEMP`를 의도적으로 전달하지 않아
보고서는 `/tmp`에 생성됐는데 업로더가 runner 임시 디렉터리를 찾았기 때문이다.
업로드 경로를 실제 고정 경로에 맞췄으며 비밀 환경 변수 차단을 완화하지 않았다.
원래 단계 checkpoint/result/seal과 최종 BLOCKED 보고서는 이 실패에서도 보존됐다.

이 브랜치를 운영 배포하거나 #451의 승인으로 선수/자동화 변경까지 승인됐다고 해석하지 않는다.
#445/#446/#449 원래 ref·기능 파일·데이터는 변경하지 않았으며 어느 PR도 병합하지 않는다.
원복은 이 코드·테스트·cache 참조와 추가 stage만 revert하는 것으로 가능하다.
원본 데이터나 운영 main을 되돌리는 절차는 필요하지 않다.

개별 근거: [DOB 검증](../validation/player-dob-recovery-v1-20261201.md),
[포지션 복구](V2_ROSTER_POSITION_RECOVERY.md), [전체 대응표](V2_CHECK_MAPPING.md).

후속 검증은 공통 감사 `125cd21a449dc6d0d470982dd7379d4cd0c7cf7f`와 main
`f0f7c6338937d92112af0ab5cf7f3bb5f16a2617`을 보존한 새 commit으로 수행한다.
라이브 관측 정규화와 역사 회귀의 읽기 의존성 보완을 포함하며 과거 run 증거를 섞지 않는다.

## 2026-12-02 · 승인된 PLACEHOLDER 보관 전환 결합

기존 #452 head `d7f257f467a2e56346eb282b29961944d6d81893`에 독립 #453
head `d02d682aee306a2459910c4cb27b9eb6d875e7c4`를 결합했다. 기준 main은
`d4022cf7071bfc9f6e70c5efaa54114204517739`이며, 그동안 운영 자동화가
갱신한 10개 데이터 파일은 해당 main bytes 그대로 보존한다.

기존 DOB/포지션 복구 구현·시험 21개 파일은 #452의 bytes를 보존했다.
감사 workflow·stage·manifest 회귀는 양쪽 필수 검사를 함께 유지하고,
대응표의 유일한 병합 충돌은 실제 manifest를 재생성해 해소했다.
현재 구성은 **42 stage / 208 atomic + 4 derived = 212 required IDs**다.
기존 CORE_TESTS 26개, UI 72개와 추가 DOB Chromium 18개가 그대로 필수다.

보호 데이터의 main 대비 차이는 승인된 11-byte PLACEHOLDER의 원문 보관 이동
한 건뿐이다. 실제 경기·선수·MASTER의 다른 bytes는 변경하지 않는다.
누락·변조·경로 참조가 있는 보관 계약은 실패하고, 정확한 과거 JSON_PARSE
한 건만 확인된 보관 증거로 해결한다. 기존 ID 충돌과 운영 미검증을 유지한다.

로컬 검증: 감사 Python **287/287**, DOB·충돌보호·프로필 Node **57/57**,
KOVO roster 관련 Python **43/43 PASS**. 임시 후보 replay 안의 기존 Node
8개는 **7 PASS / 1 전역 ID 충돌 FAIL**을 예상대로 보존했다. 로컬에서
추가 Chromium을 중복 실행하지 않으며 정확한 결합 commit의 실제 Actions에서
검증한다. 실제 전체 감사·산출물 검증 전에는 PASS 또는 배포 가능으로 표기하지 않는다.
