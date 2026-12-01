/* 只同步界面反馈；生成、保存、录音、选择等动作仍由原脚本负责。 */
(() => {
  const views = {
    setup: ['音色建立', '首次建音色', '从一段真实录音开始，留下可以反复调用的声音。'],
    demos: ['声音参考', '语气示范', '听一听节奏和停顿，找到适合自己的表达状态。'],
    voices: ['音色库', '我的音色', '把不同风格的声音放在一起，下次按名称直接调用。'],
    daily: ['配音工作台', '日常配音', '选一个熟悉的声音，让新的文案开口说话。']
  };
  let lastView = '';
  const setText = (id, value) => {
    const e = document.getElementById(id);
    if (e && e.textContent !== value) e.textContent = value;
  };
  function syncView() {
    const view = views[location.hash.slice(1)] ? location.hash.slice(1) : 'setup';
    const [eyebrow, title, description] = views[view];
    setText('viewEyebrow', eyebrow); setText('viewTitle', title); setText('viewDescription', description);
    if (view !== lastView) {
      const content = document.getElementById('pageContent');
      content.classList.remove('view-enter');
      requestAnimationFrame(() => content.classList.add('view-enter'));
      lastView = view;
    }
  }
  function syncFeedback() {
    if (!S) return;
    const task = document.getElementById('task');
    task.dataset.state = S.job?.status || 'idle';
    const view = views[location.hash.slice(1)] ? location.hash.slice(1) : 'setup';
    const jobView = ({daily:'daily',rename:'voices',demos:'demos'})[S.job?.action] || 'setup';
    task.hidden = !S.job || (S.job.status !== 'running' && S.job.status !== 'error' && view !== jobView);
    setText('taskSymbol', S.job?.status === 'error' ? '!' : '✓');
    setText('librarySummary', S.voices.length ? `已保存 ${S.voices.length} 个音色` : '还没有保存音色');
    setText('voiceCount', String(S.voices.length));
    setText('resultCount', String(S.deliveries.length));
    document.getElementById('resultEmpty').hidden = S.deliveries.length > 0;
    const stage = S.job?.action === 'daily' ? (S.job.status === 'running' ? 1 : S.job.status === 'done' ? 2 : 0) : 0;
    document.querySelectorAll('.flow-strip li').forEach((item, i) => {
      item.dataset.state = i < stage ? 'complete' : i === stage ? 'active' : 'pending';
      if (i === stage) item.setAttribute('aria-current', 'step');
      else item.removeAttribute('aria-current');
    });
    const s = S.session;
    const currentCard = document.getElementById('sessionCard');
    if (s && currentCard.parentElement.firstElementChild !== currentCard) currentCard.parentElement.prepend(currentCard);
    const step = !s ? 0 : s.step === 'saved' || s.step === 'validation' ? 3 : s.step === 'blind_listening' ? 2 : 1;
    document.querySelectorAll('#setupSteps li').forEach((item, i) => item.dataset.state = i < step ? 'complete' : i === step ? 'active' : 'pending');
    setText('sessionBadge', s?.step === 'saved' ? '已保存' : '进行中');
    syncView();
  }
  const previousRender = render;
  render = function(old) { previousRender(old); syncFeedback(); };
  document.getElementById('dailyText').addEventListener('input', e => setText('characterCount', `${Array.from(e.target.value.replace(/\s/g, '')).length} 个字符`));
  document.addEventListener('play', e => { if (e.target.tagName === 'AUDIO') e.target.closest('.row')?.setAttribute('data-playing', 'true'); }, true);
  for (const event of ['pause', 'ended']) document.addEventListener(event, e => { if (e.target.tagName === 'AUDIO') e.target.closest('.row')?.removeAttribute('data-playing'); }, true);
  addEventListener('hashchange', () => { syncView(); syncFeedback(); });
  syncView();
  if (S) syncFeedback();
})();

