import { CONFIG } from './config.js';

// ---------- utilidades ----------
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const uid = () => crypto.randomUUID();
const hoje = () => { const t = new Date(); t.setHours(0, 0, 0, 0); return t; };
const dt = (s) => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
const iso = (x) => x.getFullYear() + '-' + String(x.getMonth() + 1).padStart(2, '0') + '-' + String(x.getDate()).padStart(2, '0');
const ddmm = (s) => (s ? dt(s).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' }) : '');
const dataLonga = (s) => (s ? dt(s).toLocaleDateString('pt-BR', { day: 'numeric', month: 'short', year: 'numeric' }) : '');
const semana = (s) => dt(s).toLocaleDateString('pt-BR', { weekday: 'long' });
const diasAte = (s) => Math.round((dt(s) - hoje()) / 864e5);
const brl = (n) => (n == null || n === '' ? '—' : Number(n).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 }));
const porOrdem = (a, b) => (a.ordem ?? 0) - (b.ordem ?? 0);
const proxOrdem = (lista) => lista.reduce((m, r) => Math.max(m, r.ordem ?? 0), 0) + 1;
const TABELAS = ['tarefas', 'custos', 'reservas', 'dias', 'atividades', 'fotos'];
const SITUACOES = ['a reservar', 'reservado', 'pago', 'cancelado'];

function aviso(txt) {
  const a = $('#aviso'); a.textContent = txt; a.classList.add('on');
  clearTimeout(aviso.t); aviso.t = setTimeout(() => a.classList.remove('on'), 2600);
}

// ---------- camada de dados ----------
async function criarApi() {
  if (CONFIG.supabaseUrl && CONFIG.supabaseKey) {
    // supabase-js vem junto com o site (vendor/supabase.js, copiado do npm no build da imagem), sem CDN de terceiros
    await new Promise((res, rej) => { const sc = document.createElement('script'); sc.src = 'vendor/supabase.js'; sc.onload = res; sc.onerror = rej; document.head.append(sc); });
    // Mesmo projeto Supabase do Multiagentes; as tabelas do portal ficam no schema "viagens"
    const sb = window.supabase.createClient(CONFIG.supabaseUrl, CONFIG.supabaseKey, { db: { schema: 'viagens' } });
    const ok = ({ data, error }) => { if (error) throw error; return data; };
    const temAcesso = (s) => (s?.user?.app_metadata?.apps || []).includes('viagens');
    return {
      modo: 'nuvem',
      aoMudarSessao: (f) => sb.auth.onAuthStateChange((ev) => f(ev)),
      async sessao() { return (await sb.auth.getSession()).data.session; },
      async entrar(email, senha) { ok(await sb.auth.signInWithPassword({ email, password: senha })); },
      async trocarSenha(senha) { ok(await sb.auth.updateUser({ password: senha })); },
      async sair() { await sb.auth.signOut(); },
      async eu() {
        let s = await this.sessao(); if (!s) return null;
        // A permissão vai dentro do token: um token emitido antes de ela ser dada ainda não a traz
        if (!temAcesso(s)) s = (await sb.auth.refreshSession()).data.session || s;
        if (!temAcesso(s)) return { email: s.user.email, nome: null, acesso: false };
        const m = ok(await sb.from('membros').select('nome').eq('email', s.user.email.toLowerCase()).maybeSingle());
        // Exportar, Importar e Família ficam só para o administrador: marca viagens_admin no app_metadata, que só o servidor altera.
        // É só interface: quem tem acesso já vê e edita tudo pelas telas.
        return { email: s.user.email, nome: m?.nome || null, acesso: true, admin: s.user.app_metadata?.viagens_admin === true };
      },
      async listar(t, filtro = {}) {
        let q = sb.from(t).select('*');
        for (const [k, v] of Object.entries(filtro)) q = q.eq(k, v);
        return ok(await q);
      },
      async salvar(t, row) { ok(await sb.from(t).upsert(row)); },
      async salvarVarios(t, rows) { if (rows.length) ok(await sb.from(t).upsert(rows)); },
      async apagar(t, id) { ok(await sb.from(t).delete().eq('id', id)); },
      // Planejador de Viagens, no backend do Multiagentes: lê a resposta em streaming (SSE) e repassa cada evento
      async analisar(viagemId, tipo, aoEvento, sinal) {
        const chamar = async () => fetch(`${CONFIG.apiUrl.replace(/\/$/, '')}/v2/viagens/${encodeURIComponent(viagemId)}/analise`, {
          method: 'POST', signal: sinal, body: JSON.stringify({ tipo }),
          headers: { Authorization: 'Bearer ' + (await this.sessao())?.access_token, 'Content-Type': 'application/json' },
        });
        let r = await chamar();
        if (r.status === 403) { await sb.auth.refreshSession(); r = await chamar(); } // permissão dada depois do login
        if (!r.ok) {
          const detalhe = await r.json().then((j) => (typeof j.detail === 'string' ? j.detail : ''), () => '');
          throw new Error(detalhe || `erro ${r.status}`);
        }
        const leitor = r.body.pipeThrough(new TextDecoderStream()).getReader();
        let buf = '';
        for (;;) {
          const { value, done } = await leitor.read(); if (done) break;
          buf += value.replace(/\r\n/g, '\n');
          for (let i; (i = buf.indexOf('\n\n')) >= 0;) {
            const bloco = buf.slice(0, i); buf = buf.slice(i + 2);
            let ev = 'message', dado = '';
            for (const l of bloco.split('\n')) { if (l.startsWith('event:')) ev = l.slice(6).trim(); else if (l.startsWith('data:')) dado += l.slice(5).trim(); }
            if (dado) aoEvento(ev, JSON.parse(dado));
          }
        }
      },
      // Montagem guiada (3c): abre um rascunho e conversa com o Assistente (resposta em streaming, como a análise)
      async criarRascunho() {
        const chamar = async () => fetch(`${CONFIG.apiUrl.replace(/\/$/, '')}/v2/viagens/rascunhos`, {
          method: 'POST', headers: { Authorization: 'Bearer ' + (await this.sessao())?.access_token },
        });
        let r = await chamar();
        if (r.status === 403) { await sb.auth.refreshSession(); r = await chamar(); }
        if (!r.ok) {
          const detalhe = await r.json().then((j) => (typeof j.detail === 'string' ? j.detail : ''), () => '');
          throw new Error(detalhe || `erro ${r.status}`);
        }
        return r.json();
      },
      conversar(rascunhoId, texto, aoEvento, sinal) { return this.sse(`rascunhos/${encodeURIComponent(rascunhoId)}/mensagens`, { texto }, aoEvento, sinal); },
      montarPlano(rascunhoId, inicio, fim, aoEvento, sinal) { return this.sse(`rascunhos/${encodeURIComponent(rascunhoId)}/plano`, { inicio, fim }, aoEvento, sinal); },
      async sse(caminho, corpo, aoEvento, sinal) {
        const chamar = async () => fetch(`${CONFIG.apiUrl.replace(/\/$/, '')}/v2/viagens/${caminho}`, {
          method: 'POST', signal: sinal, body: JSON.stringify(corpo),
          headers: { Authorization: 'Bearer ' + (await this.sessao())?.access_token, 'Content-Type': 'application/json' },
        });
        let r = await chamar();
        if (r.status === 403) { await sb.auth.refreshSession(); r = await chamar(); }
        if (!r.ok) {
          const detalhe = await r.json().then((j) => (typeof j.detail === 'string' ? j.detail : ''), () => '');
          throw new Error(detalhe || `erro ${r.status}`);
        }
        const leitor = r.body.pipeThrough(new TextDecoderStream()).getReader();
        let buf = '';
        for (;;) {
          const { value, done } = await leitor.read(); if (done) break;
          buf += value.replace(/\r\n/g, '\n');
          for (let i; (i = buf.indexOf('\n\n')) >= 0;) {
            const bloco = buf.slice(0, i); buf = buf.slice(i + 2);
            let ev = 'message', dado = '';
            for (const l of bloco.split('\n')) { if (l.startsWith('event:')) ev = l.slice(6).trim(); else if (l.startsWith('data:')) dado += l.slice(5).trim(); }
            if (dado) aoEvento(ev, JSON.parse(dado));
          }
        }
      },
      // Colar confirmação: o backend lê o e-mail colado e devolve os dados para revisar (não grava nada)
      async lerConfirmacao(viagemId, texto) {
        const chamar = async () => fetch(`${CONFIG.apiUrl.replace(/\/$/, '')}/v2/viagens/${encodeURIComponent(viagemId)}/confirmacao`, {
          method: 'POST', body: JSON.stringify({ texto }),
          headers: { Authorization: 'Bearer ' + (await this.sessao())?.access_token, 'Content-Type': 'application/json' },
        });
        let r = await chamar();
        if (r.status === 403) { await sb.auth.refreshSession(); r = await chamar(); }
        if (!r.ok) {
          const detalhe = await r.json().then((j) => (typeof j.detail === 'string' ? j.detail : ''), () => '');
          throw new Error(detalhe || `erro ${r.status}`);
        }
        return r.json();
      },
      // Roteiro em PDF, gerado no backend a partir do banco (o mesmo arquivo que o Hermes pede)
      async roteiroPdf(viagemId) {
        const chamar = async () => fetch(`${CONFIG.apiUrl.replace(/\/$/, '')}/v2/viagens/${encodeURIComponent(viagemId)}/roteiro.pdf`, {
          headers: { Authorization: 'Bearer ' + (await this.sessao())?.access_token },
        });
        let r = await chamar();
        if (r.status === 403) { await sb.auth.refreshSession(); r = await chamar(); }
        if (!r.ok) {
          const detalhe = await r.json().then((j) => (typeof j.detail === 'string' ? j.detail : ''), () => '');
          throw new Error(detalhe || `erro ${r.status}`);
        }
        return r.blob();
      },
      // Capa sugerida: foto de abertura do artigo da Wikipédia sobre o destino, buscada no backend (o site não fala com a Wikipédia)
      async capaSugerida(destino) {
        const r = await fetch(`${CONFIG.apiUrl.replace(/\/$/, '')}/v2/viagens/capa?destino=${encodeURIComponent(destino)}`, {
          headers: { Authorization: 'Bearer ' + (await this.sessao())?.access_token },
        });
        return r.ok ? (await r.json()).url : null;
      },
      async enviarFoto(blob) {
        const p = uid() + '.jpg';
        ok(await sb.storage.from('viagens-fotos').upload(p, blob, { contentType: 'image/jpeg' }));
        return sb.storage.from('viagens-fotos').getPublicUrl(p).data.publicUrl;
      },
      ouvir(cb) {
        const ch = sb.channel('familia');
        for (const t of ['viagens', ...TABELAS, 'propostas', 'rascunhos', 'mensagens']) ch.on('postgres_changes', { event: '*', schema: 'viagens', table: t }, cb);
        ch.subscribe();
        return () => sb.removeChannel(ch);
      },
    };
  }
  // Modo demonstração: tudo fica no localStorage deste navegador.
  const CH = 'viagens-demo';
  const ler = () => JSON.parse(localStorage.getItem(CH) || '{}');
  const gravar = (d) => localStorage.setItem(CH, JSON.stringify(d));
  const upsert = (d, t, row) => { const a = d[t] || (d[t] = []); const i = a.findIndex((r) => r.id === row.id); if (i >= 0) a[i] = { ...a[i], ...row }; else a.push(row); };
  return {
    modo: 'demo',
    aoMudarSessao() {},
    async sessao() { return { demo: true }; },
    async eu() { return { email: 'demo', nome: 'Você', acesso: true, admin: true }; },
    async sair() {},
    async listar(t, f = {}) { return (ler()[t] || []).filter((r) => Object.entries(f).every(([k, v]) => r[k] === v)); },
    async salvar(t, row) { const d = ler(); upsert(d, t, row); gravar(d); },
    async salvarVarios(t, rows) { const d = ler(); rows.forEach((r) => upsert(d, t, r)); gravar(d); },
    async apagar(t, id) {
      const d = ler(); d[t] = (d[t] || []).filter((r) => r.id !== id);
      if (t === 'viagens') for (const x of TABELAS) d[x] = (d[x] || []).filter((r) => r.viagem_id !== id);
      if (t === 'dias') for (const x of ['atividades', 'fotos']) d[x] = (d[x] || []).filter((r) => r.dia_id !== id);
      if (t === 'rascunhos') d.mensagens = (d.mensagens || []).filter((r) => r.rascunho_id !== id);
      gravar(d);
    },
    enviarFoto: (blob) => new Promise((res) => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.readAsDataURL(blob); }),
    ouvir(cb) { const f = (e) => { if (e.key === CH) cb(); }; addEventListener('storage', f); return () => removeEventListener('storage', f); },
  };
}

