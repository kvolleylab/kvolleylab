/** Compare the first post-baseline draft change, never write or authenticate.
 * Git and a public refresh cannot establish how an administrator saved.
 * Keep actor, reasons, payloads and audit entries entirely out of stdout.
 */
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {isDeepStrictEqual as same} from 'node:util';
import {fileURLToPath} from 'node:url';
import {resolve} from 'node:path';
import {applyCommand, validate} from '../../assets/js/draft-board-core.mjs';

export const baseline = '76f596a4d8a6e082a85083b2ccae8427d4df1de5';
const ref = 'refs/remotes/origin/data/draft-board';
const files = {M:'data/drafts/2026-27/men.json', W:'data/drafts/2026-27/women.json'};
const need = value => { if (!value) throw Error('unverified'); };
const hash = value => createHash('sha256').update(value).digest('hex');

function replayOptions(row) {
  const value = row.after;
  if (row.action === 'draw_move') return [{value: value.findIndex(d => d.id === row.target)}];
  if (row.action === 'trade_cancel') return [{cascade:false}, {cascade:true}];
  if (row.action === 'trainee') {
    const prev = row.before.entries, next = value.entries;
    const removed = prev.filter(x => !next.some(y => y.id === x.id));
    if (removed.length) return [{remove_id:removed[0].id}];
    const entry = next.find(x => !prev.some(y => same(x,y)));
    if (!entry) return [{value}];
    const {id, ...fields} = entry;
    return [{value:fields, entry_id:id === row.id ? undefined : id}];
  }
  return [{value, correct_actual_team:row.action === 'result'}];
}

export function replay(before, after, division) {
  for (const state of [before, after]) {
    validate(state);
    need(state.division === division && state.season === '2026-27');
    need(state.audit.every((entry,i) => entry.revision === i + 1));
  }
  const row = after.audit.at(-1);
  need(after.revision === before.revision+1 && same(before.audit, after.audit.slice(0,-1)));
  need(typeof row.at === 'string' && row.at === after.updated_at && Number.isFinite(Date.parse(row.at)) &&
       typeof row.id === 'string' && row.id.trim() && !same(row.before, row.after));
  const content = ({audit,revision,updated_at,...rest}) => rest;
  need(!same(content(before),content(after)));
  need(replayOptions(row).some(extra => {
    try {
      const next = applyCommand(before,{type:row.action,target:row.target,reason:row.reason,...extra},
                                {now:row.at,id:row.id,actor:row.actor});
      return same(next,after);
    } catch { return false; }
  }));
  return {division, before:before.revision, after:after.revision};
}

export function firstChange(root, start=baseline) {
  const git = (...args) => execFileSync('git', ['--no-replace-objects',...args], {
    cwd:root, timeout:10000, maxBuffer:4*1024*1024, stdio:['ignore','pipe','pipe'],
    env:{PATH:process.env.PATH,GIT_NO_LAZY_FETCH:'1',GIT_OPTIONAL_LOCKS:'0',GIT_TERMINAL_PROMPT:'0'}
  });
  const id = rev => git('rev-parse','--verify',rev).toString().trim();
  const tip = id(ref+'^{commit}');
  if (tip === start) return null;
  const chain = git('rev-list','--first-parent','--reverse',start+'..'+tip).toString().trim().split('\n');
  need(chain.length && chain.length <= 500);
  let prior = start;
  for (const commit of chain) {
    need(/^[a-f0-9]{40}$/.test(commit) && id(commit+'^1') === prior);
    const changed = git('diff-tree','-r','--no-renames','--name-only','-z',prior,commit,'--',...Object.values(files))
      .toString().split('\0').filter(Boolean);
    if (changed.length) {
      const edits = [];
      for (const file of changed) {
        const division = Object.keys(files).find(key => files[key] === file);
        need(division);
        const raw = revision => {
          need(git('ls-tree',revision,'--',file).toString().startsWith('100644 blob '));
          return git('cat-file','blob',revision+':'+file);
        };
        const a=raw(prior), b=raw(commit);
        const before=JSON.parse(a), after=JSON.parse(b);
        if (same(before,after)) continue;
        // DraftStore serializes the entire model. Duplicate keys and partial edits are insufficient.
        need(b.equals(Buffer.from(JSON.stringify(after,null,2)+'\n')));
        edits.push({...replay(before,after,division), commit, oldBlob:id(prior+':'+file),
                    blob:id(commit+':'+file), model:hash(b)});
      }
      if (edits.length) {
        need(edits.length===1 && git('rev-list','--parents','-n','1',commit).toString().trim().split(' ').length===2);
        need(id(ref+'^{commit}')===tip);
        return edits[0];
      }
    }
    prior = commit;
  }
  need(prior===tip);
  return null;
}

