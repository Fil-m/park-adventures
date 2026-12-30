<template>
  <div>
    <!-- РЕЖИМ ГРИ (нове вікно /?play=<id>) -->
    <template v-if="playMode">
      <park-game v-if="activeGroupId" :group-id="activeGroupId" :group-name="activeGroupName"
                 :standalone="true" @back="closeGroup"></park-game>
      <div v-else class="text-center p-5 text-secondary">
        {{ playError || 'Завантаження гри…' }}
        <div class="mt-3"><a href="/" class="btn btn-outline-secondary">На головну</a></div>
      </div>
    </template>

    <!-- ЗВИЧАЙНИЙ РЕЖИМ: МОЇ ГРУПИ -->
    <template v-else>
      <form class="card panel-card mb-3" @submit.prevent="joinByCode">
        <div class="card-body p-2 p-sm-3 d-flex flex-column flex-sm-row gap-2 align-items-stretch align-items-sm-center">
          <label class="text-secondary small text-nowrap" for="joinCodeInput">Код запрошення</label>
          <input id="joinCodeInput" class="form-control" style="max-width: 220px;" v-model.trim="joinCode"
                 placeholder="напр. ABC234" autocomplete="off" autocapitalize="characters" @keyup.enter="joinByCode">
          <button type="submit" class="btn btn-primary" :disabled="busy || !joinCode">Приєднатися</button>
          <span class="text-danger small" v-if="joinError">{{ joinError }}</span>
          <span class="text-success small" v-if="joinOk">{{ joinOk }}</span>
        </div>
      </form>

      <div v-if="!me.groups.length" class="alert alert-info">
        Ти ще не в жодній групі. Модератор має додати тебе до своєї гри — дай йому email або код запрошення.
      </div>

      <template v-else>
        <h3 class="mb-3">Мої групи</h3>
        <div class="row row-cards g-3">
          <div class="col-12 col-md-6 col-lg-4" v-for="g in me.groups" :key="g.id">
            <div class="card panel-card h-100">
              <div class="card-body">
                <h4 class="mb-1">{{ g.name }}</h4>
                <div class="text-secondary small mb-3">Модератор: {{ g.moderator }}</div>
                <div class="mb-1">🪵 {{ g.state.wood }} &nbsp; ⛓️ {{ g.state.iron }} &nbsp; 🪙 {{ g.state.gold }}</div>
                <div class="mb-1">❤️ {{ g.state.life }}/{{ g.state.life_max }} &nbsp; 🐉 {{ g.state.dragon_life }}/{{ g.state.dragon_max }}</div>
                <div class="mt-3 d-grid d-sm-block">
                  <span v-if="!g.can_play" class="badge bg-secondary">Доступ ще не відкрито</span>
                  <button v-else class="btn btn-primary btn-lg w-100" @click="openGroup(g)">Грати →</button>
                </div>
              </div>
            </div>
          </div>
        </div>
        <p class="text-secondary small mt-3">
          Гра відкриється в новому вікні. Ти можеш бути в кількох групах одночасно.
        </p>
      </template>
    </template>
  </div>
</template>

<script>
export default {
  props: {
    me: { type: Object, required: true },
    initialGroupId: { type: [Number, String], default: null },
    playMode: { type: Boolean, default: false },
  },
  emits: ['changed'],
  data() {
    return { activeGroupId: null, activeGroupName: '', playError: '',
             joinCode: '', joinError: '', joinOk: '', busy: false };
  },
  mounted() {
    if (this.playMode) this.openInitial();
  },
  methods: {
    openInitial() {
      const g = (this.me.groups || []).find(x => String(x.id) === String(this.initialGroupId));
      if (!g) { this.playError = 'Тебе немає в цій групі або групу видалено.'; return; }
      if (!g.can_play) { this.playError = 'Модератор ще не відкрив доступ до цієї гри.'; return; }
      this.activeGroupId = g.id;
      this.activeGroupName = g.name;
    },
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
      if (this.playMode) {
        this.activeGroupId = g.id;
        this.activeGroupName = g.name;
        return;
      }
      window.open('/?play=' + g.id, '_blank');
    },
    closeGroup() {
      if (this.playMode) {
        try { window.close(); } catch (e) {}
        setTimeout(() => { if (!window.closed) window.location.href = '/'; }, 250);
        return;
      }
      this.activeGroupId = null;
      this.$emit('changed');
    },
  },
};
</script>
