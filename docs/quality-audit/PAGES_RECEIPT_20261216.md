# GitHub Pages 배포 전후 기록 대조

#487의 커밋 `850529c6`을 기준으로 작성했다. 기존 V-리그 자동화는 main 푸시 후 Pages 빌드를 요청하고 `scripts/kovo_vleague_ops.py`에서 남녀 경기 파일 두 개의 결과를 `deploy.json`에 남긴다. 현재 보관 기간은 7일이다. 이 파일만으로는 두 원장의 당시 버전과 KOVO컵 파일을 증명할 수 없다.

## 검토용 연결 방식

동일한 신뢰 실행 환경에서 배포할 커밋을 만든 뒤 푸시 전에 첫 명령을 실행한다. 기존 배포 절차가 성공한 뒤 두 번째 명령을 실행한다. 두 명령은 푸시와 배포를 수행하지 않는다. 이 초안은 자동 실행 설정을 바꾸지 않는다.

```sh
set -eu
sha="$(git rev-parse HEAD)"
proof="$(mktemp -d "$RUNNER_TEMP/kvl-proof.XXXXXXXX")"
python -B -m scripts.quality_audit.prepare_sync_v2 --commit "$sha" > "$proof/before.json"
# 기존 승인된 배포 작업이 성공한 이후에만 아래 명령을 실행한다.
python -B -m scripts.quality_audit.pages_receipt_v2 --commit "$sha" \
  --manifest "$proof/before.json" --receipt "$RUNNER_TEMP/kvl-vleague-publish/deploy.json"
```

별도 단계로 나누면 커밋과 임시 경로를 같은 실행 안에서 전달해야 한다. 원장 두 개의 읽기 전용 연결이 양쪽에 필요하다. 두 번째 명령은 Pages 조회에 GITHUB_TOKEN을 사용한다. 기존 배포 단계의 GH_TOKEN은 자동으로 전달되지 않는다. PR에서 인증 정보를 사용하지 않는다.

## 결과 해석

배포 전후 커밋과 트리, V-리그 두 파일의 원본 및 정규화 해시, Pages 빌드 시각과 결과, 두 원장의 버전, 운영 경기 JSON 네 개를 확인한다. 조회 도중 빌드나 원장이 바뀌면 중단한다. 생성 시각이 빌드 시작보다 늦거나 배포 확인 시각이 빌드 완료보다 이르면 기록을 채택하지 않는다.

입력 파일 자체로는 실행 출처를 증명할 수 없다. 결과는 diagnostic_only로 표시하며 공개 기록을 요구하는 기존 sync:timestamps 판정에 연결하지 않는다. 다음 검토 대상은 실제 배포 시 동일 실행에서 두 파일을 생성하고 보관할 수 있는지, 실행 출처를 독립 확인할 수 있는지다. 과거 기록을 소급해서 만들지 않는다.
