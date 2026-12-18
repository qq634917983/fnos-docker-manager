const rows = document.querySelector('#rows');
const summary = document.querySelector('#summary');
const notice = document.querySelector('#notice');

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}

async function request(url, options = {}) {
  const response = await fetch(url, {cache: 'no-store', ...options});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `请求失败 (${response.status})`);
  return data;
}

function render(containers) {
  const running = containers.filter(c => c.state === 'running').length;
  summary.innerHTML = `<div class="metric"><strong>${containers.length}</strong><span>容器总数</span></div><div class="metric"><strong>${running}</strong><span>运行中</span></div><div class="metric"><strong>${containers.length-running}</strong><span>已停止</span></div>`;
  if (!containers.length) {
    rows.innerHTML = '<tr><td colspan="6" class="empty">当前没有 Docker 容器</td></tr>';
    return;
  }
  rows.innerHTML = containers.map(c => `<tr>
    <td><div class="name">${esc(c.name)}</div><div class="sub" title="${esc(c.id)}">${esc(c.id.slice(0,12))} · ${new Date(c.created*1000).toLocaleString()}</div></td>
    <td><span class="badge ${c.state === 'running' ? 'running' : ''}">${esc(c.status || c.state)}</span></td>
    <td><div class="sub" title="${esc(c.image)}">${esc(c.image)}</div></td>
    <td class="ports">${c.ports.length ? c.ports.map(esc).join('<br>') : '—'}</td>
    <td><div class="note-box"><input maxlength="500" data-note="${esc(c.key)}" value="${esc(c.note)}" placeholder="这是什么服务？"><button class="save" data-save="${esc(c.key)}">保存</button></div></td>
    <td class="actions">${c.state === 'running' ? `<button class="action" data-action="stop" data-id="${esc(c.id)}">停止</button><button class="action" data-action="restart" data-id="${esc(c.id)}">重启</button>` : `<button class="action start" data-action="start" data-id="${esc(c.id)}">启动</button>`}</td>
  </tr>`).join('');
}

async function load() {
  notice.hidden = true;
  rows.innerHTML = '<tr><td colspan="6" class="empty">正在加载…</td></tr>';
  try { const data = await request('/api/containers'); render(data.containers); }
  catch (error) { rows.innerHTML = `<tr><td colspan="6" class="empty error">${esc(error.message)}</td></tr>`; summary.innerHTML = ''; }
}

document.querySelector('#refresh').addEventListener('click', load);
rows.addEventListener('click', async event => {
  const save = event.target.closest('[data-save]');
  const action = event.target.closest('[data-action]');
  if (save) {
    const key = save.dataset.save;
    const input = rows.querySelector(`[data-note="${CSS.escape(key)}"]`);
    save.disabled = true;
    try { await request('/api/note', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({key,note:input.value})}); save.textContent='已保存'; setTimeout(()=>{save.textContent='保存';save.disabled=false;},900); }
    catch (error) { notice.textContent=error.message; notice.hidden=false; save.disabled=false; }
  }
  if (action) {
    action.disabled = true;
    try { await request(`/api/container/${encodeURIComponent(action.dataset.id)}/${action.dataset.action}`, {method:'POST'}); await new Promise(resolve=>setTimeout(resolve,700)); await load(); }
    catch (error) { notice.textContent=error.message; notice.hidden=false; action.disabled=false; }
  }
});
load();
setInterval(load, 15000);
