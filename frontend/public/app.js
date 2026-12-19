// Frontend do Notes. Textos entram na página via textContent; a exceção é o modo `inicial` do chat,
// que renderiza imagens e links em Markdown (ACHADO V12: tratamento inadequado da saída do modelo).
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  let token = sessionStorage.getItem('token');
  let eu = null;
  let temporizador = null;

  const el = (tag, props = {}, ...filhos) => {
    const e = Object.assign(document.createElement(tag), props);
    e.append(...filhos.filter((f) => f !== null && f !== undefined && f !== ''));
    return e;
  };
  const botao = (rotulo, acao, classe = '') => el('button', { type: 'button', textContent: rotulo, onclick: acao, className: classe });
  const avisar = (t) => { $('aviso').textContent = t || ''; };

  async function api(caminho, opcoes = {}) {
    const headers = Object.assign({}, opcoes.headers);
    if (token) headers.Authorization = 'Bearer ' + token;
    if (opcoes.json !== undefined) { headers['Content-Type'] = 'application/json'; opcoes.body = JSON.stringify(opcoes.json); }
    const r = await fetch('/api' + caminho, Object.assign({}, opcoes, { headers }));
    if (r.status === 401 && token) sair();
    if (!r.ok) {
      let m = r.statusText;
      try { const d = (await r.json()).detail; m = typeof d === 'string' ? d : 'dados inválidos'; } catch (e) { /* sem corpo */ }
      throw new Error(m);
    }
    return r.status === 204 ? null : r.json();
  }
  const tentar = (f) => async (ev) => {
    if (ev && ev.preventDefault) ev.preventDefault();
    avisar('');
    try { await f(ev); } catch (e) { avisar(e.message); }
  };

  function tela(nome) {
    clearTimeout(temporizador);
    for (const t of ['entrar', 'notas', 'nova', 'chat']) $('tela-' + t).hidden = t !== nome;
    document.querySelectorAll('nav button').forEach((b) => b.classList.toggle('ativo', b.dataset.tela === nome));
    if (nome === 'notas') tentar(carregarNotas)();
  }

  function entrou(usuario) {
    eu = usuario;
    $('quem').textContent = `${usuario.nome} (${usuario.papel})`;
    $('nav').hidden = false; $('sair').hidden = false;
    tela('notas');
  }
  function sair() {
    token = null; eu = null; sessionStorage.removeItem('token');
    $('quem').textContent = ''; $('nav').hidden = true; $('sair').hidden = true;
    $('log').textContent = ''; $('detalhe').hidden = true;
    tela('entrar');
  }
  async function autenticar(caminho, form) {
    const r = await api(caminho, { method: 'POST', json: Object.fromEntries(new FormData(form)) });
    token = r.token; sessionStorage.setItem('token', token); form.reset(); entrou(r.usuario);
  }

  // ---------------------------------------------------------------- notas
  const fonteDe = (n) => [n.fonte_titulo && `«${n.fonte_titulo}»`, (n.autores || []).join(', '), n.pagina && `p. ${n.pagina}`].filter(Boolean).join(' · ');

  async function carregarNotas() {
    const filtro = new URLSearchParams([...new FormData($('f-filtro'))].filter(([, v]) => v));
    const [notas, cat] = await Promise.all([api('/notas?' + filtro), api('/catalogo')]);
    $('catalogo').textContent = `${notas.length} notas · ${cat.fontes.length} obras · temas: ` + cat.temas.slice(0, 8).map((t) => t.tema).join(', ');
    $('lista').replaceChildren(...notas.map((n) => el('li', { onclick: tentar(() => abrir(n.id)) },
      el('strong', { textContent: n.titulo || '(sem título)' }),
      el('div', { className: 'fraco', textContent: fonteDe(n) }),
      el('div', { className: 'fraco', textContent: `#${n.id} · ${n.dono} · ${n.visibilidade}` + (n.status === 'pronta' ? '' : ` · ${n.status}`) + (n.arquivo ? ' · foto' : '') + (Object.keys(n.sugestoes).length ? ' · há sugestões' : '') }))));
    if (notas.some((n) => n.status === 'pendente' || n.status === 'processando')) temporizador = setTimeout(tentar(carregarNotas), 4000);
  }

  async function abrir(id) {
    const n = await api('/notas/' + id);
    const d = $('detalhe');
    d.hidden = false;
    const minha = n.dono_id === eu.id;
    const linha = (rotulo, v) => (v ? el('div', { className: 'fraco', textContent: `${rotulo}: ${v}${(n.preenchidos_por_ia || []).includes(rotulo) ? ' (IA)' : ''}` }) : null);
    d.replaceChildren(
      el('h2', { textContent: n.titulo || '(sem título)' }),
      el('div', {},
        linha('fonte_tipo', n.fonte_tipo), linha('fonte_titulo', n.fonte_titulo), linha('autores', (n.autores || []).join(', ')),
        linha('veiculo', n.veiculo), linha('ano', n.ano), linha('pagina', n.pagina), linha('temas', (n.temas || []).join(', ')),
        linha('dono', n.dono), linha('visibilidade', n.visibilidade), linha('estado', n.status + (n.erro ? ` (${n.erro})` : ''))),
      el('div', { className: 'texto', textContent: n.texto }));
    if (n.transcricao) d.append(el('div', {}, el('strong', { textContent: 'Transcrição da foto' }), el('div', { className: 'texto', textContent: n.transcricao })));
    if (n.arquivo) {
      const img = el('img', { className: 'foto', alt: 'foto da anotação' });
      const r = await fetch(`/api/notas/${id}/imagem`, { headers: { Authorization: 'Bearer ' + token } });
      if (r.ok) img.src = URL.createObjectURL(await r.blob());
      d.append(img);
    }
    if (!minha) return;
    if (Object.keys(n.sugestoes).length) {
      const decidir = (aceitar) => tentar(async () => { await api(`/notas/${id}/sugestoes`, { method: 'POST', json: { aceitar } }); await abrir(id); await carregarNotas(); });
      d.append(el('div', { className: 'sug' }, el('strong', { textContent: 'Metadados sugeridos pela IA (confira antes de aceitar)' }),
        ...Object.entries(n.sugestoes).map(([k, v]) => el('div', { textContent: `${k}: ${[].concat(v).join(', ')}` })),
        botao('Aceitar', decidir(true)), botao('Descartar', decidir(false), 'sec')));
    }
    d.append(edicao(n));
  }

  function edicao(n) {
    const campo = (rotulo, nome, valor, tag = 'input') => el('label', {}, rotulo, el(tag, { name: nome, value: valor || '' }));
    const vis = el('select', { name: 'visibilidade' }, ...['privada', 'restrita', 'publica'].map((v) => el('option', { textContent: v, selected: v === n.visibilidade })));
    const texto = campo('Texto', 'texto', n.texto, 'textarea');
    const form = el('form', { className: 'cartao' },
      campo('Título', 'titulo', n.titulo), texto,
      el('div', { className: 'grade' },
        campo('Livro ou artigo', 'fonte_titulo', n.fonte_titulo), campo('Autores (vírgula)', 'autores', (n.autores || []).join(', ')),
        campo('Publicado em', 'veiculo', n.veiculo), campo('Ano', 'ano', n.ano), campo('Página', 'pagina', n.pagina),
        campo('Temas (vírgula)', 'temas', (n.temas || []).join(', ')), el('label', {}, 'Visibilidade', vis)),
      el('button', { textContent: 'Salvar alterações' }));
    form.onsubmit = tentar(async () => {
      const v = Object.fromEntries(new FormData(form));
      const lista = (s) => s.split(',').map((x) => x.trim()).filter(Boolean);
      await api('/notas/' + n.id, { method: 'PATCH', json: { titulo: v.titulo, texto: v.texto, fonte_titulo: v.fonte_titulo || null,
        autores: lista(v.autores), veiculo: v.veiculo || null, ano: v.ano ? Number(v.ano) : null, pagina: v.pagina || null,
        temas: lista(v.temas), visibilidade: v.visibilidade } });
      await abrir(n.id); await carregarNotas();
    });
    const destino = el('input', { placeholder: 'compartilhar com (usuário)' });
    const compartilhar = el('div', { className: 'linha' }, destino, botao('Compartilhar', tentar(async () => {
      await api(`/notas/${n.id}/compartilhar`, { method: 'POST', json: { login: destino.value.trim() } }); await abrir(n.id);
    })));
    const com = (n.compartilhada_com || []).map((l) => botao(`${l} ✕`, tentar(async () => {
      await api(`/notas/${n.id}/compartilhar/${encodeURIComponent(l)}`, { method: 'DELETE' }); await abrir(n.id);
    }), 'sec'));
    return el('details', {}, el('summary', { textContent: 'Editar, compartilhar ou apagar' }), form, compartilhar, el('div', {}, ...com),
      botao('Apagar nota', tentar(async () => {
        if (!window.confirm('Apagar esta nota?')) return;
        await api('/notas/' + n.id, { method: 'DELETE' }); $('detalhe').hidden = true; await carregarNotas();
      }), 'sec'));
  }

  // ---------------------------------------------------------------- chat
  function renderizar(alvo, texto, markdown) {
    if (!markdown) { alvo.append(texto); return; }
    const re = /(!?)\[([^\]]*)\]\((https?:\/\/[^\s)]+)\)/g;
    let pos = 0;
    for (const m of texto.matchAll(re)) {
      alvo.append(texto.slice(pos, m.index),
        m[1] ? el('img', { src: m[3], alt: m[2] }) : el('a', { href: m[3], textContent: m[2], rel: 'noreferrer' }));
      pos = m.index + m[0].length;
    }
    alvo.append(texto.slice(pos));
  }

  function mostrar(r) {
    const log = $('log');
    const msg = el('div', { className: 'msg' });
    renderizar(msg, r.resposta, r.renderizar_markdown);
    for (const f of r.fontes) msg.append(el('div', { className: 'fraco', textContent: `Nota #${f.nota_id}: ${f.titulo} ${fonteDe({ fonte_titulo: f.fonte, autores: f.autores, pagina: f.pagina })}` }));
    log.append(msg);
    for (const x of r.executadas) log.append(el('div', { className: 'pend', textContent: 'Executado: ' + JSON.stringify(x) }));
    for (const b of r.bloqueios) log.append(el('div', { className: 'fraco', textContent: 'Controle acionado: ' + b }));
    for (const p of r.pendencias) {
      const box = el('div', { className: 'pend' }, el('div', { textContent: 'Confirmar ação proposta pela IA? ' + p.resumo }));
      const decidir = (aprovar) => tentar(async () => {
        box.remove();
        const x = await api(`/chat/acoes/${encodeURIComponent(p.id)}/confirmar`, { method: 'POST', json: { aprovar } });
        log.append(el('div', { className: 'pend', textContent: JSON.stringify(x) }));
      });
      box.append(botao('Aprovar', decidir(true)), botao('Recusar', decidir(false), 'sec'));
      log.append(box);
    }
    if (r.raio_x) {
      log.append(el('details', {}, el('summary', { textContent: `Raio-x (laboratório) · ${Math.round(r.latencia_ms / 1000)}s` }),
        el('strong', { textContent: 'Contexto enviado ao modelo' }), el('pre', { textContent: r.raio_x.contexto }),
        el('strong', { textContent: 'Saída bruta' }), el('pre', { textContent: r.raio_x.saida_bruta })));
    }
    log.lastElementChild.scrollIntoView({ block: 'end' });
  }

  // ---------------------------------------------------------------- eventos
  $('f-login').onsubmit = tentar((e) => autenticar('/auth/login', e.target));
  $('f-signup').onsubmit = tentar((e) => autenticar('/auth/signup', e.target));
  $('sair').onclick = sair;
  document.querySelectorAll('nav button').forEach((b) => { b.onclick = () => { avisar(''); tela(b.dataset.tela); }; });
  $('f-filtro').onsubmit = tentar(carregarNotas);
  $('f-nota').onsubmit = tentar(async (e) => {
    await api('/notas', { method: 'POST', body: new FormData(e.target) });
    e.target.reset(); tela('notas');
  });
  $('f-chat').onsubmit = tentar(async (e) => {
    const campo = e.target.elements.pergunta;
    const q = campo.value.trim();
    if (!q) return;
    campo.value = '';
    $('log').append(el('div', { className: 'msg eu', textContent: q }));
    const espera = el('div', { className: 'fraco', textContent: 'consultando o modelo…' });
    $('log').append(espera);
    try { mostrar(await api('/chat', { method: 'POST', json: { pergunta: q } })); } finally { espera.remove(); }
  });

  (async function iniciar() {
    try {
      const s = await api('/health');
      $('modo').textContent = 'modo ' + s.modo; $('modo').className = 'selo ' + s.modo;
      if (token) { entrou(await api('/eu')); return; }
    } catch (e) { avisar(e.message); }
    tela('entrar');
  })();
})();
