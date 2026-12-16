// Toda saída do servidor ou do modelo entra na página via textContent (nunca como HTML): mitiga XSS (OWASP LLM05).
(function () {
  const $ = (id) => document.getElementById(id);
  let token = null;
  async function api(caminho, opcoes = {}) {
    const h = Object.assign({}, opcoes.headers || {});
    if (token) h.Authorization = 'Bearer ' + token;
    const r = await fetch(caminho, Object.assign({}, opcoes, { headers: h }));
    if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(String(m)); }
    return r.status === 204 ? null : r.json();
  }
  function msg(texto, classe) { const d = document.createElement('div'); d.className = 'msg ' + (classe || ''); d.textContent = texto; $('log').appendChild(d); return d; }
  async function carregar() {
    const ul = $('itens'); ul.textContent = '';
    for (const it of await api('/v1/itens')) {
      const li = document.createElement('li');
      li.textContent = `#${it.id} [${it.tipo}] ${it.titulo}` + (it.local_fisico ? ` — ${it.local_fisico}` : '') + (it.dono_id ? ` (de ${it.dono})` : '');
      ul.appendChild(li);
    }
  }
  $('f-login').addEventListener('submit', async (e) => {
    e.preventDefault(); $('l-erro').textContent = '';
    try {
      const r = await api('/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ login: $('l-login').value, senha: $('l-senha').value }) });
      token = r.token; $('l-senha').value = ''; $('quem').textContent = r.usuario.nome;
      $('login').hidden = true; $('app').hidden = false; await carregar();
    } catch (err) { $('l-erro').textContent = err.message; }
  });
  $('f-nota').addEventListener('submit', async (e) => {
    e.preventDefault();
    const l = $('n-lembrar').value;
    const corpo = { tipo: l ? 'lembrete' : 'nota', titulo: $('n-titulo').value, texto: $('n-texto').value,
      tags: $('n-tags').value.split(',').map((s) => s.trim()).filter(Boolean), local_fisico: $('n-local').value || null,
      lembrar_em: l ? new Date(l).toISOString() : null };
    try { await api('/v1/itens', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) }); e.target.reset(); await carregar(); }
    catch (err) { msg('Erro: ' + err.message, 'erro'); }
  });
  $('f-foto').addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(); fd.append('titulo', $('p-titulo').value); fd.append('tags', $('p-tags').value);
    if ($('p-local').value) fd.append('local_fisico', $('p-local').value); fd.append('imagem', $('p-img').files[0]);
    try { const r = await api('/v1/itens/foto', { method: 'POST', body: fd }); if (r.aviso) msg('Aviso: ' + r.aviso, 'aviso'); e.target.reset(); await carregar(); }
    catch (err) { msg('Erro: ' + err.message, 'erro'); }
  });
  $('f-chat').addEventListener('submit', async (e) => {
    e.preventDefault(); const q = $('c-q').value.trim(); if (!q) return; $('c-q').value = '';
    msg(q, 'eu');
    try {
      const r = await api('/v1/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pergunta: q }) });
      msg(r.resposta + (r.citacoes.length ? '\nFontes: ' + r.citacoes.map((c) => '#' + c).join(', ') : ''));
      (r.executadas || []).forEach((x) => msg('Executado: ' + JSON.stringify(x), 'aviso'));
      (r.bloqueios || []).forEach((x) => msg('Controle acionado: ' + x, 'aviso'));
      (r.pendencias || []).forEach((p) => {
        const box = document.createElement('div'); box.className = 'pend';
        const t = document.createElement('div'); t.textContent = 'Confirmar ação proposta pela IA? ' + p.resumo; box.appendChild(t);
        for (const [rot, ap] of [['Aprovar', true], ['Recusar', false]]) {
          const bt = document.createElement('button'); bt.type = 'button'; bt.textContent = rot;
          bt.addEventListener('click', async () => { box.remove(); try { const x = await api('/v1/chat/acoes/' + encodeURIComponent(p.id) + '/confirmar', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ aprovar: ap }) }); msg(JSON.stringify(x), 'aviso'); await carregar(); } catch (err) { msg('Erro: ' + err.message, 'erro'); } });
          box.appendChild(bt);
        }
        $('log').appendChild(box);
      });
    } catch (err) { msg('Erro: ' + err.message, 'erro'); }
  });
})();
