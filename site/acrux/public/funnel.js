(() => {
  const { $, api, enterApp, onSubmit, showRecovery, clearClient, base } = Acrux;
  // chave, titulo, descricao, itens no menu, o que o painel mostra
  const MODULES = [
    ['finance', 'Finanças e Open Finance', 'Saldo, extrato, tetos e contas conectadas', ['Finanças'], 'Saldo do mês, contas a vencer e quanto ainda cabe no teto.'],
    ['tasks', 'Tarefas e Kanban', 'Lista, quadro e calendário', ['Tarefas', 'Kanban', 'Calendário'], 'A próxima ação do dia e o quadro do que está andando.'],
    ['habits', 'Hábitos', 'Rotinas e sequência de dias', ['Hábitos'], 'O que marcar hoje e há quantos dias você mantém.'],
    ['brain', 'Segundo Cérebro', 'Notas ligadas entre si', ['Notas'], 'Ideias capturadas e notas relacionadas.'],
    ['study', 'Estudos SM-2', 'Cartões com revisão espaçada', ['Estudos'], 'Os cartões que vencem hoje.'],
    ['fitness', 'Treino e Saúde', 'Fichas, sono e água', ['Academia', 'Saúde'], 'O treino do dia e os registros de saúde.'],
    ['ai', 'Copiloto IA', 'Assistente que lê os dados da sua conta', ['IA'], 'Peça para lançar, organizar ou resumir o seu dia.'],
  ];
  const ROUTINES = ['Trabalho fixo', 'Autônomo ou freelancer', 'Estudante', 'Empreendo', 'Trabalho e estudo'];
  const PAINS = [['Não sei para onde vai o dinheiro', 'finance'], ['Esqueço prazos e tarefas', 'tasks'], ['Começo e não mantenho', 'habits'],
    ['Perco ideias e anotações', 'brain'], ['Estudo e esqueço', 'study'], ['Treino e sono sem controle', 'fitness'], ['Demoro para me organizar', 'ai']];
  const HABITS = [['Planejar o dia', 7], ['Ler 20 minutos', 5], ['Treinar', 3], ['Dormir no horário', 7], ['Revisar os gastos', 1], ['Beber água', 7]];
  const BANKS = ['Nubank', 'Itaú', 'Bradesco', 'Banco do Brasil', 'Caixa', 'Santander', 'Inter', 'C6', 'Outro'];
  const CATEGORIES = ['Mercado', 'Moradia', 'Transporte', 'Lazer'];
  const GOALS = [['Montar uma reserva de emergência', 'financas'], ['Entregar o projeto principal', 'carreira'],
    ['Manter a rotina por 90 dias', 'pessoal'], ['Passar na próxima prova', 'estudos'], ['Treinar com constância', 'saude']];

  const state = { step: 1, routine: '', pains: [], modules: [], focus: '', habits: [], banks: [], budgets: {}, goals: [], own: '', plan: 'trial', touched: false };
  let open = null; // null = API fora do ar

  const el = (tag, text, cls) => { const n = document.createElement(tag); if (text) n.textContent = text; if (cls) n.className = cls; return n; };
  function chips(id, items, type, change) {
    const box = $('#' + id);
    items.forEach((label) => {
      const wrap = el('label'), input = el('input');
      input.type = type; input.name = id; input.value = label;
      input.onchange = () => { change([...box.querySelectorAll('input:checked')].map((i) => i.value)); render(); };
      wrap.append(input, el('span', label));
      box.append(wrap);
    });
  }
  chips('routine', ROUTINES, 'radio', (v) => { state.routine = v[0] || ''; });
  chips('pains', PAINS.map((p) => p[0]), 'checkbox', (v) => {
    state.pains = v;
    if (state.touched) return; // quem ja mexeu no montador manda
    const wanted = PAINS.filter((p) => v.includes(p[0])).map((p) => p[1]);
    state.modules = MODULES.map((m) => m[0]).filter((k) => wanted.includes(k));
    state.focus = wanted[0] || '';
    $('#modules').querySelectorAll('input').forEach((i) => { i.checked = state.modules.includes(i.value); });
  });
  MODULES.forEach(([key, title, desc]) => {
    const row = el('label'), text = el('span'), input = el('input', '', 'sw');
    text.append(el('b', title), el('small', desc));
    input.type = 'checkbox'; input.value = key;
    input.onchange = () => {
      state.touched = true;
      state.modules = [...$('#modules').querySelectorAll('input:checked')].map((i) => i.value);
      render();
    };
    row.append(text, input);
    $('#modules').append(row);
  });
  chips('habits', HABITS.map((h) => h[0]), 'checkbox', (v) => { state.habits = v; });
  chips('banks', BANKS, 'checkbox', (v) => { state.banks = v; });
  chips('goals', GOALS.map((g) => g[0]), 'checkbox', (v) => { state.goals = v; });
  CATEGORIES.forEach((cat) => {
    const l = el('label', cat + ' (R$)', 'field'), input = el('input');
    input.type = 'number'; input.min = '0'; input.step = 'any'; input.inputMode = 'decimal';
    input.oninput = () => { state.budgets[cat] = Number(input.value) || 0; render(); };
    l.append(input);
    $('#budgets').append(l);
  });
  $('#focus').onchange = (e) => { state.focus = e.target.value; render(); };
  $('#owngoal').oninput = (e) => { state.own = e.target.value.trim(); render(); };
  $('#plans').onchange = (e) => { state.plan = e.target.value; };

  function chosenGoals() {
    const list = GOALS.filter((g) => state.goals.includes(g[0])).map((g) => ({ title: g[0], area: g[1] }));
    if (state.own) list.push({ title: state.own, area: 'pessoal' });
    return list;
  }
  function setup() {
    const has = (k) => state.modules.includes(k);
    return {
      routine: state.routine, bottlenecks: state.pains, modules: state.modules, focus: state.focus, plan: state.plan,
      habits: has('habits') ? HABITS.filter((h) => state.habits.includes(h[0])).map((h) => ({ name: h[0], target: h[1] })) : [],
      banks: has('finance') ? state.banks : [],
      budgets: has('finance') ? Object.entries(state.budgets).filter(([, v]) => v > 0).map(([category, limit]) => ({ category, limit })) : [],
      goals: chosenGoals(),
    };
  }

  function preview() {
    const on = MODULES.filter((m) => state.modules.includes(m[0]));
    const focus = on.find((m) => m[0] === state.focus) || on[0];
    const s = setup();
    const names = ['Início', ...on.flatMap((m) => m[3]), ...(s.goals.length ? ['Metas'] : []), 'Configurações'];
    $('#p-side').replaceChildren(...names.map((n) => el('li', n, focus && focus[3][0] === n ? 'on' : '')));
    const cards = (focus ? [focus, ...on.filter((m) => m !== focus)] : []).map((m, i) => {
      const c = el('div', '', i ? '' : 'on');
      c.append(el('b', m[1]), el('p', m[4]));
      return c;
    });
    if (!cards.length) { const c = el('div', '', 'on'); c.append(el('p', 'Ligue um módulo para ver o seu painel se formar.')); cards.push(c); }
    $('#p-cards').replaceChildren(...cards);
    const lines = [...s.goals.map((g) => g.title), ...s.habits.map((h) => `${h.name}, ${h.target}x por semana`), ...s.budgets.map((b) => `Teto de ${b.category}: R$ ${b.limit.toLocaleString('pt-BR')}`)];
    $('#p-goals').replaceChildren(...lines.map((t) => el('li', t)));
    $('#p-goals-box').hidden = !lines.length;
    $('#p-banks').replaceChildren(...s.banks.map((b) => el('span', b)));
    $('#p-banks-box').hidden = !s.banks.length;
    $('#count').textContent = `${on.length} de ${MODULES.length} módulos`;
  }

  function render() {
    document.querySelectorAll('.step').forEach((s) => { s.hidden = Number(s.dataset.step) !== state.step; });
    document.querySelectorAll('.steps button').forEach((b) => {
      if (Number(b.dataset.go) === state.step) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current');
    });
    const focus = $('#focus');
    if (!state.modules.includes(state.focus)) state.focus = state.modules[0] || '';
    focus.replaceChildren(...MODULES.filter((m) => state.modules.includes(m[0])).map((m) => new Option(m[1], m[0])));
    focus.value = state.focus;
    $('#x-habits').hidden = !state.modules.includes('habits');
    $('#x-finance').hidden = !state.modules.includes('finance');
    $('#back').style.visibility = state.step === 1 ? 'hidden' : 'visible';
    $('#next').hidden = state.step === 4;
    $('#next').disabled = state.step === 2 && !state.modules.length;
    preview();
  }

  function paintAccount() {
    const reg = open === true;
    $('#t4').textContent = reg ? 'Crie sua conta' : open === false ? 'Peça seu acesso' : 'Servidor indisponível';
    $('#d4').textContent = reg ? 'Seu app é criado com o que você montou.'
      : open === false ? 'O cadastro ainda não está aberto. Deixe seu e-mail: o pedido e a sua montagem ficam guardados para análise. Não enviamos e-mail automático.'
      : 'Não consegui falar com o servidor agora, então nada foi enviado. Sua montagem continua nesta página: tente novamente em instantes.';
    const toggle = (node, on) => {
      node.hidden = !on;
      node.querySelectorAll('input').forEach((i) => { i.required = on; i.disabled = !on; });
    };
    document.querySelectorAll('[data-reg]').forEach((n) => toggle(n, reg));
    toggle($('[data-mail]'), open !== null);
    $('#send').textContent = reg ? 'Criar minha conta' : open === false ? 'Pedir acesso' : 'Tentar de novo';
  }
  async function probe() {
    try { open = !!(await api('/auth/config')).registrationOpen; } catch { open = null; }
    paintAccount();
  }
  function go(step) {
    if (step > 2 && !state.modules.length) step = 2;
    state.step = step;
    render();
    if (step === 4) probe();
    window.scrollTo(0, 0);
  }
  $('#next').onclick = () => go(state.step + 1);
  $('#back').onclick = () => go(state.step - 1);
  document.querySelectorAll('.steps button').forEach((b) => { b.onclick = () => go(Number(b.dataset.go)); });

  onSubmit($('#f'), async (v, msg) => {
    if (open === null) {
      await probe();
      if (open === null) msg.textContent = 'Ainda sem resposta do servidor.';
      return;
    }
    if (!open) {
      await api('/funnel/access-request', { email: v.email, setup: setup() });
      msg.className = 'msg ok';
      msg.textContent = 'Pedido registrado.';
      return;
    }
    const r = await api('/auth/register', { name: v.name, email: v.email, password: v.password, setup: setup() });
    await clearClient();
    $('#navrow').hidden = true;
    document.querySelector('.steps').hidden = true;
    showRecovery($('#box'), r.recoveryCode, enterApp);
  });
  $('#signin').href = base && !base.endsWith('.invalid') ? base + '/login' : '../app/';
  render();
})();