// Comparing evidence is deliberately separate from accepting its provenance.
// A supplied file, screenshot, commit message or cron job alone never grants a pass.
export function compareEvidence(edit, ui, publicReport) {
  if (!edit) return 'WAITING';
  try {
    need(edit.after===edit.before+1 && Object.hasOwn(files,edit.division));
    need(ui.origin==='https://kvolleylab.com' && ui.page==='/v-league-draft.html' &&
         ui.branch==='data/draft-board' && ui.file===files[edit.division] &&
         ui.permission==='push' && ui.actorMatched===true &&
         ui.authRevision===edit.before && ui.putBase===edit.oldBlob &&
         ui.commit===edit.commit && ui.putBlob===edit.blob && ui.savedRevision===edit.after &&
         ui.readBlob===edit.blob && ui.readRevision===edit.after);
    need(publicReport.kind==='draft-public-ui-read-only' && publicReport.base_url===ui.origin &&
         publicReport.production_writes_performed===false && publicReport.public_ui_outcome==='PASS' &&
         publicReport.runtime_read_outcome==='PASS' && publicReport.results.length===6 &&
         Date.parse(publicReport.started_at)>=Date.parse(ui.readAt) &&
         Date.parse(publicReport.finished_at)>=Date.parse(publicReport.started_at));
    for (const gender of ['M','W']) for (const width of [1440,390,360]) {
      const row=publicReport.results.find(x=>x.id==='draft:public-ui:'+gender+':'+width);
      const view=row.observed, source=view.source;
      need(row.outcome==='PASS' && row.asset_verification.outcome==='PASS' &&
           row.resource_verification.outcome==='PASS' && row.network_guard.non_read_attempts===0 &&
           /^[a-f0-9]{64}$/.test(row.screenshot_sha256) &&
           view.runtime_read_confirmed===true && view.source_fallback===false && view.gender===gender &&
           source.kind==='runtime' && source.ref===ui.branch && source.path===files[gender] &&
           view.rendered_revision===source.revision);
      if (gender===edit.division) need(source.revision===edit.after &&
        source.git_blob_sha===edit.blob && source.model_sha256===edit.model);
    }
    return 'MATCH_REQUIRES_REVIEW';
  } catch { return 'INCOMPLETE'; }
}

if (process.argv[1] && resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  try {
    const edit=firstChange(process.cwd());
    if (process.argv.includes('--stage')) {
      console.log(JSON.stringify(edit ? {status:'NEEDS_UI',...edit} : {status:'WAITING'}));
    } else if (process.argv.includes('--compare')) {
      if (!edit) process.exit(0);
      const {readFileSync}=await import('node:fs');
      const {ui,publicReport}=JSON.parse(readFileSync(0,'utf8'));
      const status=compareEvidence(edit,ui,publicReport);
      const proof=status==='MATCH_REQUIRES_REVIEW' ?
        {ui_sha256:hash(JSON.stringify(ui)),public_sha256:hash(JSON.stringify(publicReport))} : {};
      console.log(JSON.stringify({status,...edit,...proof}));
    } else if (edit) console.log(JSON.stringify({status:'NEEDS_UI',...edit}));
  } catch {
    console.log(JSON.stringify({status:'UNVERIFIED'}));
    process.exitCode=1;
  }
}
