(() => {
  'use strict';
  let token = sessionStorage.getItem('ouatt_j04c_token') || '';
  let products = [];
  let me = null;
  let isLoading = false;
  let adjustments = [];
  const requestId = () => { const b=new Uint8Array(20); crypto.getRandomValues(b);return Array.from(b,x=>x.toString(16).padStart(2,'0')).join(''); };
  const $ = id => document.getElementById(id);
  const fcfa = v => new Intl.NumberFormat('fr-FR').format(Number(v || 0)) + ' FCFA';
  const text = (node, value) => { node.textContent = String(value); };
  const errorMsg = (id, message, ok) => { const el = $(id); text(el, message); el.className = 'message ' + (ok ? 'success' : 'error'); };

  async function api(path, method = 'GET', body = null) {
    const headers = { 'Accept': 'application/json' };
    if (token) headers.Authorization = 'Bearer ' + token;
    if (body !== null) headers['Content-Type'] = 'application/json';
    let resp;
    try { resp = await fetch('/api/' + path, { method, headers, body: body === null ? undefined : JSON.stringify(body), cache: 'no-store' }); }
    catch (_) { throw new Error('Serveur inaccessible. Vérifiez le réseau local.'); }
    let data;
    try { data = await resp.json(); } catch (_) { throw new Error('Réponse serveur invalide.'); }
    if (resp.status === 401 && path !== 'auth/login') { logout(false); throw new Error('Session expirée : reconnectez-vous.'); }
    if (!resp.ok) throw new Error(data.error || 'Erreur de communication.');
    return data;
  }
  function displayLogin() {
    $('app-view').classList.add('hidden');
    $('auth-view').classList.remove('hidden');
    $('password').value = '';
  }
  function displayApp() {
    $('auth-view').classList.add('hidden');
    $('app-view').classList.remove('hidden');
  }
  let priceTarget=null, priceLoadId=0;
  function clearPrices() {
    priceTarget=null; priceLoadId++; $('price-history').replaceChildren();
    $('price-form').reset(); $('save-prices').disabled=true; $('price-message').textContent='';
  }
  function logout(notify = true) {
    clearPrices();clearMedia();
    const old = token;
    token = '';
    sessionStorage.removeItem('ouatt_j04c_token');
    me=null;
    displayLogin();
    if (notify && old) fetch('/api/logout', { method:'POST', headers: { Authorization: 'Bearer ' + old } }).catch(() => {});
  }
  const can = p => Boolean(me && me.permissions && me.permissions.includes(p));
  function applyPermissions() {
    const visible=(id,yes)=>$(id).classList.toggle('hidden',!yes);
    visible('sale-card',can('sales:create'));
    visible('sales-panel',can('sales:read'));
    visible('metric-sales-card',can('finance:read'));
    visible('metric-revenue-card',can('finance:read'));
    visible('create-product-card',can('catalog:create'));
    visible('price-card',can('prices:manage'));
    visible('photo-form',can('catalog:create'));
    visible('count-form',can('stock:adjust'));
    visible('load-count',can('stock:adjust'));
    if(!can('prices:manage'))clearPrices();
    visible('stock-nav',can('stock:read'));
    visible('stock-adjust-card',can('stock:adjust'));
    visible('users-nav',can('users:read'));
    visible('audit-panel',can('audit:read'));
    const adminRole=$('new-role').querySelector('[value="administrateur"]');
    adminRole.disabled=me.role!=='proprietaire';
    text($('current-user'),`${me.display_name} • ${me.role}`);
    document.querySelectorAll('.nav-item').forEach(button=>{
      if(button.classList.contains('active') && button.classList.contains('hidden')) {
        $('view-'+button.dataset.view).classList.add('hidden');
        $('view-dashboard').classList.remove('hidden');
        document.querySelector('[data-view="dashboard"]').classList.add('active');
      }
    });
  }
  async function loadMe() {me=await api('me');applyPermissions();}
  function renderUsers(users) {
    const el=$('users-body');el.replaceChildren();
    for (const user of users){
      const tr=document.createElement('tr');
      for(const field of ['username','display_name','role']){
        const td=document.createElement('td');text(td,user[field]);tr.append(td);
      }
      const state=document.createElement('td');text(state,user.active?'Actif':'Désactivé');tr.append(state);
      const actions=document.createElement('td');
      const allowed=user.role!=='proprietaire'&&user.id!==me.id&&(me.role==='proprietaire'||user.role!=='administrateur');
      if(allowed){
        const reset=document.createElement('button');reset.type='button';reset.className='small-button';text(reset,'Mot de passe');
        reset.addEventListener('click',async()=>{
          const password=prompt(`Nouveau mot de passe de ${user.username} (12 caractères minimum) :`);
          if(password===null)return;
          try {await api(`users/${user.id}/reset-password`,'POST',{password});errorMsg('user-message','Mot de passe modifié, sessions révoquées.',true);}
          catch(e){errorMsg('user-message',e.message,false)}
        });
        actions.append(reset);
        if(user.active){
          const disable=document.createElement('button');disable.type='button';disable.className='small-button danger-button';text(disable,'Désactiver');
          disable.addEventListener('click',async()=>{
            if(!confirm(`Désactiver ${user.username} ? Ses sessions seront révoquées.`))return;
            try{await api(`users/${user.id}/deactivate`,'POST',{});await refresh();errorMsg('user-message','Compte désactivé.',true)}
            catch(e){errorMsg('user-message',e.message,false)}
          });
          actions.append(disable);
        }
      } else text(actions,'—');
      tr.append(actions);el.append(tr);
    }
  }
  function renderAudit(entries) {
    const parent=$('audit-body');parent.replaceChildren();
    for(const a of entries)row(parent,[a.created_at.replace('T',' ').slice(0,19),a.username,a.action,a.target,a.details]);
  }

  function renderProducts() {
    const parent = $('product-list');
    parent.replaceChildren();
    const select = $('product');
    const prev = select.value;
    select.replaceChildren();
    for (const p of products) {
      const row = document.createElement('div'); row.className = 'product-row';
      const info = document.createElement('div');
      const name = document.createElement('span'); text(name, p.variant ? p.name+" — "+p.variant : p.name);
      const subtitle = document.createElement('small'); text(subtitle, `${p.sku} • ${fcfa(p.price_fcfa)} / ${p.unit}`);
      info.append(name, subtitle);
      const stock = document.createElement('div'); stock.className = 'stock ' + (p.stock <= p.warning_stock ? 'low' : ''); text(stock, p.stock + ' en stock');
      row.append(info, stock); parent.appendChild(row);
      const opt = document.createElement('option'); opt.value = p.id; text(opt, `${p.sku} — ${p.name}${p.variant ? " — "+p.variant : ""} (${p.stock} ${p.unit})`);
      if (p.stock === 0 || !p.active) opt.disabled = true;
      select.appendChild(opt);
    }
    if (products.some(p => String(p.id) === prev && p.stock > 0)) select.value = prev;
    updateTotal();
    renderCatalog();renderStock();renderPriceSelect();renderMediaSelects();
  }
  function row(target, values) {
    const tr=document.createElement('tr');
    values.forEach(value=>{const td=document.createElement('td');text(td,value);tr.appendChild(td);});
    target.appendChild(tr);
  }
  function renderCatalog() {
    const q=$('catalogue-search').value.toLocaleLowerCase('fr-FR').trim();
    const body=$('catalogue-body');body.replaceChildren();
    for (const p of products.filter(p=>[p.sku,p.name,p.category,p.variant,p.barcode,p.unit].some(x=>String(x||"").toLocaleLowerCase('fr-FR').includes(q)))) {
      row(body,[p.barcode ? p.sku+" / "+p.barcode : p.sku,p.variant ? p.name+" — "+p.variant : p.name,p.category,p.unit,fcfa(p.price_fcfa),p.stock,p.active ? (p.stock<=p.warning_stock?'Stock faible':'Actif'):'Désactivé']);
      const td=document.createElement('td');body.lastElementChild.prepend(td);thumbnail(p,td);
    }
  }
  let photoTarget=null,countTarget=null,mediaEpoch=0;
  const photoCache=new Map();
  function clearMedia(){
    mediaEpoch++;photoTarget=null;countTarget=null;photoCache.clear();
    $('photo-preview').removeAttribute('src');$('photo-preview').classList.add('hidden');
    $('photo-empty').classList.remove('hidden');$('count-history').replaceChildren();$('save-count').disabled=true;
  }
  function thumbnail(p,td){
    const placeholder=document.createElement('span');placeholder.className='photo-placeholder';text(placeholder,'Sans photo');td.append(placeholder);
    if(!p.has_photo)return;
    const cacheKey=p.id+':'+p.photo_revision;
    if(!photoCache.has(cacheKey)){
      if(photoCache.size>=64)photoCache.clear();
      photoCache.set(cacheKey,api('catalog/products/'+p.id+'/photo').then(r=>r.revision===p.photo_revision?r.png:null).catch(()=>null));
    }
    const epoch=mediaEpoch;
    photoCache.get(cacheKey).then(png=>{
      if(!png||!td.isConnected||mediaEpoch!==epoch)return;
      const img=document.createElement('img');img.className='catalogue-thumb';img.alt=p.name;
      img.src='data:image/png;base64,'+png;td.replaceChildren(img);
    });
  }
  function renderMediaSelects(){
    for(const id of ['photo-product','count-product']){
      const el=$(id),prev=el.value;
      el.replaceChildren();
      for(const p of products){const o=document.createElement('option');o.value=p.id;text(o,p.sku+' — '+p.name);el.append(o);}
      if(products.some(p=>String(p.id)===prev))el.value=prev;
    }
  }
  async function loadPhoto(){
    const id=$('photo-product').value,epoch=++mediaEpoch;photoTarget=null;
    $('photo-preview').removeAttribute('src');$('photo-preview').classList.add('hidden');$('photo-empty').classList.remove('hidden');
    if(!id)return;
    try{
      const data=await api('catalog/products/'+id+'/photo');
      if(epoch!==mediaEpoch||$('photo-product').value!==id)return;
      photoTarget={id,revision:data.revision};
      if(data.png){$('photo-preview').src='data:image/png;base64,'+data.png;$('photo-preview').classList.remove('hidden');$('photo-empty').classList.add('hidden');}
    }catch(e){if(epoch===mediaEpoch)errorMsg('photo-message',e.message,false);}
  }
  $('photo-product').addEventListener('change',loadPhoto);
  $('reload-photo').addEventListener('click',loadPhoto);
  async function imagePng(file){
    if(!file||!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>8*1024*1024)throw new Error('Choisissez une image JPG, PNG ou WebP de 8 Mo maximum.');
    const bitmap=await createImageBitmap(file);
    try{
      if(!bitmap.width||!bitmap.height||bitmap.width*bitmap.height>40000000)throw new Error('Image trop grande.');
      const ratio=Math.min(1,384/Math.max(bitmap.width,bitmap.height));
      const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(bitmap.width*ratio));canvas.height=Math.max(1,Math.round(bitmap.height*ratio));
      canvas.getContext('2d').drawImage(bitmap,0,0,canvas.width,canvas.height);
      return canvas.toDataURL('image/png').split(',')[1];
    }finally{bitmap.close();}
  }
  async function savePhoto(remove){
    if(!can('catalog:create'))return;
    const id=$('photo-product').value;
    if(!photoTarget||photoTarget.id!==id){errorMsg('photo-message','Affichez la photo actuelle avant modification.',false);return;}
    const target=photoTarget;
    $('save-photo').disabled=true;$('remove-photo').disabled=true;
    try{
      const png=remove?null:await imagePng($('photo-file').files[0]);
      if($('photo-product').value!==id||photoTarget!==target)return;
      await api('catalog/products/'+id+'/photo','POST',{png,expected_revision:target.revision});
      $('photo-file').value='';photoCache.clear();await refresh();
      if($('photo-product').value===id){await loadPhoto();errorMsg('photo-message',remove?'Photo supprimée.':'Photo enregistrée.',true);}
    }catch(e){errorMsg('photo-message',e.message,false);}finally{$('save-photo').disabled=false;$('remove-photo').disabled=false;}
  }
  $('photo-form').addEventListener('submit',e=>{e.preventDefault();savePhoto(false);});
  $('remove-photo').addEventListener('click',()=>{if(confirm('Supprimer la photo de cette référence ?'))savePhoto(true);});
  function resetCount(){
    countTarget=null;$('save-count').disabled=true;$('count-baseline').textContent='Commencez un nouveau comptage.';
    $('count-form').reset();
  }
  $('count-product').addEventListener('change',resetCount);
  $('load-count').addEventListener('click',async()=>{
    resetCount();await refresh();
    const p=products.find(x=>String(x.id)===$('count-product').value);
    if(!p)return;
    countTarget={id:p.id,revision:p.stock_revision};
    text($('count-baseline'),'Stock théorique au début du comptage : '+p.stock+' '+p.unit);
    $('save-count').disabled=false;
  });
  async function loadInventory(){
    if(!can('stock:read'))return;
    const data=await api('inventory'),body=$('count-history');body.replaceChildren();
    for(const h of data.counts)row(body,[h.created_at.replace('T',' ').slice(0,19),h.sku,h.username,h.stock_before,h.counted,h.delta,h.reason]);
  }
  $('count-form').addEventListener('submit',async e=>{
    e.preventDefault();if(!countTarget||!can('stock:adjust'))return;
    const target=countTarget;
    $('save-count').disabled=true;
    try{
      const result=await api('catalog/products/'+target.id+'/inventory','POST',{counted:Number($('count-quantity').value),expected_revision:target.revision,reason:$('count-reason').value,request_id:requestId()});
      resetCount();await refresh();await loadInventory();
      errorMsg('count-message','Comptage enregistré. Écart : '+result.delta+'. Stock : '+result.stock_after,true);
    }catch(e){resetCount();errorMsg('count-message',e.message,false);}
  });
  function renderPriceSelect(){
    if(!can('prices:manage'))return;
    const select=$('price-product'), prev=select.value;
    select.replaceChildren();
    for(const p of products){
      const option=document.createElement('option'); option.value=p.id;
      text(option,p.sku+" — "+p.name+(p.variant?" — "+p.variant:""));select.append(option);
    }
    if(products.some(p=>String(p.id)===prev))select.value=prev;
    if(!priceTarget || String(priceTarget.id)!==select.value){
      $('save-prices').disabled=true;
      priceTarget=null;
      $('price-history').replaceChildren();
    }
  }
  async function loadPrices(){
    if(!can('prices:manage'))return;
    const id=$('price-product').value;
    clearPrices();
    if(!id)return;
    const loadId=priceLoadId;
    try{
      const data=await api('catalog/products/'+id+'/prices');
      if(loadId!==priceLoadId || !can('prices:manage') || $('price-product').value!==id)return;
      priceTarget=data.product;
      $('edit-price').value=priceTarget.price_fcfa;
      $('edit-cost').value=priceTarget.cost_fcfa;
      for(const h of data.history){
        const amount=v=>v===null?'—':fcfa(v);
        row($('price-history'),[h.created_at.replace('T',' ').slice(0,19),h.username||'Initialisation',amount(h.old_cost_fcfa),amount(h.new_cost_fcfa),amount(h.old_price_fcfa),amount(h.new_price_fcfa),h.reason]);
      }
      $('save-prices').disabled=false;
    } catch(e){if(loadId===priceLoadId)errorMsg('price-message',e.message,false);}
  }
  $('price-product').addEventListener('change',loadPrices);
  $('reload-prices').addEventListener('click',loadPrices);
  $('price-form').addEventListener('submit',async e=>{
    e.preventDefault();
    if(!can('prices:manage')||!priceTarget)return;
    const target=priceTarget, id=String(target.id);
    if($('price-product').value!==id)return;
    $('save-prices').disabled=true;
    const price_fcfa=Number($('edit-price').value),cost_fcfa=Number($('edit-cost').value),reason=$('price-reason').value;
    try{
      await api('catalog/products/'+id+'/prices','POST',{price_fcfa,cost_fcfa,reason,expected_revision:target.price_revision});
      await refresh();
      if(can('prices:manage')&&$('price-product').value===id){await loadPrices();errorMsg('price-message','Tarifs enregistrés et historisés.',true);}
    }catch(err){
      if(can('prices:manage')&&$('price-product').value===id){errorMsg('price-message',err.message,false);$('save-prices').disabled=false;}
    }
  });
  function renderStock() {
    const body=$('stock-table-body');body.replaceChildren();
    const select=$('adjust-product'),prev=select.value;select.replaceChildren();
    for (const p of products){
      row(body,[p.sku,p.name,p.stock,p.warning_stock]);
      const op=document.createElement('option');op.value=p.id;text(op,`${p.sku} — ${p.name}`);select.appendChild(op);
    }
    if(products.some(p=>String(p.id)===prev))select.value=prev;
  }
  function renderAdjustments() {
    const parent=$('adjustments-body');parent.replaceChildren();
    for (const a of adjustments)row(parent,[a.created_at.replace('T',' ').slice(0,19),a.name,a.delta>0?'+'+a.delta:a.delta,a.stock_before,a.stock_after,a.reason]);
  }
  function updateTotal() {
    const p = products.find(p => String(p.id) === $('product').value);
    text($('calculated-total'), p ? 'Total : ' + fcfa(p.price_fcfa * Number($('quantity').value || 0)) : 'Total : —');
  }
  function renderSales(sales) {
    const el = $('sales-body'); el.replaceChildren();
    if (!sales.length) {
      const tr = document.createElement('tr'); const td = document.createElement('td'); td.colSpan = 5; text(td, 'Aucune vente de test'); tr.appendChild(td); el.appendChild(tr); return;
    }
    for (const s of sales) {
      const tr = document.createElement('tr');
      const values = ['V-' + String(s.id).padStart(6,'0'), s.product_name, s.quantity, fcfa(s.total_fcfa), s.created_at.replace('T',' ').slice(0,19)];
      values.forEach(v => { const td = document.createElement('td'); text(td,v); tr.appendChild(td); });
      el.appendChild(tr);
    }
  }
  async function refresh() {
    if (!token || isLoading || !me) return;
    isLoading=true;
    try {
      const requests=[api('products'), can('sales:read')?api('sales'):Promise.resolve({sales:[]}),
        can('finance:read')?api('stats'):Promise.resolve({stats:null}),
        can('stock:read')?api('stock-adjustments'):Promise.resolve({adjustments:[]}),
        can('users:read')?api('users'):Promise.resolve({users:[]}),
        can('audit:read')?api('audit'):Promise.resolve({audit:[]})];
      const [p,s,st,adj,usr,aud]=await Promise.all(requests);
      products=p.products;adjustments=adj.adjustments;renderProducts();renderSales(s.sales);renderAdjustments();
      renderUsers(usr.users);renderAudit(aud.audit);
      await loadInventory();
      text($('metric-products'),products.length);
      text($('metric-warnings'),products.filter(p=>p.stock<=p.warning_stock).length);
      if(st.stats){text($('metric-sales'),st.stats.sales);text($('metric-revenue'),fcfa(st.stats.revenue_fcfa));}
      text($('last-refresh'),'Actualisé à '+new Date().toLocaleTimeString('fr-FR'));
      text($('server-pill'),'● Serveur connecté');$('server-pill').className='pill live';
    } catch (e) {
      text($('server-pill'),'● Serveur indisponible');$('server-pill').className='pill off';
      errorMsg('sale-message',e.message,false);
    } finally {isLoading=false;}
  }
  $('login-form').addEventListener('submit',async e=>{
    e.preventDefault(); const btn = e.currentTarget.querySelector('button'); btn.disabled=true;
    try {
      const result = await api('auth/login','POST',{username:$('username').value.trim().toLowerCase(),password:$('password').value});
      token=result.token; sessionStorage.setItem('ouatt_j04c_token',token);
      await loadMe(); displayApp(); await refresh();
    } catch(err) { errorMsg('login-message',err.message,false); }
    finally { btn.disabled=false; }
  });
  $('sale-form').addEventListener('submit',async e=>{
    e.preventDefault(); const btn=e.currentTarget.querySelector('button');
    const product_id=Number($('product').value), quantity=Number($('quantity').value);
    if (!Number.isInteger(product_id)||!Number.isInteger(quantity)||quantity<1||quantity>1000) { errorMsg('sale-message','Choisissez un article et une quantité valide.',false); return; }
    const request_id = requestId(); // crypto.getRandomValues fonctionne aussi en LAN HTTP
    btn.disabled=true;
    try {
      const selected=products.find(p=>p.id===product_id);
      if(!selected)throw new Error('Article indisponible.');
      const res=await api('sales','POST',{product_id,quantity,request_id,expected_price_fcfa:selected.price_fcfa});
      errorMsg('sale-message',`Vente de test ${res.receipt} enregistrée • ${fcfa(res.total_fcfa)} • Stock restant : ${res.stock_now}`,true);
      await refresh();
    } catch(err) { errorMsg('sale-message',err.message,false); await refresh(); }
    finally { btn.disabled=false; }
  });
  document.querySelectorAll('.nav-item').forEach(button=>button.addEventListener('click',()=>{
    const which=button.dataset.view;
    document.querySelectorAll('.nav-item').forEach(b=>b.classList.toggle('active',b===button));
    ['dashboard','catalogue','stock','users'].forEach(id=>$('view-'+id).classList.toggle('hidden',id!==which));
  }));
  $('catalogue-search').addEventListener('input',renderCatalog);
  $('reload-catalogue').addEventListener('click',refresh);
  $('reload-stock').addEventListener('click',refresh);
  $('create-product-form').addEventListener('submit',async e=>{
    e.preventDefault();const button=e.currentTarget.querySelector('button');button.disabled=true;
    const val=id=>Number($(id).value);
    try{
      const data={sku:$('new-sku').value,name:$('new-name').value,category:$('new-category').value,unit:$('new-unit').value,variant:$('new-variant').value,barcode:$('new-barcode').value,
        price_fcfa:val('new-price'),cost_fcfa:val('new-cost'),stock:val('new-stock'),warning_stock:val('new-warning')};
      if(!['price_fcfa','cost_fcfa','stock','warning_stock'].every(k=>Number.isSafeInteger(data[k]))) throw new Error('Montants et quantités invalides.');
      const result=await api('catalog/products','POST',data);
      errorMsg('product-message','Produit test '+result.sku+' ajouté.',true);
      e.currentTarget.reset();await refresh();
    }catch(err){errorMsg('product-message',err.message,false);}finally{button.disabled=false;}
  });
  $('adjust-stock-form').addEventListener('submit',async e=>{
    e.preventDefault();const button=e.currentTarget.querySelector('button');button.disabled=true;
    try{
      const id=Number($('adjust-product').value),delta=Number($('adjust-delta').value),reason=$('adjust-reason').value;
      if(!Number.isSafeInteger(id)||!Number.isSafeInteger(delta)||delta===0)throw new Error('Variation invalide.');
      const result=await api('catalog/products/'+id+'/adjust-stock','POST',{delta,reason,request_id:requestId()});
      errorMsg('stock-message','Mouvement test enregistré. Stock final : '+result.stock_after,true);
      e.currentTarget.reset();await refresh();
    }catch(err){errorMsg('stock-message',err.message,false);}finally{button.disabled=false;}
  });
  $('create-user-form').addEventListener('submit',async e=>{
    e.preventDefault();const button=e.currentTarget.querySelector('button');button.disabled=true;
    try {
      const payload={username:$('new-username').value,display_name:$('new-display-name').value,
        role:$('new-role').value,password:$('new-password').value};
      const created=await api('users','POST',payload);
      e.currentTarget.reset();
      await refresh();errorMsg('user-message','Compte '+created.username+' créé. Communiquez son mot de passe par canal sécurisé.',true);
    }catch(err){errorMsg('user-message',err.message,false)}finally{button.disabled=false}
  });
  $('product').addEventListener('change', updateTotal);
  $('quantity').addEventListener('input', updateTotal);
  $('refresh').addEventListener('click', refresh);
  $('logout').addEventListener('click',()=>logout(true));
  if (token) {
    loadMe().then(()=>{displayApp();refresh()}).catch(()=>logout(false));
  } else displayLogin();
  setInterval(()=>{ if(token) refresh(); },12000);
})();