# Audit v2: source-preserving player correction candidate — 2026-12-03

Historical snapshot of the pre-approval candidate. The owner subsequently confirmed
all 32 pairs as different people and approved only the isolated-branch source correction.
[Approved source correction and verification](V2_APPROVED_SOURCE_CORRECTIONS_20261203.md)
supersedes the source-immutability restriction for those exact 35 entries. The prior
run results below and their original source hashes remain historical evidence.

Status: IMPLEMENTED, NOT DEPLOYED. Independent branch: `fix/audit-player-corrections-20261203`.
Parent: `d7aa7c7152b5f1e8b7f107e79837a61f9dd38af6` (#454). Base main: `07c24ea273cf6a2d42b268d3e166e27b918cad57`.

## What this candidate changes

- Keeps all original MASTER, national links, historical records, and private/member storage byte-for-byte unchanged.
- Builds a source-qualified public projection for 32 reused pro IDs and three name corrections. A source row must match its reviewed SHA-256 before a correction can be read. Duplicate rows, an existing new ID, or changed identity fail closed. Unknown DOBs remain unknown.
- Applies the same projection at the public read boundary for search, detail, teams, comparison, university and draft pages. Exact same-origin GET paths only; POSTs, external requests and all other data pass through unchanged. JSON URLs themselves continue to expose the original source; this is not a MASTER migration.
- Preserves legacy profile URLs with an explicit professional/national choice. Professional aliases cannot be overwritten with the national names/DOBs. Old 32 IDs remain quarantined for existing private UI controls; no bookmarks, notes or analyses are reassigned.
- Rebuilds the existing validated notice projection and current roster: Kim Young-tae's position is MB and its source is notice 157686. The original notice index is unchanged. Its current official HTML digest was fetched and matched `23baf6661184bbc3697b2a56d1b863c5d2b67ec6f8724431a0cd24811cfe04e7`. No collector, schedule or writer workflow changed.

## The mandatory raw-source gate remains

The original `vleague-rosters.test.cjs` global identity assertion is retained without exception. Its position regression is repaired, but the original sources still contain conflicting IDs and therefore its original identity assertion must still FAIL. Additional projection tests are not a replacement or an exemption. This candidate cannot turn a display correction into a claim that all MASTER identities have been reconciled.

The 32 new IDs below are candidate reservations in this branch, not assignments to Google Drive or operational/member databases. Before activation, check the then-current main, complete compressed school registry, common Drive registry and all existing ID allocators. An authenticated CI registry comparison and reviewed canonical-source activation/migration are still required. The current external observation is not a CI attestation. The original prohibition on editing MASTER and member data remains in force.

## Name corrections

Only `name_ko` and an exactly equal old `name_native` are projected. ID, DOB, school, affiliation and every other field stay unchanged.

| ID | Original spelling | Corrected spelling | Primary source |
|---|---|---|---|
| KVL-P-000009 | 이관우 | 여광우 | https://kusf.or.kr/league/league_player_detail.html?l_code=M&l_year=2026&p_code=46786 |
| KVL-P-000010 | 박건빈 | 박경빈 | https://kusf.or.kr/league/league_player_detail.html?l_code=M&l_year=2026&p_code=46787 |
| KVL-P-000165 | 신주우 | 신준우 | https://kuvf.co.kr/104 |

The common Drive source was reread, with unchanged file digest `fd8ffa4b75369041a148ae8aa3834b436f08d27f09e8d281ed56dac76546150a`. Its private identities, rows and native document contents are not committed. Public pro row digests and source qualifications are in `config/quality-audit/player-corrections-v2.json`.

## Verification and operating limitations

- Original 26 Node suites and 72 UI checks remain mandatory. Added source-projection regression suite has its own required ID.
- Existing 18 Chromium cases are preserved and expanded to 45 at 1440/390/360px: new canonical detail, team profile, three names, all six externally detected legacy-ID choices and complete 2039-ID catalog comparison. All actual HTTP writes and external traffic are blocked by the browser fixture; this does not certify a live administrator save.
- Integrity tests cover immutable source hashes, new-ID uniqueness including compressed school data, unchanged unknown DOBs and histories, bad sources, duplicate rows, wrong registration identities, and HTTP pass-through.
- Final Actions evidence is reported in the PR, including any FAIL/NOT VERIFIED/NOT RUN. Do not treat the candidate as release ready based on local tests.
- Free-agent notice 158486, military notice 160592 and other queued events retain their review state. This change does not remove players or infer registration status from absence alone.
- Drive CI, full roster/source reconciliation, deployment-time evidence, legacy public classification, workflow policy, actual release enforcement and real admin storage remain independent gates.
- No production Supabase data or function deployment, no protected PR merges, no main push, no ChatGPT automation edits.

## Maintenance and rollback

Edit the reviewed correction registry only with source evidence. Run `python scripts/build_player_corrections_v2.py` and commit the registry and generated JS together. `--check` rejects source drift and stale compiled code; never repair that failure by merely refreshing a hash. Rerun the source, HTTP, profile, Chromium and full audit gates on the exact resulting commit/base.

Rollback this candidate by reverting its isolated commit; originals need no restoration. Remove projection entrypoints and return to the existing quarantine if a projection source becomes uncertain. Never resolve a failed guard by skipping a row or by moving private records to a new ID.

## Candidate identity correspondence

The original ID is preserved in original sources. Only the verified pro source projects to the candidate ID; existing national/common ownership is not reassigned.

| Original ID | Candidate pro ID | Public pro name |
|---|---|---|
| KVL-P-001620 | KVL-P-001817 | 김규민 |
| KVL-P-001621 | KVL-P-001818 | 한선수 |
| KVL-P-001622 | KVL-P-001819 | 류 |
| KVL-P-001623 | KVL-P-001820 | 케트진스키 |
| KVL-P-001624 | KVL-P-001821 | 조재영 |
| KVL-P-001625 | KVL-P-001822 | 서현일 |
| KVL-P-001626 | KVL-P-001823 | 최준혁 |
| KVL-P-001627 | KVL-P-001824 | 정의영 |
| KVL-P-001628 | KVL-P-001825 | 김민재 |
| KVL-P-001629 | KVL-P-001826 | 김영태 |
| KVL-P-001630 | KVL-P-001827 | 이준호 |
| KVL-P-001631 | KVL-P-001828 | 임재영 |
| KVL-P-001632 | KVL-P-001829 | 장추안 |
| KVL-P-001633 | KVL-P-001830 | 황승빈 |
| KVL-P-001634 | KVL-P-001831 | 김진영 |
| KVL-P-001635 | KVL-P-001832 | 최민호 |
| KVL-P-001636 | KVL-P-001833 | 레오 |
| KVL-P-001637 | KVL-P-001834 | 이재현 |
| KVL-P-001638 | KVL-P-001835 | 이준협 |
| KVL-P-001639 | KVL-P-001836 | 이승준 |
| KVL-P-001640 | KVL-P-001837 | 배준솔 |
| KVL-P-001641 | KVL-P-001838 | 이시우 |
| KVL-P-001642 | KVL-P-001839 | 장아성 |
| KVL-P-001643 | KVL-P-001840 | 송원근 |
| KVL-P-001644 | KVL-P-001841 | 이시몬 |
| KVL-P-001645 | KVL-P-001842 | 한태준 |
| KVL-P-001646 | KVL-P-001843 | 박상우 |
| KVL-P-001647 | KVL-P-001844 | 김영준 |
| KVL-P-001648 | KVL-P-001845 | 박준혁 |
| KVL-P-001649 | KVL-P-001846 | 이유빈 |
| KVL-P-001650 | KVL-P-001847 | 김동민 |
| KVL-P-001651 | KVL-P-001848 | 김동영 |
