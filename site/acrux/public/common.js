// Base das paginas de conta e funil. window.ACRUX_API_BASE vazia = mesma origem.
(() => {
  const base = String(window.ACRUX_API_BASE || '').replace(/\/+$/, '');
  const $ = (s, el = document) => el.querySelector(s);
  async function api(path, body, method) {
    let res;
    try {
      res = await fetch(base + '/api/v1' + path, {
        method: method || (body === undefined ? 'GET' : 'POST'),
        credentials: base ? 'include' : 'same-origin',
        headers: body === undefined ? {} : { 'content-type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch { throw Object.assign(new Error('Não consegui falar com o servidor. Tente de novo em instantes.'), { offline: true }); }
    let data = null;
    try { data = await res.json(); } catch { /* resposta sem JSON */ }
    if (!res.ok || data === null) {
      const detail = data && typeof data.detail === 'string' ? data.detail : '';
      throw Object.assign(new Error(detail || 'O servidor não respondeu como esperado.'), { status: res.status });
    }
    return data;
  }
  // Nada da conta anterior pode sobrar neste navegador.
  async function clearClient() {
    try { localStorage.clear(); sessionStorage.clear(); } catch {}
    try {
      const dbs = indexedDB.databases ? await indexedDB.databases() : [];
      await Promise.all(dbs.map((d) => new Promise((done) => {
        const req = indexedDB.deleteDatabase(d.name);
        req.onsuccess = req.onerror = req.onblocked = () => done();
      })));
    } catch {}
    try { for (const key of await caches.keys()) await caches.delete(key); } catch {}
  }
  const enterApp = async () => { await clearClient(); location.replace(base + '/'); };
  // Envio de formulario: bloqueia o botao e mostra o erro em .msg.
  function onSubmit(form, fn) {
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const msg = $('.msg', form), btn = $('[type=submit]', form);
      if (msg) { msg.textContent = ''; msg.className = 'msg'; }
      const values = Object.fromEntries(new FormData(form));
      if (btn) btn.disabled = true;
      try { await fn(values, msg); }
      catch (e) { if (msg) msg.textContent = e.message; }
      finally { if (btn) btn.disabled = false; }
    });
  }
  // O codigo de recuperacao aparece uma unica vez.
  function showRecovery(container, code, done) {
    container.innerHTML = `<div class="stack">
      <h2>Guarde seu código de recuperação</h2>
      <p class="muted">Não enviamos e-mail. Se você esquecer a senha, este código é a única forma de voltar, e ele não será mostrado de novo.</p>
      <div class="code" data-code></div>
      <div class="row"><button type="button" class="btn" data-copy>Copiar</button><button type="button" class="btn" data-save>Baixar .txt</button></div>
      <label class="check"><input type="checkbox" data-ok> <span>Guardei o código em um lugar seguro</span></label>
      <button type="button" class="btn primary" data-continue disabled>Continuar</button></div>`;
    $('[data-code]', container).textContent = code;
    $('[data-copy]', container).onclick = async (e) => {
      try { await navigator.clipboard.writeText(code); e.target.textContent = 'Copiado'; } catch { e.target.textContent = 'Selecione e copie'; }
    };
    $('[data-save]', container).onclick = () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([`Acrux - código de recuperação\n${code}\n`], { type: 'text/plain' }));
      a.download = 'acrux-recuperacao.txt';
      a.click();
      URL.revokeObjectURL(a.href);
    };
    $('[data-ok]', container).onchange = (e) => { $('[data-continue]', container).disabled = !e.target.checked; };
    $('[data-continue]', container).onclick = done;
  }
  window.Acrux = { base, $, api, clearClient, enterApp, onSubmit, showRecovery };
})();