// Reduz a foto no próprio aparelho antes de enviar (até 1400 px, JPEG).
async function reduzir(arquivo) {
  const url = URL.createObjectURL(arquivo);
  try {
    const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = url; });
    const k = Math.min(1, 1400 / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement('canvas');
    c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
    c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
    return await new Promise((res) => c.toBlob(res, 'image/jpeg', 0.82));
  } finally { URL.revokeObjectURL(url); }
}

// ---------- formulário genérico ----------
const CAMPOS = {
  datas_plano: [['inicio', 'Ida', 'date', 1], ['fim', 'Volta', 'date', 1]],
  viagens: [['nome', 'Nome da viagem', 'text', 1], ['destino', 'Destino', 'text'], ['inicio', 'Ida', 'date', 1], ['fim', 'Volta', 'date', 1], ['resumo', 'Resumo (quem vai, base, ideia geral)', 'textarea'], ['capa', 'Foto de capa (endereço da imagem; em branco, o portal escolhe uma do destino)', 'text'], ['capa_arquivo', 'ou trocar por uma foto do celular ou do computador', 'file']],
  tarefas: [['titulo', 'Tarefa', 'text', 1], ['grupo', 'Grupo', 'text', 0, 'grupos'], ['prazo', 'Prazo', 'date'], ['nota', 'Observação', 'textarea']],
  custos: [['item', 'Item', 'text', 1], ['minimo', 'Previsto, mínimo (R$)', 'number'], ['maximo', 'Previsto, máximo (R$)', 'number'], ['pago', 'Já pago (R$)', 'number'], ['estimado', 'O valor ainda é estimativa', 'checkbox']],
  reservas: [['titulo', 'O quê', 'text', 1], ['tipo', 'Tipo', 'select', 0, ['Voo', 'Hospedagem', 'Transporte', 'Passeio', 'Seguro', 'Outro']], ['situacao', 'Situação', 'select', 0, SITUACOES], ['data', 'Data', 'date'], ['hora', 'Horário', 'text'], ['codigo', 'Código ou localizador', 'text'], ['contato', 'Contato', 'text'], ['link', 'Link (voucher, anúncio, site)', 'url'], ['nota', 'Observação', 'textarea']],
  viajantes: [['nome', 'Nome', 'text', 1], ['papel', 'Papel na família (ex.: esposa, filha, enteada)', 'text'], ['nascimento', 'Data de nascimento', 'date'], ['observacoes', 'Observações para viagens (ex.: precisa de autorização do pai biológico, bebê de colo, restrição alimentar). Sem número de documento.', 'textarea']],
  dias: [['data', 'Data', 'date', 1], ['titulo', 'Título do dia', 'text', 1], ['local', 'Cidade', 'text'], ['dica', 'Dica do dia', 'textarea']],
  atividades: [['hora', 'Horário', 'text'], ['texto', 'Atividade', 'textarea', 1], ['destaque', 'Destacar no roteiro', 'checkbox']],
  fotos: [['arquivo', 'Foto do celular ou do computador', 'file'], ['url', 'ou endereço da imagem', 'text'], ['legenda', 'Legenda', 'text'], ['credito', 'Crédito', 'text'], ['credito_url', 'Link do crédito', 'url']],
};

function campo([k, rot, tipo, req, op], v, listas) {
  const r = req ? ' required' : '';
  if (tipo === 'checkbox') return `<label class="chk"><input type="checkbox" name="${k}"${v ? ' checked' : ''}> ${esc(rot)}</label>`;
  if (tipo === 'select') return `<label>${esc(rot)}<select name="${k}">${op.map((o) => `<option${o === v ? ' selected' : ''}>${esc(o)}</option>`).join('')}</select></label>`;
  if (tipo === 'textarea') return `<label>${esc(rot)}<textarea name="${k}"${r}>${esc(v)}</textarea></label>`;
  if (tipo === 'file') return `<label>${esc(rot)}<input type="file" name="${k}" accept="image/*"></label>`;
  const lista = typeof op === 'string' && listas[op] ? ` list="dl-${k}"` : '';
  const dl = lista ? `<datalist id="dl-${k}">${listas[op].map((o) => `<option value="${esc(o)}">`).join('')}</datalist>` : '';
  const extra = tipo === 'number' ? ' inputmode="decimal" step="any" min="0"' : '';
  return `<label>${esc(rot)}<input type="${tipo}" name="${k}" value="${esc(v)}"${r}${lista}${extra}>${dl}</label>`;
}

function lerCampos(f, tabela) {
  const dados = {};
  for (const [k, , tipo] of CAMPOS[tabela]) {
    const el = f.elements[k];
    if (tipo === 'checkbox') dados[k] = el.checked;
    else if (tipo === 'file') dados[k] = el.files[0] || null;
    else if (tipo === 'number') dados[k] = el.value === '' ? null : Number(el.value);
    else dados[k] = el.value.trim() || null;
  }
  return dados;
}

function editar(tabela, row, { titulo, novo = false, listas = {} } = {}) {
  return new Promise((resolve) => {
    const dlg = $('#dlg'); const f = $('form', dlg);
    f.innerHTML = `<h2>${esc(titulo)}</h2>` + CAMPOS[tabela].map((c) => campo(c, row[c[0]], listas)).join('') +
      `<div class="acoes">${novo ? '' : '<button type="button" class="perigo" data-apagar>Apagar</button>'}<span></span><button value="cancelar" formnovalidate>Cancelar</button><button value="ok" class="pri">Salvar</button></div>`;
    let dados = null;
    f.onsubmit = (e) => {
      if (e.submitter?.value !== 'ok') return;
      dados = lerCampos(f, tabela);
    };
    const ap = $('[data-apagar]', f);
    if (ap) ap.onclick = () => { if (confirm('Apagar este item? Não dá para desfazer.')) dlg.close('apagar'); };
    dlg.onclose = () => resolve(dlg.returnValue === 'ok' && dados ? { acao: 'salvar', dados } : { acao: dlg.returnValue === 'apagar' ? 'apagar' : 'nada' });
    dlg.returnValue = '';
    dlg.showModal();
    const primeiro = f.querySelector('input:not([type=checkbox]):not([type=file]),textarea');
    if (primeiro && novo) primeiro.focus();
  });
}

// ---------- estado e roteamento ----------
let api, eu = null, pararOuvir = null;
const S = { viagens: [], tarefasTodas: [], atual: null };
const app = $('#app');

async function salvar(t, row) {
  try { await api.salvar(t, row); return true; } catch (e) { aviso('Não foi possível salvar: ' + e.message); return false; }
}
async function apagar(t, id) {
  try { await api.apagar(t, id); return true; } catch (e) { aviso('Não foi possível apagar: ' + e.message); return false; }
}

