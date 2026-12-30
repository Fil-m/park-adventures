/* Кореневий застосунок SPA «Паркові пригоди» (Vue 3 + vue3-sfc-loader). */
(function () {
  const { createApp, defineAsyncComponent } = Vue;
  const { loadModule } = window['vue3-sfc-loader'];

  const appVersion = Date.now();
  const loaderOptions = {
    moduleCache: { vue: Vue },
    async getFile(url) {
      const res = await fetch(url + (url.includes('?') ? '&' : '?') + 'v=' + appVersion);
      if (!res.ok) throw new Error('Не вдалося завантажити ' + url);
      return {
        getContentData: (asBinary) => asBinary ? res.arrayBuffer() : res.text(),
      };
    },
    addStyle(textContent) {
      const style = document.createElement('style');
      style.textContent = textContent;
      document.head.appendChild(style);
    },
  };

  function csrfToken() {
    const m = document.cookie.match(/csrftoken=([^;]+)/);
    return m ? m[1] : '';
  }

  const app = createApp({
    data() {
      let pendingJoin = '';
      try { pendingJoin = localStorage.getItem('pendingJoin') || ''; } catch (e) {}
      return { loading: true, me: null, providers: {}, view: null,
               email: '', password: '', authError: '', authBusy: false,
               pendingJoin: pendingJoin, joinInfo: '', joinError: '',
               playGroupId: null, playMode: false };
    },
    computed: {
      notConfigured() {
        const names = { google: 'Google', facebook: 'Facebook', telegram: 'Telegram' };
        return Object.keys(names).filter(k => !this.providers[k] || !this.providers[k].configured).map(k => names[k]);
      },
    },
    methods: {
      async attemptJoin() {
        const code = this.pendingJoin;
        if (!code || !this.me) return;
        this.pendingJoin = '';
        try { localStorage.removeItem('pendingJoin'); } catch (e) {}
        try {
          const res = await fetch('/api/groups/join/', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
            body: JSON.stringify({ code }),
          });
          let data = {};
          try { data = await res.json(); } catch (e) {}
          if (!res.ok) {
            this.joinError = data.error || 'Не вдалося приєднатися за запрошенням';
          } else if (data.joined) {
            this.joinInfo = 'Ти приєднався до групи «' + data.group_name + '» (модератор: ' + data.moderator + ')';
            this.view = 'player';
          } else if (data.message) {
            this.joinInfo = data.message;
          }
          await this.loadMe();
        } catch (e) {
          this.joinError = 'Помилка мережі під час приєднання';
        }
      },
      async emailAuth(isRegister) {
        this.authError = '';
        if (!this.email || !this.password) { this.authError = 'Введи email і пароль'; return; }
        this.authBusy = true;
        try {
          const url = isRegister ? '/api/auth/register/' : '/api/auth/login/';
          const res = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
            body: JSON.stringify({ email: this.email, password: this.password }),
          });
          let data = {};
          try { data = await res.json(); } catch (e) {}
          if (!res.ok) { this.authError = data.error || data.detail || ('Помилка ' + res.status); return; }
          this.password = '';
          await this.loadMe();
        } catch (e) {
          this.authError = 'Помилка мережі. Спробуй ще раз.';
        } finally {
          this.authBusy = false;
        }
      },
      roleLabel(role) {
        return { owner: 'Власник', moderator: 'Модератор', player: 'Гравець' }[role] || role;
      },
      setView(v) { this.view = v; },
      async loadProviders() {
        try {
          const res = await fetch('/api/auth/providers/');
          if (res.ok) this.providers = await res.json();
        } catch (e) { console.error(e); }
      },
      async loadMe() {
        try {
          const res = await fetch('/api/me/', { headers: { 'Accept': 'application/json' } });
          if (res.ok) {
            this.me = await res.json();
            if (this.pendingJoin) { await this.attemptJoin(); return; }
            const allowed = this.allowedViews();
            if (!this.view || !allowed.includes(this.view)) {
              this.view = allowed[0];
            }
            if (this.playMode) this.view = 'player';
          } else {
            this.me = null;
          }
        } catch (e) { console.error(e); this.me = null; }
      },
      allowedViews() {
        if (!this.me) return [];
        if (this.me.role === 'owner') return ['owner', 'moderator', 'player'];
        if (this.me.role === 'moderator') return ['moderator', 'player'];
        return ['player'];
      },
      async logout() {
        try {
          await fetch('/accounts/logout/', { method: 'POST', headers: { 'X-CSRFToken': csrfToken() } });
        } catch (e) { console.error(e); }
        window.location.href = '/';
      },
    },
    mounted() {
      try {
        const params = new URLSearchParams(window.location.search);
        const code = params.get('join');
        if (code) {
          this.pendingJoin = code.trim().toUpperCase();
          localStorage.setItem('pendingJoin', this.pendingJoin);
          params.delete('join');
          const qs = params.toString();
          history.replaceState(null, '', window.location.pathname + (qs ? '?' + qs : ''));
        }
      } catch (e) { console.error(e); }
      try {
        const params = new URLSearchParams(window.location.search);
        const play = params.get('play');
        if (play && /^\d+$/.test(play)) {
          this.playGroupId = Number(play);
          this.playMode = true;
          params.delete('play');
          const qs = params.toString();
          history.replaceState(null, '', window.location.pathname + (qs ? '?' + qs : ''));
        }
      } catch (e) { console.error(e); }
      this.loadProviders();
      this.loadMe().finally(() => { this.loading = false; });
    },
  });

  const components = {
    'park-game': 'ParkGame',
    'player-home': 'PlayerHome',
    'moderator-panel': 'ModeratorPanel',
    'owner-panel': 'OwnerPanel',
  };
  Object.entries(components).forEach(([tag, file]) => {
    app.component(tag, defineAsyncComponent(() => loadModule(`/static/components/${file}.vue`, loaderOptions)));
  });

  app.config.errorHandler = (err, instance, info) => {
    console.error('Vue error:', err, info);
    const el = document.createElement('div');
    el.className = 'alert alert-danger';
    el.style.cssText = 'position:fixed;bottom:8px;left:8px;right:8px;z-index:9999;';
    el.textContent = 'Помилка інтерфейсу: ' + (err && err.message ? err.message : err);
    document.body.appendChild(el);
  };

  app.mount('#app');
})();
