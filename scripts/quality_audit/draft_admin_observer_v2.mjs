/** Passive observer for an existing operator session. No action, navigation,
 * authentication, request headers, tracing, screenshots or network writes.
 * Only call after initial load, before the operator authenticates. */
import {decodePublicModel} from './draft_live_readonly_v2.mjs';
import {replay} from './draft_storage_v2.mjs';

const repo='https://api.github.com/repos/kvolleylab/kvolleylab';
const branch='data/draft-board';
const need = ok => { if (!ok) throw Error('Incomplete draft observation'); };

export function observeOperator(page) {
  const initial = new URL(page.url()), division=initial.searchParams.get('gender');
  need(initial.origin==='https://kvolleylab.com' ||
    initial.protocol==='http:' && initial.hostname==='127.0.0.1');
  need(initial.pathname==='/v-league-draft.html' && initial.searchParams.get('season')==='2026-27' &&
       ['M','W'].includes(division));
  const file='data/drafts/2026-27/'+(division==='M'?'men':'women')+'.json';
  const endpoint=repo+'/contents/'+file;
  let login, permission, start, ack, count=0, receipt=null, failed=false, sequence=Promise.resolve();
  const checkView = async pattern => {
    await page.waitForFunction(re=>!document.querySelector('#adminBar').hidden &&
      new RegExp(re).test(document.querySelector('#saveStatus').textContent),pattern,{timeout:5000});
    need(page.url()===initial.href);
  };
  const consume = async res => {
    const url = new URL(res.url()), method=res.request().method();
    if (url.origin!=='https://api.github.com') return;
    if (![repo,'https://api.github.com/user',endpoint].includes(url.origin+url.pathname)) {
      need(method==='GET'); return;
    }
    need(res.frame()===page.mainFrame() && res.status()===200 && !res.fromServiceWorker());
    if (url.href===repo) {
      need(!start && !permission && method==='GET' && (await res.json()).permissions?.push===true);
      permission='push'; return;
    }
    if (url.href==='https://api.github.com/user') {
      need(!start && !login && method==='GET');
      login=(await res.json()).login; need(typeof login==='string' && login.length); return;
    }
    need(login && permission && url.origin+url.pathname===endpoint);
    if (method==='PUT') {
      need(start && !ack && url.href===endpoint && ++count===1);
      const {branch:target,sha}=res.request().postDataJSON();
      const {commit,content}=await res.json();
      need(target===branch && sha===start.evidence.git_blob_sha &&
           /^[0-9a-f]{40}$/.test(commit.sha) && /^[0-9a-f]{40}$/.test(content.sha));
      ack={commit:commit.sha,putBase:sha,putBlob:content.sha,savedRevision:start.model.revision+1};
      await checkView('^저장 완료 · .* · 버전 '+ack.savedRevision+' · '+ack.commit.slice(0,7)+'$');
      return;
    }
    need(method==='GET' && url.searchParams.toString()==='ref=data%2Fdraft-board');
    const snapshot=decodePublicModel(await res.body(),{kind:'runtime',gender:division,sourcePath:file,ref:branch});
    if (!start) {
      start=snapshot;
      await checkView('^관리자 인증 완료 · 버전 '+start.model.revision+'$');
      return;
    }
    need(ack && !receipt && snapshot.evidence.git_blob_sha===ack.putBlob);
    const {before,after}=replay(start.model,snapshot.model,division);
    need(snapshot.model.audit.at(-1).actor===login && after===ack.savedRevision);
    await checkView('^최신 저장 확인 · 버전 '+after+'$');
    receipt={origin:initial.origin,page:initial.pathname,branch,file,permission,actorMatched:true,
      authRevision:before,...ack,readBlob:snapshot.evidence.git_blob_sha,readRevision:after,readAt:new Date().toISOString()};
  };
  const observe=res=>{sequence=sequence.then(()=>{if (!failed) return consume(res);}).catch(()=>{failed=true;});};
  const invalidate=()=>{failed=true;};
  page.on('response',observe);
  page.on('framenavigated',invalidate);
  return async function finish() {
    page.off('response',observe);
    page.off('framenavigated',invalidate);
    await sequence;
    login=start=null;
    need(!failed && receipt && count===1 && page.url()===initial.href);
    return receipt;
  };
}