function rota() {
  const h = location.hash;
  const m = h.match(/^#\/v\/([\w-]+)(?:\/(\w+))?/);
  if (h === '#/familia') return { viagem: null, familia: true };
  const mr = h.match(/^#\/r\/([\w-]+)/);
  if (mr) return { viagem: null, rascunho: mr[1] };
  return m ? { viagem: m[1], aba: m[2] || 'preparativos' } : { viagem: null };
}

async function render() {
  app.onclick = null; // só a tela Família usa; as outras telas ligam os cliques em #corpo
  if (!eu) return telaLogin();
  if (!eu.acesso) return telaSemAcesso();
  const r = rota();
  if (r.viagem) return telaViagem(r.viagem, r.aba);
  if (r.familia && eu.admin) return telaFamilia();
  if (r.rascunho) return telaRascunho(r.rascunho); // só o administrador; o banco também barra os demais
  return telaInicio();
}

function cabecalho() {
  $('#quem').innerHTML = eu ? `<span>${esc(eu.nome || eu.email)}</span>${api.modo === 'nuvem' ? `${eu.acesso ? '<button id="senha">Senha</button>' : ''}<button id="sair">Sair</button>` : ''}` : '';
  const b = $('#sair'); if (b) b.onclick = async () => { await api.sair(); eu = null; location.hash = '#/'; render(); };
  const sn = $('#senha'); if (sn) sn.onclick = trocarSenha;
  const faixa = $('.demo');
  if (api.modo === 'demo' && !faixa) $('.topo').insertAdjacentHTML('afterend', '<div class="demo">Modo demonstração: os dados ficam só neste navegador. Configure o Supabase em config.js para compartilhar.</div>');
}

// ---------- login ----------
function telaLogin() {
  cabecalho();
  app.innerHTML = `<form class="login" id="f1"><h1>Entrar</h1><p>Use o mesmo e-mail e senha do Multiagentes.</p>
    <label>E-mail<input type="email" name="email" required autocomplete="username" inputmode="email"></label>
    <label>Senha<input type="password" name="senha" required autocomplete="current-password"></label>
    <button class="pri">Entrar</button></form>`;
  $('#f1').onsubmit = async (e) => {
    e.preventDefault();
    const btn = $('button', e.target); btn.disabled = true;
    try { await api.entrar(e.target.email.value.trim().toLowerCase(), e.target.senha.value); eu = await api.eu(); render(); }
    catch (err) { btn.disabled = false; aviso(/invalid login credentials/i.test(err.message) ? 'E-mail ou senha incorretos.' : 'Não foi possível entrar: ' + err.message); }
  };
}
function telaSemAcesso() {
  cabecalho();
  app.innerHTML = `<div class="login"><h1>Sem acesso</h1><p>A conta ${esc(eu.email)} entrou, mas ainda não tem acesso ao portal de viagens. Peça para liberar (permissão "viagens" no Supabase) e entre de novo.</p></div>`;
}
async function trocarSenha() {
  const dlg = $('#dlg'), f = $('form', dlg);
  f.innerHTML = `<h2>Trocar senha</h2><p>A senha é a mesma do Multiagentes: trocar aqui troca lá também.</p>
    <label>Nova senha<input type="password" name="senha" required minlength="8" autocomplete="new-password"></label>
    <label>Repita a nova senha<input type="password" name="conf" required minlength="8" autocomplete="new-password"></label>
    <div class="acoes"><span></span><button value="cancelar" formnovalidate>Cancelar</button><button value="ok" class="pri">Salvar</button></div>`;
  let senha = null;
  f.onsubmit = (e) => { if (e.submitter?.value === 'ok') senha = [f.senha.value, f.conf.value]; };
  dlg.returnValue = '';
  const ok = await new Promise((res) => { dlg.onclose = () => res(dlg.returnValue === 'ok' && senha); dlg.showModal(); });
  f.innerHTML = '';
  if (!ok) return;
  if (senha[0] !== senha[1]) return aviso('As duas senhas não são iguais.');
  try { await api.trocarSenha(senha[0]); aviso('Senha trocada.'); }
  catch (err) { aviso('Não foi possível trocar: ' + err.message); }
}

// ---------- início ----------
function situacaoViagem(v) {
  if (!v.inicio) return '';
  const a = diasAte(v.inicio), b = v.fim ? diasAte(v.fim) : a;
  if (a > 1) return `faltam ${a} dias`;
  if (a === 1) return 'é amanhã';
  if (b >= 0) return 'em andamento';
  return 'realizada';
}

async function telaInicio() {
  cabecalho();
  [S.viagens, S.tarefasTodas] = await Promise.all([api.listar('viagens'), api.listar('tarefas')]);
  const recentes = (a, b) => (b.atualizado_em || '').localeCompare(a.atualizado_em || '');
  const [rascunhos, arquivados] = temPlanejador() ? (await Promise.all([api.listar('rascunhos', { situacao: 'aberto' }), api.listar('rascunhos', { situacao: 'arquivado' })])).map((l) => l.sort(recentes)) : [[], []];
  const h = iso(hoje());
  const futuras = S.viagens.filter((v) => !v.fim || v.fim >= h).sort((a, b) => (a.inicio || '').localeCompare(b.inicio || ''));
  const passadas = S.viagens.filter((v) => v.fim && v.fim < h).sort((a, b) => b.inicio.localeCompare(a.inicio));
  const card = (v) => {
    const ts = S.tarefasTodas.filter((t) => t.viagem_id === v.id); const f = ts.filter((t) => t.feito).length;
    const pct = ts.length ? Math.round((f / ts.length) * 100) : 0;
    return `<a class="card" href="#/v/${v.id}"><div class="img${v.capa ? '' : ' sem'}" style="${v.capa ? `background-image:url('${esc(v.capa)}')` : ''}">${v.capa ? '' : `<span>${esc(v.destino || v.nome)}</span>`}</div><div class="tx"><h3>${esc(v.nome)}</h3>
      <p>${esc(v.destino || '')}${v.destino ? ' · ' : ''}${esc(dataLonga(v.inicio))}${v.fim ? ' a ' + esc(dataLonga(v.fim)) : ''}</p><p><b>${esc(situacaoViagem(v))}</b>${ts.length ? ` · ${f} de ${ts.length} tarefas` : ''}</p>
      ${ts.length ? `<div class="bar"><div style="width:${pct}%"></div></div>` : ''}</div></a>`;
  };
  app.innerHTML = `<div class="wrap"><div class="cab"><h1>Nossas viagens</h1><div class="acoes">${temPlanejador() ? '<button class="pri" id="montar">Montar viagem com IA</button>' : ''}<button class="${temPlanejador() ? '' : 'pri'}" id="nova">Nova viagem</button>${eu?.admin ? '<a class="btn" href="#/familia">Família</a>' : ''}${eu?.admin ? '<label class="btn">Importar<input type="file" id="imp" accept="application/json,.json" hidden></label>' : ''}</div></div>
    ${rascunhos.length ? `<p class="secao">Em planejamento</p><div class="cards">${rascunhos.map((r) => `<a class="card rasc" href="#/r/${r.id}"><div class="tx"><h3>${esc(r.titulo)}</h3><p>${esc(ETAPAS[r.etapa] || '')}${r.criado_por ? ' · começado por ' + esc(r.criado_por) : ''}</p></div></a>`).join('')}</div>` : ''}
    ${futuras.length ? `<p class="secao">Próximas</p><div class="cards">${futuras.map(card).join('')}</div>` : '<div class="vazio">Nenhuma viagem planejada ainda. Comece em "Nova viagem".</div>'}
    ${passadas.length ? `<p class="secao">Viagens realizadas</p><div class="cards">${passadas.map(card).join('')}</div>` : ''}
    ${arquivados.length ? `<details class="arquivados"><summary>Rascunhos arquivados (${arquivados.length})</summary><ul>${arquivados.map((r) => `<li data-id="${r.id}"><a href="#/r/${r.id}">${esc(r.titulo)}</a><small>${esc(dataLonga((r.atualizado_em || '').slice(0, 10)))}</small><span><button data-reabrir>Reabrir</button>${eu?.admin ? '<button class="perigo" data-apagar-rasc>Apagar</button>' : ''}</span></li>`).join('')}</ul></details>` : ''}<p style="height:40px"></p></div>`;
  app.onclick = async (ev) => {
    const li = ev.target.closest('.arquivados li'); if (!li) return;
    const r = arquivados.find((x) => x.id === li.dataset.id);
    if (ev.target.closest('[data-reabrir]') && (await salvar('rascunhos', { id: r.id, situacao: 'aberto' }))) telaInicio();
    if (ev.target.closest('[data-apagar-rasc]') && (await apagarRascunho(r))) telaInicio();
  };
  if ($('#montar')) $('#montar').onclick = async (e) => {
    e.target.disabled = true;
    try { const r = await api.criarRascunho(); location.hash = `#/r/${r.id}`; }
    catch (err) { aviso('Não foi possível começar: ' + err.message); e.target.disabled = false; }
  };
  $('#nova').onclick = async () => {
    const r = await editar('viagens', {}, { titulo: 'Nova viagem', novo: true });
    if (r.acao !== 'salvar') return;
    const v = { id: uid(), ...(await capaDaViagem(r.dados)) };
    if (await salvar('viagens', v)) location.hash = `#/v/${v.id}`;
  };
  if ($('#imp')) $('#imp').onchange = async (e) => {
    const arq = e.target.files[0]; if (!arq) return;
    try { const id = await importar(JSON.parse(await arq.text())); aviso('Viagem importada.'); location.hash = `#/v/${id}`; }
    catch (err) { aviso('Não foi possível importar: ' + err.message); }
  };
}

// ---------- família (3c) ----------
// Idade completa numa data (hoje, ou o início de uma viagem).
function idade(nasc, em = iso(hoje())) {
  if (!nasc) return null;
  const [a, m, d] = nasc.split('-').map(Number), [ra, rm, rd] = em.split('-').map(Number);
  return ra - a - (rm < m || (rm === m && rd < d) ? 1 : 0);
}
const textoIdade = (n) => (n == null ? '' : n < 1 ? 'menos de 1 ano' : n === 1 ? '1 ano' : n + ' anos');

async function telaFamilia() {
  cabecalho();
  const vs = (await api.listar('viajantes')).sort(porOrdem);
  app.innerHTML = `<div class="wrap"><div class="cab"><h1>Família</h1><div class="acoes"><a class="btn" href="#/">Voltar</a></div></div>
    <p class="mut">Quem costuma viajar. A montagem de viagem com IA usa a idade na data da viagem e as observações para gerar as tarefas de documento certas (validade do RG, autorização de menor, bebê de colo). Não guarde número de documento aqui.</p>
    ${vs.length ? `<div class="familia">${vs.map((v) => `<article class="pessoa" data-id="${v.id}"><div><h3>${esc(v.nome)}</h3><p>${esc([v.papel, textoIdade(idade(v.nascimento))].filter(Boolean).join(' · '))}</p>${v.observacoes ? `<p class="obs">${esc(v.observacoes)}</p>` : ''}</div><button class="ic" data-ed aria-label="Editar ${esc(v.nome)}">✎</button></article>`).join('')}</div>` : '<div class="vazio">Ninguém cadastrado ainda.</div>'}
    <button class="pri add" id="np">Adicionar pessoa</button><p style="height:40px"></p></div>`;
  app.onclick = async (e) => {
    if (e.target.closest('#np')) {
      const r = await editar('viajantes', {}, { titulo: 'Nova pessoa', novo: true });
      if (r.acao === 'salvar' && (await salvar('viajantes', { id: uid(), ordem: proxOrdem(vs), ...r.dados }))) telaFamilia();
      return;
    }
    const b = e.target.closest('[data-ed]'); if (!b) return;
    const v = vs.find((x) => x.id === b.closest('.pessoa').dataset.id);
    const r = await editar('viajantes', v, { titulo: 'Editar ' + v.nome });
    if (r.acao === 'salvar' && (await salvar('viajantes', { ...v, ...r.dados }))) telaFamilia();
    if (r.acao === 'apagar' && (await apagar('viajantes', v.id))) telaFamilia();
  };
}

// ---------- montagem guiada (3c) ----------
const ETAPAS = { entender: 'Entender a viagem', destino: 'Escolher o destino', esqueleto: 'Montar o esqueleto', detalhes: 'Pronto para detalhar' };
const SAUDACAO = 'Vamos montar a viagem. Me conte o que tiverem: quando pensam em viajar e por quantos dias, quanto querem gastar, o que gostariam de fazer (praia, cidade, natureza, descanso) e se já têm um destino em mente. Eu já conheço o perfil da família e as viagens que vocês fizeram.';

// Texto do agente: escapa tudo e só depois aplica negrito, listas e quebras de linha
function textoRico(t) {
  const linhas = esc(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').split('\n');
  let html = '', lista = false;
  for (const l of linhas) {
    const item = l.match(/^\s*(?:[-•*]|\d+[.)])\s+(.*)/);
    if (item) { if (!lista) { html += '<ul>'; lista = true; } html += `<li>${item[1]}</li>`; continue; }
    if (lista) { html += '</ul>'; lista = false; }
    html += l.trim() ? `<p>${l}</p>` : '';
  }
  return html + (lista ? '</ul>' : '');
}

const reais = (n) => (n == null ? '' : 'R$ ' + Math.round(n).toLocaleString('pt-BR'));
const faixa = (a, b) => (a != null && b != null && a !== b ? `${reais(a)} a ${reais(b)}` : reais(a ?? b));

function painelEsboco(r) {
  const e = r.esboco || {};
  const ordem = Object.keys(ETAPAS); const atual = ordem.indexOf(r.etapa);
  const sec = (titulo, corpo) => (corpo ? `<section><h4>${titulo}</h4>${corpo}</section>` : '');
  const lista = (xs) => (xs?.length ? `<ul>${xs.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : '');
  const quando = [e.inicio && e.fim ? `${dataLonga(e.inicio)} a ${dataLonga(e.fim)}` : '', e.periodo].filter(Boolean).map(esc).join('<br>');
  const custos = e.custos || [];
  const tot = (k) => custos.reduce((s, c) => s + (c[k] ?? c.maximo ?? c.minimo ?? 0), 0);
  return `<div class="etapas">${ordem.map((k, i) => `<span class="${i < atual ? 'feita' : i === atual ? 'atual' : ''}">${ETAPAS[k]}</span>`).join('')}</div>
    <h3>${esc(e.titulo || r.titulo)}</h3>${e.destino ? `<p class="dest">${esc(e.destino)}</p>` : ''}
    ${sec('Quem vai', e.quem_vai?.length ? `<ul>${e.quem_vai.map((p) => `<li>${esc(p.nome)}${p.idade != null ? ` · ${p.idade < 1 ? 'menos de 1 ano' : p.idade + (p.idade === 1 ? ' ano' : ' anos')}` : ''}${p.observacao ? `<br><small>${esc(p.observacao)}</small>` : ''}</li>`).join('')}</ul>` : '')}
    ${sec('Quando', quando)}${sec('Saindo de', esc(e.saida_de || ''))}${sec('Orçamento', esc(e.orcamento || ''))}
    ${sec('O que querem', lista(e.preferencias))}${sec('Evitar', lista(e.evitar))}
    ${sec('Opções de destino', e.opcoes?.length ? e.opcoes.map((o) => `<div class="opcao${e.destino && o.destino === e.destino ? ' escolhida' : ''}"><b>${esc(o.destino)}</b><p>${esc(o.porque)}</p>${o.pros?.length ? `<p class="pros">+ ${o.pros.map(esc).join('; ')}</p>` : ''}${o.contras?.length ? `<p class="contras">− ${o.contras.map(esc).join('; ')}</p>` : ''}${o.fonte ? `<a href="${esc(o.fonte)}" target="_blank" rel="noopener">fonte</a>` : ''}</div>`).join('') : '')}
    ${sec('Bases', e.bases?.length ? `<ul>${e.bases.map((b) => `<li><b>${esc(b.local)}</b>${b.noites ? ` · ${b.noites} noite${b.noites > 1 ? 's' : ''}` : ''}${b.porque ? `<br><small>${esc(b.porque)}</small>` : ''}</li>`).join('')}</ul>` : '')}
    ${sec('Transporte', esc(e.transporte || ''))}
    ${sec('Custos estimados', custos.length ? `<table>${custos.map((c) => `<tr><td>${esc(c.bloco)}${c.nota ? `<br><small>${esc(c.nota)}</small>` : ''}</td><td>${faixa(c.minimo, c.maximo)}</td></tr>`).join('')}<tr class="tot"><td>Total</td><td>${faixa(tot('minimo'), tot('maximo'))}</td></tr></table>` : '')}
    ${sec('Atenção', e.atencao?.length ? `<ul class="atencao">${e.atencao.map((a) => `<li><b>${esc(a.titulo)}</b>${a.detalhe ? `<br>${esc(a.detalhe)}` : ''}${[a.confirmado ? 'confirmado na fonte oficial' : a.tipo === 'documento' ? 'confirmar no órgão emissor' : '', a.fonte ? `<a href="${esc(a.fonte)}" target="_blank" rel="noopener">fonte</a>` : ''].filter(Boolean).map((x) => `<br><small>${x}</small>`).join('').replace('</small><br><small>', ' · ')}</li>`).join('')}</ul>` : '')}
    ${sec('Em aberto', lista(e.em_aberto))}
    ${Object.keys(e).length ? '' : '<p class="mut">O esboço vai aparecendo aqui conforme a conversa anda.</p>'}
    ${r.situacao === 'aberto' && e.destino ? `<div class="plano-acoes"><button class="${e.plano ? '' : 'pri'}" id="mp">${e.plano ? 'Refazer plano' : 'Montar plano da viagem'}</button></div>` : ''}
    ${e.plano ? painelPlano(e.plano, r) : ''}`;
}

function painelPlano(p, r) {
  const docs = p.tarefas.filter((t) => t.grupo === 'Documentos'), outras = p.tarefas.filter((t) => t.grupo !== 'Documentos');
  const tarefa = (t) => `<li>${esc(t.titulo)}${t.prazo ? ` <small>até ${esc(ddmm(t.prazo))}</small>` : ''}${t.nota ? `<br><small>${esc(t.nota).replace(/\n/g, '<br>')}</small>` : ''}</li>`;
  const min = p.custos.reduce((s, c) => s + (c.minimo ?? c.maximo ?? 0), 0), max = p.custos.reduce((s, c) => s + (c.maximo ?? c.minimo ?? 0), 0);
  return `<section class="plano"><h4>Plano da viagem · ${esc(dataLonga(p.inicio))} a ${esc(dataLonga(p.fim))}</h4>
    <p>${esc(p.resumo)}</p>
    <details open><summary>Documentos primeiro (${docs.length})</summary><ul>${docs.map(tarefa).join('') || '<li>Nenhuma exigência apontada.</li>'}</ul></details>
    <details><summary>Roteiro (${p.dias.length} dias)</summary><ul>${p.dias.map((d) => `<li><b>${esc(ddmm(d.data))}</b> ${esc(d.titulo)}${d.atividades?.length ? `<br><small>${d.atividades.map((a) => esc([a.hora, a.texto].filter(Boolean).join(' '))).join(' · ')}</small>` : ''}</li>`).join('')}</ul></details>
    <details><summary>Outras tarefas (${outras.length})</summary><ul>${outras.map(tarefa).join('')}</ul></details>
    <details><summary>Reservas a fazer (${p.reservas.length})</summary><ul>${p.reservas.map((x) => `<li>${esc(x.tipo)}: ${esc(x.titulo)}${x.data ? ` <small>${esc(ddmm(x.data))}</small>` : ''}</li>`).join('')}</ul></details>
    <details><summary>Custos previstos (${faixa(min, max)})</summary><ul>${p.custos.map((c) => `<li>${esc(c.item)}: ${faixa(c.minimo, c.maximo)}</li>`).join('')}</ul></details>
    ${r.situacao === 'aberto' ? '<button class="pri" id="cv">Criar viagem</button><p class="mut"><small>Cria a viagem com tudo isto. Depois, use Revisar viagem para o Planejador conferir.</small></p>' : ''}</section>`;
}

// Cria a viagem a partir do plano, no formato do Importar (ids novos), e fecha o rascunho
async function criarViagemDoPlano(r) {
  const e = r.esboco, p = e.plano;
  const dias = p.dias.map((d, i) => ({ id: 'd' + i, data: d.data, titulo: d.titulo, local: d.local || null, dica: d.dica || null }));
  const atividades = p.dias.flatMap((d, i) => (d.atividades || []).map((a, j) => ({ dia_id: 'd' + i, hora: a.hora || null, texto: a.texto, destaque: !!a.destaque, ordem: j })));
  const j = {
    viagem: { nome: r.titulo, destino: e.destino, inicio: p.inicio, fim: p.fim, resumo: p.resumo },
    dias, atividades,
    tarefas: p.tarefas.map((t, i) => ({ ...t, ordem: i })),
    reservas: p.reservas.map((x, i) => ({ ...x, ordem: i })),
    custos: p.custos.map((c, i) => ({ ...c, ordem: i })),
  };
  const vid = await importar(j);
  await api.salvar('rascunhos', { id: r.id, situacao: 'criado', viagem_id: vid });
  return vid;
}

// Apagar de vez: some a conversa e o esboço (as mensagens vão junto, em cascata). A viagem criada a partir dele fica.
async function apagarRascunho(r) {
  if (!confirm(`Apagar o rascunho "${r.titulo}" de vez, com toda a conversa? Não dá para desfazer.`)) return false;
  return apagar('rascunhos', r.id);
}

async function telaRascunho(id) {
  cabecalho();
  let enviando = false;
  const desenhar = async () => {
    const [[r], msgs] = await Promise.all([api.listar('rascunhos', { id }), api.listar('mensagens', { rascunho_id: id })]);
    if (!r) { app.innerHTML = '<div class="wrap"><div class="vazio">Rascunho não encontrado. <a href="#/">Voltar</a></div></div>'; return null; }
    msgs.sort((a, b) => a.criado_em.localeCompare(b.criado_em));
    $('#conv').innerHTML = `<div class="msg agente"><div class="quem">Assistente</div>${textoRico(SAUDACAO)}</div>` + msgs.map((m) => `<div class="msg ${m.papel}"><div class="quem">${esc(m.papel === 'agente' ? 'Assistente' : m.autor || 'Família')}</div>${m.papel === 'agente' ? textoRico(m.texto) : `<p>${esc(m.texto).replace(/\n/g, '<br>')}</p>`}${m.buscas?.length ? `<small class="buscas">pesquisou: ${m.buscas.map(esc).join(' · ')}</small>` : ''}</div>`).join('');
    $('#esb').innerHTML = painelEsboco(r);
    $('#tit').textContent = r.titulo;
    const fechado = r.situacao !== 'aberto';
    $('#fm').hidden = fechado; $('#arq').hidden = fechado; $('#reab').hidden = r.situacao !== 'arquivado';
    $('#conv').scrollTop = $('#conv').scrollHeight;
    return r;
  };
  app.innerHTML = `<div class="wrap"><div class="cab"><h1 id="tit">Viagem nova</h1><div class="acoes"><a class="btn" href="#/">Voltar</a><button id="reab" hidden>Reabrir</button><button id="arq">Arquivar rascunho</button>${eu?.admin ? '<button class="perigo" id="del">Apagar rascunho</button>' : ''}</div></div>
    <div class="montagem"><div class="chat"><div id="conv" class="conv" aria-live="polite"></div>
      <p id="st" class="st" hidden></p>
      <form id="fm" class="enviar"><label class="sr" for="tx">Mensagem</label><textarea id="tx" rows="3" maxlength="4000" placeholder="Escreva para o Assistente"></textarea><button class="pri" id="ok">Enviar</button></form></div>
    <aside id="esb" class="esboco"></aside></div><p style="height:40px"></p></div>`;
  let r = await desenhar(); if (!r) return;
  S.redesenharRascunho = () => { if (!enviando && rota().rascunho === id) desenhar(); };
  $('#esb').onclick = async (ev) => {
    if (ev.target.closest('#mp')) {
      const d = await editar('datas_plano', { inicio: r.esboco?.inicio || '', fim: r.esboco?.fim || '' }, { titulo: 'Datas da viagem', novo: true });
      if (d.acao !== 'salvar') return;
      if (d.dados.fim < d.dados.inicio) { aviso('A volta tem de ser depois da ida.'); return; }
      enviando = true; ev.target.disabled = true;
      const st = $('#st'); st.hidden = false; st.textContent = 'Montando o plano (leva um ou dois minutos)…';
      let erro = null;
      try { await api.montarPlano(id, d.dados.inicio, d.dados.fim, (n, x) => { if (n === 'busca') st.textContent = 'Pesquisando: ' + x.consulta; if (n === 'erro') erro = x.mensagem; }); }
      catch (err) { erro = err.message; }
      enviando = false; st.hidden = true;
      if (erro) aviso(erro);
      r = await desenhar();
      return;
    }
    if (ev.target.closest('#cv')) {
      if (!confirm('Criar a viagem com este plano? O rascunho é fechado.')) return;
      ev.target.disabled = true;
      try { const vid = await criarViagemDoPlano(r); aviso('Viagem criada. Use Revisar viagem para o Planejador conferir.'); location.hash = `#/v/${vid}`; }
      catch (err) { aviso('Não foi possível criar a viagem: ' + err.message); ev.target.disabled = false; }
    }
  };
  $('#reab').onclick = async () => { if (await salvar('rascunhos', { id, situacao: 'aberto' })) r = await desenhar(); };
  if ($('#del')) $('#del').onclick = async () => { if (await apagarRascunho(r)) location.hash = '#/'; };
  $('#arq').onclick = async () => {
    if (!confirm('Arquivar este rascunho? Ele some da tela inicial.')) return;
    if (await salvar('rascunhos', { id, situacao: 'arquivado' })) location.hash = '#/';
  };
  $('#tx').onkeydown = (e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) $('#fm').requestSubmit(); };
  $('#fm').onsubmit = async (e) => {
    e.preventDefault();
    const texto = $('#tx').value.trim(); if (!texto || enviando) return;
    // A caixa esvazia na hora e avisa que é para aguardar: o texto enviado já aparece na conversa e não convida a reenviar.
    const tx = $('#tx'), dica = tx.placeholder;
    enviando = true; $('#ok').disabled = true; $('#ok').textContent = 'Aguarde…';
    tx.value = ''; tx.disabled = true; tx.placeholder = 'Aguarde: o Assistente está respondendo…';
    const st = $('#st'); st.hidden = false; st.textContent = 'Pensando…';
    $('#conv').insertAdjacentHTML('beforeend', `<div class="msg familia"><div class="quem">${esc(eu.nome || 'Você')}</div><p>${esc(texto).replace(/\n/g, '<br>')}</p></div>`);
    $('#conv').scrollTop = $('#conv').scrollHeight;
    let erro = null;
    try {
      await api.conversar(id, texto, (ev, d) => {
        if (ev === 'busca') st.textContent = 'Pesquisando: ' + d.consulta;
        if (ev === 'erro') erro = d.mensagem;
      });
    } catch (err) { erro = err.message; }
    enviando = false; $('#ok').disabled = false; $('#ok').textContent = 'Enviar'; tx.disabled = false; tx.placeholder = dica; st.hidden = true;
    if (erro) { aviso(erro); tx.value = texto; } // não perde o que foi escrito
    r = await desenhar(); tx.focus();
  };
}

