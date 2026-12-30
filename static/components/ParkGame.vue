<template>
  <div class="park-adventures-wrapper" :class="[backgroundClass, { 'pa-standalone': standalone }]">
    <div class="pa-shell">

      <!-- TOP BAR -->
      <div class="pa-topbar">
        <button class="pa-icon-btn" @click="$emit('back')" aria-label="Назад">←</button>
        <div class="pa-title">{{ groupName }}</div>
        <button class="pa-icon-btn" @click="fetchStatus" aria-label="Оновити">↻</button>
      </div>

      <!-- HUD: resources + mode -->
      <div class="pa-hud">
        <div class="pa-res">
          <div class="pa-chip" title="Дерево">
            <span class="pa-chip-icon icon-wood"></span>
            <span class="pa-chip-txt">
              <span class="pa-chip-count">{{ player.wood }}</span>
              <span class="pa-chip-name">дерево</span>
            </span>
          </div>
          <div class="pa-chip" title="Залізо">
            <span class="pa-chip-icon icon-iron"></span>
            <span class="pa-chip-txt">
              <span class="pa-chip-count">{{ player.iron }}</span>
              <span class="pa-chip-name">залізо</span>
            </span>
          </div>
          <div class="pa-chip" title="Золото">
            <span class="pa-chip-icon icon-gold"></span>
            <span class="pa-chip-txt">
              <span class="pa-chip-count">{{ player.gold }}</span>
              <span class="pa-chip-name">золото</span>
            </span>
          </div>
        </div>
        <label class="pa-mode" :class="{ 'is-on': battleMode }">
          <input type="checkbox" v-model="battleMode">
          <span>{{ battleMode ? '⚔ Бій' : '🛠 Будівництво' }}</span>
        </label>
      </div>

      <!-- HEALTH -->
      <div class="pa-health">
        <div class="pa-hp" title="Твоє життя">
          <span class="pa-hp-icon icon-heart"></span>
          <div class="pa-hp-body">
            <div class="pa-hp-bar"><i :style="{ width: lifePct + '%' }"></i></div>
          </div>
          <span class="pa-hp-num">{{ player.life }}</span>
        </div>
        <div class="pa-hp pa-hp-dragon" title="Життя дракона">
          <span class="pa-hp-icon icon-dragon"></span>
          <div class="pa-hp-body">
            <div class="pa-hp-bar"><i :style="{ width: dragonPct + '%' }"></i></div>
          </div>
          <span class="pa-hp-num">{{ player.dragon_life }}</span>
        </div>
      </div>

      <!-- STAGE -->
      <div class="pa-stage">
        <button v-if="player.castle === 0 && !battleMode && backgroundClass !== 'forge_view' && backgroundClass !== 'magic_view' && backgroundClass !== 'won_view'"
                class="pa-build" @click="doAction('castle')">
          <span class="pa-build-img icon-castle"></span>
          <span class="pa-build-label">Збудувати замок</span>
        </button>
        <button v-if="player.forge === 0 && player.castle > 0 && !battleMode && backgroundClass !== 'magic_view' && backgroundClass !== 'won_view'"
                class="pa-build" @click="doAction('forge')">
          <span class="pa-build-img icon-forge"></span>
          <span class="pa-build-label">Збудувати кузню</span>
        </button>
        <button v-if="player.magic === 0 && player.forge > 0 && !battleMode && backgroundClass !== 'won_view'"
                class="pa-build" @click="doAction('magic')">
          <span class="pa-build-img icon-magic"></span>
          <span class="pa-build-label">Збудувати магію</span>
        </button>

        <div class="pa-arsenal" v-if="player.forge > 0 || battleMode">
          <button class="pa-tool" :class="{ 'is-empty': player.shield <= 0 }" @click="doMainAction('shield')">
            <span class="pa-tool-icon icon-shield"></span>
            <span class="pa-tool-name">Щит</span>
            <span class="pa-tool-count">{{ player.shield }}</span>
          </button>
          <button class="pa-tool" :class="{ 'is-empty': player.sword <= 0 }" @click="doMainAction('sword')">
            <span class="pa-tool-icon icon-sword"></span>
            <span class="pa-tool-name">Меч</span>
            <span class="pa-tool-count">{{ player.sword }}</span>
          </button>
          <template v-if="player.magic > 0 || battleMode">
            <button class="pa-tool" :class="{ 'is-empty': player.magic_shield <= 0 }" @click="doMainAction('magic_shield')">
              <span class="pa-tool-icon icon-magic-shield"></span>
              <span class="pa-tool-name">Маг. щит</span>
              <span class="pa-tool-count">{{ player.magic_shield }}</span>
            </button>
            <button class="pa-tool" :class="{ 'is-empty': player.magic_sword <= 0 }" @click="doMainAction('magic_sword')">
              <span class="pa-tool-icon icon-magic-sword"></span>
              <span class="pa-tool-name">Маг. меч</span>
              <span class="pa-tool-count">{{ player.magic_sword }}</span>
            </button>
            <button class="pa-tool" :class="{ 'is-empty': player.elixir <= 0 }" @click="doMainAction('elixir')">
              <span class="pa-tool-icon icon-elixir"></span>
              <span class="pa-tool-name">Еліксир</span>
              <span class="pa-tool-count">{{ player.elixir }}</span>
            </button>
            <button class="pa-tool" :class="{ 'is-empty': player.flash <= 0 }" @click="doMainAction('flash')">
              <span class="pa-tool-icon icon-flash"></span>
              <span class="pa-tool-name">Спалах</span>
              <span class="pa-tool-count">{{ player.flash }}</span>
            </button>
          </template>
        </div>

        <div v-if="!battleMode && player.castle === 0" class="pa-tip">
          Збери ресурси, скануючи QR-коди в парку, і збудуй замок.
        </div>
      </div>

      <!-- BOTTOM: log + scanner -->
      <div class="pa-bottom">
        <div class="pa-log">{{ player.log || 'Ласкаво просимо в парк! 🐉' }}</div>

        <div class="pa-scanner">
          <div class="pa-video" :class="{ 'is-ready': lastFound, 'is-error': cameraError }">
            <video ref="qrVideo" playsinline autoplay muted></video>
            <canvas ref="qrCanvas" style="display: none;"></canvas>
            <div class="pa-frame" v-if="!cameraError"></div>

            <div v-if="!cameraActive && !lastFound && !cameraError" class="pa-overlay">
              <div class="spinner-border text-primary mb-2" role="status"></div>
              <p class="small mb-2">Ініціалізація камери…</p>
              <button class="pa-btn pa-btn-ghost" @click="startCamera">Перезавантажити камеру</button>
            </div>

            <div v-if="cameraError" class="pa-overlay pa-overlay-error">
              <div style="font-size: 22px; line-height: 1;">⚠️</div>
              <div class="fw-bold mb-1">Проблема з камерою</div>
              <div class="small mb-2">{{ cameraError }}</div>
              <div class="d-flex gap-2">
                <button class="pa-btn pa-btn-ghost" @click="startCamera">Спробувати знову</button>
                <a v-if="!isSecure" :href="httpsUrl" class="pa-btn pa-btn-warn">HTTPS</a>
              </div>
            </div>

            <div v-if="lastFound" class="pa-found">✅ {{ lastFound }}</div>
          </div>

          <div class="pa-hint">
            <template v-if="cameraError">Камера недоступна — введи код вручну</template>
            <template v-else-if="lastFound">Код знайдено — натисни кнопку</template>
            <template v-else>Наведи камеру на QR-код ресурсу</template>
          </div>

          <div class="pa-manual">
            <button type="button" class="pa-linkbtn" @click="showManual = !showManual">
              {{ showManual ? 'Сховати ручний ввід' : 'Ввести код вручну' }}
            </button>
            <div v-if="showManual" class="d-flex gap-2 mt-2">
              <input class="form-control" v-model.trim="manualCode" placeholder="напр. w або wood_1" autocomplete="off"
                     autocapitalize="characters" @keyup.enter="submitManual">
              <button type="button" class="btn btn-primary px-3" @click="submitManual" :disabled="!manualCode || loading">Ввести</button>
            </div>
          </div>

          <button id="send-qrcode" class="pa-send" @click="scanQR" :disabled="loading || !lastFound">
            <span v-if="loading" class="spinner-border spinner-border-sm me-2"></span>
            Отримати ресурс!
          </button>
        </div>
      </div>

    </div>
  </div>
