# VNL 연도별 남녀 최종순위 통합 카드 v1

2026-11-29. Base a3d58d25e8e34d1cf7cffa9ce95cd7540cae7221. Branch feature/vnl-hub-paired-rankings-v1.

USER REQUESTED / IMPLEMENTED IN ISOLATED BRANCH / DATA MODEL CHECKS PASSED / BROWSER QA NOT VERIFIED / NOT DEPLOYED.

- 기준: university-competitions.html, university-hub-years-v1.js 및 university-hub-years-v1.css의 기존 PC 3열 대회 정보 + 남녀 최종순위(1~4위), 금/은/동 트로피, 4위 표기. 실제 대학 CSS와 트로피 skin을 PC(901px 이상)에만 읽어 같은 클래스/치수 재사용. 국제 남자 FIVB 보라와 여자 로즈, 기존 VNL 남자 HERO 경로/사진 유지. 제목 20px 및 대학 행 높이/폭 그대로. VNL category 필터에만 적용. 모바일 기존 개별 카드 방식 유지. 남자/여자 상세 링크와 순위 직접 링크 구분.
- 기존 senior registry에는 남자부만 있었으므로 검수 완료된 2026 여자부 config/data의 경로·일정·개최지·팀 수·우승을 추가. 최근 3개 홈에 영향이 없도록 showInRecent false. 순위 원본을 복제하지 않고 기존 각 시즌 data.json finalRanking을 읽는다. 2026 남녀 원본 data/config, 대학 파일, 공통 상세 엔진, MASTER, 자동화는 변경 없음. 시즌·성별 분리, 날짜와 source status completed 및 1~4위 고유값을 모두 검증. 예정/미확인/불완전/중복 결과를 표시하지 않는다.
- 2027과 후속 시즌은 registry 등록 시 자동으로 같은 카드. 2027 자체 데이터는 별도 Draft PR #445에 남겨 두고 병합/MASTER 등록/공식 검증 전 이 PR에서 공개하지 않는다. 두 PR이 공통 hub/registry/decision log를 수정하므로 #445 통합 시 최신 main 기준 변경 충돌 검토 필요.
- 실행한 검사: tool runtime에서 2026 남녀 순위 정확 일치(남 폴란드/미국/슬로베니아/일본; 여 튀르키예/브라질/이탈리아/중국), 2027 이전 시즌 결과 차단, 데이터 누락, 미종료, 중복, 시즌 분리, VNL 외 범위 차단, 최근 노출 대상 수 보존, 대학 CSS 실제 3열 확인. Node test file 추가(별도 Node CLI 및 GitHub CI 실행 결과 확인 필요). 실제 브라우저(PC 1440/1180/901, 모바일 390/360), 링크 이동, HERO 가독성, 다른 필터와 과거 목록, CI 미검증. Google Drive MASTER는 새 데이터 추가가 아닌 기존 공개 데이터 읽기 전용 표시이므로 이번 변경에서는 재검증/쓰기 없음. 공개 사이트 변경 없음.
- 복구: Draft PR 닫기; 이후 승인된 병합 시 해당 커밋 revert. 운영 배포는 소유자 명시 승인 필요.

## 2026-11-29 운영 반영 승인·공개 export 검수
사용자 운영 반영 승인 수신. 기준 main의 기존 registry 5개 항목 및 recentPolicy는 값 단위 동일하고 신규 2026 여자부 항목만 추가됐다. 기존 PUBLIC/VERIFIED 여자부 config/data의 SHA-256을 다시 계산해 manifest와 일치 확인: config fcc9d68d0fa7c2effab7cf8fce29ad14c89bcbf1a2fb1c42b22062dcbcc1d5fc, data dfa96dbba943d41a2836306cfb80d239cd142016d62bfd988d2bcb7d673bc902. 성별·시즌·대회명·일정·장소·참가국 수·우승·상세 링크를 해당 원본과 일치 검증하고 registry에서 비공개 필드 없음 확인. registry SHA-256 e47588b61018826b58e0a6c322e8bb3039129ca2ab82ee91f54ae0633ae97507을 공개 검수 manifest에 추가한다. 이는 새 2027 데이터 또는 MASTER 연결의 승인이 아니다. Gate changed public exports의 첫 실행 실패 원인은 registry manifest 누락이며 검수 근거로 보완한다. CI 재검사와 운영 배포/실제 화면은 별도 확인한다.