// Importa um arquivo exportado (ou preparado), gerando ids novos.
async function importar(j) {
  if (!j.viagem?.nome) throw new Error('arquivo sem viagem');
  const vid = uid(); const mapa = {};
  const limpa = (r) => { const x = { ...r }; delete x.criado_em; return x; };
  const capa = j.viagem.capa || (await sugerirCapa(j.viagem)); // viagem criada pelo Assistente ou importada sem foto
  await api.salvar('viagens', { ...limpa(j.viagem), id: vid, ...(capa ? { capa } : {}) });
  const dias = (j.dias || []).map((d) => { const n = uid(); mapa[d.id] = n; return { ...limpa(d), id: n, viagem_id: vid }; });
  await api.salvarVarios('dias', dias);
  for (const t of ['tarefas', 'custos', 'reservas', 'atividades', 'fotos']) {
    const rows = (j[t] || []).map((r) => ({ ...limpa(r), id: uid(), viagem_id: vid, ...(r.dia_id ? { dia_id: mapa[r.dia_id] } : {}) }));
    await api.salvarVarios(t, rows);
  }
  return vid;
}

// ---------- viagem ----------
async function carregarViagem(id) {
  const [vs, ...resto] = await Promise.all([api.listar('viagens', { id }), ...TABELAS.map((t) => api.listar(t, { viagem_id: id }))]);
  if (!vs.length) return null;
  const d = { viagem: vs[0] }; TABELAS.forEach((t, i) => (d[t] = resto[i]));
  // Propostas do Planejador (3b): ficam fora de TABELAS para não entrar no Exportar/Importar
  d.propostas = temPlanejador() ? await api.listar('propostas', { viagem_id: id }).catch(() => []) : [];
  return d;
}

