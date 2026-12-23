(() => {
  const q = selector => document.querySelector(selector);
  const upload = q('#upload-form'), config = q('#danmaku-form');
  const message = q('#media-message'), send = q('#media-send');
  let preview = null, sending = false, configDirty=false, configLoaded=false;
  window.feiyuMediaDirty=()=>configDirty;
  config.addEventListener('input',()=>{configDirty=true;window.feiyuSettingsBadges?.()});

  async function request(path, body) {
    const opts = {cache:'no-store'};
    if (body) {
      const settings = await (await fetch('/api/settings')).json();
      Object.assign(opts, {method:'POST', headers:{'Content-Type':'application/json','X-Studio-CSRF':settings.csrf}, body:JSON.stringify(body)});
    }
    const response = await fetch('/api/media' + path, opts);
    const value = await response.json();
    if (!response.ok) throw Error(value.error || '请求失败');
    return value;
  }

  async function load(discard=false) {
    const panel = await request('');
    if(discard)configDirty=false;
    if(!configDirty&&(!configLoaded||discard)){configLoaded=true;config.elements.enabled.checked = panel.settings.enabled;
    config.elements.cap.value = panel.settings.cap;}
    config.querySelector('button').disabled = false;
    window.feiyuSettingsBadges?.();
    q('#media-folder').textContent = '请把成片和封面放入 ' + panel.inbox;
    const history = q('#media-history');
    history.replaceChildren();
    if (!panel.history.length) history.textContent = '还没有投稿或弹幕回执。';
    for (const item of panel.history) {
      const row = document.createElement('p');
      const bv = item.receipt?.bvid;
      row.textContent = item.kind + ' · ' + item.title + ' · ' + (bv || item.receipt?.dmid || '结果待核实，请先检查 B 站');
      if (item.receipt?.scheduledAt) row.append(' · 计划公开 ' + displayTime(item.receipt.scheduledAt));
      if (bv) {
        const status = document.createElement('button');
        status.textContent = '查询审核状态';
        status.onclick = async () => {
          try {const result = await request('/status',{bvid:bv}); status.textContent = result.state_desc || '状态未知';}
          catch (e) {status.textContent = e.message;}
        };
        row.append(status);
      }
      history.append(row);
    }
  }

  window.feiyuMediaReload=()=>load(true);
  config.onsubmit = async e => {
    e.preventDefault();
    if(window.feiyuSettingsBusy?.())return;
    window.feiyuSettingsSetBusy?.(true);config.querySelector('fieldset').disabled=true;
    try {
      await request('/config',{enabled:config.elements.enabled.checked,cap:Number(config.elements.cap.value)});
      configDirty=false;window.feiyuSettingsBadges?.();config.querySelector('output').textContent = '已保存';
    } catch (err) {config.querySelector('output').textContent = err.message;}
    finally {window.feiyuSettingsSetBusy?.(false);config.querySelector('fieldset').disabled=false;}
  };
  const platform = q('#publish-platform');
  function showPlatform() {
    q('#publish-bilibili').hidden = platform.value !== 'bilibili';
    q('#publish-douyin').hidden = platform.value !== 'douyin';
  }
  platform.addEventListener('change', showPlatform);
  showPlatform();
  const mode = upload.elements.publishMode, schedule = upload.elements.scheduledAt;
  const displayTime = value => value.replace('T', ' ') + '（北京时间）';
  function syncSchedule() {
    const scheduled = mode.value === 'scheduled';
    q('#schedule-field').hidden = !scheduled;
    schedule.disabled = !scheduled;
    schedule.required = scheduled;
    send.textContent = scheduled ? '确认定时投稿' : '确认投稿';
  }
  mode.addEventListener('change', () => {syncSchedule(); invalidate();});
  syncSchedule();
  function invalidate() {preview = null; send.disabled = true; message.textContent = '';}
  upload.oninput = invalidate;
  const zones = upload.elements.zoneChoice, loadZones = q('#load-zones');
  zones.addEventListener('change', invalidate);
  loadZones.onclick = async () => {
    if (sending || loadZones.disabled) return;
    invalidate();
    loadZones.disabled = true;
    loadZones.textContent = '读取中…';
    try {
      const result = await request('/zones',{});
      for (const item of result.zones) zones.add(new Option(item.name,String(item.id)));
      loadZones.hidden = true;
      zones.focus();
    } catch (err) {
      loadZones.textContent = '重新读取分区';
      loadZones.disabled = false;
      if (!preview && !sending) message.textContent = err.message;
    }
  };
  upload.onsubmit = async e => {
    e.preventDefault();
    if (sending) return;
    invalidate();
    const body = Object.fromEntries(new FormData(upload));
    body.tags = body.tags.split(/[,，]/).map(t=>t.trim()).filter(Boolean);
    upload.querySelector('fieldset').disabled = true;
    message.textContent = '正在检查素材、标签和分区…';
    try {
      const result = await request('/preview',body);
      if (body.publishMode === 'scheduled' && result.scheduledAt !== body.scheduledAt) throw Error('服务端未确认定时时间，请刷新后重新预览');
      preview = {...body,preview:result.preview,zone:result.zone};
      const z = result.zone;
      const label = z.zone_name || '分区 ' + z.zone;
      const detail = z.tid_name || (z.tid === 17 && z.zone === 1008 ? '单机游戏' : '子分区 ' + z.tid);
      message.textContent = '投稿到 UID ' + result.uid + ' · ' + label + ' / ' + detail +
        '（' + result.zoneSource + '） · 自制 · 含 AI 生成内容。请核对上方稿件。';
      if (result.scheduledAt) message.textContent += ' 计划公开：' + displayTime(result.scheduledAt);
      send.disabled = false;
    } catch (err) {message.textContent = err.message;}
    finally {upload.querySelector('fieldset').disabled = false;}
  };
  send.onclick = async () => {
    if (!preview || sending) return;
    const body = preview;
    invalidate();
    sending = true;
    upload.querySelector('fieldset').disabled = true;
    message.textContent = '正在提交，请等待回执…';
    try {const result = await request('/submit',body); message.textContent = '已提交 ' + result.bvid + (result.scheduledAt ? ' · 计划公开 ' + displayTime(result.scheduledAt) : '');}
    catch (err) {message.textContent = err.message;}
    finally {sending = false; upload.querySelector('fieldset').disabled = false; load().catch(()=>{});}
  };
  window.addEventListener('feiyu:navigation',e=>{if((e.detail.page==='settings'&&e.detail.tab==='interaction')||e.detail.tab==='creations')load().catch(error=>{message.textContent=error.message;config.querySelector('output').textContent=error.message;})});
})();
