# 2027 FIVB 남자 월드컵 조추첨 반영

- 기준 main: `b2dde8668eaf7a275f07339b66e58db420c22b98`
- 사용자 요청: “Fivb 월드컵 조추첨이 완료되었다. Kvolleylab 홈페이지에 반영해” (2026-12-04 KST). 이번 조추첨 갱신의 운영 반영 승인으로 적용.
- 상태: IMPLEMENTED / LOCAL QA VERIFIED / RELEASE AUTHORIZED. 병합·Pages·운영 확인 결과는 PR에 기록.

## 공식 근거와 반영

FIVB 2026-12-03 발표와 Volleyball World의 동일 공식 발표를 2026-12-04 대조했다.
- https://www.fivb.com/2027-fivb-mens-volleyball-world-cup-pools-revealed/
- https://en.volleyballworld.com/news/2027-fivb-men-s-volleyball-world-cup-pools-revealed

A–H 8개 조·32개국을 공식 발표 순서대로 수록. 한국 G조는 FRA/GER/KOR/EGY, 조별리그는 올슈틴 Urania Hall. A/B 그단스크 ERGO ARENA, C/H 카토비체 Spodek, D/G 올슈틴 Urania Hall, E/F 우치 Atlas Arena. 대회 기간은 최신 공식 발표의 2027-09-09~09-26으로 수정(이전 09-10 대체). 준결승·메달 결정전은 크라쿠프 TAURON Arena로 로드맵 세부 기록에 명시.

기존 상세 페이지와 로드맵 간편 안내는 동일 월드컵 JSON을 사용하므로 renderer/CSS/HTML 변경 없이 조 편성이 표시된다. 남자 역사표의 해당 월드컵 1건과 간소화 요약을 갱신하여 날짜·한국 조·경기장을 맞췄다. 조추첨일은 현지 2026-12-03. 개별 경기 날짜·시간·대진 순서, 선수 엔트리, 경기결과·최종 순위·LA28 획득국은 추정하지 않았다.

## 원본 및 보호 범위

Google Drive의 `국가대표팀_국제대회_출전권_MASTER`를 읽기 대조했다. 최종 수정 2026-07-25이며 구 대회명과 한국 참가 미확정 상태가 남아 있다. 검색에서 2027 월드컵 전용 MASTER·조추첨 원본 아카이브는 확인되지 않았다(NOT VERIFIED). 기존 정적 개요 갱신이며 Drive 수정, 새 대회 Engine 등록, 자동 수집 활성화가 아니다.

여자 월드컵 event 전체, 남자 참가국 32명단, 다른 남자 역사 64건, 다른 요약 27건, 기존 장소 overlay 10건은 기준 main과 deep equality로 일치. 여자 로드맵/VNL의 대기 PR을 병합하지 않는다. 기존 source별 확인일은 유지하고 새 공식 발표에 별도 source ID·확인일을 기록했다.

## 검증

- Node 60/60 PASS: 월드컵 10, 올림픽 주기·개최국, 역사 모델·요약·아시아 결과·월드리그 회귀. 중복/미검증 조, 미래 결과, 올림픽 기확보국 재배정 차단 유지.
- 기존 역사 hash 보존 검사의 승인 변경 기록을 추가했다. 해당 월드컵 1건 외 내용 불변을 먼저 검증하고 hash를 갱신했다. CSS/renderer/model hash는 불변.
- 실제 Chromium PC 1348px, 모바일 iframe 390/360px 확인. 월드컵 8개 조/32개국, G조 강조·국기·경기장, 09.09 시작일, 남녀 전환, 360px Enter 전환, 상세→로드맵 성별 유지, 남자 G조 간편 안내·역사 펼침 정상.
- document clientWidth/scrollWidth PC 1348/1348, 390 iframe 375/375, 360 iframe 345/345. 15px 차이는 스크롤바이며 가로 넘침 없음. 모바일 실기기 검증은 아님.
- 조 편성·출처·대회 연결과 기존 LA28 미획득·경기일정 미확정 표시 확인. 전체 품질 감사 CI 및 공개 JSON gate는 PR에서 확인.
- 로컬 preview용 `.openai/`, `dist/`는 git 제외. 운영 코드에는 포함하지 않는다.

## 복구

본 PR만 revert 후 Pages 재배포. 기존 다른 운영 변경과 대기 PR은 유지한다. 배포 완료 표기는 병합 SHA 일치 Pages 성공 및 실제 공개 URL 표시 확인 이후에만 한다.
