<template>
  <div>
    <div v-if="error" class="alert alert-danger alert-dismissible">
      {{ error }}
      <button class="btn-close" @click="error = ''"></button>
    </div>

    <!-- СПИСОК ГРУП -->
    <template v-if="!selected">
      <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
        <h3 class="m-0 me-auto">Мої групи</h3>
        <input class="form-control" style="max-width: 280px" v-model.trim="newName" placeholder="Назва нової групи (напр. «Субота, Шлосспарк»)" @keyup.enter="createGroup">
        <button class="btn btn-primary" :disabled="busy || !newName" @click="createGroup">+ Створити групу</button>
      </div>
      <div v-if="!groups.length" class="alert alert-info">
        Груп ще немає. Створи першу групу, додай у неї гравців і налаштуй параметри гри.
      </div>
      <div class="row row-cards g-3">
        <div class="col-md-6 col-lg-4" v-for="g in groups" :key="g.id">
          <div class="card panel-card">
            <div class="card-body">
              <h4 class="mb-1">{{ g.name }}</h4>
              <div class="text-secondary small">Учасників: {{ g.members_count }}</div>
              <button class="btn btn-primary btn-sm mt-3" @click="openGroup(g.id)">Відкрити →</button>
            </div>
          </div>
        </div>
      </div>
    </template>

    <!-- ГРУПА -->
    <template v-else>
      <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
        <button class="btn btn-sm btn-outline-secondary" @click="backToList">← Групи</button>
        <h3 class="m-0 me-auto">{{ selected.name }}</h3>
        <button class="btn btn-sm btn-outline-warning" @click="newRound">🔄 Новий раунд</button>
        <button class="btn btn-sm btn-outline-danger" @click="deleteGroup">Видалити групу</button>
      </div>
      <div class="mb-3">
        <button class="btn btn-sm" :class="tab === 'players' ? 'btn-primary' : 'btn-outline-secondary'" @click="tab = 'players'">Гравці</button>
        <button class="btn btn-sm ms-2" :class="tab === 'settings' ? 'btn-primary' : 'btn-outline-secondary'" @click="tab = 'settings'">Налаштування гри</button>
        <button class="btn btn-sm ms-2" :class="tab === 'awards' ? 'btn-primary' : 'btn-outline-secondary'" @click="openAwards">🏅 Нагороди</button>
      </div>

      <!-- ЗАПРОШЕННЯ -->
      <div class="card panel-card mb-3">
        <div class="card-body">
          <div class="d-flex flex-wrap align-items-center gap-3">
            <div>
              <div class="text-secondary small">Код запрошення</div>
              <div class="fs-2 fw-bold font-monospace">{{ selected.join_code }}</div>
            </div>
            <div class="flex-grow-1" style="min-width: 240px">
              <div class="text-secondary small mb-1">Посилання для учасників</div>
              <input class="form-control form-control-sm font-monospace" readonly :value="inviteLink" @focus="$event.target.select()">
            </div>
          </div>
          <div class="d-flex flex-wrap gap-2 mt-2 align-items-center">
            <button class="btn btn-sm btn-primary" @click="copyInvite">📋 Копіювати посилання</button>
            <button class="btn btn-sm btn-outline-primary" v-if="canShare" @click="shareInvite">📤 Надіслати</button>
            <button class="btn btn-sm btn-outline-secondary" @click="toggleQr">{{ showQr ? 'Сховати QR' : 'Показати QR' }}</button>
            <button class="btn btn-sm btn-outline-warning" @click="rotateInvite">🔄 Оновити код</button>
            <span class="text-success small" v-if="copyMsg">{{ copyMsg }}</span>
          </div>
          <div v-if="showQr" class="text-center mt-3">
            <div ref="qrbox" class="d-inline-block bg-white p-2 rounded"></div>
            <div class="text-secondary small mt-1">Наведи камеру телефона — відкриється сайт із запрошенням. Або продиктуй код.</div>
          </div>
          <div class="text-secondary small mt-2">Хто відкриє посилання або введе код на сайті — одразу потрапляє в групу з доступом до гри.</div>
        </div>
      </div>

      <!-- ГРАВЦІ -->
      <template v-if="tab === 'players'">
        <div class="card panel-card mb-3">
          <div class="card-body">
            <label class="form-label">Додати гравця (пошук по email / імені / username)</label>
            <div class="d-flex gap-2 flex-wrap">
              <input class="form-control" style="max-width: 340px" v-model.trim="searchQ" placeholder="email або ім'я" @keyup.enter="searchUsers">
              <button class="btn btn-outline-primary" @click="searchUsers">Знайти</button>
            </div>
            <div v-if="searchResults.length" class="mt-3">
              <div class="d-flex align-items-center justify-content-between border-top py-2" v-for="u in searchResults" :key="u.id">
                <div>
                  <strong>{{ u.name || u.username }}</strong>
                  <span class="text-secondary small ms-2">{{ u.email }} · {{ roleLabel(u.role) }}</span>
                </div>
                <button class="btn btn-sm btn-primary" :disabled="isMember(u.id)" @click="addMember(u)">
                  {{ isMember(u.id) ? 'Уже в групі' : 'Додати' }}
                </button>
              </div>
            </div>
            <div class="text-secondary small mt-2" v-if="searchDone && !searchResults.length">Нікого не знайдено. Гравець має спершу зайти на сайт і зареєструватися через Google/Facebook/Telegram.</div>
          </div>
        </div>

        <div class="card panel-card">
          <div class="card-header d-flex justify-content-between align-items-center">
            <span>Гравці групи ({{ selected.members.length }}) — прогрес онлайн</span>
            <button class="btn btn-sm btn-outline-secondary" @click="refresh">↻ Оновити</button>
          </div>
          <div class="table-responsive">
            <table class="table table-sm table-dark mb-0">
              <thead>
                <tr>
                  <th>Гравець</th>
                  <th>Доступ</th>
                  <th>🪵</th><th>⛓️</th><th>🪙</th>
                  <th>🏰</th><th>⚒️</th><th>✨</th>
                  <th>❤️</th><th>🐉</th>
                  <th>Щит / М.щит</th><th>Меч / М.меч</th><th>Елікс.</th><th>Flash</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                <template v-for="m in selected.members" :key="m.user.id">
                <tr>
                  <td>
                    <div class="fw-bold">{{ m.user.name || m.user.username }}</div>
                    <div class="text-secondary small">{{ m.user.email }}</div>
                    <div class="text-secondary small member-log" v-if="m.state.log">{{ m.state.log }}</div>
                  </td>
                  <td>
                    <button class="btn btn-sm" :class="m.can_play ? 'btn-outline-success' : 'btn-outline-secondary'"
                            @click="toggleAccess(m)" :title="m.can_play ? 'Доступ відкрито — натисни, щоб закрити' : 'Доступ закрито — натисни, щоб відкрити'">
                      {{ m.can_play ? 'Видано' : 'Закрито' }}
                    </button>
                  </td>
                  <td>{{ m.state.wood }}</td><td>{{ m.state.iron }}</td><td>{{ m.state.gold }}</td>
                  <td>{{ m.state.castle }}</td><td>{{ m.state.forge }}</td><td>{{ m.state.magic }}</td>
                  <td>{{ m.state.life }}/{{ m.state.life_max }}</td>
                  <td>{{ m.state.dragon_life }}/{{ m.state.dragon_max }}</td>
                  <td>{{ m.state.shield }} / {{ m.state.magic_shield }}</td>
                  <td>{{ m.state.sword }} / {{ m.state.magic_sword }}</td>
                  <td>{{ m.state.elixir }}</td><td>{{ m.state.flash }}</td>
                  <td class="text-nowrap">
                    <button class="btn btn-sm me-1" :class="resEdit === m.user.id ? 'btn-primary' : 'btn-outline-primary'"
                            @click="toggleRes(m)" title="Додати або забрати ресурси гравця">🪵±</button>
                    <button class="btn btn-sm btn-outline-secondary me-1" @click="resetPlayer(m)" title="Скинути прогрес гравця">↺</button>
                    <button class="btn btn-sm btn-outline-danger" @click="removeMember(m)" title="Видалити з групи">✕</button>
                  </td>
                </tr>
                <tr v-if="resEdit === m.user.id" class="res-editor-row">
                  <td colspan="15">
                    <div class="res-editor">
                      <div class="res-line" v-for="r in resourceList" :key="r.key">
                        <span class="res-label">{{ r.icon }} {{ r.label }}</span>
                        <div class="btn-group btn-group-sm" role="group">
                          <button class="btn btn-outline-danger" :disabled="busy || m.state[r.key] <= 0" @click="changeRes(m, r.key, -10)">−10</button>
                          <button class="btn btn-outline-danger" :disabled="busy || m.state[r.key] <= 0" @click="changeRes(m, r.key, -1)">−1</button>
                        </div>
                        <span class="res-val">{{ m.state[r.key] }}</span>
                        <div class="btn-group btn-group-sm" role="group">
                          <button class="btn btn-outline-success" :disabled="busy" @click="changeRes(m, r.key, 1)">+1</button>
                          <button class="btn btn-outline-success" :disabled="busy" @click="changeRes(m, r.key, 10)">+10</button>
                        </div>
                        <input class="form-control form-control-sm res-set" type="number" min="0" max="999999"
                               :value="m.state[r.key]" :disabled="busy" @change="setRes(m, r.key, $event)"
                               title="Встановити точне значення">
                      </div>
                      <div class="text-secondary small">Зміни одразу зберігаються на сервері й видно гравцю в грі.</div>
                    </div>
                  </td>
                </tr>
                </template>
                <tr v-if="!selected.members.length"><td colspan="15" class="text-center text-secondary py-3">Ще немає гравців — додай першого вище.</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>

      <!-- НАЛАШТУВАННЯ -->
      <template v-else-if="tab === 'settings'">
        <div class="alert alert-info small" v-if="saveMsg">{{ saveMsg }}</div>
        <div class="card panel-card mb-3">
          <div class="card-header">Загальне</div>
          <div class="card-body settings-grid">
            <div>
              <label>Кулдаун QR-коду для групи, сек</label>
              <input type="number" min="0" class="form-control num-input" v-model.number="draft.cooldown_seconds">
              <div class="text-secondary small">Спільний на всю групу: після скану коду жоден гравець групи не отримає ресурс, поки не мине час.</div>
            </div>
          </div>
        </div>

        <div class="card panel-card mb-3">
          <div class="card-header d-flex justify-content-between align-items-center">
            <span>QR-коди (код → ресурс → кількість)</span>
            <button class="btn btn-sm btn-outline-primary" @click="addQrRow">+ Додати код</button>
          </div>
          <div class="card-body">
            <div class="row g-2 align-items-center mb-2" v-for="(row, i) in draft.qr" :key="i">
              <div class="col-4"><input class="form-control" v-model.trim="row.code" placeholder="код у QR (напр. wood_1)"></div>
              <div class="col-3">
                <select class="form-select" v-model="row.resource">
                  <option value="wood">wood (дерево)</option>
                  <option value="iron">iron (залізо)</option>
                  <option value="gold">gold (золото)</option>
                </select>
              </div>
              <div class="col-2"><input type="number" min="1" class="form-control" v-model.number="row.amount"></div>
              <div class="col-3"><button class="btn btn-sm btn-outline-danger" @click="draft.qr.splice(i, 1)">✕ Прибрати</button></div>
            </div>
            <div class="text-secondary small" v-if="!draft.qr.length">QR-кодів немає — додай хоч один.</div>
          </div>
        </div>

        <div class="card panel-card mb-3">
          <div class="card-header">Ціни (скільки ресурсів коштує)</div>
          <div class="table-responsive">
            <table class="table table-sm table-dark mb-0">
              <thead><tr><th>Дія</th><th>🪵 дерево</th><th>⛓️ залізо</th><th>🪙 золото</th><th>Потрібні будівлі</th></tr></thead>
              <tbody>
                <tr v-for="action in actionList" :key="action">
                  <td class="text-nowrap">{{ actionLabel(action) }}</td>
                  <td><input type="number" min="0" class="form-control form-control-sm num-input" v-model.number="draft.prices[action].wood"></td>
                  <td><input type="number" min="0" class="form-control form-control-sm num-input" v-model.number="draft.prices[action].iron"></td>
                  <td><input type="number" min="0" class="form-control form-control-sm num-input" v-model.number="draft.prices[action].gold"></td>
                  <td>
                    <template v-for="b in buildingList" :key="b">
                      <label class="form-check form-check-inline" v-if="b !== action">
                        <input class="form-check-input" type="checkbox" :value="b" v-model="draft.requirements[action]">
                        <span class="form-check-label">{{ actionLabel(b) }}</span>
                      </label>
                    </template>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div v-for="sec in battleSections" :key="sec.title" class="card panel-card mb-3">
          <div class="card-header">{{ sec.title }}</div>
          <div class="card-body settings-grid">
            <div v-for="key in sec.keys" :key="key">
              <label>{{ battleLabel(key) }}</label>
              <input type="number" min="0" class="form-control num-input" v-model.number="draft.battle[key]">
            </div>
          </div>
        </div>
        <div class="alert alert-info small" v-if="draft && draft.battle">
          Шкода — випадкове число з діапазону «від…до». Шанси — у відсотках (0–100). Крит множить ушкодження на «множник».
          Дракон б'є у відповідь після кожної атаки, крім перемоги; еліксир — вільна дія (лікує +HP, дракон не б'є).
          Меч ламається після N ударів; щит — після N ударів дракона. Поразка не скидає прогрес: HP стає 0, дракон лишається пораненим.
        </div>

        <div class="d-flex gap-2 mb-5">
          <button class="btn btn-primary" :disabled="busy" @click="saveSettings">{{ busy ? 'Зберігаю…' : '💾 Зберегти налаштування' }}</button>
          <button class="btn btn-outline-secondary" @click="draft = clone(selected.settings)">Відновити поточні</button>
        </div>
      </template>

      <!-- НАГОРОДИ -->
      <template v-else-if="tab === 'awards'">
        <div class="card panel-card mb-3">
          <div class="card-header d-flex justify-content-between align-items-center">
            <span>Нагороди за раунд</span>
            <button class="btn btn-sm btn-outline-secondary" @click="loadAwards">↻ Оновити</button>
          </div>
          <div class="card-body">
            <div class="small text-secondary mb-2" v-if="awards && awards.group">
              Знайдено кодів: <b>{{ awards.group.codes_found }}</b> з {{ awards.group.codes_total || '—' }}
              <span v-if="awards.group.rarest"> · найдовше шукали «{{ awards.group.rarest.code }}» — {{ fmtTime(awards.group.rarest.seconds) }}</span>
            </div>
            <div class="table-responsive" v-if="awards && awards.players.length">
              <table class="table table-sm table-dark mb-0">
                <thead>
                  <tr><th>Гравець</th><th>Нагорода</th><th>Сканів</th><th>Кодів</th><th>Крити</th><th>Макс. удар</th><th>Перемога</th></tr>
                </thead>
                <tbody>
                  <tr v-for="p in awards.players" :key="p.user.id">
                    <td>
                      <div class="fw-bold">{{ p.user.name || p.user.username }}</div>
                      <div class="text-secondary small">{{ p.user.username }}</div>
                    </td>
                    <td>
                      <div class="fw-bold" v-if="p.award">{{ p.award.icon }} {{ p.award.title }}</div>
                      <div class="text-secondary small" v-if="p.award">{{ p.award.desc }}</div>
                    </td>
                    <td>{{ p.stats.scans }}</td>
                    <td>{{ p.stats.codes }}</td>
                    <td>{{ p.stats.crits }}</td>
                    <td>{{ p.stats.max_hit }}</td>
                    <td>{{ p.stats.win_seconds != null ? fmtTime(p.stats.win_seconds) : '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-else class="text-secondary small">Натисни «Оновити», щоб побачити нагороди.</div>
            <div class="text-secondary small mt-2">Нагороди рахуються за поточний раунд. «Новий раунд» починає новий відлік статистики.</div>
          </div>
        </div>
      </template>
    </template>
  </div>
</template>

<script>
export default {
  props: ['me'],
  data() {
    return {
      groups: [], selected: null, tab: 'players', busy: false, error: '',
      newName: '', searchQ: '', searchResults: [], searchDone: false,
      draft: null, saveMsg: '', timer: null,
      showQr: false, copyMsg: '', canShare: false,
      actionList: ['castle', 'forge', 'magic', 'shield', 'magic_shield', 'sword', 'magic_sword', 'elixir', 'flash'],
      buildingList: ['castle', 'forge', 'magic'],
      battleSections: [
        { title: 'Здоров\'я і зношуваність', keys: ['player_hp', 'dragon_hp', 'sword_clicks_limit'] },
        { title: 'Меч', keys: ['sword_min', 'sword_max', 'crit_chance'] },
        { title: 'Магічний меч', keys: ['magic_sword_min', 'magic_sword_max', 'magic_sword_crit_chance'] },
        { title: 'Спалах', keys: ['flash_min', 'flash_max', 'flash_self_damage'] },
        { title: 'Еліксир', keys: ['elixir_heal'] },
        { title: 'Захист', keys: ['shield_min', 'shield_max', 'shield_block_chance', 'shield_uses', 'magic_shield_min', 'magic_shield_max', 'magic_shield_block_chance', 'magic_shield_uses', 'no_shield_min', 'no_shield_max'] },
        { title: 'Удача', keys: ['crit_multiplier', 'dragon_crit_chance', 'dodge_chance'] },
      ],
      labels: {
        castle: 'Замок', forge: 'Кузня', magic: 'Магія', shield: 'Щит', magic_shield: 'Магічний щит',
        sword: 'Меч', magic_sword: 'Магічний меч', elixir: 'Еліксир', flash: 'Flash',
      },
      battleLabels: {
        player_hp: 'HP гравця', dragon_hp: 'HP дракона', sword_clicks_limit: 'Ударів до зносу меча',
        sword_min: 'Меч: шкода від', sword_max: 'Меч: шкода до', crit_chance: 'Меч: шанс криту, %',
        magic_sword_min: 'Маг. меч: шкода від', magic_sword_max: 'Маг. меч: шкода до',
        magic_sword_crit_chance: 'Маг. меч: шанс криту, %',
        flash_min: 'Спалах: шкода від', flash_max: 'Спалах: шкода до', flash_self_damage: 'Спалах: віддача тобі',
        elixir_heal: 'Еліксир: лікування',
        shield_min: 'Щит: пропускає від', shield_max: 'Щит: пропускає до',
        shield_block_chance: 'Щит: шанс відбити, %',
        magic_shield_min: 'Маг. щит: пропускає від', magic_shield_max: 'Маг. щит: пропускає до',
        magic_shield_block_chance: 'Маг. щит: шанс відбити, %',
        shield_uses: 'Щит: ударів дракона до зносу', magic_shield_uses: 'Маг. щит: ударів до зносу',
        no_shield_min: 'Без щита: шкода від', no_shield_max: 'Без щита: шкода до',
        crit_multiplier: 'Крит: множник шкоди', dragon_crit_chance: 'Дракон: шанс криту, %',
        dodge_chance: 'Ухилення, %',
      },
      roles: { owner: 'Власник', moderator: 'Модератор', player: 'Гравець' },
      resEdit: null,
      awards: null,
      resourceList: [
        { key: 'wood', label: 'Дерево', icon: '🪵' },
        { key: 'iron', label: 'Залізо', icon: '⛓️' },
        { key: 'gold', label: 'Золото', icon: '🪙' },
      ],
    };
  },
  computed: {
    inviteLink() {
      return this.selected ? (window.location.origin + '/?join=' + this.selected.join_code) : '';
    },
  },
  methods: {
    clone(o) { return JSON.parse(JSON.stringify(o)); },
    actionLabel(a) { return this.labels[a] || a; },
    battleLabel(k) { return this.battleLabels[k] || k; },
    roleLabel(r) { return this.roles[r] || r; },
    headers(extra) { return Object.assign({ 'X-CSRFToken': this.csrf() }, extra || {}); },
    csrf() { const m = document.cookie.match(/csrftoken=([^;]+)/); return m ? m[1] : ''; },
    async api(url, opts) {
      const res = await fetch(url, opts);
      let data = null;
      try { data = await res.json(); } catch (e) { data = null; }
      if (!res.ok) {
        const msg = (data && (data.error || data.detail)) ? (data.error || data.detail) : ('Помилка ' + res.status);
        throw new Error(msg);
      }
      return data;
    },
    async loadGroups() {
      try { this.groups = await this.api('/api/moderator/groups/'); } catch (e) { this.error = e.message; }
    },
    async createGroup() {
      if (!this.newName) return;
      this.busy = true;
      try {
        const g = await this.api('/api/moderator/groups/', {
          method: 'POST', headers: this.headers({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ name: this.newName }),
        });
        this.newName = '';
        this.groups = await this.api('/api/moderator/groups/');
        this.selectDetail(g);
      } catch (e) { this.error = e.message; } finally { this.busy = false; }
    },
    selectDetail(g) {
      this.selected = g;
      this.draft = this.clone(g.settings);
      this.tab = 'players';
      this.saveMsg = '';
      this.searchQ = ''; this.searchResults = []; this.searchDone = false;
      this.showQr = false;
      this.awards = null;
      this.startTimer();
    },
    async openGroup(id) {
      try {
        const g = await this.api(`/api/moderator/groups/${id}/`);
        this.selectDetail(g);
      } catch (e) { this.error = e.message; }
    },
    backToList() {
      this.stopTimer();
      this.selected = null;
      this.loadGroups();
    },
    fmtTime(sec) {
      sec = Math.round(sec || 0);
      if (sec < 60) return sec + ' с';
      const m = Math.floor(sec / 60);
      if (m < 60) return m + ' хв';
      return Math.floor(m / 60) + ' год ' + (m % 60) + ' хв';
    },
    openAwards() {
      this.tab = 'awards';
      this.loadAwards();
    },
    async loadAwards() {
      if (!this.selected) return;
      try {
        this.awards = await this.api(`/api/moderator/groups/${this.selected.id}/awards/`);
      } catch (e) { this.error = e.message; }
    },
    toggleRes(m) {
      this.resEdit = this.resEdit === m.user.id ? null : m.user.id;
    },
    async changeRes(m, key, delta) {
      await this.applyRes(m, key, delta);
    },
    async setRes(m, key, ev) {
      const raw = parseInt(ev.target.value, 10);
      if (isNaN(raw) || raw < 0) { ev.target.value = m.state[key]; return; }
      const target = Math.min(999999, raw);
      const delta = target - m.state[key];
      if (!delta) return;
      const ok = await this.applyRes(m, key, delta);
      if (!ok) ev.target.value = m.state[key];
    },
    async applyRes(m, key, delta) {
      if (!delta || this.busy) return false;
      this.busy = true;
      try {
        this.selected = await this.api(`/api/moderator/groups/${this.selected.id}/members/${m.user.id}/resources/`, {
          method: 'POST',
          headers: this.headers({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ resource: key, delta }),
        });
        this.error = '';
        return true;
      } catch (e) {
        this.error = e.message;
        return false;
      } finally { this.busy = false; }
    },
    async refresh() {
      if (!this.selected) return;
      try {
        const g = await this.api(`/api/moderator/groups/${this.selected.id}/`);
        this.selected = g;
      } catch (e) { /* тихо */ }
    },
    startTimer() {
      this.stopTimer();
      this.timer = setInterval(() => { if (this.tab === 'players') this.refresh(); }, 5000);
    },
    stopTimer() { if (this.timer) { clearInterval(this.timer); this.timer = null; } },
    async copyText(text) {
      try {
        await navigator.clipboard.writeText(text);
        this.copyMsg = 'Скопійовано ✓';
      } catch (e) {
        const ta = document.createElement('textarea');
        ta.value = text; document.body.appendChild(ta); ta.select();
        try { document.execCommand('copy'); this.copyMsg = 'Скопійовано ✓'; } catch (e2) { this.copyMsg = 'Не вдалося скопіювати'; }
        document.body.removeChild(ta);
      }
      setTimeout(() => { this.copyMsg = ''; }, 2500);
    },
    copyInvite() { this.copyText(this.inviteLink); },
    shareInvite() {
      if (!navigator.share) { this.copyInvite(); return; }
      navigator.share({ title: 'Паркові пригоди', text: 'Запрошую в гру «Паркові пригоди»! Код: ' + this.selected.join_code, url: this.inviteLink }).catch(() => {});
    },
    renderQr() {
      this.$nextTick(() => {
        const el = this.$refs.qrbox;
        if (!el || !window.QRCode) return;
        el.innerHTML = '';
        new window.QRCode(el, { text: this.inviteLink, width: 230, height: 230, correctLevel: window.QRCode.CorrectLevel.M });
      });
    },
    toggleQr() {
      this.showQr = !this.showQr;
      if (this.showQr) this.renderQr();
    },
    async rotateInvite() {
      if (!confirm('Оновити код запрошення? Старе посилання перестане діяти.')) return;
      try {
        this.selected = await this.api(`/api/moderator/groups/${this.selected.id}/invite/rotate/`, { method: 'POST', headers: this.headers() });
        if (this.showQr) this.renderQr();
      } catch (e) { this.error = e.message; }
    },
    isMember(uid) { return this.selected && this.selected.members.some(m => m.user.id === uid); },
    async searchUsers() {
      this.searchDone = false;
      try {
        const q = encodeURIComponent(this.searchQ);
        this.searchResults = await this.api(`/api/users/?q=${q}`);
        this.searchDone = true;
      } catch (e) { this.error = e.message; }
    },
    async addMember(u) {
      try {
        this.selected = await this.api(`/api/moderator/groups/${this.selected.id}/members/`, {
          method: 'POST', headers: this.headers({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ user_id: u.id }),
        });
      } catch (e) { this.error = e.message; }
    },
    async toggleAccess(m) {
      try {
        this.selected = await this.api(`/api/moderator/groups/${this.selected.id}/members/${m.user.id}/`, {
          method: 'PATCH', headers: this.headers({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ can_play: !m.can_play }),
        });
      } catch (e) { this.error = e.message; }
    },
    async removeMember(m) {
      if (!confirm(`Видалити ${m.user.name || m.user.username} з групи? Прогрес у цій групі зникне.`)) return;
      try {
        await this.api(`/api/moderator/groups/${this.selected.id}/members/${m.user.id}/`, {
          method: 'DELETE', headers: this.headers(),
        });
        await this.refresh();
      } catch (e) { this.error = e.message; }
    },
    async resetPlayer(m) {
      if (!confirm(`Скинути прогрес ${m.user.name || m.user.username}?`)) return;
      try {
        this.selected = await this.api(`/api/moderator/groups/${this.selected.id}/reset/`, {
          method: 'POST', headers: this.headers({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ user_id: m.user.id }),
        });
      } catch (e) { this.error = e.message; }
    },
    async newRound() {
      if (!confirm('Новий раунд: скинути прогрес усіх гравців і кулдауни?')) return;
      try {
        this.selected = await this.api(`/api/moderator/groups/${this.selected.id}/new-round/`, {
          method: 'POST', headers: this.headers(),
        });
        this.draft = this.clone(this.selected.settings);
      } catch (e) { this.error = e.message; }
    },
    async deleteGroup() {
      if (!confirm(`Видалити групу «${this.selected.name}» разом з прогресом?`)) return;
      try {
        await this.api(`/api/moderator/groups/${this.selected.id}/`, { method: 'DELETE', headers: this.headers() });
        this.backToList();
      } catch (e) { this.error = e.message; }
    },
    addQrRow() { this.draft.qr.push({ code: '', resource: 'wood', amount: 1 }); },
    async saveSettings() {
      this.busy = true; this.saveMsg = '';
      try {
        // Прибираємо порожні ціни (0 = безкоштовно — лишаємо), NaN — у 0
        const draft = this.clone(this.draft);
        this.actionList.forEach(a => {
          const cost = {};
          ['wood', 'iron', 'gold'].forEach(r => {
            const v = draft.prices[a] ? draft.prices[a][r] : undefined;
            if (v !== undefined && v !== null && v !== '') cost[r] = v;
          });
          draft.prices[a] = cost;
        });
        draft.battle = draft.battle || {};
        Object.keys(draft.battle).forEach(k => { if (typeof draft.battle[k] !== 'number' || isNaN(draft.battle[k])) draft.battle[k] = 0; });
        this.selected = await this.api(`/api/moderator/groups/${this.selected.id}/settings/`, {
          method: 'PUT', headers: this.headers({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ settings: draft }),
        });
        this.draft = this.clone(this.selected.settings);
        this.saveMsg = 'Налаштування збережено.';
      } catch (e) { this.error = e.message; } finally { this.busy = false; }
    },
  },
  mounted() { this.canShare = !!(navigator.share); this.loadGroups(); },
  beforeUnmount() { this.stopTimer(); },
};
</script>