</template>

<script>
export default {
    props: {
        groupId: [String, Number],
        groupName: { type: String, default: '' },
        standalone: { type: Boolean, default: false }
    },
    emits: ['back'],
    data() {
        return {
            player: {
                wood: 0, iron: 0, gold: 0,
                castle: 0, forge: 0, magic: 0,
                life: 100, dragon_life: 100,
                shield: 0, magic_shield: 0, sword: 0, magic_sword: 0,
                elixir: 0, flash: 0, log: ''
            },
            battleMode: false,
            lastFound: '',
            loading: false,
            isScanning: false,
            scanInterval: null,
            cameraSupported: true,
            cameraActive: false,
            cameraError: '',
            showManual: false,
            manualCode: '',
            life_max: 100,
            dragon_max: 100
        }
    },
    computed: {
        lifePct() { return Math.max(0, Math.min(100, this.life_max ? this.player.life / this.life_max * 100 : this.player.life)); },
        dragonPct() { return Math.max(0, Math.min(100, this.dragon_max ? this.player.dragon_life / this.dragon_max * 100 : this.player.dragon_life)); },
        backgroundClass() {
            if (this.player.dragon_life <= 0) return 'won_view';
            if (this.battleMode) return 'fight_view';
            if (this.player.magic > 0) return 'magic_view';
            if (this.player.forge > 0) return 'forge_view';
            if (this.player.castle > 0) return 'castle_view';
            return '';
        },
        isSecure() {
            return window.isSecureContext;
        },
        httpsUrl() {
            return window.location.href.replace('http://', 'https://');
        }
    },
    methods: {
        csrfHeaders() {
            const m = document.cookie.match(/csrftoken=([^;]+)/);
            return m ? { 'X-CSRFToken': m[1] } : {};
        },
        async fetchStatus() {
            try {
                const res = await fetch(`/api/groups/${this.groupId}/status/`, { headers: this.csrfHeaders() });
                if (res.ok) {
                    const data = await res.json();
                    this.player = data;
                    if (data.life_max) this.life_max = data.life_max;
                    if (data.dragon_max) this.dragon_max = data.dragon_max;
                }
            } catch (e) {
                console.error("Game error:", e);
            }
        },
        async doAction(actionName) {
            this.loading = true;
            try {
                const res = await fetch(`/api/groups/${this.groupId}/action/`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', ...this.csrfHeaders() },
                    body: JSON.stringify({ action: actionName, battle_mode: false })
                });

                if (res.ok) {
                    const data = await res.json();
                    this.player = data;
                    if (data.life_max) this.life_max = data.life_max;
                    if (data.dragon_max) this.dragon_max = data.dragon_max;
                } else {
                    const error = await res.json();
                    alert(error.error || "Помилка");
                }
            } catch (e) {
                console.error(e);
            } finally {
                this.loading = false;
            }
        },
        async doMainAction(actionName) {
            this.loading = true;
            try {
                const res = await fetch(`/api/groups/${this.groupId}/action/`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', ...this.csrfHeaders() },
                    body: JSON.stringify({ action: actionName, battle_mode: this.battleMode })
                });
                if (res.ok) {
                    const data = await res.json();
                    this.player = data;
                    if (data.life_max) this.life_max = data.life_max;
                    if (data.dragon_max) this.dragon_max = data.dragon_max;
                }
            } catch (e) {
                console.error(e);
            } finally {
                this.loading = false;
            }
        },
        submitManual() {
            if (!this.manualCode.trim()) return;
            this.lastFound = this.manualCode.trim();
            this.manualCode = '';
            this.showManual = false;
            this.scanQR();
        },
        async scanQR() {
            if (!this.lastFound.trim()) return;
            const codeToProcess = this.lastFound.trim();
            this.loading = true;
            try {
                const res = await fetch(`/api/groups/${this.groupId}/qr/`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', ...this.csrfHeaders() },
                    body: JSON.stringify({ resource_input: codeToProcess })
                });

                if (res.ok || res.status === 429) {
                    const data = await res.json();
                    this.player = data;
                    if (data.life_max) this.life_max = data.life_max;
                    if (data.dragon_max) this.dragon_max = data.dragon_max;
                } else {
                    alert("Недійсний код!");
                }
            } catch (e) {
                console.error(e);
            } finally {
                this.lastFound = '';
                this.loading = false;
            }
        },
        startCamera() {
            this.cameraError = '';
            this.cameraActive = false;
            if (!this.isSecure) {
                this.cameraError = "Для доступу до камери необхідне безпечне з'єднання (HTTPS).";
                this.cameraSupported = false;
                return;
            }

            if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
                this.cameraError = "Браузер не підтримує доступ до камери.";
                this.cameraSupported = false;
                return;
            }

            navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
                .then(stream => {
                    const video = this.$refs.qrVideo;
                    if (video) {
                        video.srcObject = stream;
                        video.setAttribute("playsinline", true);
                        video.play();
                        this.cameraActive = true;
                        if (this.scanInterval) clearInterval(this.scanInterval);
                        this.scanInterval = setInterval(this.processVideoFrame, 500);
                    }
                })
                .catch(err => {
                    console.error("Camera error:", err);
                    this.cameraSupported = false;
                    this.showManual = true;
                    if (err.name === 'NotAllowedError') {
                        this.cameraError = "Доступ до камери заборонено користувачем.";
                    } else if (err.name === 'NotFoundError') {
                        this.cameraError = "Камеру не знайдено на пристрої.";
                    } else {
                        this.cameraError = "Не вдалося відкрити камеру: " + err.message;
                    }
                });
        },
        processVideoFrame() {
            const video = this.$refs.qrVideo;
            const canvas = this.$refs.qrCanvas;
            if (this.lastFound !== '') return;
            if (!video || !canvas || !window.jsQR) return;

            if (video.readyState === video.HAVE_ENOUGH_DATA) {
                this.cameraActive = true;
                if (this.isScanning) return;

                this.isScanning = true;
                const ctx = canvas.getContext('2d', { willReadFrequently: true });
                canvas.height = video.videoHeight;
                canvas.width = video.videoWidth;

                ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
                const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);

                const code = window.jsQR(imageData.data, canvas.width, canvas.height, {
                    inversionAttempts: "dontInvert"
                });

                if (code && code.data && code.data.trim() !== '') {
                    this.lastFound = code.data;
                }
                this.isScanning = false;
            }
        }
    },
    mounted() {
        this.fetchStatus();
        this.startCamera();
    },
    beforeUnmount() {
        const video = this.$refs.qrVideo;
        if (video && video.srcObject) {
            video.srcObject.getTracks().forEach(track => track.stop());
        }
        if (this.scanInterval) clearInterval(this.scanInterval);
    }
}
</script>

