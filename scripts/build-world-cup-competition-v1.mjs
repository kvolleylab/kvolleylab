// Project reviewed facts into Competition Engine V2; never ingest unreviewed results.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {validateWorldCup,worldCupView} from '../assets/js/world-cup-model-v1.mjs';
const root=fileURLToPath(new URL('../',import.meta.url));
const read=p=>JSON.parse(fs.readFileSync(path.join(root,p),'utf8'));
export function projectWorldCup(source,cycle,continentals,event){
 const errors=validateWorldCup(source,cycle,continentals);
 if(errors.length)throw Error(errors.join(', '));
 if(event.status!=='upcoming'||event.schedule.matches.length)throw Error('Only reviewed pre-event draw projection is supported');
 const view=worldCupView(source,cycle,continentals,event.gender),slug=event.id,gender=event.gender==='women'?'여자':'남자';
 const sources=[...new Set([...event.metadataSourceIds,...event.draw.sourceIds,...source.ruleSourceIds,'la28-'+event.gender,'rename'])].map(id=>source.sources.find(s=>s.id===id));
 const groups=new Map(event.pools.flatMap(p=>p.teams.map(code=>[code,p.id])));
 const participants=event.participants.map(t=>({code:t.code,countryId:t.countryId,name:t.nameKo,en:t.nameEn,flag:'https://flagcdn.com/w80/'+t.flagIso2+'.png',group:groups.get(t.code),qualificationRoute:t.qualificationRoute,sourceIds:t.sourceIds}));
 const config={schemaVersion:2,slug,competition:{competitionId:event.id,displayName:`2027 FIVB ${gender} 월드컵`,officialName:event.officialName,season:'2027',gender:event.gender,competitionFamily:'fivb'},structure:{
  presentation:'international-home-v2',heroPresentation:'preserve',meaningPlacement:'before-calendar',divisionLabel:gender+'부',
  hubUrl:`olympic-roadmap.html?cycle=la2028&worldcup=${event.gender}`,hubCategoryLabel:'국가대표팀',hubLabel:'올림픽·대표팀 로드맵',returnLink:{url:`olympic-roadmap.html?cycle=la2028&worldcup=${event.gender}`,label:'대표팀 로드맵'},calendar:true,
  labels:{groupsTab:'조 편성·순위',groupsKpi:'조 편성',groupsKpiUnit:'개 조',standingsTitle:'조 편성·순위',standingsEyebrow:'POOL PLAY',participantsTitle:'참가국',rostersTab:'참가국·선수명단',knockoutTab:'대진·최종순위',knockoutTitle:'대진·최종순위'},
  schedule:{pendingLabel:'경기별 일정 확인 전',stages:['전체','조별리그','16강','8강','준결승','3위결정전','결승']},standings:{mode:'pools-combined',combined:false,overall:false},
  knockout:{mode:'none',showFinalRanking:false,statusLabel:'대회 시작 전 · 결과 미확정',note:'공식 대진 확인 전',emptyMessage:'16강 → 8강 → 준결승 → 결승·3위 결정전. 결선 대진과 경기별 일정은 공식 발표 확인 후 표시합니다.'},
  participants:{mode:'flat',groupLabel:`2027 ${gender} 월드컵 참가국`,linkMode:'team-roster',sort:'name-ko',searchLabels:{label:'참가국 검색',placeholder:'국가명 검색',sortNote:'국가명 가나다순',emptyMessage:'검색한 국가가 없습니다.'}},
  roster:{mode:'full'},overviewMetrics:{scheduleLabel:'전체 일정',schedulePendingLabel:'확인 전',teamUnit:'개국',iconStyle:'solid'},teamResults:{summary:'record',preliminaryStages:['조별리그']},
  genderLinks:{men:'/competition-engine.html?competition=fivb-world-cup-2027-men',women:'/competition-engine.html?competition=fivb-world-cup-2027-women'}
 },hero:{pcImage:'/assets/img/competition-hero/kvl-hero-international-hub-pc-v1.webp',mobileImage:'/assets/img/competition-hero/kvl-hero-international-hub-mobile-v1.webp',alt:'K-Volley Lab 국제 배구 경기장',showImage:true,mode:'photo',position:'center 75%',mobilePosition:'72% center'},seo:{title:`2027 FIVB ${gender} 월드컵 | K-Volley Lab`,description:`2027 FIVB ${gender} 월드컵 조 편성, 참가국, 개최지와 LA28 출전권 안내.`},data:'data.json'};
 const korea=view.koreaPool;
 const data={status:'upcoming',stageLabel:'조 편성 확정',dateLabel:`${event.startDate.replaceAll('-','.')} – ${event.endDate.replaceAll('-','.')}`,startDate:event.startDate,endDate:event.endDate,locationLabel:event.hosts.join(' · '),venueLabel:[...new Set(event.pools.map(p=>p.city))].join(' · '),
  teamCount:event.participantCount,groupCount:event.format.poolCount,matchCount:null,knockoutTeamCount:event.format.poolCount*event.format.advancePerPool,focusTeamCode:'KOR',champion:null,finalRanking:[],matches:[],rosters:{},participants,
  meaning:{eyebrow:'FIVB WORLD CUP · ROAD TO LA28',title:'대회 방식 · 올림픽 출전권',note:source.nameNote},
  qualifications:[
   {id:'format',className:'is-wc',brand:'대회 방식',pill:'조 편성 확정',title:'32개국 · 8개 조',description:`${event.format.poolCount}개 조 · 각 ${event.format.teamsPerPool}개국. 조별 상위 ${event.format.advancePerPool}개국이 16강에 진출한 뒤 토너먼트를 진행합니다.`,foot:`조추첨 ${event.draw.date.replaceAll('-','.')} · 경기별 일정 확인 전`,resultTeams:[]},
   {id:'la28',className:'is-la',brand:'LA28 출전권',pill:`${view.quota}장`,title:'기확보국 제외 상위 3개국',description:source.ruleText,foot:'기확보국: '+view.previous.map(t=>t.nameKo).join(' · '),resultTeams:[]},
   {id:'korea',className:'is-wr',brand:`대한민국 ${gender}대표팀`,pill:korea.id+'조',title:'월드컵 출전 확정',description:korea.teams.map(c=>participants.find(t=>t.code===c).name).join(' · '),foot:`${korea.city} · ${korea.venue} / ${event.korea.routeLabel} · LA28 출전권 아직 미확보`,resultTeams:[]}
  ],
  standings:{pools:event.pools.map(p=>({id:p.id,title:p.id+'조'+(p.teams.includes('KOR')?' · 대한민국':''),venueLabel:p.city+' · '+p.venue,sourceIds:p.sourceIds,rows:p.teams.map(code=>({team:{code},rank:null,wins:null,losses:null,points:null,setRatio:null,pointRatio:null}))}))},
  standingsStatus:'조 편성 확정 · 대회 시작 전',standingsNote:'조추첨 순서로 표시합니다. 경기 전 순위·승패·승점은 미정입니다.',standingsRule:'각 조 상위 2개국이 16강에 진출합니다. 경기 전에는 순위를 산출하지 않습니다.',
  scheduleNote:event.schedule.note,rosterNote:event.roster.note,rosterStatus:'공식 엔트리 확인 전',rosterPendingLabel:event.roster.note,recordNote:`대한민국 ${korea.id}조 · ${korea.city} · ${korea.venue}. ${event.schedule.note}`,
  resources:[...sources.map(s=>({title:s.title,url:s.url})),{title:'LA28 출전권·대표팀 로드맵',url:'https://kvolleylab.com/'+config.structure.hubUrl}],sourceIds:sources.map(s=>s.id),sourceProjection:{path:'data/national/fivb-world-cup-2027-v1.json',eventId:event.id,checkedAt:event.checkedAt},updatedAt:event.updatedAt
 };
 return {config,data};
}
export function outputs(){const source=read('data/national/fivb-world-cup-2027-v1.json'),cycle=read('data/olympics/la2028_v1.json'),continentals=read('data/olympics/la2028-continentals-v1.json');return source.events.map(e=>projectWorldCup(source,cycle,continentals,e));}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 for(const result of outputs())for(const key of ['config','data']){
  const file=path.join(root,'data/competitions',result.config.slug,key+'.json'),content=JSON.stringify(result[key],null,2)+'\n';
  if(process.argv.includes('--check')){if(fs.readFileSync(file,'utf8')!==content)throw Error('Stale projection: '+file);}
  else{fs.mkdirSync(path.dirname(file),{recursive:true});fs.writeFileSync(file,content);}
 }
 console.log(process.argv.includes('--check')?'World Cup projections match reviewed sources':'Generated World Cup common-engine projections');
}
