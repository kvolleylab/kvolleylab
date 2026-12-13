(() => {
  const nativeFetch = window.fetch.bind(window);
  const matchUrl = new URL('data/matches/vnl-2026-men.json', document.baseURI);
  const resultUrl = new URL('data/results/vnl-2026-men-results.json', document.baseURI);
  const jsonResponse = data => new Response(JSON.stringify(data), {
    headers: {'Content-Type': 'application/json;charset=utf-8'}
  });

  function asResult(row) {
    const {match_id, home_sets, away_sets, sets} = row;
    return {
      result_id: match_id + '-R2', match_id, status: 'final',
      winner: {side: home_sets > away_sets ? 'home' : 'away'},
      final_score: {home_sets, away_sets, display: home_sets + '-' + away_sets},
      sets: sets.map(({home, away}, i) => ({set: i + 1, home_points: home, away_points: away})),
      set_scores_status: 'confirmed'
    };
  }

  window.fetch = (input, init) => {
    const url = new URL(input instanceof Request ? input.url : input, document.baseURI);
    const method = init?.method || input?.method || 'GET';
    if (method === 'GET' && url.origin === matchUrl.origin) {
      if (url.pathname === matchUrl.pathname) {
        return window.KVLVnl2026Calendar.load().then(matches =>
          jsonResponse({competition_id:'KVL-COMP-000001', timezone:'Asia/Seoul', matches}));
      }
      if (url.pathname === resultUrl.pathname) {
        return nativeFetch('data/results/vnl-2026-men-set-scores.json', {cache:'no-store'})
          .then(response => {
            if (!response.ok) throw new Error('VNL set scores ' + response.status);
            return response.json();
          })
          .then(data => jsonResponse({competition_id:data.competition_id, results:data.matches.map(asResult)}));
      }
    }
    return nativeFetch(input, init);
  };
})();
