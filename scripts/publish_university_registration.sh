#!/usr/bin/env bash
# Only the final dispatch step receives GH_TOKEN. A stale checkout must stop.
set -euo pipefail
branch=refs/heads/fix/university-registration-2026
test "$GITHUB_EVENT_NAME" = workflow_dispatch
test "$GITHUB_REPOSITORY" = kvolleylab/kvolleylab
test "$GITHUB_REPOSITORY_ID" = 1267923840
test "$GITHUB_ACTOR" = kvolleylab
test "$REVIEWED_SHA" = "$GITHUB_SHA"
test "$GITHUB_ACTOR_ID" = 293255989
test "$GITHUB_TRIGGERING_ACTOR" = "$GITHUB_ACTOR"
test "$GITHUB_REF" = "$branch"
if [[ "$(git rev-parse HEAD)" == "$GITHUB_SHA" ]]; then
  echo 'No change to push.'
  exit 0
fi
test "$(git rev-parse HEAD^)" = "$GITHUB_SHA"
remote_git() {
  git -c credential.helper= -c 'credential.https://github.com.helper=!gh auth git-credential' "$@"
}
test "$(remote_git ls-remote --exit-code origin "$branch" | cut -f1)" = "$GITHUB_SHA"
remote_git push origin "HEAD:$branch"