async function telaViagem(id, aba) {
  cabecalho();
  if (S.atual?.viagem.id !== id) {
    app.innerHTML = '<p class="carregando">Carregando…</p>';
    S.atual = await carregarViagem(id);
  }
  const D = S.atual;
  if (!D) { app.innerHTML = '<div class="wrap"><div class="cab"><h1>Viagem não encontrada</h1></div><a class="btn" href="#/">Voltar</a></div>'; return; }
  const v = D.viagem;
  const a = v.inicio ? diasAte(v.inicio) : null;
  const cont = a == null ? '' : a > 0 ? `<b>${a}</b><span>${a === 1 ? 'dia' : 'dias'} para o embarque</span>` : situacaoViagem(v) === 'em andamento' ? '<b>Boa</b><span>viagem</span>' : '<span>Viagem realizada</span>';
  const ABAS = [['preparativos', 'Preparativos'], ['custos', 'Custos'], ['reservas', 'Reservas'], ['roteiro', 'Roteiro']];
  app.innerHTML = `<section class="hero" style="${v.capa ? `background-image:url('${esc(v.capa)}')` : ''}"><div class="wrap">
      <h1>${esc(v.nome)}</h1><p>${esc(v.destino || '')}${v.destino ? ' · ' : ''}${esc(dataLonga(v.inicio))}${v.fim ? ' a ' + esc(dataLonga(v.fim)) : ''}</p>
      ${v.resumo ? `<p>${esc(v.resumo)}</p>` : ''}<div class="cont">${cont}</div>
      <div class="acoes">${temPlanejador() ? '<button id="rev">Revisar viagem</button>' : ''}${temPdf() ? '<button id="pdf">Roteiro em PDF</button>' : ''}<button id="ed-v">Editar viagem</button>${eu?.admin ? '<button id="exp">Exportar</button>' : ''}</div></div></section>
    <nav class="abas" aria-label="Seções"><div class="wrap">${ABAS.map(([k, n]) => `<a href="#/v/${id}/${k}"${k === aba ? ' aria-current="page"' : ''}>${n}</a>`).join('')}</div></nav>
    <div class="wrap corpo" id="corpo"></div>`;
  $('#ed-v').onclick = async () => {
    const r = await editar('viagens', v, { titulo: 'Editar viagem' });
    if (r.acao === 'salvar' && (await salvar('viagens', { ...v, ...(await capaDaViagem(r.dados)) }))) recarregar();
    if (r.acao === 'apagar' && confirm(`Apagar a viagem "${v.nome}" inteira, com tarefas, custos, reservas e roteiro?`) && (await apagar('viagens', v.id))) { S.atual = null; location.hash = '#/'; }
  };
  if ($('#rev')) $('#rev').onclick = () => planejador('revisao');
  if ($('#pdf')) $('#pdf').onclick = () => baixarRoteiro(v);
  if ($('#exp')) $('#exp').onclick = () => {
    const out = { versao: 1, viagem: v }; TABELAS.forEach((t) => (out[t] = D[t]));
    const b = new Blob([JSON.stringify(out, null, 1)], { type: 'application/json' });
    const l = document.createElement('a'); l.href = URL.createObjectURL(b);
    l.download = 'viagem-' + v.nome.toLowerCase().normalize('NFD').replace(/[^\w]+/g, '-').replace(/^-|-$/g, '') + '.json';
    l.click(); setTimeout(() => URL.revokeObjectURL(l.href), 2000);
  };
  ({ preparativos: abaPreparativos, custos: abaCustos, reservas: abaReservas, roteiro: abaRoteiro }[aba] || abaPreparativos)(D);
}

async function recarregar() {
  if (!S.atual) return;
  const id = S.atual.viagem.id;
  const novo = await carregarViagem(id);
  if (S.atual?.viagem.id !== id) return;
  S.atual = novo;
  const r = rota(); if (r.viagem === id) telaViagem(id, r.aba);
}

