<template>
  <div>
    <div v-if="error" class="alert alert-danger">{{ error }} <button class="btn-close" @click="error=''"></button></div>

    <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
      <h3 class="m-0 me-auto">Панель власника</h3>
      <button class="btn btn-sm" :class="tab === 'users' ? 'btn-primary' : 'btn-outline-secondary'" @click="tab = 'users'">Користувачі</button>
      <button class="btn btn-sm" :class="tab === 'groups' ? 'btn-primary' : 'btn-outline-secondary'" @click="tab = 'groups'">Групи та прогрес</button>
      <button v-if="!me.offline" class="btn btn-sm" :class="tab === 'offline' ? 'btn-primary' : 'btn-outline-secondary'" @click="tab = 'offline'">📴 Без інтернету</button>
    </div>

    <!-- КОРИСТУВАЧІ -->
    <template v-if="tab === 'users'">
      <div class="card panel-card mb-3">
        <div class="card-body">
          <div class="d-flex gap-2 flex-wrap">
            <input class="form-control" style="max-width: 360px" v-model.trim="q" placeholder="Пошук: email / ім'я / username" @keyup.enter="loadUsers">
            <button class="btn btn-outline-primary" @click="loadUsers">Знайти</button>
          </div>
        </div>
      </div>
      <div class="card panel-card">
        <div class="table-responsive">
          <table class="table table-sm table-dark mb-0">
            <thead><tr><th>Користувач</th><th>Email</th><th>Роль</th><th>Групи</th><th>Дії</th></tr></thead>
            <tbody>
              <tr v-for="u in users" :key="u.id">
                <td>{{ u.name || u.username }} <span class="text-secondary small">@{{ u.username }}</span></td>
                <td>{{ u.email }}</td>
                <td>
                  <span class="badge" :class="{ 'bg-purple': u.role === 'owner', 'bg-blue': u.role === 'moderator', 'bg-secondary': u.role === 'player' }">{{ roleLabel(u.role) }}</span>
                </td>
                <td class="small text-secondary">{{ (u.groups || []).join(', ') || '—' }}</td>
                <td class="text-nowrap">
                  <template v-if="u.role !== 'owner'">
                    <button v-if="u.role !== 'moderator'" class="btn btn-sm btn-outline-success me-1" @click="setRole(u, 'moderator')">Зробити модератором</button>
                    <button v-if="u.role === 'moderator'" class="btn btn-sm btn-outline-warning" @click="setRole(u, 'player')">Зняти модератора</button>
                  </template>
                  <span v-else class="text-secondary small">власник</span>
                </td>
              </tr>
              <tr v-if="!users.length"><td colspan="5" class="text-center text-secondary py-3">Нічого не знайдено</td></tr>
            </tbody>
          </table>
        </div>
      </div>
      <p class="text-secondary small mt-2">
        Власник бачить усіх. Модератори збирають групи, додають гравців і проводять ігри; їхні групи — нижче у вкладці «Групи та прогрес».
      </p>
    </template>

    <!-- ГРУПИ -->
    <template v-else-if="tab === 'groups'">
      <div class="d-flex justify-content-between align-items-center mb-2">
        <span class="text-secondary">Груп: {{ overview.length }} · оновлюється кожні 5 с</span>
        <button class="btn btn-sm btn-outline-secondary" @click="loadOverview">↻ Оновити</button>
      </div>
      <div v-if="!overview.length" class="alert alert-info">Ще немає жодної групи.</div>
      <div class="card panel-card mb-3" v-for="g in overview" :key="g.id">
        <div class="card-header d-flex flex-wrap gap-2 justify-content-between">
          <span class="fw-bold">{{ g.name }}</span>
          <span class="text-secondary small">Модератор: {{ g.moderator.name || g.moderator.username }} · гравців: {{ g.members.length }}</span>
        </div>
        <div class="table-responsive">
          <table class="table table-sm table-dark mb-0">
            <thead>
              <tr>
                <th>Гравець</th><th>Доступ</th>
                <th>🪵</th><th>⛓️</th><th>🪙</th>
                <th>🏰</th><th>⚒️</th><th>✨</th>
                <th>❤️</th><th>🐉</th>
                <th>Оновлено</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in g.members" :key="m.user.id">
                <td>{{ m.user.name || m.user.username }} <span class="text-secondary small">{{ m.user.email }}</span></td>
                <td><span class="badge" :class="m.can_play ? 'bg-success' : 'bg-secondary'">{{ m.can_play ? 'так' : 'ні' }}</span></td>
                <td>{{ m.state.wood }}</td><td>{{ m.state.iron }}</td><td>{{ m.state.gold }}</td>
                <td>{{ m.state.castle }}</td><td>{{ m.state.forge }}</td><td>{{ m.state.magic }}</td>
                <td>{{ m.state.life }}/{{ m.state.life_max }}</td>
                <td>{{ m.state.dragon_life }}/{{ m.state.dragon_max }}</td>
                <td class="text-secondary small">{{ (m.state.updated_at || '').replace('T', ' ').slice(0, 16) }}</td>
              </tr>
              <tr v-if="!g.members.length"><td colspan="11" class="text-center text-secondary py-2">Гравців немає</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>

    <!-- БЕЗ ІНТЕРНЕТУ (сервер на телефоні) -->
    <template v-else-if="tab === 'offline' && !me.offline">
      <div class="card panel-card mb-3">
        <div class="card-header fw-bold">📴 Провести гру без інтернету — сервер на твоєму телефоні</div>
        <div class="card-body">
          <p class="mb-2">
            Немає інтернету на місці? Твій телефон може сам стати сервером гри: вмикаєш точку доступу (хотспот),
            діти підключаються до неї своїми телефонами і відкривають сайт. Інтернет для цього не потрібен.
            Сканер QR працює, бо офлайн-сервер віддає сайт через https.
          </p>
          <a class="btn btn-primary mb-3" href="/api/owner/offline-bundle/" download>⬇️ Завантажити офлайн-комплект (~21 МБ)</a>
          <ol class="mb-3">
            <li>На телефоні встанови <b>Termux</b> (безкоштовно з F-Droid / Play). Один раз виконай у ньому:<br>
              <code>pkg update &amp;&amp; pkg install python openssl</code></li>
            <li>Файл <code>park-offline.tar.gz</code> (кнопка вище) ляже у «Завантаження».</li>
            <li>У Termux виконай:<br>
              <code>termux-setup-storage</code><br>
              <code>cd ~/storage/downloads</code><br>
              <code>tar xzf park-offline.tar.gz</code><br>
              <code>cd park-offline</code><br>
              <code>python park_offline.py</code></li>
            <li>Перший запуск спитає email і пароль власника — це твій вхід. Скрипт покаже посилання
              <code>https://…:8443/</code> та намалює QR, щоб діти приєдналися.</li>
            <li>Увімкни точку доступу. Діти відкривають посилання (або сканують QR), один раз натискають
              «Додатково» → «Перейти на сайт», реєструються і грають. Ти заходиш як власник і керуєш грою, як завжди.</li>
          </ol>
          <div class="small text-secondary mt-3">
            Після завантаження інтернет не потрібен: гра, база і всі налаштування працюють із телефона.
            Дані лежать у теці <code>park-offline/data</code>; зупинити сервер — Ctrl+C у Termux.
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script>
export default {
  props: ['me'],
  emits: ['reload'],
  data() {
    return { tab: 'users', users: [], overview: [], q: '', error: '', timer: null };
  },
  methods: {
    roleLabel(r) { return { owner: 'Власник', moderator: 'Модератор', player: 'Гравець' }[r] || r; },
    csrf() { const m = document.cookie.match(/csrftoken=([^;]+)/); return m ? m[1] : ''; },
    async api(url, opts) {
      const res = await fetch(url, opts);
      let data = null;
      try { data = await res.json(); } catch (e) { data = null; }
      if (!res.ok) throw new Error((data && (data.error || data.detail)) || ('Помилка ' + res.status));
      return data;
    },
    async loadUsers() {
      try {
        this.users = await this.api('/api/owner/users/?q=' + encodeURIComponent(this.q));
      } catch (e) { this.error = e.message; }
    },
    async setRole(u, role) {
      try {
        await this.api(`/api/owner/users/${u.id}/role/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': this.csrf() },
          body: JSON.stringify({ role }),
        });
        await this.loadUsers();
        await this.loadOverview();
      } catch (e) { this.error = e.message; }
    },
    async loadOverview() {
      try {
        const data = await this.api('/api/owner/overview/');
        this.overview = data.groups || [];
      } catch (e) { this.error = e.message; }
    },
  },
  mounted() {
    this.loadUsers();
    this.loadOverview();
    this.timer = setInterval(() => { if (this.tab === 'groups') this.loadOverview(); }, 5000);
  },
  beforeUnmount() { if (this.timer) clearInterval(this.timer); },
};
</script>