<style scoped>
.park-adventures-wrapper {
    --pad: clamp(10px, 2.8vw, 18px);
    --glass: rgba(3, 9, 16, 0.84);
    --line: rgba(255, 255, 255, 0.16);
    --green: #4ca528;
    position: relative;
    width: 100%;
    min-height: 100vh;
    min-height: 100dvh;
    display: flex;
    flex-direction: column;
    color: #fff;
    font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
    background: #0c1220 url(/static/images/background.png) center/cover no-repeat;
    overflow-x: hidden;
}

.park-adventures-wrapper.fight_view { background-image: url(/static/images/fight_bcgrd.png); }
.park-adventures-wrapper.castle_view { background-image: url(/static/images/castle.png); }
.park-adventures-wrapper.forge_view { background-image: url(/static/images/forge_view.png); }
.park-adventures-wrapper.magic_view { background-image: url(/static/images/magic_view.png); }
.park-adventures-wrapper.won_view { background-image: url(/static/images/won.jpg); }

.pa-shell {
    width: 100%;
    max-width: 760px;
    margin: 0 auto;
    padding: var(--pad);
    padding-top: max(var(--pad), env(safe-area-inset-top));
    padding-bottom: max(var(--pad), env(safe-area-inset-bottom));
    display: flex;
    flex-direction: column;
    gap: 10px;
    flex: 1;
}