// Preparativos
function classePrazo(t) {
  if (t.feito || !t.prazo) return '';
  const n = diasAte(t.prazo); return n < 0 ? 'atraso' : n <= 7 ? 'logo' : '';
}
function abaPreparativos(D) {
  const ts = [...D.tarefas].sort(porOrdem);
  const grupos = [...new Set(ts.map((t) => t.grupo || 'Geral'))];
  const feitas = ts.filter((t) => t.feito).length; const pct = ts.length ? Math.round((feitas / ts.length) * 100) : 0;
  const abertas = ts.filter((t) => !t.feito && t.prazo).sort((a, b) => a.prazo.localeCompare(b.prazo));
  const atras = abertas.filter((t) => diasAte(t.prazo) < 0).length;
  const semana7 = abertas.filter((t) => diasAte(t.prazo) <= 7).length;
  const linha = (t) => {
    const c = classePrazo(t);
    const nota = [t.nota, t.feito ? `feito${t.feito_por ? ' por ' + t.feito_por : ''}${t.feito_em ? ' em ' + ddmm(t.feito_em) : ''}` : ''].filter(Boolean).join(' · ');
    return `<div class="tarefa${t.feito ? ' feita' : ''}" data-id="${t.id}"><input type="checkbox" id="t-${t.id}"${t.feito ? ' checked' : ''}><label for="t-${t.id}">${esc(t.titulo)}</label>
      <span class="prazo ${c}">${t.prazo ? (c === 'atraso' ? 'atrasado · ' : '') + 'até ' + ddmm(t.prazo) : ''}</span><button class="ic" data-ed aria-label="Editar tarefa">✎</button>${nota ? `<small>${esc(nota)}</small>` : ''}</div>`;
  };
  $('#corpo').innerHTML = `<div class="prog"><div class="big">${pct}%</div><span>${feitas} de ${ts.length} tarefas concluídas</span><div class="bar"><div style="width:${pct}%"></div></div></div>
    ${pendentes(D).length ? `<div class="prox pend">${pendentes(D).length === 1 ? '1 proposta do Planejador espera' : pendentes(D).length + ' propostas do Planejador esperam'} sua decisão<button id="vp">Ver propostas</button></div>` : ''}
    ${abertas.length ? `<div class="prox">Próximo prazo: ${esc(abertas[0].titulo)} · até ${ddmm(abertas[0].prazo)}<small>${atras ? atras + ' atrasada(s) · ' : ''}${semana7} vencem nos próximos 7 dias</small></div>` : ts.length && feitas === ts.length ? '<div class="prox">Tudo pronto. Boa viagem!</div>' : ''}
    <div class="grupos">${grupos.map((g) => `<div class="grp"><h3>${esc(g)}</h3>${ts.filter((t) => (t.grupo || 'Geral') === g).map(linha).join('')}</div>`).join('')}</div>
    <div class="botoes-fim"><button class="pri add" id="nt">Nova tarefa</button>${temPlanejador() ? '<button class="add" id="ck">Gerar checklist</button>' : ''}</div>`;
  $('#corpo').onchange = async (e) => {
    const box = e.target.closest('.tarefa input'); if (!box) return;
    const t = D.tarefas.find((x) => x.id === box.closest('.tarefa').dataset.id);
    const novo = { ...t, feito: box.checked, feito_em: box.checked ? iso(hoje()) : null, feito_por: box.checked ? eu.nome || eu.email : null };
    Object.assign(t, novo); abaPreparativos(D);
    if (await salvar('tarefas', novo)) aviso(box.checked ? 'Marcado como feito.' : 'Desmarcado.'); else recarregar();
  };
  $('#corpo').onclick = async (e) => {
    const listas = { grupos };
    if (e.target.closest('#ck')) return planejador('checklist');
    if (e.target.closest('#vp')) return painelPropostas();
    if (e.target.closest('#nt')) {
      const r = await editar('tarefas', {}, { titulo: 'Nova tarefa', novo: true, listas });
      if (r.acao === 'salvar' && (await salvar('tarefas', { id: uid(), viagem_id: D.viagem.id, feito: false, ordem: proxOrdem(ts), ...r.dados }))) recarregar();
      return;
    }
    const b = e.target.closest('[data-ed]'); if (!b) return;
    const t = D.tarefas.find((x) => x.id === b.closest('.tarefa').dataset.id);
    const r = await editar('tarefas', t, { titulo: 'Editar tarefa', listas });
    if (r.acao === 'salvar' && (await salvar('tarefas', { ...t, ...r.dados }))) recarregar();
    if (r.acao === 'apagar' && (await apagar('tarefas', t.id))) recarregar();
  };
}

// Planejador de Viagens: o agente só propõe; cada proposta vira tarefa se alguém clicar
const temPlanejador = () => Boolean(api.analisar && CONFIG.apiUrl);
const temPdf = () => Boolean(api.roteiroPdf && CONFIG.apiUrl);

// Foto de capa sugerida para o destino (ou o nome da viagem). Sem backend ou sem foto, fica sem capa (o portal mostra o degradê).
async function sugerirCapa(v) {
  if (!api.capaSugerida || !CONFIG.apiUrl) return null;
  try { return await api.capaSugerida(v.destino || v.nome); } catch { return null; }
}

// Dados do formulário da viagem → linha para gravar: foto enviada vira a capa; capa em branco pede uma sugerida.
async function capaDaViagem(dados) {
  const { capa_arquivo: arquivo, ...v } = dados;
  if (arquivo) {
    aviso('Enviando foto…');
    try { v.capa = await api.enviarFoto(await reduzir(arquivo)); } catch (err) { aviso('Não foi possível enviar a foto: ' + err.message); }
  }
  if (!v.capa && (v.destino || v.nome)) v.capa = await sugerirCapa(v);
  return v;
}

async function baixarRoteiro(v) {
  const b = $('#pdf'); b.disabled = true; b.textContent = 'Gerando PDF…';
  try {
    const pdf = await api.roteiroPdf(v.id);
    const l = document.createElement('a'); l.href = URL.createObjectURL(pdf);
    l.download = 'roteiro-' + v.nome.toLowerCase().normalize('NFD').replace(/[^\w]+/g, '-').replace(/^-|-$/g, '') + '.pdf';
    l.click(); setTimeout(() => URL.revokeObjectURL(l.href), 2000);
  } catch (e) {
    aviso('Não deu para gerar o PDF: ' + e.message);
  } finally {
    b.disabled = false; b.textContent = 'Roteiro em PDF';
  }
}
const linkSeguro = (u) => /^https?:\/\//i.test(u || '');
const GRAVIDADE = { alta: 'Importante', media: 'Atenção', baixa: 'Sugestão' };
const ORIGEM = { revisao: 'Revisão', checklist: 'Checklist', confirmacao: 'Confirmação colada', roteiro: 'Sugestão de roteiro', hermes: 'Hermes' };
const pendentes = (D) => (D.propostas || []).filter((p) => p.situacao === 'pendente');

// Aceitar grava o item na viagem com a conta de quem clicou; descartar só marca (o Planejador não sugere de novo).
async function decidir(p, situacao) {
  const { repetidas, ...linha } = p;
  return salvar('propostas', { ...linha, viagem_id: S.atual.viagem.id, situacao, decidido_em: new Date().toISOString(), decidido_por: eu?.nome || eu?.email || null });
}

async function aceitar(p) {
  const D = S.atual;
  if (p.tipo === 'dia') return (await gravarDia(p.dados || {})) && decidir(p, 'aceita');
  if (p.tipo === 'tarefa') {
    const nota = [p.detalhe, linkSeguro(p.fonte) ? 'Fonte: ' + p.fonte : '', p.confirmado === false ? 'Não confirmado no órgão oficial: confira antes.' : ''].filter(Boolean).join(' ');
    const tarefa = { id: uid(), viagem_id: D.viagem.id, grupo: p.grupo || null, titulo: String(p.titulo).slice(0, 200), prazo: /^\d{4}-\d{2}-\d{2}$/.test(p.prazo || '') ? p.prazo : null, nota, feito: false, ordem: proxOrdem(D.tarefas) };
    if (!(await salvar('tarefas', tarefa))) return false;
    D.tarefas.push(tarefa);
  }
  return decidir(p, 'aceita');
}

// Dia sugerido: cria o dia (ou completa o que já existe na data, sem apagar nada) e acrescenta as atividades que faltam.
async function gravarDia(d) {
  const D = S.atual, vid = D.viagem.id;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(d.data || '')) return false;
  let dia = D.dias.find((x) => x.data === d.data);
  if (dia) {
    const completo = { ...dia, titulo: dia.titulo || d.titulo || null, local: dia.local || d.local || null, dica: dia.dica || d.dica || null };
    if (!(await salvar('dias', completo))) return false;
  } else {
    dia = { id: uid(), viagem_id: vid, data: d.data, titulo: d.titulo || null, local: d.local || null, dica: d.dica || null };
    if (!(await salvar('dias', dia))) return false;
    D.dias.push(dia);
  }
  const doDia = D.atividades.filter((a) => a.dia_id === dia.id);
  const ja = new Set(doDia.map((a) => String(a.texto).trim().toLowerCase()));
  let ordem = proxOrdem(doDia);
  for (const a of d.atividades || []) {
    if (!a.texto || ja.has(String(a.texto).trim().toLowerCase())) continue;
    const nova = { id: uid(), viagem_id: vid, dia_id: dia.id, hora: a.hora || null, texto: String(a.texto).slice(0, 500), destaque: !!a.destaque, ordem: ordem++ };
    if (!(await salvar('atividades', nova))) return false;
    D.atividades.push(nova);
  }
  return true;
}

const ROTULO = { tarefa: ['Criar tarefa', 'Tarefa criada'], dia: ['Adicionar ao roteiro', 'Dia no roteiro'] };

function listaPropostas(itens, alvo) {
  alvo.innerHTML = `<ul class="propostas">${itens.map((it, i) => `<li class="g-${esc(it.gravidade || 'baixa')}" data-i="${i}">
      <div class="pt"><b>${esc(it.titulo)}</b>${it.gravidade && it.tipo !== 'dia' ? `<span class="tag g-${esc(it.gravidade)}">${esc(GRAVIDADE[it.gravidade] || it.gravidade)}</span>` : ''}${it.confirmado === false ? '<span class="tag nc">não confirmado</span>' : ''}</div>
      ${it.detalhe ? `<p>${esc(it.detalhe)}</p>` : ''}
      ${it.tipo === 'dia' && it.dados?.atividades?.length ? `<ul class="tl mini">${it.dados.atividades.map((a) => `<li class="${a.destaque ? 'dest' : ''}"><time>${esc(a.hora || '')}</time><span>${esc(a.texto)}</span></li>`).join('')}</ul>${it.dados.dica ? `<p class="dica">${esc(it.dados.dica)}</p>` : ''}` : ''}
      <small>${esc([ORIGEM[it.origem], it.grupo].filter(Boolean).join(' · '))}${it.prazo ? ' · até ' + esc(ddmm(it.prazo)) : ''}${linkSeguro(it.fonte) ? ` · <a href="${esc(it.fonte)}" target="_blank" rel="noopener noreferrer">fonte</a>` : ''}</small>
      <div class="decide"><button type="button" class="pri" data-ac="aceitar">${(ROTULO[it.tipo] || ['Aceitar'])[0]}</button><button type="button" data-ac="descartar">Descartar</button></div></li>`).join('')}</ul>`;
  alvo.onclick = async (e) => {
    const b = e.target.closest('[data-ac]'); if (!b) return;
    const li = b.closest('li'); const it = itens[li.dataset.i];
    li.querySelectorAll('button').forEach((x) => (x.disabled = true));
    const ok = b.dataset.ac === 'aceitar' ? await aceitar(it) : await decidir(it, 'descartada');
    if (!ok) { li.querySelectorAll('button').forEach((x) => (x.disabled = false)); return; }
    it.situacao = b.dataset.ac === 'aceitar' ? 'aceita' : 'descartada';
    $('.decide', li).innerHTML = `<span class="feito">${it.situacao === 'aceita' ? (ROTULO[it.tipo] || [, 'Aceita'])[1] : 'Descartada'}</span>`;
    li.classList.add('decidida');
  };
}

