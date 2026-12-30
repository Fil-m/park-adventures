<template>
  <div>
    <div class="card panel-card mb-3">
      <div class="card-body d-flex flex-wrap gap-2 align-items-center">
        <span class="text-secondary small">Код запрошення:</span>
        <input class="form-control form-control-sm" style="max-width: 180px" v-model.trim="joinCode" placeholder="напр. ABC234" @keyup.enter="joinByCode">
        <button class="btn btn-sm btn-primary" :disabled="busy || !joinCode" @click="joinByCode">Приєднатися</button>
        <span class="text-danger small" v-if="joinError">{{ joinError }}</span>
        <span class="text-success small" v-if="joinOk">{{ joinOk }}</span>
      </div>
    </div>

    <div v-if="!me.groups.length" class="alert alert-info">
      Ти ще не в жодній групі. Модератор має додати тебе до своєї гри — дай йому email, з яким ти зареєструвався.
    </div>

    <template v-else>
      <div v-if="!activeGroupId">
        <h3 class="mb-3">Мої групи</h3>
        <div class="row row-cards g-3">
          <div class="col-md-6 col-lg-4" v-for="g in me.groups" :key="g.id">
            <div class="card panel-card h-100">
              <div class="card-body">
                <div class="d-flex justify-content-between align-items-start">
                  <h4 class="mb-1">{{ g.name }}</h4>
                </div>
                <div class="text-secondary small mb-3">Модератор: {{ g.moderator }}</div>
                <div class="mb-1">🪵 {{ g.state.wood }} &nbsp; ⛓️ {{ g.state.iron }} &nbsp; 🪙 {{ g.state.gold }}</div>
                <div class="mb-1">❤️ {{ g.state.life }}/{{ g.state.life_max }} &nbsp; 🐉 {{ g.state.dragon_life }}/{{ g.state.dragon_max }}</div>
                <div class="mt-3">
                  <span v-if="!g.can_play" class="badge bg-secondary">Доступ ще не відкрито</span>
                  <button v-else class="btn btn-primary" @click="openGroup(g)">Грати →</button>
                </div>
              </div>
            </div>
          </div>
        </div>
        <p class="text-secondary small mt-3">
          Група — це гра певного модератора. Ти можеш бути в кількох групах одночасно.
        </p>
      </div>

      <div v-else>
        <park-game :group-id="activeGroupId" :group-name="activeGroupName" @back="closeGroup"></park-game>

        <div class="card panel-card mt-3">
          <div class="card-header d-flex justify-content-between align-items-center">
            <span>Таблиця групи «{{ activeGroupName }}»</span>
            <button class="btn btn-sm btn-outline-secondary" @click="loadBoard">↻</button>
          </div>
          <div class="table-responsive">
            <table class="table table-sm table-dark board-table mb-0">
              <thead>
                <tr>
                  <th>Гравець</th><th>🪵</th><th>⛓️</th><th>🪙</th>
                  <th>🏰</th><th>⚒️</th><th>✨</th>
                  <th>❤️</th><th>🐉</th>
                  <th>Меч / Маг.меч</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="p in board" :key="p.user_id" :class="{ 'text-me': p.is_me }">
                  <td>{{ p.name }}<span v-if="p.is_me"> (ти)</span></td>
                  <td>{{ p.wood }}</td><td>{{ p.iron }}</td><td>{{ p.gold }}</td>
                  <td>{{ p.castle }}</td><td>{{ p.forge }}</td><td>{{ p.magic }}</td>
                  <td>{{ p.life }}</td><td>{{ p.dragon_life }}</td>
                  <td>{{ p.sword }} / {{ p.magic_sword }}</td>
                </tr>
                <tr v-if="!board.length"><td colspan="10" class="text-center text-secondary">Порожньо</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script>
export default {
  props: ['me'],
  emits: ['changed'],
  data() {
    return { activeGroupId: null, activeGroupName: '', board: [], timer: null,
             joinCode: '', joinError: '', joinOk: '', busy: false };
  },
  methods: {
    async joinByCode() {
      this.joinError = ''; this.joinOk = '';
      if (!this.joinCode) return;
      this.busy = true;
      try {
        const csrf = (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || '';
        const res = await fetch('/api/groups/join/', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
          body: JSON.stringify({ code: this.joinCode }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) { this.joinError = data.error || ('Помилка ' + res.status); return; }
        this.joinOk = data.message || ('Ти в групі «' + data.group_name + '»!');
        this.joinCode = '';
        this.$emit('changed');
      } catch (e) {
        this.joinError = 'Помилка мережі';
      } finally {
        this.busy = false;
      }
    },
    openGroup(g) {
      this.activeGroupId = g.id;
      this.activeGroupName = g.name;
      this.board = [];
      this.loadBoard();
      this.startTimer();
    },
    closeGroup() {
      this.stopTimer();
      this.activeGroupId = null;
      this.board = [];
      this.$emit('changed');
    },
    async loadBoard() {
      if (!this.activeGroupId) return;
      try {
        const res = await fetch(`/api/groups/${this.activeGroupId}/board/`);
        if (res.ok) {
          const data = await res.json();
          this.board = data.players || [];
        }
      } catch (e) { console.error(e); }
    },
    startTimer() {
      this.stopTimer();
      this.timer = setInterval(() => this.loadBoard(), 5000);
    },
    stopTimer() {
      if (this.timer) { clearInterval(this.timer); this.timer = null; }
    },
  },
  beforeUnmount() { this.stopTimer(); },
};
</script>
