# 회원 공간 개발본

2026-12-18 기준. 운영 미반영. 기존 공개 저장소에서는 아래 권한을 보장할 수 없다. 이 변경만 병합해서 가입을 열지 않는다.

## 분리 범위

- 기존 관리자 인증과 일반 회원 계정 테이블을 유지한다. 가입은 서버 설정과 인증된 Google 또는 Kakao 계정이 필요하다. 정지 계정은 재가입으로 복구되지 않는다.
- 회원 화면은 국내 검수 목록만 읽는다. 이름, 팀, 포지션, 신장, 국적, 선수 ID만 반환한다. 국제 원장, 국내 리그 외국인, 국적 미상 등은 기본 비공개다. 관리자 통합 검색과 기존 선수 페이지는 별도다.
- 한국시간 일 3건, 10분 간격, 7일 중복 제한, 본인 답변 조회, 관리자 상태·답변·메모와 작성 제한을 제공한다. 문의는 선수 원장을 수정하지 않는다. 첨부파일은 받지 않는다.
- 문의 관리 탭에서 신규 건을 확인한다. 메일 알림, 욕설 자동 분류, IP별 대량 차단, 개별 처리 이력 UI는 아직 없다. 개인정보 고지와 보존·삭제 정책을 확정하기 전 실사용자 접수를 열지 않는다.

## 개발 검증

- python tests/member-portal-sandbox.py 출력 SQL을 PostgreSQL 17에서 실행한다. 임시 이름의 별도 스키마에서 모의 회원·관리자 테이블로 19개 검사를 수행하고 롤백한다. 실제 auth 외래키와 실계정은 검증 대상에서 빠진다.
- python tests/member-browser.py 는 Playwright Chromium과 가상 인증, 가상 API 및 가상 Turnstile을 사용한다. 390px와 1440px에서 세 권한의 화면과 문의 동작을 검사한다.
- node tests/member-origin.mjs 와 python tests/member-catalog.py 는 파일 접근 및 국내 목록 필터를 검증한다. 실데이터와 Google Drive MASTER는 NOT VERIFIED. 원본과 자동화는 변경하지 않았다.

## 운영 전 남은 작업

1. 운영자 승인 후 원본과 자동화 산출물을 비공개 저장소로 이전하고 공개 Pages·원본 URL·과거 브랜치·릴리스·캐시의 잔여 공개 범위를 파악한다. 기존 복사본의 회수는 보장할 수 없다. 기존 폼 응답 보존과 신규 접수 종료도 별도로 처리한다.
2. 비공개 웹 전용 디렉터리를 구성한다. scripts/member-origin.mjs 는 단일 인스턴스 TLS 프록시 뒤에서만 사용하는 개발 서버다. KVL_WEB_ROOT, KVL_PUBLIC_MANIFEST, KVL_PUBLISHABLE_KEY를 지정한다. 별도 검수한 공개 파일의 상대경로와 SHA-256을 매핑한다. 혼합 대회 JSON은 일정·점수·팀만 추출한 공개 사본으로 교체한다. 홈페이지, 경기일정, 결과 페이지 및 정적 의존성 검수와 해시 목록은 미완성이다. 빈 목록으로는 회원 화면만 열린다. 서버에서 바로 원본으로 우회하는 경로를 두지 않는다. 기존 관리자 화면은 15분 세션 만료 후 재로그인이 필요하다.
3. 별도 개발 DB에서 기존 계정 스키마와 함께 마이그레이션을 실행한다. scripts/member-catalog.py 에 비공개 master 디렉터리와 승인 JSON 경로를 전달한다. 승인 형식은 선수 ID별로 project 함수의 필드 배열을 UTF-8 JSON으로 직렬화한 SHA-256이다. 구분자와 순서는 tests/member-catalog.py 참고. 승인 파일은 공개 저장소 밖에 둔다. ID 충돌 시 전체 교체 전에 중단한다. 실제 선수 수, 충돌 및 누락을 검토한 뒤에만 비공개 DB로 가져온다.
4. 별도 환경의 member-access 및 member-portal 함수에 허용 출처를 맞춘다. Google·Kakao 공급자 설정, 리디렉션 허용 목록, 가입 정책, Turnstile 사이트 키와 KVL_TURNSTILE_SECRET을 연결한다. KVL_PORTAL_ENABLED와 KVL_JOIN_ENABLED는 기본 닫힘이다. 회원 테스트 시에만 해당 환경에서 true로 설정한다. data/member-access-v1.json의 privateOrigin, signupEnabled, googleEnabled, kakaoEnabled와 turnstileSiteKey를 환경에 맞춘다. 간편로그인 실제 동작, 기존 관리자 워크스페이스·관심선수·메모 분리, 회원 정지, 로그아웃, CDN 캐시, 반복 요청 및 동시 접수 테스트가 남아 있다.
5. 포털 검색 등록과 운영 전환은 별도 승인 후 진행한다. 장애 시 신규 가입과 포털을 끄고 비공개 원본은 유지한다. 기존 공개 혼합 원장으로 자동 복귀하지 않는다. 개발 브랜치만 폐기할 때는 PR을 닫으면 된다.
