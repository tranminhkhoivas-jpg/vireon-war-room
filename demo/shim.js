// Static (GitHub Pages) shim for the War Room page: answers the page's /api/* calls from snapshot files and the saved runs,
// so Replay, saved briefs and every card work with no server and no key. Live Play and new briefs need server.py + a key.
(() => {
  const RUNS = '../warroom/runs/';
  const NOKEY = 'This hosted copy has no server and no AI key: live Play and new briefs are off. Use Replay and the saved briefs, or run python atenos-strategy/warroom/server.py locally.';
  const of = window.fetch.bind(window);
  const J = o => Promise.resolve(new Response(JSON.stringify(o), { headers: { 'Content-Type': 'application/json' } }));
  window.fetch = (u, o) => {
    if (typeof u === 'string' && u.startsWith('/api/')) {
      const x = new URL(u, location.origin), p = x.pathname, q = x.searchParams;
      if (p === '/api/scan') return of('api/scan.json');
      if (p === '/api/runs') return of('api/runs.json');
      if (p === '/api/predict') return of('api/predict/' + encodeURIComponent(q.get('move') || 'hold-sea') + '.json').then(r => r.ok ? r : of('api/predict/hold-sea.json'));
      if (p === '/api/synthesis') return of(RUNS + encodeURIComponent(q.get('file')));
      if (p === '/api/synthesize') return J({ error: NOKEY });
      if (p === '/api/choose') return J({ ok: true });
    }
    return of(u, o);
  };
  class StaticEvents {
    constructor(u) {
      this.onmessage = null; this.onerror = null; this.closed = false;
      const x = new URL(u, location.origin);
      if (x.pathname === '/api/replay') {
        const f = x.searchParams.get('file'), d = +(x.searchParams.get('delay') || 0.6) * 1000;
        of(RUNS + encodeURIComponent(f)).then(r => r.json()).then(async t => {
          for (const e of t.events || []) {
            if (this.closed) return;
            this._m(e);
            await new Promise(r => setTimeout(r, ['actor', 'world', 'company'].includes(e.type) ? d : d / 3));
          }
          this._m({ type: 'saved', file: f });
        });
      } else setTimeout(() => this._m({ type: 'error', error: NOKEY }), 50);
    }
    _m(e) { if (!this.closed && this.onmessage) this.onmessage({ data: JSON.stringify(e) }); }
    close() { this.closed = true; }
  }
  window.EventSource = StaticEvents;
})();
