# 2027 월드컵 공통 대회 양식 적용 · 2026-12-04

Status: USER CORRECTION / RELEASE AUTHORIZED / IMPLEMENTED / LOCAL QA VERIFIED.
Base: `94ca037e73c5e360dcdadb8261fc7fc8d4f0fcc0`.

## 문제와 변경
사용자는 월드컵도 기존 KVL 대회 양식을 사용하도록 정정했다. 독립 안내 화면을 운영한 이전 표시 방식을 대체한다. 남녀 모두 Competition Engine V2의 `international-home-v2`를 사용한다. 공통 Hero, 6개 메뉴, 한눈에/KPI, 달력, 조별표, 결선, 참가국 검색, 공식자료와 기존 국제 Hero PC/mobile 자산을 재사용한다. 새 HTML/CSS 대회 화면을 복제하지 않는다.

- `/competition-engine.html?competition=fivb-world-cup-2027-men`
- `/competition-engine.html?competition=fivb-world-cup-2027-women`
- 기존 `fivb-world-cup-2027.html`은 같은 origin의 공통 페이지로 replace 이동. 남녀 query, 옛 womenPanel, wc-groups/wc-teams/wc-schedule/wc-sources 및 유효한 view/team 보존. 임의 외부 redirect 없음.
- 기존 국가대표·올림픽·조추첨 원본 JSON과 식별키는 그대로 유지한다. 기존 event ID를 engine competitionId로 재사용하며 새 정규 MASTER ID를 발급하지 않는다.
- 빌더가 검수된 원본에서 config/data를 생성하고 `--check` 및 PR CI로 일치 여부를 검사한다. 미지원 경기/결과 유입 시 생성을 거부한다.
- 공통 컴포넌트 추가는 선택형 조별 경기장, 일정 미확인 문구, 결선 상태 문구, Hero 복귀 링크뿐이다. 기존 대회에 해당 필드가 없으면 기존 동작을 보존한다.

## 확인된 내용과 미확정 구분
PR #456에서 검증한 FIVB 2026-12-03 남자 조추첨을 그대로 투영한다. 남자 G조 FRA/GER/KOR/EGY, 올슈틴 Urania Hall, 2027.09.09–09.26. 여자 기존 B조 BRA/CZE/KEN/KOR와 기간·개최지를 그대로 유지한다. 8조 각4국, 각32국. 경기/명단/순위/득점/우승/LA28 추가 획득국을 만들지 않는다. 조별 순위와 통계는 null/대시이며 총 경기 수는 확인 전이다. 16강 진행 방식은 설명만 제시하며 미확정 대진을 실제 경기로 생성하지 않는다.

## 출처와 운영 범위
- `AGENTS.md`, 운영원칙 MASTER v19(Drive modified 2026-11-12), 국제 기본 템플릿 문서, 신규 대회 생성·자동화·모델 독립 기준을 대조했다.
- 원본: `data/national/fivb-world-cup-2027-v1.json`, `data/olympics/la2028_v1.json`, `data/olympics/la2028-continentals-v1.json`의 검수된 공식 sourceIds와 URL.
- [남자 공식 조추첨](https://www.fivb.com/2027-fivb-mens-volleyball-world-cup-pools-revealed/).
- 전용 월드컵 Drive MASTER 미연결. 기존 읽기 확인된 출전권 MASTER와 원본은 수정하지 않는다. `operations.json`은 DRAFT, automation.enabled=false. 페이지 양식 적용과 수집·MASTER 쓰기·자동화 활성화는 별개이며 자동 운영 완료로 표시하지 않는다.
- 개인정보·회원 메모·선수명단·다른 대회 데이터·기존 workflow 권한/예약은 변경하지 않는다. 추가 CI는 contents:read 및 PR 검사만 수행한다.

## 검증
- 통합 Node 검사 113/113 PASS (World Cup data/model + new common template + domestic presentation + config/starter/operations + roadmap/history/data-contract). PR #457에서 기존 대학 Hero 코드 형태를 검사하는 KOVO Cup 정적 검사가 실패해 대학 경로를 원래대로 보존하고 명시적 returnLink만 별도로 적용했다. 이 수정 후 월드컵·대학·KOVO Cup 실제 DOM 및 국내/컵 회귀 79/79 PASS. 중복 실행 결과는 합산하지 않는다.
- 양쪽 `scaffold-competition-v2.cjs --check` 및 production:true 계약 검증 PASS, projection --check, git diff --check.
- 실제 Chromium PC 1348px: 공통 Hero·6메뉴·8조32행·8개 경기장·국기 로딩·G조·기간·한눈에 일정 확인 전·참가국 검색·결선 미정 상태 검증.
- Chromium 390/360px iframe: 문서 client/scroll 375/375, 345/345. 실제 viewport의 scrollbar 차이 포함. 공통 6개 메뉴, 남녀 전환(Enter 포함)/현재 탭 보존, 여자 B조, 공식자료, 로드맵 복귀 확인. 표의 내부 스크롤은 기존 공통 템플릿 동작이다. 실물 휴대전화/인쇄 PDF는 검증하지 않았다. 공식 대회 명단이 없으므로 인쇄 결과를 주장하지 않는다.
- HTTP 내부 미리보기는 기존 HTTPS canonical 검사가 거부하므로 ignored dist HTML의 preview 설정만 production:false로 사용했다. 추적된 production HTML은 true를 유지하고 실제 HTTPS 계약은 Node 및 배포 후 검증한다.
- 기존 VNL 116경기·6메뉴·반환 링크 없음, AVC/국내 공통 계약/로드맵 회귀 확인. 전체 공통 감사의 통과와 이번 범위 검증을 혼동하지 않는다.
- 후속 CI에서 공통 달력의 대회 수 고정값 47이 신규 남녀 월드컵 2건으로 49가 된 점을 반영했다. 기존 전체 달력 검사를 유지하고 월드컵의 미발표 경기가 달력에 만들어지지 않는지 추가 검증해 7/7 PASS. V-리그 선수 MASTER·명단의 기존 불일치 4건은 수정 전 base 94ca037의 격리 worktree에서도 동일하게 재현했다. 이 PR에서 변경하지 않으며 별도 원장 검수 범위다.

## 배포와 복구
병합 SHA, CI와 GitHub Pages run, 실제 운영 화면 결과는 release PR에 기록한다. 사용자 원래 운영 반영 지시와 현재 양식 수정 지시의 연속 범위다. 복구는 이 변경 PR만 revert하며 PR #456의 조추첨 원본을 되돌리지 않는다.