/* ---------- icons ---------- */
.icon-wood, .icon-iron, .icon-gold, .icon-heart, .icon-dragon,
.icon-castle, .icon-forge, .icon-magic, .icon-shield, .icon-sword,
.icon-magic-shield, .icon-magic-sword, .icon-elixir, .icon-flash {
    display: block;
    background-position: center;
    background-repeat: no-repeat;
    background-size: contain;
}
.icon-wood { background-image: url(/static/images/wood.png); }
.icon-iron { background-image: url(/static/images/iron.png); }
.icon-gold { background-image: url(/static/images/gold.png); }
.icon-heart { background-image: url(/static/images/health.png); }
.icon-dragon { background-image: url(/static/images/dragon_health.png); }
.icon-castle { background-image: url(/static/images/build_castle.png); }
.icon-forge { background-image: url(/static/images/build_forge.png); }
.icon-magic { background-image: url(/static/images/build_magic.png); }
.icon-shield { background-image: url(/static/images/shield.png); }
.icon-sword { background-image: url(/static/images/sword.png); }
.icon-magic-shield { background-image: url(/static/images/magic_shield.png); }
.icon-magic-sword { background-image: url(/static/images/magic_sword.png); }
.icon-elixir { background-image: url(/static/images/elixir.png); background-size: 72%; }
.icon-flash { background-image: url(/static/images/flash.png); }