// Colar confirmação (3b): lê o e-mail no backend e abre um formulário editável; só grava ao clicar em Gravar.
function colarConfirmacao() {
  const D = S.atual; if (!D) return;
  const dlg = $('#dlg'), f = $('form', dlg);
  f.innerHTML = `<h2>Colar confirmação</h2>
    <p class="mut">Cole o texto do e-mail de confirmação (voo, hotel, aluguel, passeio, seguro). O Planejador preenche a reserva, o custo e a tarefa ligada, e você revisa antes de gravar. O texto vai para o modelo de IA: apague antes dados de cartão.</p>
    <label>Texto da confirmação<textarea name="texto" rows="10" required minlength="20" maxlength="20000"></textarea></label>
    <div class="acoes"><span class="andamento"></span><button value="cancelar" formnovalidate>Cancelar</button><button value="ok" class="pri">Ler confirmação</button></div>`;
  dlg.onclose = () => { f.innerHTML = ''; };
  f.onsubmit = async (e) => {
    if (e.submitter?.value !== 'ok') return;
    e.preventDefault();
    const b = e.submitter; b.disabled = true; $('.andamento', f).textContent = 'Lendo a confirmação…';
    try {
      revisarConfirmacao(await api.lerConfirmacao(D.viagem.id, f.elements.texto.value));
    } catch (err) {
      $('.andamento', f).textContent = 'Não deu para ler: ' + err.message; b.disabled = false;
    }
  };
  dlg.returnValue = '';
  dlg.showModal();
  f.elements.texto.focus();
}

function revisarConfirmacao(L) {
  const D = S.atual, dlg = $('#dlg'), f = $('form', dlg);
  if (!L.reconhecida) {
    f.innerHTML = `<h2>Colar confirmação</h2><p>${esc(L.resumo || 'O texto não parece uma confirmação de reserva.')}</p><div class="acoes"><span></span><button value="fechar" class="pri">Fechar</button></div>`;
    f.onsubmit = null; return;
  }
  const semVazios = (o) => Object.fromEntries(Object.entries(o || {}).filter(([, v]) => v !== null && v !== ''));
  const lida = semVazios(L.reserva);
  const reservaDe = (id) => ({ situacao: 'reservado', ...(D.reservas.find((r) => r.id === id) || {}), ...lida });
  const c = L.custo || {};
  const emReais = !c.moeda || c.moeda.toUpperCase() === 'BRL';
  const tarefa = D.tarefas.find((t) => t.id === L.tarefa_id);
  const opcoes = (lista, rot, sel, nova) => `<option value="">${nova}</option>` + lista.map((x) => `<option value="${x.id}"${x.id === sel ? ' selected' : ''}>${esc(rot(x))}</option>`).join('');
  f.innerHTML = `<h2>Revisar confirmação</h2><p class="mut">${esc(L.resumo)} Confira e corrija antes de gravar.</p>
    <fieldset><legend>Reserva</legend>
      <label>Gravar em<select name="_reserva">${opcoes(D.reservas, (r) => `${r.tipo || 'Reserva'} · ${r.titulo}${r.situacao ? ' (' + r.situacao + ')' : ''}`, L.reserva_id, 'Nova reserva')}</select></label>
      <div class="campos-reserva">${CAMPOS.reservas.map((cp) => campo(cp, reservaDe(L.reserva_id)[cp[0]], {})).join('')}</div></fieldset>
    <fieldset><legend>Custo</legend>
      <label class="chk"><input type="checkbox" name="_custo"${c.valor != null ? ' checked' : ''}> Lançar o custo</label>
      <label>Gravar em<select name="_custoAlvo">${opcoes(D.custos, (x) => x.item, L.custo_id, 'Novo custo')}</select></label>
      <label>Item<input name="_citem" value="${esc(c.item || lida.titulo || '')}"></label>
      <label>Valor (R$)<input type="number" name="_cvalor" inputmode="decimal" step="any" min="0" value="${emReais && c.valor != null ? esc(c.valor) : ''}"></label>
      ${!emReais && c.valor != null ? `<small class="mut">No e-mail: ${esc(c.moeda)} ${esc(Number(c.valor).toLocaleString('pt-BR'))}. Informe o valor em reais.</small>` : ''}
      <label class="chk"><input type="checkbox" name="_cpago"${c.pago ? ' checked' : ''}> Já foi pago</label></fieldset>
    ${tarefa ? `<fieldset><legend>Tarefa</legend><label class="chk"><input type="checkbox" name="_tarefa" checked> Marcar como feita: ${esc(tarefa.titulo)}</label></fieldset>` : ''}
    <div class="acoes"><span></span><button value="cancelar" formnovalidate>Cancelar</button><button value="ok" class="pri">Gravar</button></div>`;
  f.elements._reserva.onchange = () => {
    const r = reservaDe(f.elements._reserva.value || null);
    $('.campos-reserva', f).innerHTML = CAMPOS.reservas.map((cp) => campo(cp, r[cp[0]], {})).join('');
  };
  f.onsubmit = async (e) => {
    if (e.submitter?.value !== 'ok') return;
    e.preventDefault();
    e.submitter.disabled = true;
    const el = f.elements;
    const existente = D.reservas.find((r) => r.id === el._reserva.value);
    const reserva = existente ? { ...existente, ...lerCampos(f, 'reservas') } : { id: uid(), viagem_id: D.viagem.id, ordem: proxOrdem(D.reservas), ...lerCampos(f, 'reservas') };
    let ok = await salvar('reservas', reserva);
    if (ok && el._custo.checked) {
      const valor = el._cvalor.value === '' ? null : Number(el._cvalor.value);
      const pago = el._cpago.checked ? valor : null;
      const atual = D.custos.find((x) => x.id === el._custoAlvo.value);
      const item = el._citem.value.trim() || reserva.titulo;
      const custo = atual
        ? { ...atual, item, ...(valor != null ? { minimo: valor, maximo: valor, estimado: false } : {}), ...(pago != null ? { pago } : {}) }
        : { id: uid(), viagem_id: D.viagem.id, ordem: proxOrdem(D.custos), item, minimo: valor, maximo: valor, pago, estimado: valor == null };
      ok = await salvar('custos', custo);
    }
    if (ok && tarefa && el._tarefa?.checked) ok = await salvar('tarefas', { ...tarefa, feito: true, feito_em: iso(hoje()), feito_por: eu?.nome || eu?.email || null });
    if (ok) { aviso('Confirmação gravada.'); dlg.close(); recarregar(); } else e.submitter.disabled = false;
  };
}

function painelPropostas() {
  const D = S.atual; if (!D) return;
  const dlg = $('#dlg'), f = $('form', dlg);
  const itens = pendentes(D).sort((a, b) => String(a.criado_em || '').localeCompare(String(b.criado_em || '')));
  f.innerHTML = `<h2>Propostas do Planejador</h2><p class="mut">Aceite para gravar na viagem ou descarte: o Planejador não sugere de novo o que foi descartado.</p><div class="lista-prop"></div>
    <div class="acoes"><span></span><button value="fechar" class="pri">Fechar</button></div>`;
  f.onsubmit = null;
  listaPropostas(itens, $('.lista-prop', f));
  if (!itens.length) $('.lista-prop', f).innerHTML = '<p>Nenhuma proposta pendente.</p>';
  dlg.onclose = () => { f.innerHTML = ''; recarregar(); };
  dlg.returnValue = '';
  dlg.showModal();
}

async function planejador(tipo) {
  const D = S.atual; if (!D) return;
  const v = D.viagem;
  const dlg = $('#dlg'), f = $('form', dlg);
  const titulo = { revisao: 'Revisão da viagem', checklist: 'Checklist de preparação', roteiro: 'Sugestão de roteiro' }[tipo];
  f.innerHTML = `<h2>${titulo}</h2><div class="plan" aria-live="polite"><p class="andamento">O Planejador está analisando a viagem. Leva até um ou dois minutos.</p><ul class="buscas"></ul></div>
    <div class="acoes"><span></span><button value="fechar" class="pri">Fechar</button></div>`;
  f.onsubmit = null;
  const area = $('.plan', f);
  const parar = new AbortController();
  dlg.onclose = () => { parar.abort(); f.innerHTML = ''; recarregar(); };
  dlg.returnValue = '';
  dlg.showModal();

  const mostrar = (d) => {
    const repetidas = d.repetidas ? `<p class="mut">${d.repetidas === 1 ? '1 sugestão repetia' : d.repetidas + ' sugestões repetiam'} uma proposta que já estava registrada e ficou de fora.</p>` : '';
    const qtd = d.itens.length > 2 ? `<p class="mut">${d.itens.length} sugestões. Role a janela para ver todas.</p>` : '';
    area.innerHTML = `<p>${esc(d.resumo)}</p>${qtd}${repetidas}<div class="lista-prop"></div>`;
    listaPropostas(d.itens, $('.lista-prop', area));
    if (!d.itens.length) $('.lista-prop', area).innerHTML = '<p>Nada novo a apontar.</p>';
  };

  try {
    let terminou = false;
    await api.analisar(v.id, tipo, (ev, d) => {
      if (ev === 'busca') $('.buscas', area)?.insertAdjacentHTML('beforeend', `<li>Pesquisando: ${esc(d.consulta)}</li>`);
      if (ev === 'resultado') { terminou = true; mostrar(d); }
      if (ev === 'erro') { terminou = true; area.innerHTML = `<p>${esc(d.mensagem)} Tente de novo em instantes.</p>`; }
    }, parar.signal);
    if (!terminou && dlg.open) area.innerHTML = '<p>A análise foi interrompida. Tente de novo.</p>';
  } catch (e) {
    if (e.name !== 'AbortError' && dlg.open) area.innerHTML = `<p>Não foi possível analisar: ${esc(e.message)}</p>`;
  }
}

