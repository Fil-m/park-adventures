<template>
  <div class="park-adventures-wrapper" :class="backgroundClass">

    <!-- СЦЕНА: побудовані будівлі стоять на траві; привид наступної будівлі — кнопка -->
    <div class="pa-scene">
      <div v-if="player.castle > 0" class="pa-sprite sprite-castle" title="Замок"></div>
      <div v-if="player.forge > 0" class="pa-sprite sprite-forge" title="Кузня"></div>
      <div v-if="player.magic > 0" class="pa-sprite sprite-magic" title="Магія"></div>
      <button v-if="nextBuild" class="pa-sprite is-ghost" :class="['sprite-' + nextBuild, { 'is-missing': goal && !goal.ok }]"
              @click="doAction(nextBuild)" :aria-label="'Збудувати: ' + (goal ? goal.name : nextBuild)">
        <span class="pa-ghost-plus">＋</span>
        <span class="pa-ghost-label">{{ goal && goal.ok ? 'Будувати' : 'Бракує' }}</span>
      </button>
    </div>

    <div class="pa-shell">

      <!-- TOP: resources -->
      <div class="pa-top">
        <div class="pa-res">
          <div class="pa-res-item" title="Дерево">
            <span class="pa-res-icon icon-wood"></span>
            <span class="pa-badge">{{ player.wood }}</span>
          </div>
          <div class="pa-res-item" title="Залізо">
            <span class="pa-res-icon icon-iron"></span>
            <span class="pa-badge">{{ player.iron }}</span>
          </div>
          <div class="pa-res-item" title="Золото">
            <span class="pa-res-icon icon-gold"></span>
            <span class="pa-badge">{{ player.gold }}</span>
          </div>
        </div>
        <button class="pa-mode" :class="{ 'is-on': battleMode }" :aria-pressed="battleMode"
                :aria-label="battleMode ? 'Перемкнути на будівництво' : 'Перемкнути на бій'"
                @click="toggleBattle">
          {{ battleMode ? '🛠 Будівництво' : '⚔ Бій' }}
        </button>
      </div>

      <!-- health -->
      <div class="pa-vitals">
        <div class="pa-vital" title="Твоє життя">
          <span class="pa-vital-icon icon-heart"></span>
          <span class="pa-vital-num">{{ player.life }}</span>
        </div>
        <div class="pa-vital pa-vital-dragon" title="Життя дракона">
          <span class="pa-vital-icon icon-dragon"></span>
          <span class="pa-vital-num">{{ player.dragon_life }}</span>
        </div>
      </div>

      <!-- FIELD: building / arsenal right on the picture -->
      <div class="pa-field" :class="{ 'has-arsenal': showArsenal }">
        <div class="pa-arsenal" v-if="showArsenal">
          <button class="pa-tool" :class="{ 'is-empty': player.shield <= 0 }" title="Щит"
                  @click="doMainAction('shield')">
            <span class="pa-tool-icon icon-shield"></span>
            <span class="pa-tool-count">{{ player.shield }}</span>
          </button>
          <button class="pa-tool" :class="{ 'is-empty': player.sword <= 0 }" title="Меч"
                  @click="doMainAction('sword')">
            <span class="pa-tool-icon icon-sword"></span>
            <span class="pa-tool-count">{{ player.sword }}</span>
          </button>
          <button class="pa-tool" :class="{ 'is-empty': player.elixir <= 0 }" title="Еліксир"
                  @click="doMainAction('elixir')">
            <span class="pa-tool-icon icon-elixir"></span>
            <span class="pa-tool-count">{{ player.elixir }}</span>
          </button>
          <template v-if="player.magic > 0 || battleMode">
            <button class="pa-tool" :class="{ 'is-empty': player.magic_shield <= 0 }" title="Магічний щит"
                    @click="doMainAction('magic_shield')">
              <span class="pa-tool-icon icon-magic-shield"></span>
              <span class="pa-tool-count">{{ player.magic_shield }}</span>
            </button>
            <button class="pa-tool" :class="{ 'is-empty': player.magic_sword <= 0 }" title="Магічний меч"
                    @click="doMainAction('magic_sword')">
              <span class="pa-tool-icon icon-magic-sword"></span>
              <span class="pa-tool-count">{{ player.magic_sword }}</span>
            </button>
            <button class="pa-tool" :class="{ 'is-empty': player.flash <= 0 }" title="Спалах"
                    @click="doMainAction('flash')">
              <span class="pa-tool-icon icon-flash"></span>
              <span class="pa-tool-count">{{ player.flash }}</span>
            </button>
          </template>
        </div>
      </div>

      <!-- BOTTOM: info, goal, scanner -->
      <div class="pa-bottom">
        <div class="pa-log">{{ player.log || 'Ласкаво просимо в парк! 🐉' }}</div>

        <div class="pa-goal" v-if="goal">
          <template v-if="goal.ok">Збудувати {{ goal.name }} — {{ goal.cost }}</template>
          <template v-else>Збудувати {{ goal.name }} — {{ goal.cost }}.
            <b class="pa-missing">Не вистачає: {{ goal.missing }}</b></template>
        </div>
        <div class="pa-goal" v-else-if="player.dragon_life <= 0">Дракона переможено! 🎉</div>
        <div class="pa-goal" v-else-if="battleMode">Бій! Тисни на предмет, щоб атакувати дракона.</div>
        <div class="pa-goal pa-goal-soft" v-else>Усе збудовано — час перемагати дракона!</div>

        <button v-if="!battleMode" class="pa-scan-toggle" @click="openScanner">📷 Збирати ресурси</button>
      </div>

    </div>

    <!-- тап будь-де над слайдом згортає сканер -->
    <div v-if="scannerOpen" class="pa-sheet-backdrop" @click="closeScanner"></div>

    <!-- СКАНЕР: слайд знизу -->
    <transition name="pa-sheet">
      <div v-show="scannerOpen" class="pa-sheet"
           @touchstart.passive="sheetTouchStart" @touchend.passive="sheetTouchEnd">
        <button type="button" class="pa-sheet-handle" @click="closeScanner" aria-label="Згорнути сканер">
          <span></span>
        </button>

        <!-- поле опису над сканом: що знайдено / скільки чекати -->
        <div class="pa-log pa-scan-info">{{ scanInfo }}</div>

        <div class="pa-video" :class="{ 'is-ready': lastFound, 'is-error': cameraError }">
          <video ref="qrVideo" playsinline autoplay muted></video>
          <canvas ref="qrCanvas" style="display: none;"></canvas>
          <div class="pa-frame" v-if="cameraActive && !cameraError"></div>

          <div v-if="!cameraActive && !lastFound && !cameraError" class="pa-overlay">
            <div class="spinner-border text-light mb-2" role="status"></div>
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

        <button id="send-qrcode" class="pa-send" @click="scanQR" :disabled="loading || !lastFound">
          <span v-if="loading" class="spinner-border spinner-border-sm me-2"></span>
          Отримати ресурс!
        </button>
      </div>
    </transition>

    <!-- ЕКРАН РЕЗУЛЬТАТУ: перемога / поразка -->
    <div v-if="result" class="pa-result" :class="'is-' + result">
      <div class="pa-result-inner">
        <div class="pa-result-title">{{ result === 'win' ? 'Перемога!' : 'Поразка' }}</div>
        <div class="pa-result-sub">{{ result === 'win' ? 'Дракона переможено 🎉' : 'Дракон тебе повалив… Але він поранений! Зроби еліксир і повертайся в бій 💪' }}</div>
        <div v-if="award" class="pa-award">
          <div class="pa-award-icon">{{ award.icon }}</div>
          <div class="pa-award-title">{{ award.title }}</div>
          <div class="pa-award-desc">{{ award.desc }}</div>
          <div v-if="awardStats" class="pa-award-stats">
            Сканів: {{ awardStats.scans }} · Кодів: {{ awardStats.codes }}<template v-if="awardStats.crits"> · Критів: {{ awardStats.crits }}</template><template v-if="awardStats.max_hit"> · Макс. удар: {{ awardStats.max_hit }}</template>
          </div>
        </div>
        <button class="pa-result-btn" @click="dismissResult">{{ result === 'win' ? 'Грати ще' : 'Повернутися' }}</button>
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
                elixir: 0, flash: 0, log: '', prices: {}, requirements: {}
            },
            battleMode: false,
            lastFound: '',
            loading: false,
            isScanning: false,
            scanInterval: null,
            stream: null,
            cameraSupported: true,
            cameraActive: false,
            cameraError: '',
            scannerOpen: false,
            life_max: 100,
            dragon_max: 100,
            result: null,
            resultFor: '',
            initialized: false,
            pendingAction: false,
            award: null,
            awardStats: null
        }
    },
    computed: {
        showArsenal() { return this.player.forge > 0 || this.battleMode; },
        nextBuild() {
            if (this.battleMode || this.player.dragon_life <= 0) return null;
            if (this.player.castle === 0) return 'castle';
            if (this.player.forge === 0 && this.player.castle > 0) return 'forge';
            if (this.player.magic === 0 && this.player.forge > 0) return 'magic';
            return null;
        },
        goal() {
            const nb = this.nextBuild;
            if (!nb) return null;
            const names = { castle: 'замок', forge: 'кузню', magic: 'магію' };
            const resEmoji = { wood: '🪵', iron: '⛓️', gold: '🪙' };
            const resNames = { wood: 'дерево', iron: 'залізо', gold: 'золото' };
            const cost = (this.player.prices && this.player.prices[nb]) || {};
            const parts = [];
            const missing = [];
            Object.keys(cost).forEach(r => {
                const n = cost[r];
                parts.push(n + ' ' + (resEmoji[r] || r));
                const have = this.player[r] || 0;
                if (have < n) missing.push((resNames[r] || r) + ' ×' + (n - have));
            });
            return {
                key: nb,
                name: names[nb] || nb,
                cost: parts.join(' + '),
                missing: missing.join(', '),
                ok: missing.length === 0
            };
        },
        scanInfo() {
            if (this.lastFound) return 'Знайдено код: ' + this.lastFound + ' — натисни «Отримати ресурс!»';
            if (this.player.log) return this.player.log;
            if (this.cameraError) return 'Камера недоступна — перевір дозвіл на камеру';
            return 'Наведи камеру на QR-код ресурсу';
        },
        backgroundClass() {
            if (this.battleMode) return 'fight_view';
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
        applyState(data) {
            const prevLog = this.player.log || '';
            this.player = data;
            if (data.life_max) this.life_max = data.life_max;
            if (data.dragon_max) this.dragon_max = data.dragon_max;
            const log = data.log || '';
            if (!this.initialized) {
                // перше завантаження: не показуємо екран результату зі старого логу
                this.initialized = true;
                this.resultFor = log;
                return;
            }
            if (this.result || !log || log === this.resultFor) return;
            const acted = this.pendingAction;
            const isWin = log.indexOf('Перемога') !== -1 && (acted || prevLog.indexOf('Перемога') === -1);
            const isLose = log.indexOf('Поразка') !== -1 && (acted || prevLog.indexOf('Поразка') === -1);
            if (isWin) {
                this.result = 'win'; this.resultFor = log; this.battleMode = false;
                this.fetchAward();
            } else if (isLose) {
                this.result = 'lose'; this.resultFor = log; this.battleMode = false;
            }
        },
        async fetchAward() {
            this.award = null; this.awardStats = null;
            try {
                const res = await fetch(`/api/groups/${this.groupId}/awards/`, { headers: this.csrfHeaders() });
                if (res.ok) {
                    const data = await res.json();
                    if (data.me) { this.award = data.me.award; this.awardStats = data.me.stats; }
                }
            } catch (e) { console.error(e); }
        },
        dismissResult() {
            this.result = null;
            this.award = null; this.awardStats = null;
        },
        async fetchStatus() {
            try {
                const res = await fetch(`/api/groups/${this.groupId}/status/`, { headers: this.csrfHeaders() });
                if (res.ok) {
                    this.applyState(await res.json());
                }
            } catch (e) {
                console.error("Game error:", e);
            }
        },
        async doAction(actionName) {
            this.loading = true;
            this.pendingAction = true;
            try {
                const res = await fetch(`/api/groups/${this.groupId}/action/`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', ...this.csrfHeaders() },
                    body: JSON.stringify({ action: actionName, battle_mode: false })
                });

                if (res.ok) {
                    this.applyState(await res.json());
                } else {
                    const error = await res.json();
                    alert(error.error || "Помилка");
                }
            } catch (e) {
                console.error(e);
            } finally {
                this.loading = false;
                this.pendingAction = false;
            }
        },
        async doMainAction(actionName) {
            this.loading = true;
            this.pendingAction = true;
            try {
                const res = await fetch(`/api/groups/${this.groupId}/action/`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', ...this.csrfHeaders() },
                    body: JSON.stringify({ action: actionName, battle_mode: this.battleMode })
                });
                if (res.ok) {
                    this.applyState(await res.json());
                }
            } catch (e) {
                console.error(e);
            } finally {
                this.loading = false;
                this.pendingAction = false;
            }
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
                    this.applyState(await res.json());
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
        sheetTouchStart(e) {
            this._touchY = e.touches && e.touches.length ? e.touches[0].clientY : null;
        },
        sheetTouchEnd(e) {
            if (this._touchY == null) return;
            const y = e.changedTouches && e.changedTouches.length ? e.changedTouches[0].clientY : this._touchY;
            if (y - this._touchY > 70) this.closeScanner();
            this._touchY = null;
        },
        toggleBattle() {
            this.battleMode = !this.battleMode;
            if (this.battleMode) this.closeScanner();
        },
        openScanner() {
            if (this.battleMode) return;
            this.scannerOpen = true;
            this.$nextTick(() => {
                if (this.stream && this.stream.active) this.attachStream();
                else this.startCamera();
            });
        },
        closeScanner() {
            this.scannerOpen = false;
            if (this.scanInterval) { clearInterval(this.scanInterval); this.scanInterval = null; }
            const video = this.$refs.qrVideo;
            if (video) { try { video.pause(); } catch (e) {} }
            this.isScanning = false;
            this.lastFound = '';
            this.cameraError = '';
        },
        attachStream() {
            const video = this.$refs.qrVideo;
            if (!video || !this.stream) return;
            if (video.srcObject !== this.stream) video.srcObject = this.stream;
            video.setAttribute("playsinline", true);
            const p = video.play();
            if (p && p.catch) p.catch(() => {});
            this.cameraActive = true;
            if (this.scanInterval) clearInterval(this.scanInterval);
            this.scanInterval = setInterval(this.processVideoFrame, 500);
        },
        stopCamera() {
            if (this.scanInterval) { clearInterval(this.scanInterval); this.scanInterval = null; }
            const video = this.$refs.qrVideo;
            if (video && video.srcObject) {
                video.srcObject.getTracks().forEach(track => track.stop());
                video.srcObject = null;
            }
            if (this.stream) {
                try { this.stream.getTracks().forEach(t => t.stop()); } catch (e) {}
                this.stream = null;
            }
            this.cameraActive = false;
            this.isScanning = false;
            this.lastFound = '';
            this.cameraError = '';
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

            if (this.stream && this.stream.active) {
                this.attachStream();
                return;
            }
            navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
                .then(stream => {
                    this.stream = stream;
                    this.attachStream();
                })
                .catch(err => {
                    console.error("Camera error:", err);
                    this.cameraSupported = false;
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
    },
    beforeUnmount() {
        this.stopCamera();
    }
}
</script>

<style scoped>
.park-adventures-wrapper {
    --pad-x: clamp(10px, 3vw, 18px);
    --green: #4ca528;
    --sheet-h: clamp(330px, 60dvh, 70dvh);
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

.park-adventures-wrapper::before {
    content: '';
    position: absolute;
    inset: 0;
    z-index: 0;
    pointer-events: none;
    background: linear-gradient(180deg,
        rgba(0, 0, 0, 0.42) 0%,
        rgba(0, 0, 0, 0) 24%,
        rgba(0, 0, 0, 0) 52%,
        rgba(0, 0, 0, 0.62) 100%);
}

.park-adventures-wrapper.fight_view { background-image: url(/static/images/fight_bcgrd.png); }

/* ---------- СЦЕНА: спрайти будівель на траві ---------- */
.pa-scene {
    position: absolute;
    inset: 0;
    z-index: 0;
    pointer-events: none;
}
.pa-sprite {
    position: absolute;
    bottom: 24%;
    width: clamp(92px, 28vw, 150px);
    aspect-ratio: 1 / 1;
    transform: translateX(-50%);
    background-position: center bottom;
    background-repeat: no-repeat;
    background-size: contain;
    filter: drop-shadow(0 6px 8px rgba(0, 0, 0, 0.45));
    animation: spr-pop 0.42s cubic-bezier(0.34, 1.56, 0.64, 1);
    pointer-events: auto;
    -webkit-tap-highlight-color: transparent;
}
.sprite-castle { left: 50%; background-image: url(/static/images/build_castle.png); }
.sprite-forge { left: 22%; background-image: url(/static/images/build_forge.png); }
.sprite-magic { left: 78%; background-image: url(/static/images/build_magic.png); }

.pa-sprite.is-ghost {
    padding: 0;
    border: none;
    background-color: transparent;
    opacity: 0.72;
    animation: ghost-pulse 1.6s ease-in-out infinite alternate;
    filter: drop-shadow(0 6px 8px rgba(0, 0, 0, 0.4)) saturate(0.9);
}
.pa-sprite.is-ghost.is-missing { opacity: 0.55; }
.pa-ghost-plus {
    position: absolute;
    left: 50%;
    top: 50%;
    transform: translate(-50%, -50%);
    width: 44px;
    height: 44px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    background: rgba(0, 0, 0, 0.62);
    border: 2px solid rgba(255, 255, 255, 0.85);
    color: #fff;
    font-size: 26px;
    font-weight: 800;
    line-height: 1;
}
.pa-ghost-label {
    position: absolute;
    left: 50%;
    bottom: -6px;
    transform: translate(-50%, 100%);
    white-space: nowrap;
    padding: 2px 10px;
    border-radius: 99px;
    background: rgba(0, 0, 0, 0.72);
    color: #fff;
    font-size: 12px;
    font-weight: 800;
    text-shadow: 0 1px 3px rgba(0, 0, 0, 0.9);
}
@keyframes spr-pop {
    from { opacity: 0; transform: translateX(-50%) scale(0.7) translateY(10px); }
    to { opacity: 1; transform: translateX(-50%) scale(1) translateY(0); }
}
@keyframes ghost-pulse {
    from { transform: translateX(-50%) scale(1); }
    to { transform: translateX(-50%) scale(1.045); }
}

.pa-shell {
    position: relative;
    z-index: 1;
    pointer-events: none;
    width: 100%;
    max-width: 560px;
    margin: 0 auto;
    padding: max(8px, env(safe-area-inset-top)) var(--pad-x) max(10px, env(safe-area-inset-bottom));
    display: flex;
    flex-direction: column;
    gap: 4px;
    flex: 1;
}

.pa-shell button { pointer-events: auto; }

/* ---------- icons ---------- */
.icon-wood, .icon-iron, .icon-gold, .icon-heart, .icon-dragon,
.icon-build-castle, .icon-build-forge, .icon-build-magic,
.icon-shield, .icon-sword, .icon-magic-shield, .icon-magic-sword, .icon-elixir, .icon-flash {
    display: block;
    width: 100%;
    height: 100%;
    background-position: center;
    background-repeat: no-repeat;
    background-size: contain;
}
.icon-wood { background-image: url(/static/images/wood.png); }
.icon-iron { background-image: url(/static/images/iron.png); }
.icon-gold { background-image: url(/static/images/gold.png); }
.icon-heart { background-image: url(/static/images/health.png); }
.icon-dragon { background-image: url(/static/images/dragon_health.png); }
.icon-build-castle { background-image: url(/static/images/build_castle.png); }
.icon-build-forge { background-image: url(/static/images/build_forge.png); }
.icon-build-magic { background-image: url(/static/images/build_magic.png); }
.icon-shield { background-image: url(/static/images/shield.png); }
.icon-sword { background-image: url(/static/images/sword.png); }
.icon-magic-shield { background-image: url(/static/images/magic_shield.png); }
.icon-magic-sword { background-image: url(/static/images/magic_sword.png); }
.icon-elixir { background-image: url(/static/images/elixir.png); background-size: 62%; }
.icon-flash { background-image: url(/static/images/flash.png); }

/* ---------- top resources ---------- */
.pa-top, .pa-vitals, .pa-bottom { flex: none; }
.pa-top {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 8px;
}
.pa-res { display: flex; gap: clamp(4px, 2vw, 10px); }
.pa-res-item {
    position: relative;
    width: clamp(54px, 15vw, 84px);
    aspect-ratio: 1 / 1;
    filter: drop-shadow(0 4px 6px rgba(0, 0, 0, 0.55));
}
.pa-res-icon { position: absolute; inset: 0; }
.pa-badge {
    position: absolute;
    right: -4px;
    bottom: 2px;
    min-width: 26px;
    height: 26px;
    padding: 0 6px;
    border-radius: 99px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: rgba(0, 0, 0, 0.85);
    border: 2px solid var(--green);
    color: #fff;
    font-weight: 800;
    font-size: 13px;
    filter: none;
}
.pa-mode {
    min-height: 44px;
    padding: 6px 4px;
    background: none;
    border: none;
    color: #fff;
    font-weight: 800;
    font-size: 13px;
    white-space: nowrap;
    text-shadow: 0 2px 6px rgba(0, 0, 0, 0.95), 0 0 2px rgba(0, 0, 0, 0.9);
    -webkit-tap-highlight-color: transparent;
}
.pa-mode.is-on { color: #ffd166; }

/* ---------- health ---------- */
.pa-vitals {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    margin-top: -8px;
    pointer-events: none;
}
.pa-vital {
    position: relative;
    width: clamp(58px, 16vw, 92px);
    aspect-ratio: 1 / 1;
    filter: drop-shadow(0 4px 6px rgba(0, 0, 0, 0.55));
}
.pa-vital-num {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 6%;
    text-align: center;
    font-weight: 900;
    font-size: clamp(13px, 3.8vw, 17px);
    color: #fff;
    text-shadow: 0 2px 4px rgba(0, 0, 0, 0.95);
}
.pa-vital-icon { position: absolute; inset: 0; }

/* ---------- field ---------- */
.pa-field {
    position: relative;
    flex: 1 1 auto;
    min-height: 96px;
    display: flex;
    align-items: flex-end;
    justify-content: center;
    padding-bottom: 2px;
}

.pa-arsenal {
    position: absolute;
    right: 0;
    top: 50%;
    transform: translateY(-50%);
    display: grid;
    grid-template-columns: repeat(2, auto);
    gap: clamp(4px, 1.6vw, 10px);
    justify-items: center;
}
.pa-tool {
    position: relative;
    width: clamp(44px, 13vw, 68px);
    aspect-ratio: 1 / 1;
    padding: 0;
    background: none;
    border: none;
    filter: drop-shadow(0 3px 5px rgba(0, 0, 0, 0.6));
    -webkit-tap-highlight-color: transparent;
}
.pa-tool:active { transform: scale(0.92); }
.pa-tool-icon { width: 100%; height: 100%; }
.pa-tool-count {
    position: absolute;
    top: -2px;
    right: -2px;
    min-width: 20px;
    height: 20px;
    padding: 0 4px;
    border-radius: 99px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: rgba(0, 0, 0, 0.88);
    border: 1.5px solid var(--green);
    color: #fff;
    font-size: 11px;
    font-weight: 800;
    filter: none;
}
.pa-tool.is-empty .pa-tool-icon { opacity: 0.45; filter: grayscale(0.5); }
.pa-tool.is-empty .pa-tool-count { border-color: rgba(255, 255, 255, 0.3); color: rgba(255, 255, 255, 0.8); }

/* ---------- bottom ---------- */
.pa-bottom {
    display: flex;
    flex-direction: column;
    gap: 6px;
}
.pa-log {
    min-height: 42px;
    display: flex;
    align-items: center;
    padding: 8px 12px;
    border-radius: 14px;
    background: rgba(228, 230, 211, 0.93);
    color: #2f6b18;
    font-weight: 700;
    font-size: clamp(13px, 3.7vw, 16px);
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.3);
}
.pa-goal {
    min-height: 20px;
    padding: 2px 6px;
    text-align: center;
    font-weight: 600;
    font-size: clamp(13px, 3.6vw, 15px);
    line-height: 1.3;
    text-shadow: 0 2px 6px rgba(0, 0, 0, 0.95), 0 0 2px rgba(0, 0, 0, 0.8);
}
.pa-goal-soft { opacity: 0.9; }
.pa-missing { color: #ffd166; font-weight: 800; }
.pa-scan-toggle {
    align-self: center;
    min-height: 44px;
    padding: 6px 20px;
    border-radius: 99px;
    background: rgba(0, 0, 0, 0.55);
    border: 1px solid rgba(255, 255, 255, 0.4);
    color: #fff;
    font-weight: 800;
    font-size: 14px;
    -webkit-tap-highlight-color: transparent;
}
.pa-scan-toggle:active { transform: scale(0.97); }
.pa-sheet .pa-send { flex: none; }

/* ---------- scanner sheet (слайд знизу поверх гри) ---------- */
.pa-scan-info { flex: none; min-height: 44px; font-size: clamp(14px, 4vw, 16px); }
.pa-sheet-backdrop {
    position: fixed;
    left: 0;
    right: 0;
    top: 0;
    bottom: var(--sheet-h);
    z-index: 999;
    background: transparent;
    -webkit-tap-highlight-color: transparent;
}
.pa-sheet {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 1000;
    height: var(--sheet-h);
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 0 14px max(10px, env(safe-area-inset-bottom));
    background: linear-gradient(180deg, #0e1728 0%, #070b13 100%);
    border-radius: 20px 20px 0 0;
    border-top: 1px solid rgba(255, 255, 255, 0.18);
    box-shadow: 0 -12px 30px rgba(0, 0, 0, 0.55);
    overflow: hidden;
}
.pa-sheet-handle {
    flex: none;
    width: 100%;
    height: 32px;
    padding: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    background: none;
    border: none;
    -webkit-tap-highlight-color: transparent;
}
.pa-sheet-handle span {
    width: 46px;
    height: 5px;
    border-radius: 99px;
    background: rgba(255, 255, 255, 0.5);
}
.pa-sheet-enter-active, .pa-sheet-leave-active { transition: transform 0.28s ease; }
.pa-sheet-enter-from, .pa-sheet-leave-to { transform: translateY(100%); }
.pa-video {
    position: relative;
    flex: 1 1 auto;
    min-height: 96px;
    width: 100%;
    overflow: hidden;
    border-radius: 16px;
    background: #000;
    border: 2px solid rgba(255, 255, 255, 0.35);
    box-shadow: 0 8px 30px rgba(0, 0, 0, 0.45);
}
.pa-video video { width: 100%; height: 100%; object-fit: cover; display: block; }
.pa-video.is-ready { border-color: var(--green); box-shadow: 0 0 15px rgba(76, 165, 40, 0.45); }
.pa-video.is-error {
    border-color: rgba(255, 98, 98, 0.7);
    box-shadow: none;
    background: #140a0a;
}
.pa-frame {
    position: absolute;
    inset: 20%;
    border: 2px dashed rgba(255, 255, 255, 0.65);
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
    padding: 8px;
    background: rgba(0, 0, 0, 0.62);
}
.pa-overlay-error { background: rgba(30, 6, 6, 0.92); }
.pa-found {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 2;
    padding: 7px 10px;
    background: rgba(20, 60, 10, 0.88);
    text-align: center;
    font-weight: 800;
    font-size: clamp(14px, 4.2vw, 18px);
    word-break: break-all;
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
.pa-btn-ghost { background: rgba(255, 255, 255, 0.12); border: 1px solid rgba(255, 255, 255, 0.45); color: #fff; }
.pa-btn-warn { background: #ffc107; border: none; color: #1b1b1b; }
.pa-send {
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

/* ---------- екран результату ---------- */
.pa-result {
    position: fixed;
    inset: 0;
    z-index: 1100;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 24px;
    text-align: center;
    background: #0b1020 url(/static/images/won_view.png) center / cover no-repeat;
}
.pa-result.is-lose { background-image: url(/static/images/fight_bcgrd.png); }
.pa-result::before {
    content: '';
    position: absolute;
    inset: 0;
    background: radial-gradient(ellipse at center, rgba(0, 0, 0, 0.15) 0%, rgba(0, 0, 0, 0.6) 100%),
                linear-gradient(180deg, rgba(0, 0, 0, 0.25), rgba(0, 0, 0, 0.72));
    pointer-events: none;
}
.pa-result-inner { position: relative; z-index: 1; width: 100%; max-width: 420px; }
.pa-result-title {
    font-size: clamp(34px, 11vw, 58px);
    font-weight: 900;
    line-height: 1.05;
    text-shadow: 0 4px 18px rgba(0, 0, 0, 0.85);
}
.pa-result.is-win .pa-result-title { color: #ffd166; }
.pa-result.is-lose .pa-result-title { color: #ff8b8b; }
.pa-result-sub {
    margin: 8px 0 22px;
    font-size: clamp(15px, 4.4vw, 20px);
    font-weight: 600;
    text-shadow: 0 2px 8px rgba(0, 0, 0, 0.9);
}
.pa-award {
    margin: 0 auto 18px;
    max-width: 340px;
    padding: 12px 14px;
    border-radius: 16px;
    background: rgba(10, 16, 28, 0.72);
    border: 1px solid rgba(255, 209, 102, 0.55);
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
}
.pa-award-icon { font-size: 34px; line-height: 1.1; }
.pa-award-title { font-size: clamp(18px, 5.4vw, 24px); font-weight: 900; color: #ffd166; }
.pa-award-desc { margin-top: 3px; font-size: clamp(13px, 3.6vw, 15px); font-weight: 600; }
.pa-award-stats { margin-top: 6px; font-size: 12px; color: #b9c4d6; }
.pa-result-btn {
    min-height: 54px;
    padding: 10px 36px;
    border: none;
    border-radius: 99px;
    background: linear-gradient(180deg, #2f9e44, #237a33);
    color: #fff;
    font-weight: 900;
    font-size: 18px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
    -webkit-tap-highlight-color: transparent;
}
.pa-result-btn:active { transform: translateY(1px); }

@media (min-width: 760px) {
    .pa-shell { max-width: 640px; }
}
@media (max-height: 640px) {
    .pa-res-item { width: clamp(44px, 12vw, 62px); }
    .pa-vital { width: clamp(46px, 13vw, 70px); }
    .pa-goal { font-size: 12px; }
    .pa-log { min-height: 36px; padding: 6px 10px; }
    .pa-scan-toggle { min-height: 40px; }
    .pa-field { min-height: 70px; }
}
</style>
