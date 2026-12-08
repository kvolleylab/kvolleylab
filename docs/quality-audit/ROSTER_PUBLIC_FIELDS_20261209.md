# 역사 명단 공개 필드 검수
2026-12-09 KST. 운영자는 PR #455의 운영 반영을 승인했다. 이 기록은 공개할 파일 세 개의 지정된 바이트와 필드에 대한 검수 근거다. 전체 시스템 감사는 독립적으로 판정한다.

## 여자 아시안게임
조직위 공식 배구 결과집 v1의 인쇄물 PDF 81~94쪽에서 여자 14개국 C33 명단 168행을 읽었다. 공식 PDF SHA-256은 `8774d0beecf53ed598f8a2d69b36abec1233cc266df3afe6678e16250f941656`이다. 국가·등번호를 기준으로 이름과 포지션을 비교했다. 일본 리베로의 경우 영문 성명, 생년월일 및 포지션으로 행을 확인했다. 일본협회 선수 명단은 18번, 조직위 명단과 경기 기록지는 19번이므로 공개 등번호를 비웠다. 한글명은 대응하는 원장 표기다. 영문 성명은 어순과 발음기호를 정규화해 비교했고, 성과 이름이 공식명에 포함되는 약식 표기도 허용했다. 표기 차이를 확정하지 못한 20행은 한글명과 영문명을 함께 보류했다.

앞선 검수에서 보류한 3개 포지션에 공식 명단과 다른 13개를 추가해 16개를 제외했다. 생년월일·키와 대회 등록 구단은 직전 검수를 통과하고 공식 자료와 대응하는 일본 12명에 한해 유지했다. 나머지 156명의 해당 필드, 모든 자유 메모, 금융 항목, 보조 프로필 링크와 작업 상태 문구는 출력하지 않는다. 수록 인원과 원장 순서, 대회 내 식별자는 보존한다. 대회 원본 및 운영자의 내부 자료는 별도로 유지한다.

[조직위 공식 결과집](https://results.asiangames2026.org/ag2026/reports/VVO-------------------------------.RBK_1_0.pdf) · [일본배구협회 대회 명단](https://www.jva.or.jp/international/2026/asia_women/?entry=member) · [일본–네팔 공식 경기 기록지](https://results.asiangames2026.org/ag2026/reports/VVOWTEAM6-------------GPA-000100--.C73_1_0.pdf)

## 남자 VNL
34행 및 99행을 보관 원장의 국가·번호, 기존 국제 신원 자료와 대조한 필드 검수를 재사용했다. 당시 공식 팀 명단과 개인 프로필을 대조한 결과 중 확인된 값만 포함한다. 공식 URL은 각 행의 vnlProfile에 보존했다. 133명 중 확인된 107명만 당시 상태를 기록한다(Active 98, Reserve 9). 나머지 26명의 상태는 비운다. 이름 재확인 대상 13명의 영문·한글명과 검증되지 않은 개별 필드, 보관 메모·연봉은 제외한다. 모든 ID는 역사 기록을 식별하고 순서를 대조하는 용도다. 국내·국제 공통 상세 링크를 생성하지 않는다.

[공식 팀 명단 8599](https://en.volleyballworld.com/volleyball/competitions/volleyball-nations-league/teams/men/8599/players/) · [공식 팀 명단 8600](https://en.volleyballworld.com/volleyball/competitions/volleyball-nations-league/teams/men/8600/players/)

[공식 팀 명단 8616](https://en.volleyballworld.com/volleyball/competitions/volleyball-nations-league/teams/men/8616/players/) · [공식 팀 명단 8608](https://en.volleyballworld.com/volleyball/competitions/volleyball-nations-league/teams/men/8608/players/) · [공식 팀 명단 8612](https://en.volleyballworld.com/volleyball/competitions/volleyball-nations-league/teams/men/8612/players/) · [공식 팀 명단 8607](https://en.volleyballworld.com/volleyball/competitions/volleyball-nations-league/teams/men/8607/players/) · [공식 팀 명단 8613](https://en.volleyballworld.com/volleyball/competitions/volleyball-nations-league/teams/men/8613/players/) · [공식 팀 명단 8614](https://en.volleyballworld.com/volleyball/competitions/volleyball-nations-league/teams/men/8614/players/)

## 승인 파일

| 공개 경로 | 행 수 | SHA-256 |
|---|---:|---|
| data/competitions/asian-games-women-2026/rosters.json | 168 | `d125b4cf01bef6702918bbbef2ff8008d961a2b4df199d2547ce0f7c35430a56` |
| data/vnl/v25_argentina_belgium.json | 34 | `58648258a6baa3c5340930892f23a718dc39cdaaf165630afa7520a58753418c` |
| data/vnl/v25_usa_iran_slovenia_germany_serbia_turkiye.json | 99 | `2047dade0c80fca8d55c0c9b2d348c27aec64a6f14677174abe85e59f5f08247` |

여자 대회 시제품의 동일 경로 구조에 있던 원본 복사본도 같은 공개 바이트로 교체했다. 과거 연봉만 제거한 변경은 당시 승인 커밋에 대해 계속 검증한다. 현재 공개본은 별도로 원본의 행별 하위집합, 불변 ID와 순서, 지정 해시, 공개 승인 및 이전 바이트 거부를 검사한다.