/* 声音主题与真实波形仅负责展示，原生播放器和业务动作保持原样。 */
(() => {
  const heading = document.querySelector('.page-heading');
  const sound = document.createElement('div');
  sound.className = 'hero-sound';
  sound.setAttribute('aria-hidden', 'true');
  sound.innerHTML = `<svg viewBox="0 0 440 190" fill="none">
    <defs><linearGradient id="soundPeach" x1="30" y1="95" x2="420" y2="95" gradientUnits="userSpaceOnUse"><stop stop-color="#b5a1ff" stop-opacity="0"/><stop offset=".38" stop-color="#c7b5ff"/><stop offset="1" stop-color="#ffc5a8"/></linearGradient><linearGradient id="soundViolet" x1="30" y1="95" x2="420" y2="95" gradientUnits="userSpaceOnUse"><stop stop-color="#a492ff" stop-opacity="0"/><stop offset=".5" stop-color="#ad9bff"/><stop offset="1" stop-color="#e6b7d4"/></linearGradient></defs>
    <path class="sound-grid" d="M0 95h440M257 0v190M357 0v190"/>
    <ellipse class="sound-orbit" cx="290" cy="95" rx="64" ry="69"/><ellipse class="sound-orbit" cx="290" cy="95" rx="108" ry="114"/>
    <path class="sound-line" stroke="url(#soundViolet)" stroke-width="1.5" opacity=".55" d="M8 95h72c20 0 20-16 34-16s14 32 28 32 17-51 33-51 17 77 32 77 17-109 33-109 17 134 33 134 15-111 32-111 19 75 35 75 17-43 32-43 17 12 32 12h36"/>
    <path class="sound-line" stroke="url(#soundPeach)" stroke-width="3" d="M0 95h88c17 0 18-6 29-6s13 12 24 12 14-25 27-25 14 40 27 40 14-74 29-74 16 106 31 106 17-85 32-85 17 62 32 62 18-45 32-45 17 23 31 23 18-8 32-8h26"/>
    <circle cx="255" cy="148" r="4" fill="#ffc5a8"/><circle cx="287" cy="63" r="3" fill="#cfbaff"/>
  </svg>`;
  heading.append(sound);

  const glyphs = {
    explain: '<path d="M5 5h14M5 10h9M5 15h12M5 20h6"/>',
    chat: '<path d="M20 11a8 8 0 01-8 8H5l-3 3V11a9 9 0 0118 0Z"/><path d="M7 10h8M7 14h5"/>',
    story: '<path d="M12 6C9 3 5 3 2 4v15c4-1 7 0 10 2 3-2 6-3 10-2V4c-3-1-7-1-10 2v15"/><path d="M6 8h2M16 8h2M6 12h2M16 12h2"/>',
    formal: '<rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0014 0v-2M12 19v3M8 22h8"/>',
    mixed: '<path d="M3 5h12M9 2v3M5 5c1 6 5 9 10 11M13 5c-1 6-5 9-10 11M14 21l4-10 4 10M15 18h6"/>',
    opening: '<path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5L12 2Z"/>'
  };
  const waves = new WeakMap();
  const activeWaves = new Set();
  const decoded = new Map();
  let audioContext;
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const durationLabel = seconds => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;
  async function readPeaks(url) {
    if (!decoded.has(url)) decoded.set(url, (async () => {
      const response = await fetch(url);
      if (!response.ok) throw new Error('波形音频读取失败');
      // 长成品保留原生播放，避免仅为缩略波形解码过大的文件。
      if (Number(response.headers.get('Content-Length')) > 24 * 1024 * 1024) {
        if (response.body) await response.body.cancel();
        throw new Error('跳过长音频的波形缩略图');
      }
      const Context = window.AudioContext || window.webkitAudioContext;
      if (!Context) throw new Error('当前浏览器不支持波形解码');
      audioContext ||= new Context();
      const buffer = await audioContext.decodeAudioData(await response.arrayBuffer());
      const peaks = new Float32Array(112);
      for (let channel = 0; channel < buffer.numberOfChannels; channel++) {
        const samples = buffer.getChannelData(channel);
        for (let bin = 0; bin < peaks.length; bin++) {
          const start = Math.floor(bin * samples.length / peaks.length);
          const end = Math.floor((bin + 1) * samples.length / peaks.length);
          for (let i = start; i < end; i++) peaks[bin] = Math.max(peaks[bin], Math.abs(samples[i]));
        }
      }
      const max = Math.max(...peaks);
      if (max) for (let i = 0; i < peaks.length; i++) peaks[i] /= max;
      return {peaks, duration: buffer.duration};
    })());
    return decoded.get(url);
  }
  function drawWave(audio, state) {
    if (!state.data || !state.canvas.isConnected) return;
    const {canvas, data} = state;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    const scale = Math.min(devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(width * scale) || canvas.height !== Math.round(height * scale)) {
      canvas.width = Math.round(width * scale); canvas.height = Math.round(height * scale);
    }
    const context = canvas.getContext('2d');
    context.setTransform(scale, 0, 0, scale, 0, 0);
    context.clearRect(0, 0, width, height);
    const color = getComputedStyle(state.wrapper).color;
    const progress = Math.min(1, Math.max(0, audio.currentTime / data.duration));
    const gap = width / data.peaks.length;
    context.strokeStyle = color;
    context.lineCap = 'round';
    context.lineWidth = Math.max(1, gap * .5);
    for (let i = 0; i < data.peaks.length; i++) {
      const amplitude = data.peaks[i] * (height - 8) * .5;
      context.globalAlpha = progress > i / data.peaks.length ? .95 : .33;
      context.beginPath(); context.moveTo((i + .5) * gap, height / 2 - amplitude); context.lineTo((i + .5) * gap, height / 2 + amplitude); context.stroke();
    }
    if (progress > 0 && progress < 1) {
      context.globalAlpha = .75; context.lineWidth = 1;
      context.beginPath(); context.moveTo(width * progress, 2); context.lineTo(width * progress, height - 2); context.stroke();
    }
    context.globalAlpha = 1;
  }
  const resizes = new ResizeObserver(entries => {
    for (const entry of entries) {
      const audio = entry.target.parentElement?.nextElementSibling;
      const state = audio && waves.get(audio);
      if (state) drawWave(audio, state);
    }
  });
  function addWave(audio, label) {
    if (waves.has(audio)) { drawWave(audio, waves.get(audio)); return; }
    audio.preload = 'metadata';
    const wrapper = document.createElement('div'); wrapper.className = 'audio-wave'; wrapper.dataset.state = 'loading';
    const canvas = document.createElement('canvas'); canvas.setAttribute('role', 'img'); canvas.setAttribute('aria-label', `${label}的音频波形`);
    const meta = document.createElement('div'); meta.className = 'audio-wave-meta';
    const caption = document.createElement('span'); caption.textContent = '波形预览';
    const time = document.createElement('span'); time.textContent = '读取中';
    meta.append(caption, time); wrapper.append(canvas, meta); audio.before(wrapper);
    const state = {wrapper, canvas, data: null, frame: 0}; waves.set(audio, state); activeWaves.add(audio); resizes.observe(canvas);
    const redraw = () => drawWave(audio, state);
    const animate = () => {
      state.frame = 0; redraw();
      if (!audio.paused && !audio.ended && canvas.isConnected && !reducedMotion.matches) state.frame = requestAnimationFrame(animate);
    };
    audio.addEventListener('play', () => { if (!state.frame) animate(); });
    for (const event of ['pause', 'ended', 'timeupdate', 'seeking']) audio.addEventListener(event, redraw);
    readPeaks(audio.src).then(data => {
      if (!canvas.isConnected) { resizes.unobserve(canvas); return; }
      state.data = data; wrapper.dataset.state = 'ready'; time.textContent = durationLabel(data.duration); redraw();
    }).catch(() => { wrapper.dataset.state = 'error'; resizes.unobserve(canvas); });
  }
  function decorate() {
    for (const audio of activeWaves) if (!audio.isConnected) {
      const state = waves.get(audio);
      cancelAnimationFrame(state.frame); resizes.unobserve(state.canvas); activeWaves.delete(audio);
    }
    const view = ['daily', 'setup', 'voices', 'demos'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'setup';
    document.body.dataset.scene = view;
    if (!S) return;
    document.querySelectorAll('#demoList > .row').forEach((row, i) => {
      const demo = S.demos[i]; if (!demo) return;
      row.dataset.style = demo.key;
      const title = row.querySelector('h3');
      if (!title.querySelector('.demo-glyph')) {
        const glyph = document.createElement('span'); glyph.className = 'demo-glyph'; glyph.setAttribute('aria-hidden', 'true');
        glyph.innerHTML = `<svg class="icon" viewBox="0 0 24 24">${glyphs[demo.key] || glyphs.explain}</svg>`;
        title.prepend(glyph);
      }
      const audio = row.querySelector('audio');
      if (audio && view === 'demos') addWave(audio, demo.label);
    });
    if (view === 'daily') document.querySelectorAll('#deliveries .row audio').forEach(audio => addWave(audio, '配音成品'));
  }
  const previousRender = render;
  render = function(old) { previousRender(old); decorate(); };
  addEventListener('hashchange', decorate);
  addEventListener('pagehide', () => { resizes.disconnect(); if (audioContext) audioContext.close().catch(() => {}); });
  decorate();
})();
