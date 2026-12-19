(() => {
const TEAM={일본:['Japan','P01'],브라질:['Brazil','P02'],폴란드:['Poland','P03'],이란:['Iran','P04'],미국:['USA','P05'],프랑스:['France','P06'],아르헨티나:['Argentina','P07'],이탈리아:['Italy','P08'],캐나다:['Canada','P09'],벨기에:['Belgium','P10'],쿠바:['Cuba','P11'],슬로베니아:['Slovenia','P12'],독일:['Germany','P13'],세르비아:['Serbia','P14'],튀르키예:['Türkiye','P15'],불가리아:['Bulgaria','P16'],중국:['China','P17'],우크라이나:['Ukraine','P18']};
const VENUE={중국:['China','린이'],브라질:['Brazil','브라질리아'],캐나다:['Canada','오타와'],프랑스:['France','오를레앙'],폴란드:['Poland','글리비체'],슬로베니아:['Slovenia','류블랴나'],세르비아:['Serbia','베오그라드'],미국:['USA','시카고'],일본:['Japan','오사카'],'중국(닝보)':['China','닝보']};

  const finalRounds = ['Quarterfinal', 'Quarterfinal', 'Quarterfinal', 'Quarterfinal',
    'Semifinal', 'Semifinal', '3rd Place', 'Final'];

  function team(name) {
    const [english, participant] = TEAM[name];
    return {name_ko:name, name_en:english, participant_id:'KVL-COMP-000001-' + participant};
  }

  function toMatch(row, index) {
    const [date, time, week, home, away, result, place] = row;
    const [country, city] = VENUE[place];
    const [homeSets, awaySets] = result.split('-').map(Number);
    const finals = week === 4;
    return {
      match_id: 'KVL-M-' + String(index + 1).padStart(6, '0'),
      competition_id: 'KVL-COMP-000001', season: 2026,
      stage: finals ? 'finals' : 'preliminary', week,
      round: finals ? finalRounds[index - 108] : 'Week ' + week,
      date_kst: date, time_kst: time, datetime_kst: date + 'T' + time + ':00+09:00',
      timezone: 'Asia/Seoul', home: team(home), away: team(away),
      venue: {country_ko:place.split('(')[0], country_en:country, city_ko:city},
      status: 'completed', score: {home_sets:homeSets, away_sets:awaySets},
      source_text: home + ' ' + result + ' ' + away
    };
  }

  let pending;
  function load() {
    if (!pending) {
      pending = fetch('data/matches/vnl-2026-calendar.json', {cache:'no-store'})
        .then(response => {
          if (!response.ok) throw new Error('VNL calendar ' + response.status);
          return response.json();
        })
        .then(calendar => calendar.matches.map(toMatch))
        .catch(error => { pending = undefined; throw error; });
    }
    return pending;
  }
  window.KVLVnl2026Calendar = {load};
})();