// Custos
function abaCustos(D) {
  const cs = [...D.custos].sort(porOrdem);
  const soma = (k) => cs.reduce((s, c) => s + (Number(c[k] ?? (k === 'maximo' ? c.minimo : 0)) || 0), 0);
  const min = soma('minimo'), max = soma('maximo'), pago = soma('pago');
  const faixa = (c) => (c.minimo == null && c.maximo == null ? '—' : c.maximo == null || c.maximo === c.minimo ? brl(c.minimo ?? c.maximo) : `${brl(c.minimo)} a ${Number(c.maximo).toLocaleString('pt-BR')}`);
  $('#corpo').innerHTML = `<div class="totais"><div><b>${brl(min)}${max !== min ? ' a ' + brl(max) : ''}</b><span>previsto no total</span></div><div><b>${brl(pago)}</b><span>já pago</span></div>
    <div><b>${brl(Math.max(0, max - pago))}</b><span>falta pagar, no pior caso</span></div><div><b>${cs.filter((c) => c.estimado).length}</b><span>itens ainda estimados</span></div></div>
    <div class="custos">${cs.map((c) => { const teto = Number(c.maximo ?? c.minimo) || 0; const p = teto ? Math.min(100, ((Number(c.pago) || 0) / teto) * 100) : 0;
      return `<div class="custo" data-id="${c.id}"><span>${esc(c.item)}${c.estimado ? '<span class="tag">estimativa</span>' : ''}</span><span class="v">${faixa(c)}<small>pago ${brl(c.pago ?? 0)}</small></span><button class="ic" data-ed aria-label="Editar custo">✎</button><div class="trilho"><div style="width:${p}%"></div></div></div>`; }).join('')}</div>
    <button class="pri add" id="nc">Novo custo</button>`;
  $('#corpo').onchange = null;
  $('#corpo').onclick = async (e) => {
    if (e.target.closest('#nc')) {
      const r = await editar('custos', { estimado: true }, { titulo: 'Novo custo', novo: true });
      if (r.acao === 'salvar' && (await salvar('custos', { id: uid(), viagem_id: D.viagem.id, ordem: proxOrdem(cs), ...r.dados }))) recarregar();
      return;
    }
    const b = e.target.closest('[data-ed]'); if (!b) return;
    const c = D.custos.find((x) => x.id === b.closest('.custo').dataset.id);
    const r = await editar('custos', c, { titulo: 'Editar custo' });
    if (r.acao === 'salvar' && (await salvar('custos', { ...c, ...r.dados }))) recarregar();
    if (r.acao === 'apagar' && (await apagar('custos', c.id))) recarregar();
  };
}

// Reservas
function abaReservas(D) {
  const peso = (r) => SITUACOES.indexOf(r.situacao);
  const rs = [...D.reservas].sort((a, b) => peso(a) - peso(b) || (a.data || '9').localeCompare(b.data || '9') || porOrdem(a, b));
  const linha = (rot, v) => (v ? `<dt>${rot}</dt><dd>${v}</dd>` : '');
  $('#corpo').innerHTML = `<div class="reservas">${rs.map((r) => `<article class="reserva" data-id="${r.id}"><div><div class="tipo">${esc(r.tipo || 'Reserva')}<span class="tag ${esc((r.situacao || '').replace(' ', '-'))}">${esc(r.situacao)}</span></div><h3>${esc(r.titulo)}</h3></div>
      <button class="ic" data-ed aria-label="Editar reserva">✎</button><dl>${linha('Quando', esc([ddmm(r.data), r.hora].filter(Boolean).join(' · ')))}${linha('Código', esc(r.codigo))}${linha('Contato', esc(r.contato))}
      ${linha('Link', r.link ? `<a href="${esc(r.link)}" target="_blank" rel="noopener">abrir</a>` : '')}${linha('Nota', esc(r.nota))}</dl></article>`).join('') || '<div class="vazio">Nenhuma reserva ainda.</div>'}</div>
    <div class="botoes-fim"><button class="pri add" id="nr">Nova reserva</button>${temPlanejador() ? '<button class="add" id="cc">Colar confirmação</button>' : ''}</div>`;
  $('#corpo').onchange = null;
  $('#corpo').onclick = async (e) => {
    if (e.target.closest('#cc')) return colarConfirmacao();
    if (e.target.closest('#nr')) {
      const r = await editar('reservas', { situacao: 'a reservar' }, { titulo: 'Nova reserva', novo: true });
      if (r.acao === 'salvar' && (await salvar('reservas', { id: uid(), viagem_id: D.viagem.id, ordem: proxOrdem(rs), ...r.dados, situacao: r.dados.situacao || 'a reservar' }))) recarregar();
      return;
    }
    const b = e.target.closest('[data-ed]'); if (!b) return;
    const x = D.reservas.find((y) => y.id === b.closest('.reserva').dataset.id);
    const r = await editar('reservas', x, { titulo: 'Editar reserva' });
    if (r.acao === 'salvar' && (await salvar('reservas', { ...x, ...r.dados }))) recarregar();
    if (r.acao === 'apagar' && (await apagar('reservas', x.id))) recarregar();
  };
}

// Roteiro
function abaRoteiro(D) {
  const dias = [...D.dias].sort((a, b) => a.data.localeCompare(b.data));
  const atv = (dia) => D.atividades.filter((a) => a.dia_id === dia.id).sort(porOrdem);
  const fts = (dia) => D.fotos.filter((f) => f.dia_id === dia.id).sort(porOrdem);
  $('#corpo').innerHTML = `<div class="dias">${dias.map((d) => `<article class="dia" data-dia="${d.id}"><div class="dh"><div class="n">${ddmm(d.data)}</div><div class="sem">${esc(semana(d.data))}</div><div class="loc">${esc(d.local || '')}</div></div>
      <div><div class="tt"><h3>${esc(d.titulo || '')}</h3><button class="ic" data-ed-dia aria-label="Editar dia">✎</button></div>
      <ul class="tl">${atv(d).map((a) => `<li class="${a.destaque ? 'dest' : ''}" data-atv="${a.id}"><time>${esc(a.hora || '')}</time><span>${esc(a.texto)}</span><button class="ic" data-ed-atv aria-label="Editar atividade">✎</button></li>`).join('')}</ul>
      ${d.dica ? `<p class="dica">${esc(d.dica)}</p>` : ''}
      ${fts(d).length ? `<div class="gal">${fts(d).map((f) => `<figure data-foto="${f.id}"><img src="${esc(f.url)}" alt="${esc(f.legenda || '')}" loading="lazy"><figcaption>${esc(f.legenda || '')}${f.credito ? `<a href="${esc(f.credito_url || '#')}" target="_blank" rel="noopener">Foto: ${esc(f.credito)}</a>` : ''}</figcaption><button class="ic" data-ed-foto aria-label="Editar foto">✎</button></figure>`).join('')}</div>` : ''}
      <div class="botoes"><button data-nova-atv>+ Atividade</button><button data-nova-foto>+ Foto</button></div></div></article>`).join('') || '<div class="vazio">Roteiro vazio. Adicione o primeiro dia.</div>'}</div>
    <div class="botoes-fim"><button class="pri add" id="nd">Novo dia</button>${temPlanejador() ? '<button class="add" id="sr">Sugerir roteiro</button>' : ''}</div>`;
  $('#corpo').onchange = null;
  $('#corpo').onclick = async (e) => {
    const vid = D.viagem.id;
    if (e.target.closest('#sr')) return planejador('roteiro');
    if (e.target.closest('#nd')) {
      const ult = dias.at(-1); let prox = D.viagem.inicio || iso(hoje());
      if (ult) { const x = dt(ult.data); x.setDate(x.getDate() + 1); prox = iso(x); }
      const r = await editar('dias', { data: prox }, { titulo: 'Novo dia', novo: true });
      if (r.acao === 'salvar' && (await salvar('dias', { id: uid(), viagem_id: vid, ...r.dados }))) recarregar();
      return;
    }
    const art = e.target.closest('[data-dia]'); if (!art) return;
    const dia = D.dias.find((d) => d.id === art.dataset.dia);
    if (e.target.closest('[data-ed-dia]')) {
      const r = await editar('dias', dia, { titulo: 'Editar dia' });
      if (r.acao === 'salvar' && (await salvar('dias', { ...dia, ...r.dados }))) recarregar();
      if (r.acao === 'apagar' && (await apagar('dias', dia.id))) recarregar();
    } else if (e.target.closest('[data-nova-atv]')) {
      const r = await editar('atividades', {}, { titulo: 'Nova atividade', novo: true });
      if (r.acao === 'salvar' && (await salvar('atividades', { id: uid(), viagem_id: vid, dia_id: dia.id, ordem: proxOrdem(atv(dia)), ...r.dados }))) recarregar();
    } else if (e.target.closest('[data-ed-atv]')) {
      const a = D.atividades.find((x) => x.id === e.target.closest('[data-atv]').dataset.atv);
      const r = await editar('atividades', a, { titulo: 'Editar atividade' });
      if (r.acao === 'salvar' && (await salvar('atividades', { ...a, ...r.dados }))) recarregar();
      if (r.acao === 'apagar' && (await apagar('atividades', a.id))) recarregar();
    } else if (e.target.closest('[data-nova-foto]') || e.target.closest('[data-ed-foto]')) {
      const fig = e.target.closest('[data-foto]');
      const f = fig ? D.fotos.find((x) => x.id === fig.dataset.foto) : {};
      const r = await editar('fotos', f, { titulo: fig ? 'Editar foto' : 'Nova foto', novo: !fig });
      if (r.acao === 'apagar' && (await apagar('fotos', f.id))) return recarregar();
      if (r.acao !== 'salvar') return;
      const { arquivo, ...dados } = r.dados;
      if (arquivo) {
        aviso('Enviando foto…');
        try { dados.url = await api.enviarFoto(await reduzir(arquivo)); } catch (err) { return aviso('Não foi possível enviar a foto: ' + err.message); }
      }
      dados.url = dados.url || f.url;
      if (!dados.url) return aviso('Escolha uma foto ou informe um endereço.');
      if (await salvar('fotos', { ...f, id: f.id || uid(), viagem_id: vid, dia_id: dia.id, ordem: f.ordem ?? proxOrdem(fts(dia)), ...dados })) recarregar();
    }
  };
}

// ---------- início do app ----------
(async () => {
  try { api = await criarApi(); }
  catch (e) { app.innerHTML = '<p class="carregando">Não foi possível conectar. Verifique a internet e recarregue.</p>'; return; }
  eu = await api.eu().catch(() => null);
  api.aoMudarSessao(async (ev) => {
    if (ev === 'SIGNED_IN' || ev === 'SIGNED_OUT') {
      eu = await api.eu().catch(() => null);
      render();
    }
  });
  let t = null;
  pararOuvir = api.ouvir(() => { clearTimeout(t); t = setTimeout(() => { if ($('#dlg').open) return; const r = rota(); if (r.rascunho) return S.redesenharRascunho?.(); r.viagem ? recarregar() : render(); }, 400); });
  addEventListener('hashchange', render);
  render();
})();
