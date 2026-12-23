import {supabase} from './kvl-supabase-browser-v1.mjs?v=20261124-auth-singleton-v1';

const el = id => document.getElementById(id);
const message = text => { el('status').textContent = text; };

async function init() {
  const response = await fetch('data/member-access-v1.json',{cache:'no-store'});
  if (!response.ok || (await response.json()).signupEnabled !== true) {
    message('현재 회원가입은 열려 있지 않습니다.');
    return;
  }
  const {data,error} = await supabase.auth.getSession();
  if (error) throw error;
  if (data.session) {
    const current = await supabase.auth.getUser();
    const user = current.data?.user;
    if (current.error || !user?.email_confirmed_at || !user.email || user.is_anonymous) {
      message('이메일 인증 후 다시 로그인해 주세요.');
      return;
    }
    const access = await supabase.functions.invoke('member-access',{body:{action:'status'}});
    if (access.data?.access === true) {
      message('이미 이용 가능한 계정입니다. 기존 권한으로 로그인해 주세요.');
      return;
    }
    if (access.error?.context?.status !== 403) throw Error();
    const denied = await access.error.context.json();
    if (denied.account_status !== 'not_enrolled') {
      message('이 계정은 가입을 진행할 수 없습니다. 운영자에게 문의해 주세요.');
      return;
    }
    message(user.email+' 계정의 이메일 인증을 확인했습니다. 일반회원으로 가입하면 국내 선수와 V-리그 외국인 선수를 조회할 수 있습니다.');
    el('confirm').hidden = false;
    el('activate').onclick = async () => {
      const button = el('activate');
      button.disabled = true;
      try {
        const check = await supabase.auth.getUser();
        if (check.error || check.data?.user?.id !== user.id) throw Error();
        const session = await supabase.auth.getSession();
        if (session.data?.session?.user?.id !== user.id) throw Error();
        const result = await supabase.functions.invoke('member-enroll',{
          headers:{Authorization:'Bearer '+session.data.session.access_token},body:{}
        });
        if (result.error || result.data?.code !== 'active') throw Error();
        message('일반회원 가입을 완료했습니다. 로그인 화면에서 계속해 주세요.');
        el('confirm').hidden = true;
      } catch {
        message('가입을 완료하지 못했습니다. 계정 상태를 확인하거나 잠시 후 다시 시도해 주세요.');
      } finally { button.disabled = false; }
    };
    return;
  }

  message('인증 메일의 링크를 열고 이 화면에서 가입을 완료해 주세요.');
  el('request').hidden = false;
  el('signup').onsubmit = async event => {
    event.preventDefault();
    const button = event.currentTarget.querySelector('button');
    if (button.disabled) return;
    button.disabled = true;
    try {
      const result = await supabase.auth.signUp({
        email:el('email').value.trim(), password:el('password').value,
        options:{emailRedirectTo:location.origin+'/member-signup.html?confirmed=1'}
      });
      if (result.error || result.data?.session) throw Error();
      message('가입 가능한 주소라면 인증 메일이 도착합니다. 받은편지함과 스팸함을 확인해 주세요.');
      el('request').hidden = true;
    } catch {
      message('메일을 요청하지 못했습니다. 입력 내용을 확인하고 잠시 후 다시 시도해 주세요.');
    } finally {
      el('password').value = '';
      button.disabled = false;
    }
  };
}
init().catch(()=>message('가입 상태를 확인하지 못했습니다. 잠시 후 다시 시도해 주세요.'));