/* ---------- top bar ---------- */
.pa-topbar {
    display: flex;
    align-items: center;
    gap: 10px;
}
.pa-title {
    flex: 1;
    min-width: 0;
    text-align: center;
    font-weight: 800;
    font-size: clamp(15px, 4.4vw, 20px);
    text-shadow: 0 2px 6px rgba(0, 0, 0, 0.75);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}
.pa-icon-btn {
    width: 44px;
    height: 44px;
    flex: none;
    border-radius: 12px;
    background: var(--glass);
    border: 1px solid var(--line);
    color: #fff;
    font-size: 20px;
    line-height: 1;
    display: grid;
    place-items: center;
    -webkit-tap-highlight-color: transparent;
}
.pa-icon-btn:active { transform: scale(0.95); }

/* ---------- HUD ---------- */
.pa-hud {
    display: flex;
    flex-direction: column;
    gap: 8px;
}
.pa-res {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 6px;
}
.pa-chip {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    min-height: 46px;
    padding: 3px 10px 3px 3px;
    background: var(--glass);
    border: 1px solid var(--line);
    border-radius: 14px;
}
.pa-chip-icon { width: 38px; height: 38px; flex: none; }
.pa-chip-txt {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    line-height: 1.05;
}
.pa-chip-count {
    font-weight: 800;
    font-size: clamp(15px, 4.2vw, 18px);
}
.pa-chip-name {
    font-size: 10px;
    opacity: 0.75;
    letter-spacing: 0.01em;
}
.pa-mode {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    width: 100%;
    min-height: 44px;
    padding: 4px 12px;
    background: var(--glass);
    border: 1px solid var(--line);
    border-radius: 14px;
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 0.02em;
    cursor: pointer;
    white-space: nowrap;
}
.pa-mode input {
    -webkit-appearance: none;
    appearance: none;
    width: 44px;
    height: 26px;
    flex: none;
    margin: 0;
    border-radius: 99px;
    background: #3a4250;
    position: relative;
    outline: none;
    cursor: pointer;
    transition: background 0.2s;
}
.pa-mode input::after {
    content: '';
    position: absolute;
    top: 3px;
    left: 3px;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: #fff;
    transition: left 0.2s;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.4);
}
.pa-mode input:checked { background: #e5484d; }
.pa-mode input:checked::after { left: 21px; }
.pa-mode.is-on { border-color: rgba(229, 72, 77, 0.6); }

/* ---------- health ---------- */
.pa-health {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
}
.pa-hp {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 54px;
    padding: 5px 10px;
    background: var(--glass);
    border: 1px solid var(--line);
    border-radius: 14px;
}
.pa-hp-icon { width: 40px; height: 40px; flex: none; }
.pa-hp-body { flex: 1; min-width: 0; }
.pa-hp-bar {
    height: 10px;
    border-radius: 99px;
    background: rgba(255, 255, 255, 0.14);
    overflow: hidden;
}
.pa-hp-bar i {
    display: block;
    height: 100%;
    border-radius: 99px;
    background: linear-gradient(90deg, #5fd068, #9be15d);
    transition: width 0.3s;
}
.pa-hp-dragon .pa-hp-bar i { background: linear-gradient(90deg, #ff6b6b, #ff3e3e); }
.pa-hp-num {
    min-width: 2.2em;
    text-align: center;
    font-weight: 900;
    font-size: clamp(14px, 4vw, 17px);
}

/* ---------- stage ---------- */
.pa-stage {
    display: flex;
    flex-direction: column;
    gap: 10px;
    flex: 1 1 auto;
    justify-content: center;
}
.pa-build {
    display: flex;
    align-items: center;
    gap: 14px;
    width: 100%;
    padding: 10px 16px;
    border-radius: 18px;
    background: var(--glass);
    border: 1px solid var(--line);
    color: #fff;
    text-align: left;
    -webkit-tap-highlight-color: transparent;
}
.pa-build:active { transform: scale(0.985); }
.pa-build-img { width: 72px; height: 72px; flex: none; }
.pa-build-label { font-weight: 800; font-size: clamp(15px, 4.2vw, 19px); }

.pa-arsenal {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
}
.pa-tool {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: flex-end;
    gap: 4px;
    aspect-ratio: 1 / 1;
    padding: 8px 6px 9px;
    border-radius: 16px;
    background: var(--glass);
    border: 1px solid var(--line);
    color: #fff;
    -webkit-tap-highlight-color: transparent;
}
.pa-tool:active { transform: scale(0.96); }
.pa-tool.is-empty .pa-tool-icon { opacity: 0.42; filter: grayscale(0.4); }
.pa-tool.is-empty .pa-tool-count { border-color: rgba(255, 255, 255, 0.28); color: rgba(255, 255, 255, 0.8); }
.pa-tool-icon { width: 76%; flex: 1; min-height: 0; }
.pa-tool-icon.icon-elixir { background-size: 58%; }
.pa-tool-icon.icon-magic-shield, .pa-tool-icon.icon-magic-sword { background-size: 88%; }
.pa-tool-name { font-size: 12px; font-weight: 700; opacity: 0.9; }
.pa-tool-count {
    position: absolute;
    top: 6px;
    right: 6px;
    min-width: 24px;
    padding: 2px 7px;
    border-radius: 99px;
    background: #000;
    border: 1px solid var(--green);
    font-weight: 800;
    font-size: 13px;
    text-align: center;
}
.pa-tip {
    text-align: center;
    font-size: clamp(13px, 3.6vw, 15px);
    color: rgba(255, 255, 255, 0.9);
    text-shadow: 0 2px 6px rgba(0, 0, 0, 0.75);
    padding: 6px 8px;
}

/* ---------- bottom ---------- */
.pa-bottom {
    display: flex;
    flex-direction: column;
    gap: 8px;
}
.pa-log {
    min-height: 44px;
    display: flex;
    align-items: center;
    padding: 8px 12px;
    border-radius: 14px;
    background: rgba(228, 230, 211, 0.92);
    color: #2f6b18;
    font-weight: 700;
    font-size: clamp(13px, 3.7vw, 16px);
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.25);
}
.pa-scanner {
    padding: 10px;
    border-radius: 18px;
    background: var(--glass);
    border: 1px solid var(--line);
}
.pa-video {
    position: relative;
    width: 100%;
    aspect-ratio: 4 / 3;
    max-height: 40vh;
    max-height: 40dvh;
    overflow: hidden;
    border-radius: 14px;
    background: #000;
    border: 2px solid var(--line);
    box-shadow: 0 8px 30px rgba(0, 0, 0, 0.4);
}
.pa-video video { width: 100%; height: 100%; object-fit: cover; display: block; }
.pa-video.is-ready { border-color: var(--green); box-shadow: 0 0 15px rgba(76, 165, 40, 0.45); }
.pa-video.is-error {
    border-color: rgba(255, 98, 98, 0.7);
    box-shadow: none;
    aspect-ratio: 16 / 6;
    max-height: 22dvh;
    background: #140a0a;
}
.pa-frame {
    position: absolute;
    inset: 20%;
    border: 2px dashed rgba(255, 255, 255, 0.6);
    border-radius: 12px;
    pointer-events: none;
}
.pa-overlay {
    position: absolute;
    inset: 0;
    z-index: 3;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 10px;
    background: rgba(0, 0, 0, 0.62);
}
.pa-overlay-error { background: rgba(30, 6, 6, 0.92); }
.pa-found {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 2;
    padding: 8px 10px;
    background: rgba(20, 60, 10, 0.88);
    text-align: center;
    font-weight: 800;
    font-size: clamp(14px, 4.2vw, 18px);
    word-break: break-all;
}
.pa-hint {
    margin: 8px 0 2px;
    text-align: center;
    font-size: 13px;
    color: #fff;
    opacity: 0.95;
    text-shadow: 0 1px 4px rgba(0, 0, 0, 0.7);
}
.pa-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-height: 44px;
    padding: 8px 16px;
    border-radius: 12px;
    font-weight: 700;
    font-size: 14px;
    text-decoration: none;
}
.pa-btn-ghost { background: rgba(255, 255, 255, 0.1); border: 1px solid rgba(255, 255, 255, 0.45); color: #fff; }
.pa-btn-warn { background: #ffc107; border: none; color: #1b1b1b; }
.pa-linkbtn {
    display: block;
    margin: 0 auto;
    padding: 6px 12px;
    min-height: 44px;
    background: none;
    border: none;
    color: #b7dcff;
    font-weight: 600;
    font-size: 13px;
    text-decoration: underline;
}
.pa-manual { text-align: center; }
.pa-send {
    margin-top: 4px;
    position: sticky;
    bottom: max(6px, env(safe-area-inset-bottom));
    z-index: 6;
    width: 100%;
    min-height: 54px;
    border: none;
    border-radius: 16px;
    background: linear-gradient(180deg, #2f9e44, #237a33);
    color: #fff;
    font-weight: 800;
    font-size: clamp(16px, 4.4vw, 19px);
    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.35);
    -webkit-tap-highlight-color: transparent;
}
.pa-send:disabled { opacity: 0.55; box-shadow: none; }
.pa-send:active:not(:disabled) { transform: translateY(1px); }

/* ---------- wider screens ---------- */
@media (min-width: 640px) {
    .pa-arsenal { grid-template-columns: repeat(6, minmax(0, 1fr)); }
    .pa-build { max-width: 420px; margin: 0 auto; }
}
@media (min-width: 760px) {
    .pa-shell { gap: 12px; }
}
@media (min-width: 1000px) {
    .pa-shell { max-width: 900px; }
}
</style>
