import {brandMark, pictogram, compactNavIcon} from '/static/identity-art.mjs?v=8';

const app = document.querySelector('#app');
const dialog = document.querySelector('#source-dialog');
const message = document.querySelector('#message');
const labels = {identity:'Identificación',year:'Año gravable',account:'Número completo de cuenta',currency:'Moneda',date:'Fecha de corte',ownership:'Titularidad',concept:'Concepto',issuer_nit:'NIT de la entidad de la cuenta',balance:'Saldo de la cuenta'};
const employmentTaxLabels={gross:'Total de ingresos brutos',health:'Aportes obligatorios de salud',pension:'Aportes obligatorios de pensión'};
const employmentLabels={identity:'Identificación',year:'Año gravable',issuer_nit:'NIT del empleador',wages:'Pagos por salarios',withholding:'Retención en la fuente',...employmentTaxLabels};
const employmentKinds=['employment_first','employment_second'];
const receiptKind='filing_receipt';
const kinds = {draft:'Anexo al borrador',bank:'Certificado bancario',employment_first:'Certificado del primer empleo',
  employment_second:'Certificado del segundo empleo',filing_receipt:'Constancia que guardaste'};
const contextKinds = {note:'Nota de contexto',request:'Solicitud de información (no enviada)',proposal:'Propuesta para revisión profesional',response:'Respuesta a una aclaración'};
const reviewKinds={comment:'Observación de la persona revisora',request:'Solicitud de aclaración',conclusion:'Revisión acotada registrada',followup:'Seguimiento de aclaración cerrado'};
const humanLabels={no_iniciada:'No iniciada',observaciones_registradas:'Observaciones registradas',requiere_aclaracion:'Requiere aclaración',aclaracion_respondida:'Aclaración respondida · pendiente de revisión',revision_acotada_registrada:'Revisión acotada registrada',solo_registros_anteriores:'Sin revisión vigente'};
const humanLabel=()=>humanLabels[snap?.human_review]??'No iniciada';
const isOwner=()=>snap?.role!=='reviewer';
const esc = value => String(value ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = value => {
  if(value === null || value === undefined) return 'Sin dato';
  const n = BigInt(value), a = n < 0n ? -n : n;
  return (n<0n?'−':'')+'$ '+(a/100n).toLocaleString('es-CO')+(a%100n?','+(a%100n).toString().padStart(2,'0'):'');
};
let session = {user:null,csrf:null}, snap = null, cases = [], renderId = 0, toastTimer, returnFocus, refreshing=false;
let isaChat=null;
const reauth=document.querySelector('#reauth-dialog'), submissions=new WeakMap();
const dirtyForm=()=>app.querySelector('form[data-dirty="yes"],form[data-pending="yes"]:not([data-form="guide-question"])');
let pausedUser=null;
let renderedRoute=location.hash,pendingNavigation=null,restoreHash=false;
function askNavigation(destination,button){
  pendingNavigation=destination;returnFocus=button;
  dialog.innerHTML='<h2 id="source-title">Tienes cambios sin guardar.</h2><p>Tu texto o selección de archivo sigue en esta vista. Puedes quedarte para guardarlo o descartarlo y continuar. Lo que ya guardaste en el servidor no se pierde.</p><div class="mvp-actions"><button class="button secondary" data-close>Quedarme para guardar</button><button class="button primary lime" data-leave-unsaved>Descartar cambios y continuar</button></div>';
  dialog.showModal();dialog.querySelector('[data-close]').focus();
}
function pauseSession(){
  if(!session.user||reauth.open)return;
  pausedUser=session.user;session.csrf=null;
  isaChat=null;
  closeIsa();
  for(const selector of ['.isa-thread','.isa-status','.isa-suggestions']){
    const element=app.querySelector(selector);
    if(element)element.textContent='';
  }
  const goal=app.querySelector('#isa-goal');
  if(goal)goal.value='preparar';
  if(dialog.open)dialog.close();
  app.inert=true;
  reauth.innerHTML=`<h2 id="reauth-title">Tu sesión venció o se cerró.</h2><p>Lo guardado sigue en el servidor. Conservamos los cambios sin guardar y el archivo seleccionado en esta pestaña; no actualices ni cierres la página todavía.</p><form class="mvp-form"><label>Cuenta<input name="email" value="${esc(pausedUser.email)}" readonly autocomplete="username"></label><label>Contraseña<input name="password" type="password" required minlength="12" maxlength="128" autocomplete="current-password"></label><button class="button primary lime">Iniciar sesión y continuar</button></form><button class="mvp-link quiet-button" data-discard-session>Descartar cambios sin guardar y salir</button>`;
  reauth.showModal();reauth.querySelector('[name=password]').focus();
}
reauth.addEventListener('cancel',event=>event.preventDefault());
reauth.addEventListener('close',()=>{reauth.innerHTML='';});
reauth.addEventListener('click',event=>{
  if(event.target.closest('[data-discard-session]')){
    app.inert=false;reauth.close();pausedUser=null;session={user:null,csrf:null};snap=null;cases=[];location.hash='/login';render();
  }
});
reauth.addEventListener('submit',async event=>{
  event.preventDefault();const form=event.target,button=form.querySelector('button');if(button.disabled)return;
  button.disabled=true;
  try{
    const next=await api('/api/auth/login',{email:pausedUser.email,password:new FormData(form).get('password')});
    session=next;pausedUser=null;app.inert=false;reauth.close();authChannel?.postMessage('changed');
    await refreshEvidence();toast('Sesión restablecida. Revisa y vuelve a guardar los cambios pendientes.');
  }catch(error){formError(form,error);}finally{button.disabled=false;}
});
async function refreshEvidence(){
  if(!snap||!session.user||reauth.open)return;
  const caseId=snap.case.id,revision=snap.revision,route=location.hash;
  let next;
  try{next=await api('/api/cases/'+caseId);}catch(error){
    if(error.status===404||error.status===403){clearPrivateView();toast('Este caso ya no está disponible para tu cuenta. El acceso pudo haberse revocado.');await render(false);return;}
    throw error;
  }
  if(!snap||snap.case.id!==caseId||route!==location.hash)return;
  const annualChanged=annualStamp(next.annual)!==annualStamp(snap.annual);
  if(next.revision===revision&&next.review_revision===snap.review_revision&&!annualChanged){
    if(!dirtyForm()&&(next.prepared!==snap.prepared||next.notes.length!==snap.notes.length||JSON.stringify(next.reviews)!==JSON.stringify(snap.reviews)||JSON.stringify(next.access)!==JSON.stringify(snap.access)))await render(false);
    return;
  }
  if(dirtyForm()){
    if(dialog.open)dialog.close();
    closeIsa();
    if(isaChat)isaChat={...isaChat,stamp:'',turns:[]};
    app.querySelectorAll('.mvp-comparison,.mvp-exogena-comparison,.mvp-readiness,.mvp-hero,.mvp-stage-strip,.mvp-review-history,.annual-result,.isa-launch,[data-isa-open]').forEach(el=>el.hidden=true);
    app.querySelectorAll('.mvp-context-list li').forEach(el=>{
      if(!el.querySelector('[data-stale-context]')){
        const label=document.createElement('strong');label.dataset.staleContext='yes';label.textContent='Evidencia anterior: revisar vigencia';el.prepend(label);
      }
    });
    if(!document.querySelector('#evidence-changed')){
      const notice=document.createElement('div');notice.id='evidence-changed';notice.className='mvp-notice';notice.setAttribute('role','alert');
      notice.innerHTML='<strong>La evidencia o el contexto cambió en otra ventana.</strong>Ocultamos las conclusiones anteriores. Tus cambios siguen aquí, pero no se han guardado. Actualiza antes de confirmar, preparar o registrar una revisión.<div class="mvp-actions"><button class="button secondary" data-action="refresh-evidence">Revisar la evidencia actual</button></div>';
      app.querySelector('main').prepend(notice);
    }
  }else await render(false);
}
const authChannel=typeof BroadcastChannel==='undefined'?null:new BroadcastChannel('renta-clara-auth-v1');
async function refreshSession(){
  if(refreshing)return;refreshing=true;
  try{
    const next=await api('/api/auth/session');
    if(!next.user&&session.user){pauseSession();return;}
    if(next.user?.id!==session.user?.id){
      app.inert=false;if(reauth.open)reauth.close();pausedUser=null;
      reauth.innerHTML='';dialog.innerHTML='';
      ++renderId;session=next;snap=null;cases=[];
      if(dialog.open)dialog.close();
      app.innerHTML='<main><p>Actualizando tu sesión…</p></main>';
      await render(false);
    }else {session=next;await refreshEvidence();}
  }catch{ /* Keep user-entered context on temporary connectivity failure. */ }
  finally{refreshing=false;}
}
if(authChannel)authChannel.onmessage=()=>refreshSession();
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')refreshSession();});
setInterval(refreshSession,60000);
const path = () => location.hash.slice(1).split('/').filter(Boolean);
const href = (page='inicio') => '#/caso/'+snap.case.id+'/'+page;
const action = (label,url,cls='lime') => `<a class="button ${cls}" href="${esc(url)}">${esc(label)} <span aria-hidden="true">→</span></a>`;
const heading = (title,description,art='review') => `<div class="mvp-page-heading"><div><div class="mvp-top-label">${esc(snap?.case.label ?? 'Tu espacio privado')}${snap?' · Año '+esc(snap.case.year):''}</div><h1 tabindex="-1">${title}</h1><p>${description}</p></div><div class="mvp-heading-art">${pictogram(art)}</div></div>`;

async function api(url,data){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),60000);
  const requestToken=session.csrf;
  let response;
  try{response = await fetch(url,{signal:controller.signal,credentials:'same-origin',method:data===undefined?'GET':'POST',headers:data===undefined?{}:{'Content-Type':'application/json','X-CSRF-Token':session.csrf??''},body:data===undefined?undefined:JSON.stringify(data)});}
  catch{throw new Error(data===undefined?'No hay conexión. Intenta de nuevo cuando el servidor esté disponible.':'Se interrumpió la conexión y no pudimos confirmar el resultado. Conserva estos datos y vuelve a intentar; el mismo envío no se guardará dos veces.');}
  finally{clearTimeout(timer);}
  let result;
  try{result=await response.json();}
  catch{throw new Error('La respuesta se interrumpió. Revisa la conexión y vuelve a intentar el mismo envío; no duplicará lo guardado.');}
  if(response.status===401&&session.csrf===requestToken)pauseSession();
  if(!response.ok){const error=new Error(result.error || 'No pudimos completar la operación.');error.status=response.status;throw error;}
  return result;
}
function submitOnce(form,url,payload){
  const fingerprint=JSON.stringify(payload),previous=submissions.get(form);
  const operation=previous?.fingerprint===fingerprint?previous.operation:crypto.randomUUID().replaceAll('-','');
  submissions.set(form,{fingerprint,operation});
  return api(url,{...payload,operation_id:operation});
}
function toast(text){message.textContent=text;message.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>message.hidden=true,6500);}
function formError(form,error){let el=form.querySelector('.mvp-error');if(!el){el=document.createElement('p');el.className='mvp-error';el.setAttribute('role','alert');form.prepend(el);}el.textContent=error.message;el.scrollIntoView({block:'nearest'});}
function clearPrivateView(){
  if(dialog.open)dialog.close();dialog.innerHTML='';snap=null;isaChat=null;signDraft=null;
  app.innerHTML='<main><p>Actualizando el acceso a tu espacio…</p></main>';location.hash='/casos';
}

const aboutVersion=()=>`<footer class="mvp-about"><p>Versión de desarrollo en ${location.protocol==='https:'?'modo protegido':'un servidor local'} · Sin conexión con la DIAN · Todavía no está lista para información tributaria real.</p><a class="mvp-link" href="/demo/#/inicio" target="_blank" rel="noopener">Demo ilustrado ↗</a></footer>`;

function auth(){
  snap = null;
  const route = path()[0] || 'login', isRegister=route==='register', forgot=route==='forgot', reset=route==='reset';
  const protectedMode = location.protocol === 'https:';
  if (protectedMode && (forgot || reset)) {
    return `<main id="main-content" class="auth-layout"><section class="mvp-card"><h2>Recupera tu acceso</h2><p>Pide a quien administra el volumen que restablezca tu contraseña desde el equipo local.</p><a class="mvp-link" href="#/login">Volver a iniciar sesión</a></section></main>`;
  }
  const title = isRegister?'Crea tu espacio privado':forgot?'Recupera tu acceso':reset?'Elige una contraseña nueva':'Qué bueno tenerte aquí.';
  return `<main id="main-content" class="auth-layout"><section class="auth-intro"><a class="brand" href="#/login">${brandMark}<span>Renta Clara<small class="brand-caption">Tu renta, con contexto</small></span></a><h1>Las cifras tienen una historia.</h1><p>Reúne tus soportes, comprende las diferencias y prepara el contexto para tu contador.</p><div class="auth-art">${pictogram('folder')}</div><div class="mvp-notice"><strong>Versión de desarrollo${protectedMode?' · modo protegido':''}</strong>Los casos y archivos se guardan en este servidor local. Todavía no está lista para un piloto con información tributaria real.</div><a class="mvp-link" href="/demo/#/inicio" target="_blank" rel="noopener">Explorar el demo ilustrado ↗</a></section><section class="mvp-card"><h2>${title}</h2><p class="mvp-plain-summary">${forgot?'No hay proveedor de correo conectado. El enlace se entrega al operador en el buzón privado local; no se envía por correo.':reset?'El token vence a los 30 minutos y solo se puede usar una vez. Recuperar la cuenta cierra todas sus sesiones.':isRegister?'Tus casos y soportes quedan en tu cuenta, separados de los de otras personas.':'Entra para continuar con tus casos.'}</p><form class="mvp-form" data-form="${reset?'reset':forgot?'forgot':isRegister?'register':'login'}">
  ${!reset?'<label>Correo electrónico<input name="email" type="email" autocomplete="username" required maxlength="200"></label>':''}
  ${!forgot?`<label>${reset?'Nueva contraseña':'Contraseña'}<input name="password" type="password" autocomplete="${isRegister||reset?'new-password':'current-password'}" required minlength="12" maxlength="128"><small>Mínimo 12 caracteres. Usa una contraseña distinta de las de otros servicios.</small></label>`:''}
  ${reset?`<label>Token de recuperación<input name="token" value="${esc(path()[1]||'')}" required autocomplete="off"></label>`:''}
  <button class="button primary lime" type="submit">${isRegister?'Crear cuenta':forgot?'Solicitar recuperación':reset?'Guardar nueva contraseña':'Iniciar sesión'}</button></form><div class="mvp-actions">${isRegister||forgot||reset?'<a class="mvp-link" href="#/login">Volver a iniciar sesión</a>':'<a class="mvp-link" href="#/register">Crear cuenta</a><a class="mvp-link" href="#/forgot">Olvidé mi contraseña</a>'}</div>${forgot?'<details class="mvp-audit"><summary>Cómo funciona en desarrollo</summary><p>El operador local encuentra el token en <code>var/renta-clara/mail-development</code>. Nunca se publica en la app. <a class="mvp-link" href="#/reset">Ingresar token recibido</a></p></details>':''}</section></main>`;
}

function shell(content, section='cases'){
  const nav = snap?.annual?[['mi-anio','Mi año','home'],['documentos','Soportes','file'],['revisar','Revisar banco','review']]:
    snap?[['inicio','Resumen','home'],['revisar','Por revisar','review'],['documentos','Soportes','file'],['resumen','Resultado','result']]:[['cases','Mis casos','folder']];
  const navURL = page => snap?href(page):'#/casos';
  return `<div class="app-shell"><aside class="sidebar"><a class="brand" href="#/casos">${brandMark}<span>Renta Clara<small class="brand-caption">Tu renta, con contexto</small></span></a><div class="workspace-label">${snap?'Tu revisión':'Tu espacio'} <span>${esc(snap?.case.year??'Privado')}</span></div><nav class="nav-links" aria-label="Navegación principal">${nav.map(([key,name,art])=>`<a href="${navURL(key)}" class="${key===section?'active':''}" ${key===section?'aria-current="page"':''}>${pictogram(art)}${name}</a>`).join('')}</nav><div class="sidebar-bottom">${snap?`<div class="human-mini">${pictogram('reviewer')}<div>Revisión humana<strong>${humanLabel()}</strong></div></div><a class="mvp-link" href="#/casos">Cambiar de caso</a>`:''}</div></aside><div class="workspace"><header class="topbar"><a class="mobile-brand" href="#/casos">${brandMark}Renta Clara</a><span class="breadcrumb">Mi espacio <span>/</span> ${snap?esc(snap.case.year):'Mis casos'}</span><div class="topbar-right"><span class="session-email">${esc(session.user.email)}</span><button class="quiet-button" data-action="logout">Salir</button></div></header><main id="main-content" class="page">${content}${aboutVersion()}</main></div><nav class="mobile-nav" aria-label="Navegación móvil">${nav.map(([key,name,art])=>`<a href="${navURL(key)}" class="${key===section?'active':''}" ${key===section?'aria-current="page"':''}>${compactNavIcon(art==='folder'?'home':art)}${name}</a>`).join('')}</nav></div>`;
}

function caseList(){
  const owned=cases.filter(c=>c.role!=='reviewer'),shared=cases.filter(c=>c.role==='reviewer');
  const rows=list=>list.map(c=>`<a href="#/caso/${c.id}/${caseHome(c)}"><div><strong>${esc(c.label)}</strong><small>Año ${esc(c.year)} · Identificación ${esc(c.identity)}</small><span class="mvp-role">${c.role==='reviewer'?'Acceso como persona revisora':'Titular del caso'}</span></div><span aria-hidden="true">→</span></a>`).join('');
  return shell(`${heading('Tu espacio, organizado.','Un caso por persona y año. Tus casos y los que te comparten se mantienen separados.','folder')}<div class="mvp-grid"><section class="mvp-card"><h2>Mis casos</h2><p>Solo tú puedes preparar y administrar estos casos.</p><div class="mvp-case-list">${owned.length?rows(owned):'<p class="mvp-plain-summary">Todavía no tienes casos propios. Puedes crear el primero.</p>'}</div>${shared.length?`<h2 class="mvp-shared-heading">Compartidos conmigo</h2><p>Consulta las fuentes y registra una revisión, sin cambiar cifras ni documentos.</p><div class="mvp-case-list">${rows(shared)}</div>`:''}</section><section class="mvp-card"><h2>Crear un caso</h2><form class="mvp-form" data-form="case"><label>Nombre del caso (opcional)<input name="label" maxlength="100" placeholder="Mi revisión de 2025"></label><label>Identificación del titular<input name="identity" inputmode="numeric" pattern="[0-9.]{5,26}" required placeholder="Número completo, con o sin puntos"></label><label>Año gravable<input name="year" inputmode="numeric" pattern="20[0-9]{2}" required placeholder="2025"></label><label>Qué quieres hacer<select name="workflow"><option value="exogena">Entender mi año y preparar mi borrador</option><option value="draft">Anexo del borrador y certificado bancario</option></select></label><button class="button primary lime">Crear caso privado</button></form><details class="mvp-audit"><summary>Datos para una prueba con archivos sintéticos</summary><p>Identificación <strong>1000000001</strong>, año <strong>2025</strong>. Los archivos de muestra usan estos mismos datos.</p><div class="annual-secondary"><a class="mvp-link" href="/samples/exogena-mi-anio-sintetica.xlsx" download>Excel de ejemplo</a><a class="mvp-link" href="/samples/empleo-1-sintetico.pdf" download>Certificado 1</a><a class="mvp-link" href="/samples/empleo-2-sintetico.pdf" download>Certificado 2</a></div></details></section></div>`);
}

const caseHome=c=>c.role!=='reviewer'&&c.year==='2025'&&c.workflow==='exogena'?'mi-anio':'inicio';
const annualStamp=annual=>JSON.stringify(annual?[annual.profile,annual.certificates.map(d=>[d.id,d.revision_id]),annual.tax_revision??0,annual.receipt?.id??null]:null);

const isaGoals={
  preparar:['La quiero preparar yo','¿Qué me falta para preparar mi declaración?'],
  contador:['La revisaré con mi contador','¿Qué me falta para compartir el avance?'],
  dian:['Tengo información de la DIAN','¿Cómo reviso la exógena o la declaración sugerida?'],
};
const isaQuestions={
  resultado:'¿Cómo se calculó mi saldo estimado?',
  retenciones:'¿De dónde salen mis retenciones?',
};
const isaSignStarters=['¿Qué cifras compara este paso del borrador?','¿Cómo reviso las retenciones del borrador?'];
const isaStarters=[
  ['¿Qué es la Exógena?','¿Qué me falta para avanzar?'],
  ['¿Qué muestran mis certificados de trabajo?','¿Qué me falta por confirmar?'],
  ['¿Me toca declarar?','¿Qué datos me falta revisar?'],
  [isaQuestions.resultado,'¿Me toca declarar?'],
];
const isaFollowups={
  resultado:[isaQuestions.retenciones,'¿Me toca declarar?'],
  retenciones:[isaQuestions.resultado,'¿Qué muestran mis certificados de trabajo?'],
  empleadores:[isaQuestions.retenciones,'¿Me toca declarar?'],
  obligacion:['¿Qué datos me falta revisar?',isaQuestions.resultado],
  exogena:['¿Qué me falta para avanzar?','¿Qué muestra el saldo de mi cuenta bancaria?'],
  pendientes:['¿Me toca declarar?','¿Qué es la Exógena?'],
  banco:['¿Qué es la Exógena?',isaQuestions.retenciones],
};

function syncIsa(){
  if(!session.user||!snap?.annual||!isOwner()){isaChat=null;return null;}
  const key=session.user.id+':'+snap.case.id;
  const stamp=JSON.stringify([snap.revision,annualStamp(snap.annual)]);
  if(isaChat?.key!==key)isaChat={key,stamp,goal:'preparar',turns:[]};
  else if(isaChat.stamp!==stamp)isaChat={...isaChat,stamp,turns:[]};
  return isaChat;
}

function isaExplain(topic,label){
  return `<button type="button" class="mvp-link quiet-button isa-explain" data-isa-focus="${topic}" aria-haspopup="dialog" aria-label="Explícame esta cifra, ${esc(label)}">Explícame esta cifra</button>`;
}

function isaNext(next){
  if(!next)return '';
  const label=esc(next.label);
  switch(next.action){
    case 'task': return `<button type="button" class="mvp-link quiet-button" data-isa-task>${label}</button>`;
    case 'certificate': return employmentKinds.includes(next.kind)
      ? `<a class="mvp-link" href="${href('mi-anio/editar/'+next.kind)}" data-isa-task-route>${label}</a>` : '';
    case 'package': return `<a class="mvp-link" href="/api/cases/${snap.case.id}/annual-package" download>${label}</a>`;
    case 'assessment': return location.hash===href('mi-anio/calculo')
      ? '<button type="button" class="mvp-link quiet-button" data-isa-task>Ir al paso actual</button>'
      : `<a class="mvp-link" href="${href('mi-anio/calculo')}">${label}</a>`;
    case 'documents': return `<a class="mvp-link" href="${href('documentos/exogena')}">${label}</a>`;
    case 'dian': return `<a class="mvp-link" href="${annualDian}como-hacer-su-declaracion/" target="_blank" rel="noopener noreferrer">${label}</a>`;
    default: return '';
  }
}

const isaStateLabels={
  confirmado:'Confirmado',
  recibido:'Recibido/Reportado',
  pendiente:'Pendiente',
  por_aclarar:'Por aclarar',
  fuera_de_alcance:'Requiere revisión',
};

function isaFactsMarkup(facts){
  if(!Array.isArray(facts)||!facts.length)return '';
  return `<ul class="isa-case-facts" aria-label="Lo confirmado y lo pendiente en tu caso">${facts.map(fact=>{
    const state=Object.hasOwn(isaStateLabels,fact?.state)?fact.state:'pendiente';
    return `<li class="isa-case-fact isa-state-${state}">
      <div class="isa-case-fact-top"><strong>${esc(fact.label||'')}</strong><span class="isa-badge">${esc(isaStateLabels[state])}</span></div>
      <p>${esc(fact.value||'')}</p>${fact.source?`<small>${esc(fact.source)}</small>`:''}
    </li>`;
  }).join('')}</ul>`;
}

function isaGuidanceMarkup(guidance,text){
  if(!guidance||!Array.isArray(guidance.sources))return '';
  const links=guidance.sources.filter(src=>typeof src?.url==='string'&&src.url.startsWith('https://'));
  return `<section class="isa-guidance" aria-label="Referencia DIAN">
    <small class="isa-guidance-meta">Referencia DIAN${guidance.scope?' · '+esc(guidance.scope):''}${guidance.reviewed_on?' · Revisado '+esc(guidance.reviewed_on):''}</small>
    <p class="isa-guidance-title"><strong>${esc(guidance.title||'')}</strong></p>
    ${guidance.summary&&!text.startsWith(guidance.summary)?`<p class="isa-guidance-summary">${esc(guidance.summary)}</p>`:''}
    ${links.length?`<ul class="isa-guidance-sources">${links.map(src=>
      `<li><a class="mvp-link" href="${esc(src.url)}" target="_blank" rel="noopener noreferrer">${esc(src.title||'DIAN')} · ${esc(src.section||'Sección')}</a></li>`
    ).join('')}</ul>`:''}
  </section>`;
}

function isaReply(question,result){
  const citedUrls=new Set((result.guidance?.sources||[]).map(src=>src.url));
  const extraReference=result.reference&&!citedUrls.has(result.reference)&&result.reference.startsWith('https://');
  return `<p class="isa-question">${esc(question)}</p>
    <div class="isa-answer">
      <small class="isa-mode">${result.local_ai?'Isa · IA local':'Isa · Guía del caso'}</small>
      ${result.orientation?`<p>${esc(result.orientation)}</p>`:''}
      <p>${esc(result.text)}</p>${result.amount!=null?`<strong class="isa-amount">${money(result.amount)}</strong>`:''}
      ${result.breakdown?`<dl class="isa-facts">${result.breakdown.map(({label,amount})=>
        `<div><dt>${esc(label)}</dt><dd>${money(amount)}</dd></div>`).join('')}</dl>`:''}
      <div class="annual-sources isa-sources">${(result.sources||[]).map((source,i)=>
        `<button type="button" class="mvp-link quiet-button" data-source="${source.id}" data-key="${source.key}" data-page="${source.page}">${esc(source.label||'Empleo '+(i+1))} · página ${source.page}${source.amount!=null?' · '+money(source.amount):''}</button>`).join('')}
        ${result.spreadsheet?`<a class="mvp-link" href="/api/exogena/${result.spreadsheet.id}/file" download>${esc(result.spreadsheet.cell)} · Excel</a>`:''}
        ${(result.reports||[]).map(row=>`<a class="mvp-link" href="/api/exogena/${row.id}/file" download>${esc(row.name)} · ${esc(row.cell)}${row.amount!=null?' · '+money(row.amount):''}</a>`).join('')}
      </div>
      ${isaGuidanceMarkup(result.guidance,result.text)}
      ${isaFactsMarkup(result.facts?.slice(0,1))}
      ${result.facts?.length>1?`<details class="isa-more-facts annual-disclosure"><summary>Más datos del caso (${result.facts.length-1})</summary>${isaFactsMarkup(result.facts.slice(1))}</details>`:''}
      ${result.handoff?`<div class="isa-handoff"><p><strong>Para conversar con tu contador</strong></p>
        <p>${esc(result.handoff.status)}</p><p>${esc(result.handoff.question)}</p>
        <button type="button" class="mvp-link quiet-button" data-isa-copy="${esc(result.handoff.question)}">Copiar pregunta</button></div>`:''}
      <div class="isa-links">${isaNext(result.next)}
        ${extraReference?`<a class="mvp-link" href="${esc(result.reference)}" target="_blank" rel="noopener noreferrer">Ver referencia de la DIAN</a>`:''}</div>
    </div>`;
}

function isaSuggestions(stage,goal,topic,simplified=false,followup=null,hasGuidance=false,signPage=false){
  let questions=signPage?isaSignStarters:isaFollowups[topic]??(goal==='preparar'?isaStarters[stage]:[isaGoals[goal][1],isaStarters[stage][0]]);
  const canSimplify=!simplified&&(['resultado','retenciones','empleadores','banco','exogena'].includes(topic)||hasGuidance);
  if(canSimplify){
    questions=[questions[0],'Explícamelo más fácil'];
  }
  if(!signPage&&typeof followup==='string'&&followup.trim()){
    const clean=followup.trim();
    const tail=questions.filter(item=>item!==clean);
    questions=canSimplify
      ?[clean,'Explícamelo más fácil']
      :[clean,...tail].slice(0,2);
  }
  return questions.map(question=>`<button class="isa-suggestion" type="button" data-isa-question="${esc(question)}">${esc(question)}</button>`).join('');
}

const isaOpenButton=(variant='desktop')=>`<button class="button secondary isa-open-${variant}" type="button" data-isa-open aria-haspopup="dialog">Hablar con Isa</button>`;

function isaLauncher(){
  return `<section class="annual-guide isa-launch" aria-label="Isa">
    <div class="isa-heading"><span class="isa-avatar" aria-hidden="true">I</span><h2>Isa</h2></div>
    <p>Elige una pregunta sobre este paso o escribe la tuya.</p>${isaOpenButton()}</section>`;
}

function isaPanel(stage,signPage=false){
  const {goal='preparar',turns=[]}=isaChat??{};
  return `<dialog id="isa-dialog" class="isa-dialog" aria-labelledby="isa-title" data-stage="${stage}"${signPage?' data-sign-page':''}>
    <header class="isa-header">
      <div class="isa-heading"><span class="isa-avatar" aria-hidden="true">I</span>
        <div><h2 id="isa-title">Isa</h2><span>Tu guía en Renta Clara</span></div></div>
      <button class="mvp-link quiet-button isa-close" type="button" data-isa-close autofocus>Cerrar</button>
    </header>
    <div class="isa-conversation">
      <p class="isa-intro"${turns.length?' hidden':''}>Hola, soy Isa. Te ayudo a entender de dónde salen tus cifras y qué revisar primero. Mis guías de la DIAN cubren temas del año gravable ${esc(snap.case.year)}.</p>
      <ol class="isa-thread" aria-label="Conversación con Isa">${turns.map(({question,result})=>`<li class="isa-turn">${isaReply(question,result)}</li>`).join('')}</ol>
    </div>
    <div class="isa-compose">
      <div class="isa-suggestions" role="group" aria-label="Preguntas sugeridas">${isaSuggestions(stage,goal,turns.at(-1)?.result.topic,turns.at(-1)?.result.simplified,turns.at(-1)?.result.followup,Boolean(turns.at(-1)?.result.guidance),signPage)}</div>
      <form class="mvp-form isa-form" data-form="guide-question">
        <label class="sr-only" for="isa-question">Tu pregunta</label>
        <input id="isa-question" name="question" placeholder="Escribe tu pregunta" minlength="3" maxlength="300" required autocomplete="off" enterkeyhint="send">
        <button type="submit" class="button secondary">Enviar</button>
      </form>
      <details class="isa-route"><summary>Cómo quieres avanzar</summary>
        <label class="isa-goal"><span class="sr-only">Cómo quieres avanzar</span>
          <select id="isa-goal">${Object.entries(isaGoals).map(([id,[name]])=>
            `<option value="${id}"${id===goal?' selected':''}>${name}</option>`).join('')}</select>
        </label>
      </details>
      <p class="sr-only isa-status" role="status" aria-atomic="true"></p>
    </div></dialog>`;
}

function closeIsa(){
  const panel=app.querySelector('#isa-dialog');
  if(panel?.open)panel.close();
}

function openIsa(trigger){
  const panel=app.querySelector('#isa-dialog');
  if(!panel||app.querySelector('#evidence-changed'))return null;
  if(!panel.open){
    trigger.focus({preventScroll:true});
    panel.showModal();
    const conversation=panel.querySelector('.isa-conversation');
    const suggestions=panel.querySelector('.isa-suggestions');
    if(!suggestions.childElementCount){
      suggestions.innerHTML=isaSuggestions(Number(panel.dataset.stage),isaChat?.goal||'preparar',undefined,false,null,false,panel.hasAttribute('data-sign-page'));
      panel.querySelector('.isa-intro').hidden=false;
    }
    conversation.scrollTop=conversation.scrollHeight;
  }
  return panel;
}

const annualDian='https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/';

function annualIntake(){
  const preview=snap.annual.intake;
  if(preview?.state==='disponible'){
    return `<p class="annual-evidence-label">Datos reportados por terceros · ${esc(snap.case.year)}</p>
      ${preview.payroll.length?`<p>Encontramos pagos por salarios en estas filas del Excel. Confírmalos con los certificados de quienes te pagaron.</p>
        <ul class="annual-reported">${preview.payroll.slice(0,6).map(group=>`<li><strong>${esc(group.name)}</strong>
          <span>${group.rows.slice(0,4).map(row=>`${row.cents==null?'':money(row.cents)+' · '}Reporte!${esc(row.cell)}`).join(' · ')}</span></li>`).join('')}</ul>
        ${preview.payroll.length>6?'<p>El Excel trae más reportantes. Puedes revisar el archivo completo en Soportes.</p>':''}`:
        '<p>En este Excel no encontramos filas de salario que podamos identificar. Puedes contarnos de tus empleos y confirmarlos con los certificados.</p>'}
      ${preview.additional.length?'<p class="mvp-notice">También aparecen otros conceptos que conviene revisar antes de calcular.</p>':''}
      <a class="mvp-link" href="/api/exogena/${preview.report_id}/file" download>Descargar el Excel original</a>`;
  }
  return `${preview?.state==='incompatible'?'<p class="mvp-notice">El reporte guardado corresponde a otro titular o año. Carga el Excel de este caso.</p>':''}
    <p>Si tienes el Excel de información exógena, súbelo para ver qué reportaron a tu nombre los bancos y las empresas.</p>
    <form class="mvp-form annual-upload" data-form="annual-exogena">
      <label>Excel de la DIAN<input type="file" name="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" required></label>
      <button type="submit" class="button primary lime">Revisar mi Excel</button>
    </form>
    <div class="annual-secondary"><a class="mvp-link" href="${href('mi-anio/perfil')}">Continuar sin el Excel</a>
      <a class="mvp-link" href="${annualDian}preparese-para-la-declaracion/" target="_blank" rel="noopener noreferrer">Cómo conseguirlo</a></div>
    <details class="mvp-audit"><summary>Dónde y cómo descargar tu Excel en la DIAN</summary>
      <ol class="annual-how">
        <li>Ingresa al portal transaccional de la <strong>DIAN</strong> (Usuario registrado) con tu documento y contraseña.</li>
        <li>Abre <strong>Consultar información exógena</strong> (o Información reportada por terceros) y selecciona el año gravable ${esc(snap.case.year)}.</li>
        <li>Descarga el <strong>Excel original (.xlsx)</strong> y súbelo aquí tal como baja de la DIAN, sin editar ni eliminar encabezados.</li>
      </ol>
    </details>`;
}

function annualProfile(){
  return `<form class="mvp-form annual-profile" data-form="annual-profile">
    <fieldset><legend>¿Cuántas empresas te pagaron sueldo en ${esc(snap.case.year)}?</legend>
      ${[['one','Una empresa'],['two','Dos empresas'],['other','Otra situación o aún no sé']].map(([value,label])=>
        `<label class="checkbox-label"><input type="radio" name="employments" value="${value}" required ${snap.annual.profile===value?'checked':''}><span>${label}</span></label>`).join('')}
    </fieldset><button class="button primary lime" type="submit">Guardar y seguir</button></form>`;
}

function annualUpload(kind){
  return `<form class="mvp-form annual-upload" data-form="annual-upload" data-kind="${kind}">
    <label>Selecciona el certificado en PDF<input type="file" name="file" accept=".pdf,application/pdf" required></label>
    <button class="button primary lime" type="submit">Cargar certificado</button></form>`;
}

function annualFields(doc, editing, onlyTax){
  const needsEntry=editing||onlyTax||doc.extracted.state!=='datos_extraidos';
  const source=`<button class="mvp-link quiet-button" type="button" data-source="${doc.id}">Abrir certificado</button>`;
  const fields=Object.entries(employmentLabels).map(([key,label])=>{
    const original=doc.extracted.fields[key], current=doc.confirmed?.[key], optional=key in employmentTaxLabels;
    const value=current?.entered??(optional&&!needsEntry&&original?.value==null?'':original?.raw??'');
    const page=current?.page??original?.page??(doc.extracted.pages.length===1?1:'');
    if(needsEntry&&(!onlyTax||optional)){
      return `<div class="annual-field"><label>${label}<input name="${key}" value="${esc(value)}" inputmode="${optional||['wages','withholding'].includes(key)?'decimal':'numeric'}" maxlength="120" ${!optional||onlyTax?'required':''}></label>
        <label>Página<input type="number" name="${key}_page" value="${page}" min="1" max="${doc.extracted.pages.length}" ${!optional||onlyTax?'required':''}></label></div>`;
    }
    const display=onlyTax||(optional&&!value)?'':`<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`;
    return `${display}<input type="hidden" name="${key}" value="${esc(value)}"><input type="hidden" name="${key}_page" value="${page}">`;
  }).join('');
  return `<p class="annual-filename">${esc(doc.name)} · ${doc.extracted.pages.length} pág.</p>${source}
    <p>${needsEntry?'Escribe solo lo que puedas leer en el PDF. Si un dato falta, pide otra copia del certificado.':'Compara estos datos con el certificado. Al confirmarlos podremos usarlos en tu borrador.'}</p>
    <form class="mvp-form" data-form="annual-fields" data-doc="${doc.id}" data-return="${onlyTax?'calculo':'mi-anio'}">
      ${needsEntry?`<div class="annual-fields">${fields}</div><label>Motivo, si transcribes o corriges<input name="reason" minlength="5" maxlength="500"></label>`:
        `<dl class="annual-values">${fields}</dl>`}
      <button class="button primary lime" type="submit">Confirmar datos</button>
    </form><div class="annual-secondary">${needsEntry?'':`<a class="mvp-link" href="${href('mi-anio/editar/'+doc.kind)}">Corregir un dato</a>`}
      <a class="mvp-link" href="${href('mi-anio/cambiar/'+doc.kind)}">Usar otro PDF</a></div>`;
}

function annualSources(key,label=''){
  return snap.annual.certificates.map((doc,i)=>doc.confirmed?.[key]?
    `<button type="button" class="mvp-link quiet-button" data-source="${doc.id}" data-key="${key}" data-page="${doc.confirmed[key].page}" aria-label="${employmentLabels[key]}, empleo ${i+1}, página ${doc.confirmed[key].page}">${label?label+' · ':''}Empleo ${i+1} · página ${doc.confirmed[key].page}</button>`:'').join('');
}

function annualResult(totals){
  const lines=[['wages','Pagos por salarios','Se suman los pagos por salarios de tus certificados. Es un aporte a la casilla 32.'],
    ['withholding','Retenciones de tus empleadores','Es lo que te descontaron a título de renta. Es un aporte a la casilla 132.']];
  return `<div class="annual-result"><p>Estos son los datos laborales respaldados por tus certificados.</p>
    ${lines.map(([key,label,why])=>`<div class="annual-result-line"><div><h3>${label}</h3><p>${why}</p></div>
      <strong>${money(totals[key])}</strong>${key==='withholding'?isaExplain('retenciones','retenciones'):''}<div class="annual-sources">${annualSources(key)}</div></div>`).join('')}
    <p class="annual-scope">Ya puedes ver qué ingresos y retenciones respaldan tus certificados. Para estimar el impuesto también hacen falta datos de tu situación y tus bienes.</p>
    <div class="annual-secondary">${action('Revisar si me toca declarar',href('mi-anio/calculo'),'primary lime')}
      <a class="mvp-link" href="/api/cases/${snap.case.id}/annual-package" download>Descargar resumen laboral</a>
      <a class="mvp-link" href="${href('mi-anio/antes-de-firmar')}">Comparar con un borrador que me prepararon</a></div></div>`;
}

const taxGroups={
  contexto:{
    title:'Cuéntanos sobre tu situación', hint:'Si tienes dudas en alguna pregunta, elige «No sé»: al guardar te mostraremos dónde consultar ese dato para completar el flujo.',
    fields:[
      ['resident','¿Tu residencia fiscal en 2025 era Colombia?','Aplica en general si estuviste más de 183 días en Colombia o tienes aquí tu vínculo familiar o económico principal (art. 10 E.T.).'],
      ['iva','¿Eras responsable de IVA al 31 de diciembre?','Descarga copia de tu RUT en el portal de la DIAN y revisa la casilla 53 (Responsabilidades): el código 48 indica responsable de IVA y el 49 no responsable.'],
      ['first','¿Esta sería tu primera declaración de renta?','Consulta en el portal de la DIAN (Diligenciar y presentar / Consultar declaraciones) o mira en tu Exógena si aparece saldo a favor o patrimonio de un año previo.'],
      ['other','¿Tuviste otras situaciones que debamos revisar?','Por ejemplo, cesantías, intereses del banco, otros ingresos, régimen SIMPLE, dependientes, deducciones, aportes voluntarios o descuentos. Puedes revisarlo en tu Exógena o extractos bancarios.'],
    ],
  },
  bienes:{
    title:'Tus bienes y deudas al cierre del año',hint:'Usa los totales al 31 de diciembre de 2025. Escribe 0 si confirmaste que no había un valor, o deja el campo vacío si te falta el dato.',
    guide:'Descarga el <strong>certificado tributario (para declaración de renta 2025)</strong> o el <strong>extracto de diciembre de 2025</strong> de cada banco, billetera digital, crédito o fondo donde tuviste cuentas o deudas.',
    fields:[
      ['assets','Total de tus bienes y saldos en pesos','Incluye tus bienes y lo que tenías en tus cuentas, antes de descontar deudas.'],
      ['debts','Total de tus deudas en pesos','Usa el saldo pendiente de tus obligaciones al cierre del año.'],
    ],
  },
  movimientos:{
    title:'Faltan algunos totales del año',hint:'Busca los totales de 2025 en tus extractos o certificados. Si te falta un dato, déjalo vacío y guarda lo que tengas.',
    guide:'Revisa el <strong>certificado tributario 2025</strong> o los <strong>extractos del año</strong> de tus cuentas y tarjetas en cada banco o billetera digital. Para compras también puedes mirar tus <strong>facturas electrónicas recibidas</strong> en la DIAN.',
    fields:[
      ['card','Consumos con tarjeta de crédito en pesos'],
      ['spend','Total de compras y consumos en pesos'],
      ['deposits','Total de consignaciones, depósitos e inversiones financieras en pesos','Este total recoge movimientos del año. El saldo de cierre es un dato distinto.'],
    ],
  },
};

function annualSourceGuide(group){
  const config=taxGroups[group];
  if(!config.guide)return '';
  const hasExogena=snap?.annual?.intake?.state==='disponible';
  const exoTip=hasExogena?' Como ya subiste tu <strong>Excel de Exógena</strong>, puedes revisar allí los saldos o movimientos reportados como referencia inicial, confirmándolos con tus extractos.':'';
  return `<details class="mvp-audit"><summary>Dónde consultar estos datos</summary><p>${config.guide}${exoTip}</p></details>`;
}

function annualTaxForm(group,tax){
  const config=taxGroups[group], facts=tax.facts;
  const missing=(snap?.annual?.tax_revision>0&&tax.step===group)?(tax.guidance??[]).filter(item=>item.route===group):[];
  const reminder=missing.length?`<div class="mvp-notice" role="status">${missing.map(item=>`<strong>${esc(item.title)}</strong>${esc(item.where)} ${esc(item.action)}`).join('')}</div>`:'';
  return `<p>${config.hint}</p>${reminder}<form class="mvp-form annual-tax-form" data-form="annual-tax" data-group="${group}">
    ${config.fields.map(([key,label,hint])=>group==='contexto'?
      `<fieldset class="annual-choice"><legend>${label}${hint?`<small>${hint}</small>`:''}</legend>
        <div class="annual-choice-options">${[['yes','Sí'],['no','No'],['unknown','No sé']].map(([value,name])=>
          `<label class="checkbox-label"><input type="radio" name="${key}" value="${value}" required ${facts[key]===value?'checked':''}><span>${name}</span></label>`).join('')}</div></fieldset>`:
      `<label>${label}${hint?`<small>${hint}</small>`:''}
        <input name="${key}" inputmode="decimal" value="${facts[key]==null?'':esc(money(facts[key]).replace(/^\$ /,''))}" maxlength="32" placeholder="En pesos"></label>`).join('')}
    <button class="button primary lime" type="submit">Guardar y seguir</button></form>${annualSourceGuide(group)}`;
}

function annualTaxDownload(){
  const hasCertificates=snap.annual.certificates.some(doc=>doc.confirmed);
  return `<a class="button primary lime" href="/api/cases/${snap.case.id}/annual-package" download>Descargar resumen con soportes</a>
    <p class="mvp-status">${hasCertificates?'Incluye el resumen y tus certificados laborales confirmados.':'Incluye el resumen de los datos identificados en el Excel.'} Tú decides con quién compartirlo.</p>`;
}

function annualNextSteps(receipt,{hasEstimate=false,blocked=false,hasPrimary=false}={}){
  const hasCertificates=snap.annual.certificates.some(doc=>doc.confirmed);
  const downloadClass=hasPrimary?'button secondary':'button primary lime';
  return `<section class="annual-next" aria-labelledby="annual-next-title">
    <h3 id="annual-next-title">¿Qué sigue?</h3>
    <p>${blocked?'Resuelve primero lo que queda por revisar. Puedes compartir el avance con quien te ayuda.':'Tu avance queda guardado. La presentación se hace en la DIAN.'}</p>
    <ul>
      ${hasEstimate?'':`<li><div><strong>Descarga tu avance</strong>
        <span>${hasCertificates?'Incluye el resumen y tus certificados laborales confirmados.':'Incluye el resumen de los datos identificados en el Excel.'} Te sirve para diligenciar o para llevarlo a tu contador. Tú decides con quién compartirlo.</span></div>
        <a class="${downloadClass}" href="/api/cases/${snap.case.id}/annual-package" download>Descargar resumen con soportes</a></li>`}
      <li><div><strong>¿Te la preparó otra persona?</strong>
        <span>Compara el borrador con tus certificados antes de firmar y llévate las preguntas listas.</span></div>
        <a class="button secondary" href="${href('mi-anio/antes-de-firmar')}">Revisar un borrador</a></li>
      ${blocked?'':`<li><div><strong>Presenta en la DIAN</strong>
        <span>La guía oficial explica cómo diligenciar, firmar y presentar la declaración.</span></div>
        <a class="button secondary" href="${annualDian}como-hacer-su-declaracion/" target="_blank" rel="noopener noreferrer">Cómo presentar en la DIAN <span aria-hidden="true">↗</span></a></li>`}
      ${blocked&&!receipt?'':`<li><div><strong>${receipt?'Tu constancia':'Guarda tu constancia'}</strong>
        <span>${receipt?'Guardaste un PDF de constancia. La presentación está sin comprobar.':'Cuando la hayas presentado, guarda aquí el PDF que te entregue la DIAN.'}</span></div>
        <a class="button secondary" href="${href('mi-anio/constancia')}">${receipt?'Ver mi constancia':'Guardar constancia'}</a></li>`}
    </ul></section>`;
}

// --- Antes de firmar -------------------------------------------------------
// Experimento: la persona transcribe unas cifras del borrador que le preparó
// otra persona y la app las contrasta con los soportes confirmados del caso.
// Las cifras transcritas viven en la pestaña; no se guardan en el expediente.
let signDraft=null;
const signLines=[
  ['gross','32','Ingresos brutos por tu trabajo','Todo lo que te pagaron por tu trabajo en el año, antes de descuentos.'],
  ['contributions','33','Aportes obligatorios de salud y pensión','Lo que te descontaron para salud y pensión. Se resta de los ingresos.'],
  ['withholding','132','Retenciones que te descontaron','El impuesto que tus empleadores ya le adelantaron a la DIAN por ti. Se resta del impuesto.'],
  ['balance',null,'Saldo final de la declaración','Lo que queda por pagar o a tu favor después de restar las retenciones.'],
];
const signOptionalLines=[
  ['assets','29','Total patrimonio bruto','Bienes, cuentas bancarias e inversiones al cierre del año.'],
  ['debts','30','Deudas al cierre del año','Créditos, hipotecas y saldos adeudados en tarjetas al 31 de diciembre.'],
  ['non_labor','74','Ingresos brutos no laborales','Ventas, cobros comerciales o ingresos distintos a tus certificados F220.'],
  ['non_labor_costs','77','Costos y deducciones no laborales','Gastos imputados a ingresos no laborales (requieren factura electrónica y soporte).'],
  ['prior_refund','131','Saldo a favor del año anterior','Arrastre de un saldo a favor previo sin solicitud de devolución.'],
];
// Conceptos que la DIAN nombra entre los beneficios y los soportes del año
// gravable 2025. Aquí solo abren una pregunta; la app no decide si aplican.
const signFacts=[
  ['dependientes','Tuve personas a mi cargo','Tuve personas a mi cargo en 2025. ¿Se tuvo en cuenta la deducción por dependientes económicos? Dime qué certificación necesitas.'],
  ['vivienda','Pagué intereses de un crédito de vivienda','Pagué intereses de un crédito de vivienda en 2025. ¿Se incluyeron? Te puedo enviar el certificado.'],
  ['salud','Hice pagos de salud por mi cuenta','Hice pagos de salud por mi cuenta en 2025. ¿Se tuvieron en cuenta? Te puedo enviar los certificados.'],
  ['compras','Pedí factura electrónica y pagué por medios electrónicos','Pedí factura electrónica en mis compras y pagué por medios electrónicos. ¿Se revisó el beneficio del 1 % de esas compras?'],
];
const signSample={gross:'70.000.000',contributions:'5.600.000',withholding:'1.200.000',balance:'1.200.000',balance_kind:'a_favor'};

function pesos(text){
  const value=String(text??'').replace(/COP|[$\s]/gi,'');
  if(!value)return null;
  if(/^\d{1,3}(?:,\d{3})+\.\d{1,2}$/.test(value)){
    const [whole,cents]=value.split('.');
    return (BigInt(whole.replaceAll(',',''))*100n+BigInt(cents.padEnd(2,'0'))).toString();
  }
  if(!/^(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?$/.test(value))throw new Error('Escribe los valores en pesos, por ejemplo 1.200.000.');
  const [whole,cents='']=value.split(',');
  return (BigInt(whole.replaceAll('.',''))*100n+BigInt(cents.padEnd(2,'0')||'0')).toString();
}

function syncSign(){
  if(!session.user||!snap?.annual||!isOwner()){signDraft=null;return null;}
  const key=session.user.id+':'+snap.case.id;
  if(signDraft?.key!==key)signDraft={key,mode:null,values:{},facts:[],compared:false};
  return signDraft;
}

function signEmployer(annual,index){
  const digits=value=>String(value??'').replace(/\D/g,'');
  const doc=annual.certificates[index],nit=digits(doc?.confirmed?.issuer_nit?.entered??doc?.confirmed?.issuer_nit?.value);
  const group=nit&&(annual.intake?.payroll??[]).find(item=>item.nit&&nit.startsWith(digits(item.nit)));
  return group?.name||['mi primer empleo','mi segundo empleo'][index]||'uno de mis empleos';
}

function nearDianThousand(draftVal,baseVal){
  if(draftVal===null||baseVal===null||draftVal===baseVal)return false;
  const gap=draftVal>baseVal?draftVal-baseVal:baseVal-draftVal;
  return draftVal%100_000n===0n&&gap>0n&&gap<100_000n;
}

// Función pura: recibe las cifras transcritas (en centavos) y el contexto de Mi año.
function signCheck(draft,annual){
  const confirmed=annual.certificates.filter(doc=>doc.confirmed);
  const target=annual.profile==='two'?2:annual.profile==='one'?1:0;
  const nits=confirmed.map(doc=>doc.confirmed.issuer_nit?.value).filter(Boolean);
  const distinctNits=!nits.length||(nits.length===target&&new Set(nits).size===target);
  const eligible=!annual.issue&&Boolean(annual.totals)&&target>0&&confirmed.length===target&&distinctNits;
  const docs=eligible?confirmed:[];
  const each=keys=>docs.map(doc=>keys.every(key=>doc.confirmed[key])?keys.reduce((sum,key)=>sum+BigInt(doc.confirmed[key].value),0n):null);
  const perDoc={gross:each(['gross']),contributions:each(['health','pension']),withholding:each(['withholding'])};
  const total=list=>list.length&&list.every(value=>value!==null)?list.reduce((sum,value)=>sum+value,0n):null;
  const estimate=eligible?annual.tax?.estimate:null;
  const guideLines=eligible&&annual.tax?.draft_guide?.status==='ready'?Object.fromEntries((annual.tax.draft_guide.lines??[]).map(item=>[item.casilla,item])):null;
  const signed=(kind,amount)=>kind==='a_favor'?-BigInt(amount):BigInt(amount);
  const guideBalance=()=>{
    if(guideLines?.['129']?.value==null||guideLines?.['132']?.value==null||guideLines?.['133']?.value==null)return null;
    const tax=BigInt(guideLines['129'].value),advance=BigInt(guideLines['133'].value),wh=BigInt(guideLines['132'].value),prior=BigInt(guideLines['131']?.value??0);
    return tax+advance-wh-prior;
  };
  const facts=annual.tax?.facts??{},intake=annual.intake??{},signals=intake.signals??{},topes=intake.topes??{};
  const assetsRef=facts.assets??topes.assets??signals.prior_assets??null;
  const assetsSource=facts.assets!=null?'confirmed':topes.assets!=null?'tope':signals.prior_assets!=null?'prior':null;
  const debtsRef=facts.debts??null;
  const debtsSource=facts.debts!=null?'confirmed':null;
  const supported={
    gross:total(perDoc.gross),contributions:total(perDoc.contributions),withholding:total(perDoc.withholding),
    balance:estimate?signed(estimate.kind,estimate.amount):guideBalance(),
    assets:assetsRef!=null?BigInt(assetsRef):null,
    debts:debtsRef!=null?BigInt(debtsRef):null,
    non_labor:null,
    non_labor_costs:null,
    prior_refund:signals.prior_refund!=null?BigInt(signals.prior_refund):null,
  };
  const rows=(intake.payroll??[]).flatMap(group=>group.rows);
  const reported=rows.length&&rows.every(row=>row.cents!=null)?rows.reduce((sum,row)=>sum+BigInt(row.cents),0n):null;
  const buildLine=([key,casilla,label,meaning],optional=false)=>{
    const raw=draft.values[key],value=raw==null?null:key==='balance'?signed(draft.values.balance_kind,raw):BigInt(raw);
    const base=supported[key];
    const isNonLabor=key==='non_labor'||key==='non_labor_costs';
    let status=value===null?'sin_dato':isNonLabor?(value>0n?'alerta':'sin_novedad'):base===null?'sin_soporte':value===base||nearDianThousand(value,base)?'coincide':'difiere';
    const line={key,casilla,label,meaning,optional,draft:value,supported:base,delta:null,missing:null,
      rounded:status==='coincide'&&value!==null&&base!==null&&value!==base,
      double_sum:false,patrimony_drop:false,prior_refund_explained:false,
      sourceKind:key==='assets'?assetsSource:key==='debts'?debtsSource:null,
      reported:key==='gross'?reported:null,status};
    if(line.status==='difiere'||line.status==='alerta'){
      if(base!==null)line.delta=value-base;
      if(line.status==='difiere'&&!optional&&key!=='balance'&&value<base){
        const gap=-line.delta;
        line.missing=perDoc[key].findIndex(amount=>amount===gap);
        if(line.missing===-1)line.missing=null;
      }
    }
    return line;
  };
  const lines=signLines.map(item=>buildLine(item,false));
  const optionalLines=signOptionalLines.map(item=>buildLine(item,true));
  const allLines=[...lines,...optionalLines];
  const by=Object.fromEntries(allLines.map(line=>[line.key,line]));
  // Detector de doble suma en casilla 32 (ej. F220 bruto + aportes de casilla 33).
  const contribRef=by.contributions.draft??by.contributions.supported??0n;
  if(by.gross.status==='difiere'&&by.gross.delta>0n&&contribRef>0n){
    const gap=by.gross.delta-contribRef;
    if((gap<0n?-gap:gap)<100_000n)by.gross.double_sum=true;
  }
  // Alerta de caída material en patrimonio bruto (casilla 29 vs referencia).
  if(by.assets.draft!==null&&by.assets.supported!==null&&by.assets.draft<by.assets.supported){
    const drop=by.assets.supported-by.assets.draft;
    if(drop>=1_000_000_00n||(by.assets.supported>0n&&drop*100n>=by.assets.supported*15n))by.assets.patrimony_drop=true;
  }
  // El saldo cambia en el mismo valor que las retenciones que falten o que un arrastre de casilla 131.
  const explained=by.balance.status==='difiere'&&by.withholding.status==='difiere'&&by.balance.delta===-by.withholding.delta;
  const priorRefundGap=by.balance.delta!==null&&by.prior_refund.draft?by.balance.delta+by.prior_refund.draft:null;
  const priorRefundExplained=by.balance.status==='difiere'&&!explained&&by.prior_refund.draft>0n&&
    (by.balance.delta===-by.prior_refund.draft||(priorRefundGap!==null&&(priorRefundGap<0n?-priorRefundGap:priorRefundGap)<100_000n));
  by.balance.explained=explained;
  by.balance.prior_refund_explained=priorRefundExplained;
  const names={gross:'los ingresos brutos',contributions:'los aportes obligatorios de salud y pensión',withholding:'las retenciones',
    assets:'el patrimonio bruto (casilla 29)',debts:'las deudas (casilla 30)',prior_refund:'el saldo a favor del año anterior (casilla 131)'};
  const show=value=>money(value<0n?-value:value)+(value<0n?' a favor':value>0n?' a pagar':'');
  const questions=[];
  lines.filter(line=>line.status==='difiere'&&line.key!=='balance').forEach(line=>{
    if(line.double_sum){
      questions.push(`En el borrador los ingresos brutos (casilla 32) son ${money(line.draft)}, pero en mis certificados ya suman ${money(line.supported)}. La diferencia (${money(line.delta)}) coincide con mis aportes de salud y pensión (${money(contribRef)}, casilla 33). ¿Se sumaron esos aportes encima del total bruto?`);
    }else{
      questions.push(`En el borrador ${names[line.key]} son ${money(line.draft)}. En mis certificados suman ${money(line.supported)}. `+
        (line.missing!==null?`La diferencia es igual al valor del certificado de ${signEmployer(annual,annual.certificates.indexOf(docs[line.missing]))}. ¿Se incluyó ese certificado?`:'¿De dónde sale la diferencia?'));
    }
  });
  if(by.balance.status==='difiere'&&!explained){
    if(priorRefundExplained){
      questions.push(`El saldo del borrador es ${show(by.balance.draft)} y coincide con el saldo a favor arrastrado del año anterior en casilla 131 (${money(by.prior_refund.draft)}). ¿Confirmamos en mi Formulario 210 anterior que no pedí devolución ni compensación?`);
    }else{
      questions.push(`El saldo del borrador es ${show(by.balance.draft)}. Con mis certificados, una estimación para mi caso da ${show(by.balance.supported)}. ¿Qué otros conceptos se incluyeron?`);
    }
  }
  if(by.non_labor.status==='alerta'){
    questions.push(`El borrador incluye ${money(by.non_labor.draft)} en rentas no laborales (casilla 74) que no provienen de mis certificados de empleo (F220). ¿A qué operaciones o ingresos corresponden exactamente?`);
  }
  if(by.non_labor_costs.status==='alerta'){
    questions.push(`La casilla 77 resta ${money(by.non_labor_costs.draft)} en costos y deducciones no laborales. ¿Todos tienen factura electrónica o documento soporte y cumplimiento de bancarización (art. 771-5 E.T.)?`);
  }
  if(by.assets.patrimony_drop){
    questions.push(`El patrimonio bruto (casilla 29) aparece en ${money(by.assets.draft)}, por debajo de mi referencia (${money(by.assets.supported)}). ¿Faltó algún saldo o hubo retiros/ventas para respaldar la variación?`);
  }else if(by.assets.status==='difiere'&&by.assets.delta!==null){
    questions.push(`En el borrador ${names.assets} es ${money(by.assets.draft)} frente a ${money(by.assets.supported)} de referencia. ¿Qué bienes o saldos se incluyeron?`);
  }
  if(by.debts.status==='difiere'&&by.debts.delta!==null){
    questions.push(`En el borrador ${names.debts} son ${money(by.debts.draft)} frente a ${money(by.debts.supported)} de referencia. ¿Qué saldo certificado a 31 de diciembre se tomó?`);
  }
  signFacts.filter(([id])=>draft.facts.includes(id)).forEach(([, ,question])=>questions.push(question));
  const comparedLines=allLines.filter(line=>line.draft!==null&&['coincide','difiere'].includes(line.status));
  const message=questions.length?
    `Hola. Antes de firmar revisé el borrador con mis soportes y tengo ${questions.length===1?'una pregunta':questions.length+' preguntas'}:\n\n`+
      questions.map((question,index)=>`${index+1}. ${question}`).join('\n')+'\n\nSi hace falta, te envío los certificados. Gracias.':
    comparedLines.length?'Hola. Antes de firmar comparé el borrador con mis certificados y las cifras que revisé coinciden. ¿Hay algo más que deba revisar antes de firmar? Gracias.':'';
  return {lines,optionalLines,allLines,questions,message,
    counts:{
      coincide:comparedLines.filter(line=>line.status==='coincide').length,
      difiere:comparedLines.filter(line=>line.status==='difiere').length,
      sin_soporte:lines.filter(line=>line.status==='sin_soporte').length,
      alerta:optionalLines.filter(line=>line.status==='alerta').length,
    }};
}

const signPrivacy='<p class="mvp-status">El PDF y las cifras del borrador no se guardan en el expediente.</p>';
const signStep=(step,label)=>`<p class="sign-step">Paso ${step} de 3 · ${label}</p>`;
const signBack=(label='Cambiar método')=>`<button type="button" class="mvp-link quiet-button" data-sign-mode="choose">${label}</button>`;
const signAmountKeys=[...signLines,...signOptionalLines].map(([key])=>key);

function signFactOptions(draft){
  return `<details class="sign-more"><summary>Cosas que solo tú sabes${draft.facts.length?' ('+draft.facts.length+')':''}</summary>
    <fieldset class="sign-more-fields"><legend class="sr-only">Situaciones para consultar con quien preparó tu borrador</legend>
      <p class="mvp-status">Marca lo que te pasó en ${esc(snap.case.year)}. Sirve para preparar preguntas.</p>
      ${signFacts.map(([id,label])=>`<label class="checkbox-label"><input type="checkbox" name="fact" value="${id}" ${draft.facts.includes(id)?'checked':''}><span>${label}</span></label>`).join('')}
    </fieldset></details>`;
}

function signForm(draft){
  if(!draft.mode){
    const sample=snap.case.identity==='1000000001'&&snap.case.year==='2025';
    return `${signStep(1,'Elige cómo empezar')}<p>Compara el borrador que vas a firmar con tus soportes.</p>
      <form class="mvp-form sign-form" data-form="sign-start">
        <fieldset><legend class="sr-only">Cómo quieres ingresar tu borrador</legend><div class="sign-methods">
          <label class="checkbox-label"><input type="radio" name="method" value="pdf" required ${draft.lastMethod!=='manual'?'checked':''}><span><strong>Tengo el PDF del Formulario 210</strong><small>Lee las cifras del borrador que recibiste.</small></span></label>
          <label class="checkbox-label"><input type="radio" name="method" value="manual" required ${draft.lastMethod==='manual'?'checked':''}><span><strong>Voy a escribir las cifras</strong><small>Ten tu borrador a mano para ver los valores.</small></span></label>
        </div></fieldset>
        <button class="button primary lime" type="submit">Continuar</button>
      </form>
      ${sample?'<div class="annual-secondary"><button type="button" class="mvp-link quiet-button" data-sign-sample>Usar el borrador de ejemplo</button></div>':''}${signPrivacy}`;
  }
  if(draft.mode==='pdf'){
    return `${signStep(2,'Carga tu borrador')}<p>Elige el PDF preliminar del Formulario 210 de este caso.</p>
      <form class="mvp-form sign-form" data-form="sign-upload">
        <label>PDF del borrador<input name="file" type="file" accept="application/pdf,.pdf" data-f210-input required></label>
        <button type="submit" class="button primary lime" data-f210-read>Leer PDF del borrador</button>
      </form>
      <div class="annual-secondary">${signBack()}<button type="button" class="mvp-link quiet-button" data-sign-mode="manual">Escribir las cifras</button></div>
      ${signPrivacy}`;
  }
  const value=key=>esc(draft.raw?.[key]??(draft.values[key]==null?'':money(draft.values[key]).replace(/^\$ /,'')));
  if(draft.mode==='review'){
    const rows=lines=>lines.map(([key,casilla,label])=>`<div><dt>${label}<small>Casilla ${key==='balance'?(draft.values.balance_kind==='a_favor'?'137 · a favor':'136 · a pagar'):casilla}</small></dt>
      <dd>${draft.values[key]==null?'Sin dato':money(draft.values[key])}</dd></div>`).join('');
    const extras=signOptionalLines.filter(([key])=>draft.values[key]!=null);
    return `${signStep(2,'Revisa las cifras leídas')}<p>Contrasta estos valores con tu PDF antes de comparar con tus soportes.</p>
      <form class="mvp-form sign-form" data-form="sign-check" data-sign-readings>
        <dl class="sign-values sign-pdf-values">${rows(signLines)}</dl>
        ${extras.length?`<details class="sign-more"><summary>Más cifras leídas (${extras.length})</summary><dl class="sign-values sign-pdf-values sign-more-fields">${rows(extras)}</dl></details>`:''}
        <div class="sign-actions"><button class="button primary lime" type="submit">Comparar con mis soportes</button>
          <button type="button" class="mvp-link quiet-button" data-sign-mode="manual">Corregir las cifras</button></div>
        ${signFactOptions(draft)}
      </form>
      <div class="annual-secondary">${signBack()}</div>${signPrivacy}`;
  }
  const balanceKind=draft.raw?.balance_kind??draft.values.balance_kind;
  return `${signStep(2,'Escribe las cifras')}
    ${draft.notice?`<p class="mvp-notice" role="status">${esc(draft.notice)}</p>`:''}
    <p>Busca estos valores en tu borrador. Si una cifra es cero, escribe 0.</p>
    <form class="mvp-form sign-form" data-form="sign-check">
      ${signLines.slice(0,3).map(([key,casilla,label])=>`<label>${label}<small>Casilla ${casilla} del formulario${key==='contributions'?'. Puedes dejarla vacía.':''}</small>
        <input name="${key}" inputmode="decimal" maxlength="32" placeholder="En pesos" value="${value(key)}" ${key==='contributions'?'':'required'}></label>`).join('')}
      <fieldset class="annual-choice"><legend>¿Cómo termina el borrador?<small>Casilla 136 (saldo a pagar) o casilla 137 (saldo a favor).</small></legend>
        <div class="annual-choice-options sign-kind">${[['a_favor','Saldo a favor'],['a_pagar','Saldo a pagar']].map(([id,name])=>
          `<label class="checkbox-label"><input type="radio" name="balance_kind" value="${id}" required ${balanceKind===id?'checked':''}><span>${name}</span></label>`).join('')}</div></fieldset>
      <label>Valor de ese saldo<input name="balance" inputmode="decimal" maxlength="32" placeholder="En pesos" value="${value('balance')}" required></label>
      <details class="sign-more"><summary>Más cifras del borrador</summary>
        <div class="sign-more-fields">${signOptionalLines.map(([key,casilla,label])=>`<label>${label}<small>Casilla ${casilla} (opcional)</small>
          <input name="${key}" inputmode="decimal" maxlength="32" placeholder="En pesos" value="${value(key)}"></label>`).join('')}</div></details>
      ${signFactOptions(draft)}
      <button class="button primary lime" type="submit">Comparar con mis soportes</button>
    </form>
    <div class="annual-secondary">${signBack()}</div>${signPrivacy}`;
}

function signResult(draft){
  const result=signCheck(draft,snap.annual),{counts}=result;
  const visibleLines=[...result.lines,...result.optionalLines.filter(line=>line.draft!==null)];
  const show=(line,value)=>line.key==='balance'?money(value<0n?-value:value)+(value<0n?' a favor':value>0n?' a pagar':''):money(value);
  const badge={coincide:['sign-ok','Coincide'],difiere:['sign-diff','No coincide'],alerta:['sign-diff','Requiere revisión'],sin_novedad:['sign-none','En cero'],sin_soporte:['sign-none','Sin soporte para comparar'],sin_dato:['sign-none','No la escribiste']};
  const unsupported=visibleLines.filter(line=>line.status==='sin_soporte').length;
  const summary=[counts.coincide?`${counts.coincide} ${counts.coincide===1?'cifra coincide':'cifras coinciden'}`:'',
    counts.difiere?`${counts.difiere} no ${counts.difiere===1?'coincide':'coinciden'}`:'',
    counts.alerta?`${counts.alerta} ${counts.alerta===1?'casilla requiere revisión':'casillas requieren revisión'}`:'',
    unsupported?`${unsupported} sin soporte para comparar`:''].filter(Boolean).join(' · ');
  const sourceKey={gross:'gross',contributions:'health',withholding:'withholding'};
  const originLabel=line=>{
    if(line.key==='balance')return snap.annual.tax?.estimate?'Estimación de Renta Clara':'Base laboral de Mi año';
    if(line.key==='assets')return line.sourceKind==='confirmed'?'Patrimonio confirmado':'Referencia Exógena / anterior';
    if(line.key==='debts')return line.sourceKind==='confirmed'?'Deudas confirmadas':'Reportado en Exógena';
    if(line.key==='prior_refund')return 'Reportado en Exógena';
    if(line.key==='non_labor'||line.key==='non_labor_costs')return 'Alcance de tus F220';
    return 'En tus certificados';
  };
  const lineHint=line=>{
    if(line.rounded)return 'La diferencia menor a $ 1.000 corresponde al redondeo legal a miles de la DIAN (art. 577 E.T.).';
    if(line.double_sum)return 'La diferencia coincide exactamente con tus aportes obligatorios de salud y pensión (casilla 33). Verifica en la página del Formulario 220 que no se hayan sumado encima del total de ingresos brutos.';
    if(line.patrimony_drop)return 'Baja de forma marcada frente a tu referencia. Si no vendiste bienes ni retiraste saldos, verifica en tus extractos y soportes al 31 de diciembre que no falte patrimonio antes de presentar.';
    if(line.key==='non_labor'&&line.status==='alerta')return 'Declara ingresos fuera de tus certificados laborales (F220). Pide el detalle exacto de qué ventas o ingresos lo componen.';
    if(line.key==='non_labor_costs'&&line.status==='alerta')return 'Incluye costos y gastos no laborales. Deben tener relación de causalidad, factura electrónica o documento soporte y pago bancarizado.';
    if(line.status!=='difiere')return '';
    if(line.key==='balance'){
      if(line.explained)return 'El saldo cambia en el mismo valor que las retenciones que faltan.';
      if(line.prior_refund_explained)return 'Ese saldo a favor coincide con el arrastre de casilla 131 (año anterior), no con retenciones de este año.';
      return 'La estimación solo usa tus certificados. El borrador puede incluir otros conceptos.';
    }
    if(line.missing!==null){
      return `La diferencia es igual al valor del certificado de ${esc(signEmployer(snap.annual,snap.annual.certificates.indexOf(snap.annual.certificates.filter(doc=>doc.confirmed)[line.missing])))}. Puede que no se haya tenido en cuenta.`+
        (line.key==='withholding'?' Con menos retenciones, el saldo a pagar sube o el saldo a favor baja en ese valor.':'');
    }
    if(line.optional)return 'Revisa con el documento soporte o certificado al 31 de diciembre si el valor tomado en el borrador es exacto.';
    return 'La diferencia no es igual a ningún certificado. Vale la pena preguntar de dónde sale.';
  };
  const intake=snap.annual.intake;
  const reportedSources=intake?.report_id?(intake.payroll??[]).flatMap(group=>group.rows.map(row=>
    row.cell?`<a class="mvp-link" href="/api/exogena/${esc(intake.report_id)}/file" download>Excel · Reporte!${esc(row.cell)}<span class="sr-only"> · ${esc(group.name)}</span></a>`:''
  )).join(''):'';
  const renderLine=line=>{
      const gap=line.delta===null?null:line.delta<0n?-line.delta:line.delta;
      const hint=lineHint(line);
      const badgeLabel=line.rounded?'Coincide · redondeo DIAN':badge[line.status][1]+(gap!==null?' · '+money(gap):'');
      return `<li class="sign-line ${badge[line.status][0]}"><div class="sign-line-head"><strong>${line.label}</strong>
        <span class="sign-badge">${badgeLabel}</span></div>
        <p class="mvp-status">${line.meaning}${line.casilla?' Casilla '+line.casilla+'.':''}</p>
        <dl class="sign-values"><div><dt>En el borrador</dt><dd>${line.draft===null?'Sin dato':show(line,line.draft)}</dd></div>
          <div><dt>${originLabel(line)}</dt><dd>${line.supported===null?((line.key==='non_labor'||line.key==='non_labor_costs')?'Solo ingresos laborales':'Sin dato'):show(line,line.supported)}</dd></div>
          ${line.reported!==null?`<div><dt>Salarios reportados a la DIAN</dt><dd>${money(line.reported)}</dd>${reportedSources?`<dd class="sign-report-sources">${reportedSources}</dd>`:''}</div>`:''}</dl>
        ${hint?`<p class="sign-hint">${hint}</p>`:''}
        ${sourceKey[line.key]?`<div class="annual-sources">${line.key==='contributions'?annualSources('health','Salud')+annualSources('pension','Pensión'):annualSources(sourceKey[line.key])}</div>`:''}</li>`;
  };
  const needsAttention=visibleLines.filter(line=>['difiere','alerta','sin_soporte'].includes(line.status));
  const other=visibleLines.filter(line=>!needsAttention.includes(line));
  return `${signStep(3,'Resultado del cotejo')}<p class="sign-summary" role="status"><strong>${summary||'Todavía no hay cifras para comparar.'}</strong></p>
    <p class="mvp-status">Este cotejo es preliminar. Una diferencia no prueba un error y una coincidencia no aprueba la declaración.</p>
    ${result.message?`<section class="sign-message" aria-labelledby="sign-message-title">
      <h2 id="sign-message-title">Tu mensaje para quien preparó el borrador</h2>
      <p>Puedes editarlo antes de copiarlo.</p>
      <label class="sr-only" for="sign-message-text">Mensaje</label>
      <textarea id="sign-message-text" rows="3">${esc(result.message)}</textarea>
      <div class="sign-actions"><button type="button" class="button primary lime" data-sign-copy>Copiar mensaje</button>
        <button type="button" class="mvp-link quiet-button" data-sign-edit>Cambiar las cifras</button></div></section>`:
      '<div class="annual-secondary"><button type="button" class="button primary lime" data-sign-edit>Cambiar las cifras</button></div>'}
    ${needsAttention.length?`<section class="sign-differences" aria-labelledby="sign-differences-title"><h2 id="sign-differences-title">Cifras por revisar (${needsAttention.length})</h2>
      <ul class="sign-lines">${needsAttention.map(renderLine).join('')}</ul></section>`:''}
    ${other.length?`<details class="sign-more sign-other"><summary>${other.length===counts.coincide?`Cifras que coinciden (${other.length})`:`Coincidencias y otras cifras (${other.length})`}</summary>
      <ul class="sign-lines">${other.map(renderLine).join('')}</ul></details>`:''}
    ${signPrivacy}`;
}

function signTask(){
  const draft=syncSign();
  if(snap.annual.issue)return `<p class="mvp-notice">${esc(snap.annual.issue)}</p>
    <div class="annual-secondary">${action('Ir a mis certificados',href('mi-anio'),'primary lime')}</div>`;
  if(!snap.annual.totals)return `<p>Para comparar un borrador necesitas completar y confirmar los certificados de tu perfil.</p>
    <div class="annual-secondary">${action('Ir a mis certificados',href('mi-anio'),'primary lime')}</div>`;
  return draft.compared?signResult(draft):signForm(draft);
}

function annualReceipt(receipt, replacing){
  if(receipt&&!replacing){
    return `<p class="annual-evidence-label">PDF aportado por ti · Presentación sin comprobar</p>
      <p>${esc(receipt.name)}</p>
      <button class="button primary lime" type="button" data-source="${receipt.id}">Abrir PDF guardado</button>
      <div class="annual-secondary">
        <a class="mvp-link" href="${href('mi-anio/constancia/cambiar')}">Cambiar el PDF</a>
        <button class="mvp-link quiet-button" type="button" data-action="delete" data-id="${receipt.id}">Retirar el PDF</button>
      </div>`;
  }
  return `<p>Si ya presentaste la declaración, guarda aquí el PDF que obtuviste de la DIAN. Quedará en este caso para consultarlo más adelante.</p>
    <form class="mvp-form annual-upload" data-form="annual-receipt">
      <label>PDF de la constancia<input type="file" name="file" accept=".pdf,application/pdf" required></label>
      <label class="checkbox-label"><input type="checkbox" name="receipt" required><span>Este PDF corresponde a mi declaración de 2025.</span></label>
      <button type="submit" class="button primary lime">Guardar PDF</button>
    </form>`;
}

const guidanceTags={
  por_confirmar:'Por confirmar',
  fuera_de_alcance:'Revisión adicional',
  aclarar:'Soporte clave',
  nota:'Nota informativa',
};

function annualDraftGuideSection(draft){
  if(!draft)return '';
  if(draft.status!=='ready'){
    const route=href('mi-anio/calculo/'+(draft.route||'certificados'));
    return `<section class="annual-draft" aria-label="${esc(draft.title)}">
      <div class="annual-draft-head"><h3>${esc(draft.title)}</h3></div>
      <p class="annual-draft-copy">${esc(draft.summary)}</p>
      <div class="annual-secondary"><a class="mvp-link" href="${route}">Completar datos del certificado laboral</a></div>
    </section>`;
  }
  const rows=(draft.lines||[]).map(line=>`<li>
    <div class="annual-draft-row">
      <div class="annual-draft-meta">
        <div><strong>${esc(line.label)}</strong><small class="annual-draft-source">Casilla ${esc(line.casilla)}${line.value==null?'':' · '+esc(line.source)}</small></div>
      </div>
      <strong class="annual-money annual-draft-val">${line.value!=null?money(line.value):'Por confirmar'}</strong>
    </div>
    <p class="annual-draft-note">${esc(line.note)}</p>
  </li>`).join('');
  const adjustments=draft.adjustments||[];
  const adjHtml=adjustments.length?`<div class="annual-draft-adjustments">
    <h3>Otros conceptos por revisar</h3>
    <ul>${adjustments.map(item=>`<li>
      <div class="annual-draft-adj-head"><strong>${esc(item.title)}</strong></div>
      <small class="annual-draft-source">Casilla ${esc(item.casillas)}${item.value!=null?' · Referencia '+money(item.value):''}</small>
      <p>${esc(item.detail)}</p>
    </li>`).join('')}</ul>
  </div>`:'';
  return `<details class="annual-draft annual-disclosure">
    <summary><strong>Ver el borrador base laboral</strong><small>Detalle del Formulario 210 · alcance parcial</small></summary>
    <p class="annual-draft-summary"><strong>${esc(draft.summary)}</strong></p>
    <p class="annual-draft-copy">${esc(draft.disclaimer)}</p>
    <ul class="annual-draft-lines">${rows}</ul>
    ${adjHtml}
  </details>`;
}

function annualGuidanceSection(items, headingText){
  if(!items.length)return '';
  return `<section class="annual-guidance" aria-label="${esc(headingText)}">
    <div class="annual-guidance-head"><h3>${esc(headingText)}</h3></div>
    <ol class="annual-guidance-list">${items.map((item,index)=>
      `<li class="annual-guidance-item annual-guidance-${esc(item.kind)}">
        <span class="annual-step-num" aria-hidden="true">${index+1}</span>
        <div class="annual-step-body">
          <div class="annual-step-head"><strong>${esc(item.title)}</strong><span class="annual-tag">${esc(guidanceTags[item.kind]||'Revisar')}</span></div>
          <p class="annual-step-action">${esc(item.action)}</p>
          <details class="annual-step-where annual-disclosure"><summary>Dónde buscar</summary><p>${esc(item.where)}</p></details>
        </div>
      </li>`).join('')}</ol></section>`;
}

function annualTaxReviewGuidance(tax){
  const guidance=tax.guidance??[];
  if(!guidance.length)return [tax.reason?`<p class="mvp-notice">${esc(tax.reason)}</p>`:'',false];
  const pending=guidance.filter(item=>item.kind==='por_confirmar');
  const others=guidance.filter(item=>item.kind!=='por_confirmar');
  const intro=pending.length
    ?'<p class="mvp-notice"><strong>Confirma lo que falta</strong>Consulta las fuentes de los datos pendientes y luego actualiza tus respuestas.</p>'
    :'';
  const pendingCta=pending.length
    ?`<div class="annual-secondary">${action('Completar mis respuestas',href('mi-anio/calculo/'+(pending[0].route||'contexto')),'primary lime')}</div>`:'';
  const repairRoute=!pending.length?others.find(item=>item.route)?.route:null;
  const repairCta=repairRoute
    ?`<div class="annual-secondary">${action(repairRoute==='bienes'?'Revisar bienes y deudas':'Actualizar mis respuestas',href('mi-anio/calculo/'+repairRoute),'primary lime')}</div>`:'';
  const evidenceCta=!pendingCta&&!repairCta&&others.some(item=>item.kind==='aclarar')
    ?`<div class="annual-secondary">${action('Ir a mis soportes',href('documentos'),'primary lime')}</div>`:'';
  const cta=pendingCta||repairCta||evidenceCta;
  return [
    intro+cta+annualGuidanceSection(pending,'Datos por confirmar')+
      annualGuidanceSection(others,pending.length?'Otros puntos por revisar':'Cómo proceder con tu caso'),
    Boolean(cta),
  ];
}

function annualTaxResult(tax){
  const status=tax.screening.status;
  const names={a_favor:'Saldo estimado a favor',a_pagar:'Saldo estimado por pagar',sin_saldo:'Saldo estimado de cero'};
  const reasons=status==='criterio_identificado'?tax.screening.criteria.filter(rule=>rule.met===true):[];
  const exogenaReasons=!reasons.length&&tax.screening.exogena_met?tax.screening.criteria.filter(rule=>rule.reported_met===true):[];
  const estimate=tax.estimate;
  const receipt=snap.annual.receipt;
  const [guidanceHtml, hasEditCta]=estimate?['',false]:annualTaxReviewGuidance(tax);
  const obligBadge=reasons.length?['annual-badge-ok','Obligación identificada']
    :exogenaReasons.length?['annual-badge-warn','Reportado en Exógena']
    :status==='sin_criterio_identificado'?['annual-badge-ok','Sin criterio identificado']
    :['annual-badge-muted','Pendiente'];
  const obligCopy=reasons.length?'Identificamos un criterio de obligación con tus datos confirmados.'
    :exogenaReasons.length?'Tu Exógena supera al menos un tope legal (dato reportado por terceros; verifícalo con tus extractos). Declarar es presentar el formulario y no significa automáticamente saldo por pagar.'
    :status==='sin_criterio_identificado'?'Ninguno de los criterios revisados se cumple con los datos confirmados de este perfil.'
    :'Todavía faltan datos para revisar si te toca declarar.';
  const obligList=reasons.length?reasons.map(rule=>`<li><span>${esc(rule.label)}</span>${rule.value!=null?`<strong class="annual-money">${money(rule.value)} <small>frente a tope ${money(rule.limit)}</small></strong>`:''}</li>`).join('')
    :exogenaReasons.map(rule=>`<li><span>${esc(rule.label)}</span><strong class="annual-money">${money(rule.reported)} <small>frente a tope ${money(rule.limit)}</small></strong></li>`).join('');
  return `<div class="annual-result">
    <div class="annual-obligation">
      <div class="annual-obligation-head"><h3>¿Me toca declarar?</h3><span class="annual-badge ${obligBadge[0]}">${obligBadge[1]}</span></div>
      <p>${obligCopy}</p>
      ${obligList?`<ul class="annual-obligation-list">${obligList}</ul>`:''}
    </div>
    ${estimate?`<section class="annual-estimate" aria-label="Estimación para una primera declaración con ingresos laborales">
      <h3>${names[estimate.kind]}</h3><strong>${money(estimate.amount)}</strong>
      <p>Antes de sanciones e intereses. ${receipt?'Guardaste un PDF de constancia. La presentación está sin comprobar.':'La declaración sigue sin presentar en Renta Clara.'}</p>
      <div class="sign-actions"><a class="button primary lime" href="/api/cases/${snap.case.id}/annual-package" download>Descargar resumen con soportes</a>
        ${isaExplain('resultado','saldo estimado')}</div>
    </section>
    <p>De los ingresos restamos los aportes obligatorios y la parte exenta. La tarifa del año se aplica a esa base. Luego se tienen en cuenta las retenciones y el anticipo.</p>
    <dl class="annual-values annual-tax-values">
      ${[['32','Ingresos laborales brutos'],['33','Aportes obligatorios de salud y pensión'],['36','Parte exenta de tus ingresos'],['111','Base para calcular el impuesto'],['129','Impuesto estimado'],['132','Retenciones que ya te descontaron'],['133','Anticipo estimado del siguiente año']].map(([line,label])=>
        `<div><dt>${label}</dt><dd>${money(estimate.lines[line])}${line==='132'?isaExplain('retenciones','retenciones'):''}</dd></div>`).join('')}</dl>
      <p class="mvp-status">Los certificados respaldan los ingresos, aportes y retenciones. Los bienes y deudas los informaste tú.</p>
      <div class="annual-sources">${annualSources('gross')}</div>`:
      guidanceHtml+annualDraftGuideSection(tax.draft_guide)}
    ${annualNextSteps(receipt,{hasEstimate:Boolean(estimate),blocked:tax.step==='revisar',hasPrimary:hasEditCta})}
    ${hasEditCta?'':`<div class="annual-secondary"><a class="mvp-link" href="${href('mi-anio/calculo/contexto')}">Revisar mis respuestas</a></div>`}
    </div>`;
}

function annualTaxTask(tax, certificates, requested){
  const step=Object.hasOwn(taxGroups,requested)?requested:tax.step;
  if(Object.hasOwn(taxGroups,step)){
    const nextLinks=Object.keys(taxGroups).filter(group=>group!==step&&Object.hasOwn(tax.facts,taxGroups[group].fields[0][0]));
    const names={contexto:'Mi situación',bienes:'Mis bienes y deudas',movimientos:'Mis movimientos'};
    return [taxGroups[step].title,`${annualTaxForm(step,tax)}<div class="annual-secondary">
      ${nextLinks.map(group=>`<a class="mvp-link" href="${href('mi-anio/calculo/'+group)}">${names[group]}</a>`).join('')}
      <a class="mvp-link" href="/api/cases/${snap.case.id}/annual-package" download>Descargar el avance</a></div>`,2];
  }
  if(step==='certificados'){
    const missing=certificates.filter(doc=>Object.keys(employmentTaxLabels).some(key=>!doc.confirmed?.[key]));
    return ['Completa los datos de tus certificados',`<p>${esc(tax.reason)}</p>
      <div class="annual-secondary">${(missing.length?missing:certificates).map(doc=>
        `<a class="mvp-link" href="${href('mi-anio/aportes/'+doc.kind)}">${kinds[doc.kind]}</a>`).join('')}</div>`,1];
  }
  const guidance=tax.guidance??[];
  const onlyPending=step==='revisar'&&guidance.length>0&&guidance.every(item=>item.kind==='por_confirmar');
  return [step==='resultado'?'Así se calculó tu resultado':step==='sin_criterio'?'Tu revisión de obligación':onlyPending?'Falta confirmar datos para continuar':'Tu caso requiere revisar algo más',
    annualTaxResult(tax),onlyPending?2:3];
}

function annualDocuments(){
  if(!snap.annual)return '';
  const receipt=`<a class="mvp-link" href="${href('mi-anio/constancia')}">${snap.annual.receipt?'Ver constancia guardada':'Guardar constancia de presentación'}</a>`;
  if(!snap.annual.certificates.length)return receipt;
  return `<section class="mvp-card annual-documents"><h2>Certificados de tus empleos</h2>
    ${snap.annual.certificates.map(doc=>`<div class="mvp-source-line">
      <div><strong>${esc(kinds[doc.kind])}</strong><span>${esc(doc.name)}</span></div>
      <a class="mvp-link" href="${href('mi-anio/editar/'+doc.kind)}">Revisar datos</a></div>`).join('')}${receipt}
  </section>`;
}

function annualPage(parts){
  if(!snap.annual)return overview();
  const {profile,certificates,totals,issue,intake,tax,tax_revision,receipt}=snap.annual;
  const target={one:1,two:2}[profile];
  const editProfile=parts[3]==='perfil';
  const edit=parts[3]==='editar'?certificates.find(doc=>doc.kind===parts[4]):null;
  const taxEdit=parts[3]==='aportes'?certificates.find(doc=>doc.kind===parts[4]&&doc.confirmed):null;
  const replacement=parts[3]==='cambiar'?certificates.find(doc=>doc.kind===parts[4]):null;
  const missing=target?employmentKinds.slice(0,target).find(kind=>!certificates.some(doc=>doc.kind===kind&&doc.confirmed)):null;
  const slot=edit?.kind||taxEdit?.kind||missing;
  const doc=edit||taxEdit||certificates.find(doc=>doc.kind===slot);
  const receiptPage=parts[3]==='constancia';
  const signPage=parts[3]==='antes-de-firmar';
  // Etapas: 0 Tu año · 1 Certificados · 2 Tu situación · 3 Resultado.
  let title,task,stage=1;
  if(receiptPage){
    stage=3;
    title='Tu constancia';
    task=annualReceipt(receipt,parts[4]==='cambiar');
  }else if(signPage){
    stage=tax?.estimate?3:totals?2:1;
    title='Antes de firmar';
    task=signTask();
  }else if(editProfile){
    stage=0;
    title=profile?'Actualiza los datos de tu año':'Empecemos por tu trabajo';
    task=annualProfile();
  }else if(replacement){
    title='Usa un certificado actualizado';
    task=`<p>Cuando cargues otro PDF, el borrador quedará pendiente hasta que confirmes sus datos.</p>${annualUpload(replacement.kind)}
      <button type="button" class="mvp-link quiet-button" data-action="delete" data-id="${replacement.id}">Retirar este certificado</button>`;
  }else if(slot){
    title=doc?'Revisa '+(slot===employmentKinds[0]?'el primer certificado':'el segundo certificado'):
      'Sube '+(slot===employmentKinds[0]?'tu primer certificado':'el certificado de tu segundo empleo');
    task=doc?annualFields(doc,Boolean(edit),Boolean(taxEdit)):`<p>Pide a tu empleador el certificado de ingresos y retenciones de ${esc(snap.case.year)}. También se llama Formulario 220.</p>${annualUpload(slot)}
      <details class="mvp-audit"><summary>Dónde conseguir tu Formulario 220</summary>
        <p>Descárgalo desde el <strong>portal de nómina o autogestión de empleados</strong> de tu empresa, o pídelo a <strong>Talento Humano / Nómina</strong> (también si ya no trabajas ahí). El Formulario 220 lo expide tu empleador y <strong>no</strong> se descarga desde la DIAN.</p>
      </details>`;
  }else if(totals&&tax&&(parts[3]==='calculo'||tax_revision>0)){
    [title,task,stage]=annualTaxTask(tax,certificates,parts[3]==='calculo'?parts[4]:null);
  }else if(totals){
    title='Lo que dicen tus certificados';
    task=annualResult(totals);
  }else if(issue){
    title='Revisa los certificados';
    task=`<p class="mvp-notice">${esc(issue)}</p><div class="annual-secondary">${certificates.map(item=>
      `<a class="mvp-link" href="${href('mi-anio/editar/'+item.kind)}">${kinds[item.kind]}</a>`).join('')}</div>`;
  }else if(profile==='other'){
    stage=0;
    title='Reúne lo que ya tienes';
    task=`<p>Tu caso puede necesitar otros certificados. Puedes llevar el avance a quien te ayude a preparar la declaración.</p>
      ${intake?.state==='disponible'||certificates.some(doc=>doc.confirmed)?annualTaxDownload():
        action('Ir a los soportes',href('documentos'),'primary lime')}
      <div class="annual-secondary"><a class="mvp-link" href="${href('mi-anio/perfil')}">Cambiar mi respuesta sobre el trabajo</a></div>`;
  }else if(!profile&&intake?.state!=='disponible'){
    stage=0;
    title='Empieza con el archivo de la DIAN';
    task=annualIntake();
  }else{
    stage=0;
    title='Empecemos por tu trabajo';
    task=annualIntake()+annualProfile();
  }
  const bank=snap.exogena_comparison;
  const bankVisible=bank.comparable||intake?.bank_rows>0||snap.documents.some(item=>item.kind==='bank');
  const taskHeading=signPage?'h1':'h2';
  return `${signPage?'':heading('Así fue tu '+snap.case.year+'.','Reúne tus datos, entiende cada cifra y prepara tu borrador a tu ritmo.','home')}
    ${signPage?'':`<ol class="annual-steps" aria-label="Tu progreso">${['Tu año','Certificados','Tu situación','Resultado'].map((name,index)=>
      `<li class="${index===stage?'annual-current':index<stage?'annual-done':''}" ${index===stage?'aria-current="step"':''}><span class="annual-step-mark" aria-hidden="true">${index<stage?'✓':index+1}</span><span class="annual-step-name">${name}${index<stage?'<span class="sr-only">, paso completado</span>':''}</span></li>`).join('')}</ol>`}
    <div class="annual-layout">
      <section class="annual-task mvp-card">${signPage?`<a class="mvp-link sign-return" href="${href('mi-anio')}">← Volver a Mi año</a>`:''}<div class="annual-task-header"><${taskHeading} id="annual-task-title" tabindex="-1">${title}</${taskHeading}>${isaOpenButton('mobile')}</div>${task}
        ${signPage?'':receiptPage?`<a class="mvp-link annual-profile-edit" href="${href('mi-anio')}">Volver a Mi año</a>`:
          profile&&profile!=='other'&&!editProfile?`<a class="mvp-link annual-profile-edit" href="${href('mi-anio/perfil')}">Cambiar mi respuesta sobre el trabajo</a>`:''}
      </section>
      <aside class="annual-aside">
        ${isaLauncher()}
        ${bankVisible?`<section class="annual-bank"><h2>Tu banco</h2><p>${bank.comparable?
          (BigInt(bank.difference)?`Hay <strong>${money(bank.difference)}</strong> por aclarar entre el reporte y el certificado.`:'El reporte y el certificado muestran el mismo saldo.'):
          'Puedes comparar el saldo que reportó tu banco con tu certificado bancario.'}</p>
          <a class="mvp-link" href="${href('revisar')}">${bank.comparable?'Ver cotejo bancario':'Ir a Revisar banco'}</a>
        </section>`:''}
      </aside>
    </div>${isaPanel(stage,signPage)}`;
}

function isExogenaCase(){return snap.case?.workflow==='exogena';}
function activeComparison(){return isExogenaCase()?snap.exogena_comparison:snap.comparison;}
const supportHeadings={exogena:'soporte-exogena',bank:'soporte-bank',draft:'soporte-draft'};
function supportHeading(parts){
  return parts[2]==='documentos'&&Object.hasOwn(supportHeadings,parts[3])
    ? supportHeadings[parts[3]] : null;
}
function bankBalanceRows(report){
  return report?.extracted.registros.filter(r=>r.detalle.trim().toLowerCase()==='saldo cuentas bancarias (titular principal)')??[];
}
function reportMatchesCase(report){
  return report?.extracted.anio===snap.case.year&&report.extracted.titular_coincide===true;
}
function pdfSupportNext(kind){
  const doc=snap.documents.find(item=>item.kind===kind);
  const label=kind==='bank'?'certificado bancario':'anexo del borrador';
  if(!doc)return ['Cargar el '+label,href('documentos/'+kind)];
  return [(doc.confirmed?'Revisar campos del ':'Confirmar campos del ')+label,href('campos/'+doc.id)];
}
function exogenaNext(){
  if(!isOwner())return ['Ver soportes compartidos',href('documentos/exogena')];
  const report=snap.exogena_reports?.[0];
  if(!report)return ['Cargar el Excel',href('documentos/exogena')];
  const rows=bankBalanceRows(report);
  if(!reportMatchesCase(report)||!rows.some(row=>row.reportante_nit)){
    return ['Revisar el reporte de Exógena',href('documentos/exogena')];
  }
  if(!rows.some(row=>row.fuente.fila===report.confirmation?.row_number&&row.reportante_nit)){
    return ['Confirmar el saldo de la Exógena',href('documentos/exogena')];
  }
  return pdfSupportNext('bank');
}
function progress(){
  const report=isExogenaCase()?snap.exogena_reports?.[0]:null;
  const received=snap.documents.length+Number(Boolean(report));
  const extracted=snap.documents.filter(d=>d.extracted.state==='datos_extraidos').length+Number(Boolean(report));
  const confirmed=snap.documents.filter(d=>d.confirmed?.issuer_nit).length+Number(Boolean(report?.confirmation));
  return {received,extracted,confirmed,crossed:activeComparison().comparable,prepared:snap.prepared};
}
function next(){
  if(!isOwner())return ['Revisar el caso compartido',href('revisar'),'Consulta los soportes y el contexto del titular. Puedes registrar observaciones o pedir aclaraciones, sin cambiar los importes.'];
  const p=progress();
  if(p.received<2)return ['Añadir los soportes',href('documentos'),isExogenaCase()?'Carga el Excel de Exógena y el certificado de la cuenta que quieres cotejar.':'Reúne el anexo con saldo individual y el certificado de esa misma cuenta.'];
  const unconfirmed=snap.documents.find(d=>!d.confirmed?.issuer_nit);
  if(unconfirmed)return ['Confirmar los campos',href('campos/'+unconfirmed.id),'Contrasta los campos y el NIT de la entidad con sus páginas originales.'];
  if(isExogenaCase()&&!snap.exogena_reports?.[0]?.confirmation)return [...exogenaNext(),'Identifica el saldo individual y confirma que corresponde a la misma cuenta.'];
  if(snap.human_review==='requiere_aclaracion')return ['Responder con contexto',href('revisar'),'La persona revisora pidió una aclaración. Lee su pregunta y elige «Respuesta a una aclaración» para responderla.'];
  if(snap.human_review==='aclaracion_respondida')return ['Ver respuesta y revisión',href('revisar'),'Tu respuesta quedó guardada. Falta una nueva revisión de la persona revisora.'];
  if(snap.human_review==='revision_acotada_registrada')return ['Ver revisión y preguntas',href('resumen'),'Hay una revisión acotada de estos soportes y contexto. Revisa su alcance y las preguntas pendientes; la declaración no está aprobada ni presentada.'];
  if(!p.crossed)return ['Revisar por qué no coinciden',href('revisar'),isExogenaCase()?esc(activeComparison().reason):'Revisa qué datos impiden comparar las fuentes.'];
  return ['Continuar revisión',href('revisar'),p.prepared?'Revisa tu propuesta y las preguntas pendientes; falta la revisión de una persona experta.':'Inspecciona la diferencia y guarda contexto para la revisión profesional.'];
}
function stages(){const p=progress();return `<section class="mvp-stage-strip" aria-label="Estados de la evidencia">${[['file','Documento recibido',`${p.received} de 2 soportes`],['scan','Datos extraídos',`${p.extracted} de 2 · ${p.confirmed} confirmados por ${isOwner()?'ti':'el titular'}`],['compare',isExogenaCase()?'Exógena y certificado':'Borrador y certificado',p.crossed?'Comparación acotada':'Aún no comparables'],['reviewer','Revisión humana',humanLabel()]].map(([art,label,value])=>`<div>${pictogram(art)}<div><small>${label}</small><strong>${value}</strong></div></div>`).join('')}</section>`;}
function overview(){
  const [label,url,explanation]=next(),p=progress(),steps=p.received+p.confirmed+Number(p.crossed)+Number(p.prepared);
  return `${heading('Tu renta, más clara.','Tus soportes, lo que falta confirmar y el siguiente paso.','home')}<section class="mvp-hero"><div><div class="mvp-top-label" style="color:#cfddd3">Caso privado · ${esc(snap.case.year)}</div><h2>Vamos paso a paso.</h2><p>${explanation}</p><div class="mvp-actions">${action(label,url)}</div><p class="mvp-status" style="color:#cfddd3;margin-top:20px">${steps} de 6 controles de preparación. No incluye aprobación profesional.</p></div><div class="mvp-hero-art">${pictogram('folder')}</div></section>${stages()}<div class="mvp-grid"><section class="mvp-card"><h2>Qué revisar ahora</h2><p>${p.crossed?intDifference():isExogenaCase()?esc(activeComparison().reason):'Falta evidencia confirmada y compatible para comparar el borrador con el certificado.'}</p><div class="mvp-actions">${action('Abrir el asunto',href('revisar'),'secondary')}</div><p class="mvp-status">Abrir un asunto no lo resuelve. Prepararlo no lo aprueba.</p></section><section class="mvp-card"><h2>Tus soportes</h2>${snap.documents.length?snap.documents.map(d=>docLine(d)).join(''):'<p>No has cargado documentos PDF en este caso.</p>'}${isExogenaCase()?'<p>Exógena: '+(snap.exogena_reports?.[0]?'v'+snap.exogena_reports[0].version:'pendiente de carga')+'</p>':''}<div class="mvp-actions"><a class="mvp-link" href="${href('documentos')}">Administrar soportes →</a></div></section></div><div class="mvp-notice"><strong>Alcance de este corte</strong>Un saldo individual de cuenta, en COP, a 31 de diciembre, titularidad 100 %. No calcula tu impuesto ni interpreta automáticamente un formulario DIAN 210.</div>`;
}
function docLine(doc){return `<div class="mvp-source-line"><div><strong>${kinds[doc.kind]}</strong><span>v${doc.version} · ${doc.extracted.pages.length} página(s) · ${doc.confirmed?'Campos confirmados por el titular':'Falta confirmar campos'}</span></div><button class="mvp-link quiet-button" data-source="${doc.id}">Ver fuente</button></div>`;}
function exogenaUsage(row){
  if(!row?.uso_sugerida||!row.fuente.uso_sugerida)return '';
  return `<small>Uso informado en la declaración sugerida: ${esc(row.uso_sugerida)} · celda ${esc(row.fuente.uso_sugerida)} de ${esc(row.fuente.hoja)}</small>`;
}
function reportedMoney(value){
  const raw=String(value);
  const parts=/^(\d+)(?:\.(\d+))?$/.exec(raw);
  if(!parts)return esc(raw)+' COP';
  const fraction=(parts[2]??'').replace(/0+$/,'');
  return '$ '+BigInt(parts[1]).toLocaleString('es-CO')+(fraction?','+fraction.padEnd(2,'0'):'');
}
function exogenaUpload(hasReport,primary){
  return `<form class="mvp-form" data-form="exogena">
    <label>Archivo XLSX de la DIAN<input type="file" name="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" required></label>
    <div class="mvp-actions"><button class="button ${primary?'primary lime':'secondary'}" type="submit" name="mode" value="save">${hasReport?'Guardar nueva versión':'Guardar Excel'}</button>
      <button class="mvp-link quiet-button" type="submit" name="mode" value="inspect">Explorar sin guardar</button></div>
    <small>${hasReport?'Al guardar otra versión, vuelve a revisar el saldo y las conclusiones del cotejo.':'Si guardas el Excel, queda disponible para el cotejo en este caso.'}</small>
    </form><div id="exogena-results" aria-live="polite"></div>`;
}
function exogenaCard(primary=false){
  const reports=snap.exogena_reports||[], current=reports[0], confirmation=current?.confirmation;
  const owner=isOwner(), rows=bankBalanceRows(current), matches=Boolean(current&&reportMatchesCase(current));
  const selected=rows.find(r=>r.fuente.fila===confirmation?.row_number);
  const ready=matches&&rows.some(r=>r.reportante_nit);
  const status=confirmation?'Fila confirmada por el titular':current?'Reporte recibido':'Pendiente de carga';
  const title=`<div class="mvp-doc-header">${pictogram('scan')}<div><h2 id="soporte-exogena" tabindex="-1">Información exógena</h2><span class="mvp-status">${status}</span></div></div>`;
  const source=current?`<p class="support-filename"><strong>${esc(current.name)}</strong> <span class="mvp-status">· v${current.version}</span></p>`:'';
  if(!owner)return `<section class="mvp-card support-card">${title}${source}
    ${selected?`<p class="support-signed"><strong>${reportedMoney(selected.valor)}</strong> · ${esc(selected.reportante||'Entidad no indicada')}<br>Fila ${selected.fuente.fila} · celda ${esc(selected.fuente.valor)}</p>`:'<p>El titular aún no compartió una fila confirmada.</p>'}
    <p class="mvp-status">El Excel completo está disponible para el titular.</p></section>`;
  if(!current)return `<section class="mvp-card support-card">${title}<p>Busca el reporte del año del caso para revisar lo que informó tu banco.</p>${exogenaUpload(false,primary)}</section>`;
  const notice=!matches?`<p class="mvp-notice">${current.extracted.anio!==snap.case.year?'El año del reporte no coincide con el caso.':'La identificación del reporte no coincide con el caso o no se pudo leer.'} Carga el Excel de este titular y año.</p>`:
    !rows.length?'<p class="mvp-notice">Este reporte no incluye filas con el concepto «Saldo cuentas bancarias (Titular Principal)». Si obtienes un reporte con ese saldo, puedes cargarlo aquí.</p>':
    !ready?'<p class="mvp-notice">Falta el NIT del informante en las filas de saldo. Carga el Excel original que incluya ese dato.</p>':'';
  const confirmedRowReady=Boolean(selected?.reportante_nit);
  const confirm=ready?`<form class="mvp-form" data-form="exogena-confirm">
      <fieldset><legend>Selecciona el saldo de tu cuenta</legend>${rows.map(r=>`<label class="checkbox-label">
        <input type="radio" name="row" value="${r.fuente.fila}" required ${confirmation?.row_number===r.fuente.fila?'checked':''} ${r.reportante_nit?'':'disabled'}>
        <span class="support-row"><strong>${esc(r.reportante||'Entidad no indicada')} · ${reportedMoney(r.valor)}</strong>
          <small>Celda ${esc(r.fuente.valor)}${r.reportante_nit?' · NIT '+esc(r.reportante_nit):' · Falta el NIT del informante'}</small>
          ${r.informacion_adicional?`<small>${esc(r.informacion_adicional)}</small>`:''}${exogenaUsage(r)}</span></label>`).join('')}</fieldset>
      <label class="checkbox-label"><input type="checkbox" name="ack" required><span>Revisé el Excel original. Esta fila corresponde a mi cuenta individual en pesos, al 31 de diciembre del año del caso, y soy titular al 100 %.</span></label>
      <button class="button ${primary&&!confirmedRowReady?'primary lime':'secondary'}">Confirmar fila revisada</button>
      <small>Esta confirmación registra la fila que revisaste. La autenticidad y el tratamiento tributario siguen sujetos a revisión.</small>
    </form>`:'';
  return `<section class="mvp-card support-card">${title}${source}${notice}
    ${selected?`<p class="support-signed"><strong>${reportedMoney(selected.valor)}</strong> · ${esc(selected.reportante||'Entidad no indicada')}<br>Fila ${selected.fuente.fila} confirmada · celda ${esc(selected.fuente.valor)}</p>`:''}
    <div class="support-links"><a class="mvp-link" href="/api/exogena/${current.id}/file" download>Descargar Excel original</a>
    ${selected&&isExogenaCase()?action('Volver a Revisar banco',href('revisar'),'secondary'):''}</div>
    ${confirmedRowReady&&confirm?`<details class="mvp-audit"><summary>Cambiar fila confirmada</summary>${confirm}</details>`:confirm}
    ${notice?exogenaUpload(true,primary):`<details class="mvp-audit support-replace"><summary>Usar otro Excel</summary>${exogenaUpload(true,false)}</details>`}
    <details class="mvp-audit"><summary>Versiones y trazabilidad</summary>${reports.map(r=>`<p>v${r.version} · ${esc(r.name)} · <a class="mvp-link" href="/api/exogena/${r.id}/file" download>Descargar original</a><small class="mvp-fingerprint">SHA-256: ${esc(r.sha)}</small></p>`).join('')}
    <button class="mvp-link quiet-button" data-action="delete-exogena">Eliminar reporte y versiones</button></details>
  </section>`;
}
function pdfSupportCard(kind,primary=false){
  const doc=snap.documents.find(d=>d.kind===kind);
  const versions=snap.versions.filter(v=>v.kind===kind);
  const title=`<div class="mvp-doc-header">${pictogram(kind==='bank'?'bank':'file')}<div>
    <h2 id="${supportHeadings[kind]}" tabindex="-1">${kinds[kind]}</h2>
    <span class="mvp-status">${!doc?'Pendiente de carga':doc.confirmed?'Campos confirmados por el titular':'Documento recibido · falta confirmar campos'}</span></div></div>`;
  if(!isOwner())return `<section class="mvp-card support-card">${title}
    <p class="support-filename"><strong>${esc(doc.name)}</strong> <span class="mvp-status">· v${doc.version}</span></p>
    <button class="button secondary" data-source="${doc.id}">Inspeccionar PDF actual · v${doc.version}</button></section>`;
  const upload=`<form class="mvp-form" data-form="upload" data-kind="${kind}">
    <label>${doc?'Seleccionar otro PDF':'Seleccionar PDF'}<input type="file" name="file" accept="application/pdf,.pdf" required></label>
    <button class="button ${primary&&!doc?'primary lime':'secondary'}" type="submit">${doc?'Cargar nueva versión':'Cargar documento'}</button></form>`;
  return `<section class="mvp-card support-card">${title}${doc?`
    <p class="support-filename"><strong>${esc(doc.name)}</strong> <span class="mvp-status">· v${doc.version}</span></p>
    <div class="support-links">${action(doc.confirmed?'Revisar campos confirmados':'Confirmar campos',href('campos/'+doc.id),primary?'primary lime':'secondary')}
      <button class="mvp-link quiet-button" data-source="${doc.id}">Inspeccionar PDF</button></div>
    ${doc.extracted.state==='requiere_transcripcion'?`<p class="mvp-status">${esc(doc.extracted.notice)}</p>`:''}
    <details class="mvp-audit support-replace"><summary>Reemplazar PDF</summary>${upload}</details>
    <details class="mvp-audit"><summary>Versiones y trazabilidad</summary>
      ${versions.map(v=>`<p>v${v.version} · ${esc(v.name)} · <button class="mvp-link quiet-button" data-source="${v.id}">Ver esta versión</button>
        <small class="mvp-fingerprint">SHA-256: ${esc(v.sha)}</small></p>`).join('')}
      <button class="mvp-link quiet-button" data-action="delete" data-id="${doc.id}">Eliminar soporte y versiones</button>
    </details>`:upload}</section>`;
}
function documents(target){
  if(!isOwner())return `${heading('Las fuentes del caso compartido.','Solo el titular puede cargar documentos, confirmar campos y consultar versiones anteriores.','file')}
    <div class="mvp-grid support-grid">${snap.documents.map(d=>pdfSupportCard(d.kind)).join('')||'<p>No se han recibido documentos en este caso.</p>'}</div>${exogenaCard()}`;
  const options=(isExogenaCase()?['bank']:['draft','bank']).map(kind=>pdfSupportCard(kind,target===kind)).join('');
  const exogena=exogenaCard(target==='exogena');
  return `${heading('Cada cifra, con su soporte.','Consulta tus documentos y completa los que necesitas para revisar tu caso.','file')}
    ${annualDocuments()}<div class="support-stack">${isExogenaCase()?exogena:''}<div class="mvp-grid support-grid">${options}</div>${isExogenaCase()?'':exogena}</div>
    <details class="mvp-card support-help"><summary>Qué archivos puedes usar</summary><p>PDF digital de hasta 10 MiB y 20 páginas. ${isExogenaCase()?'Usa el certificado de la cuenta que aparece en el reporte.':'Usa el anexo y el certificado que correspondan al saldo de la misma cuenta.'}</p>
      <p>El Formulario 210 completo y el patrimonio total no se interpretan automáticamente. Un escaneo requiere transcripción manual. PDF cifrado o con restricciones, acciones activas o adjuntos: no admitido.</p></details>
    ${isExogenaCase()?'':`<details class="mvp-card support-help"><summary>Probar con dos PDFs sintéticos</summary><p>Usa identificación 1000000001, año 2025 y cuenta 8000003812.</p>
      <div class="support-links"><button class="button secondary" data-action="samples">Cargar ambos archivos de prueba</button><a class="mvp-link" href="/samples/draft.pdf" download>Descargar anexo</a><a class="mvp-link" href="/samples/bank.pdf" download>Descargar certificado</a></div>
      <p class="mvp-status">Las muestras pasan por el mismo proceso de lectura y confirmación. Si ya tienes archivos, se conservan.</p></details>`}`;
}
function fieldsPage(id){
  if(!isOwner())return `<h1>Solo el titular confirma los campos.</h1><p>Tu acceso permite inspeccionar fuentes y registrar observaciones, no cambiar cifras.</p>${action('Ver soportes',href('documentos'))}`;
  const doc=snap.documents.find(d=>d.id===id);
  if(!doc)return `<p class="mvp-error">Esta versión ya no es actual o no pertenece al caso.</p>${action('Ver soportes',href('documentos'))}`;
  return `${heading('Primero, confirma la fuente.','Los campos extraídos no están verificados. Revisa el PDF, corrige lo necesario y conserva el motivo del cambio.','scan')}<section class="mvp-card"><div class="mvp-doc-header">${pictogram(doc.kind==='bank'?'bank':'file')}<div><h2>${kinds[doc.kind]} · v${doc.version}</h2><span class="mvp-status">${esc(doc.name)} · ${doc.extracted.pages.length} página(s)</span></div></div><div class="mvp-actions"><button class="button secondary" data-source="${doc.id}">Abrir documento completo</button></div>${doc.extracted.state==='requiere_transcripcion'?'<div class="mvp-notice" role="status"><strong>Lectura limitada: faltan campos legibles o inequívocos.</strong>Este corte no usa OCR ni infiere importes. Inspecciona el original; transcribe solo lo legible con página y motivo, o carga otra copia. Un dato no detectado no equivale a cero.</div>':''}<p class="mvp-notice">El original y cada confirmación se conservan. Si transcribes o corriges un campo, indica página y motivo. Solo tú confirmas esta lectura; no es una verificación profesional.</p><form class="mvp-form" data-form="fields" data-doc="${doc.id}"><div class="field-grid">${Object.entries(labels).map(([key,label])=>{
    const original=doc.extracted.fields[key]??{raw:'',page:null,method:'no_detectado'}, confirmed=doc.confirmed?.[key], value=confirmed?.entered??original.raw, page=confirmed?.page??original.page??'';
    return `<div class="field-box"><label>${label}<input name="${key}" value="${esc(value)}" ${key==='issuer_nit'?'':'required'} ${key==='balance'?'inputmode="decimal"':key==='identity'||key==='account'||key==='year'?'inputmode="numeric"':''} maxlength="120"></label><small>Original: ${original.raw?esc(original.raw):original.method==='ambiguo'?'Etiqueta ambigua; transcribe desde el PDF':'No detectado'}${original.page?' · p. '+original.page:''}</small><div class="field-page"><label>Página<input name="${key}_page" type="number" min="1" max="${doc.extracted.pages.length}" value="${page}" placeholder="Indica la página" ${key==='issuer_nit'?'':'required'}></label><button class="mvp-link quiet-button" type="button" data-source="${doc.id}" data-key="${key}" data-page="${page}">Inspeccionar fuente</button></div>${page?'':'<small>La página no se detectó: búscala en el documento e indícala.</small>'}<label class="reason-field">Motivo, si corriges o transcribes<input name="${key}_reason" value="${esc(confirmed?.reason??'')}" maxlength="500" placeholder="Ej.: leído de la página original"></label>${key==='issuer_nit'?'<small>Busca el NIT de la entidad de la cuenta. Si el PDF no lo indica, deja este campo vacío y solicita otro soporte. El cotejo quedará pendiente.</small>':key==='concept'?'<small>saldo_cuenta · patrimonio_total · otro. Solo saldo_cuenta permite esta comparación.</small>':key==='ownership'?'<small>100%, 50% o 25%. Titularidad parcial requiere otro alcance.</small>':key==='date'?'<small>Formato AAAA-MM-DD.</small>':key==='balance'?'<small>Formato colombiano: 42.850.000,00. Vacío no equivale a cero.</small>':''}</div>`;
  }).join('')}</div><label class="checkbox-label"><input type="checkbox" name="ack" required><span>Contrasté estos campos con sus páginas originales. Entiendo que confirmar la lectura no verifica autenticidad ni corrección tributaria.</span></label><div class="mvp-actions"><button class="button primary lime">Guardar confirmación de campos</button><a class="mvp-link" href="${href('documentos')}">Volver a soportes</a></div></form>${doc.history.length?`<details class="mvp-audit"><summary>Historial de confirmaciones (${doc.history.length})</summary>${doc.history.map(r=>`<p>${new Date(r.created*1000).toLocaleString('es-CO')} · saldo ${money(r.fields.balance.value)} · p. ${r.fields.balance.page} · ${esc(r.fields.balance.reason||'Lectura confirmada sin cambio')}</p>`).join('')}</details>`:''}</section>`;
}
function intDifference(){
  const c=activeComparison();
  return BigInt(c.difference)===0n?'No hay diferencia en esta comparación acotada. Esto no confirma la declaración.':'Hace falta explicar '+money(c.difference)+' COP de diferencia.';
}
function comparison(){
  const c=snap.comparison;
  if(!c.comparable){
    const draft=snap.documents.find(doc=>doc.kind==='draft');
    const [label,url]=isOwner()?pdfSupportNext(draft?.confirmed?.issuer_nit?'bank':'draft')
      :['Ver soportes compartidos',href('documentos')];
    return `<section class="mvp-comparison"><h2>Aún no se pueden comparar el borrador y el certificado.</h2>
      <ul>${c.blockers.map(b=>`<li>${esc(b)}</li>`).join('')}</ul>
      <div class="support-links">${action(label,url,'secondary')}
        ${isOwner()?`<a class="mvp-link" href="${href('documentos')}">Ver todos los soportes</a>`:''}</div></section>`;
  }
  const cue=!isOwner()?'Inspecciona las dos fuentes y el contexto del titular. Registra tu observación o solicita una aclaración.':BigInt(c.difference)?'Inspecciona ambos saldos y guarda qué podría explicar la diferencia. Si falta información, prepara una solicitud.':'Guarda el contexto para que una persona experta revise el alcance de esta comparación.';
  return `<section class="mvp-comparison"><div class="mvp-top-label">Saldo de la misma cuenta · ${esc(c.account)} · COP</div><h2>Dos fuentes, una pregunta.</h2><div class="mvp-amount-grid">${[['draft',c.draft],['bank',c.bank]].map(([kind,value])=>{const doc=snap.documents.find(d=>d.kind===kind);return `<article class="mvp-amount"><span>${kinds[kind]}</span><strong>${money(value)}</strong><small>v${doc.version} · página ${doc.confirmed.balance.page} · confirmado por el titular</small><br><button class="mvp-link quiet-button" data-source="${doc.id}" data-key="balance" data-page="${doc.confirmed.balance.page}">Ver de dónde sale esta cifra ↗</button></article>`;}).join('')}</div><div class="mvp-difference"><span>${BigInt(c.difference)?'Valores distintos · no es un error confirmado':'Sin diferencia acotada · no es aprobación'}</span><strong>${money(c.difference)}</strong></div><div class="mvp-next"><strong>Siguiente paso</strong>${cue}</div><button type="button" class="mvp-link quiet-button" data-jump="${isOwner()?'context-title':'review-title'}">${isOwner()?'Añadir contexto ahora':'Registrar mi revisión'}</button><details class="mvp-audit"><summary>Por qué estos importes sí son comparables</summary><p>Misma identificación y año del caso, cuenta completa idéntica, COP, cierre anual, titularidad 100 % y concepto individual saldo_cuenta. La diferencia usa centavos enteros, sin una fórmula tributaria ni IA.</p></details></section>`;
}
function exogenaComparisonCard(primary=false){
  const c=snap.exogena_comparison;
  const report=snap.exogena_reports?.[0];
  const row=report?.extracted?.registros?.find(r=>r.fuente.fila===report.confirmation?.row_number);
  if(!c.comparable){
    const [label,url]=exogenaNext();
    return `<section class="mvp-card mvp-exogena-comparison">
      <h2>Falta completar el cotejo</h2><p>${esc(c.reason)}</p>
      <div class="support-links">${action(label,url,primary&&isOwner()?'primary lime':'secondary')}
        ${isOwner()&&url.includes('/campos/')?`<a class="mvp-link" href="${href('documentos/exogena')}">Volver a la fila de Exógena</a>`:''}</div>
    </section>`;
  }
  return `<section class="mvp-card mvp-exogena-comparison"><h2>Exógena y certificado bancario</h2>
    <div class="mvp-amount-grid">
      <article class="mvp-amount"><h3>Saldo reportado en la Exógena</h3><strong>${money(c.exogena)}</strong>
        <small>Hoja ${esc(c.sheet)} · celda ${esc(c.cell)}${isOwner()?'':' · fila compartida'}</small>
        ${isOwner()?`<a class="mvp-link" href="/api/exogena/${c.report_id}/file" download>Descargar Excel original</a>`:''}</article>
      <article class="mvp-amount"><h3>Saldo del certificado</h3><strong>${money(c.bank)}</strong>
        <button class="mvp-link quiet-button" data-source="${c.bank_doc_id}" data-key="balance" data-page="${c.bank_page}">Ver saldo en página ${c.bank_page}</button></article>
    </div>
    <div class="mvp-difference"><span>Diferencia entre las dos fuentes</span><strong>${money(c.difference)}</strong></div>
    <p class="mvp-status">Comparamos los saldos confirmados por el titular. El resultado orienta la revisión de esta cuenta.</p>
    <details class="mvp-audit"><summary>Datos que permiten comparar</summary>
      <p>NIT de la entidad: ${esc(c.issuer_nit)}${c.issuer_cell?` · celda ${esc(c.issuer_cell)} del Excel`:''}</p>
      <button class="mvp-link quiet-button" data-source="${c.bank_doc_id}" data-key="issuer_nit" data-page="${c.issuer_page}">Ver NIT en página ${c.issuer_page}</button>
      ${exogenaUsage(row)}<p class="mvp-status">La diferencia se calcula sobre los valores de las dos fuentes. Una diferencia por sí sola no confirma un error.</p></details>
  </section>`;
}
function review(){
  const exoView=isExogenaCase()||snap.exogena_reports?.length?exogenaComparisonCard(isExogenaCase()):'';
  const top=heading('Por revisar, con contexto.',isExogenaCase()?'Un saldo de cuenta entre la Exógena y el certificado bancario.':'Un saldo de cuenta entre anexo del borrador y certificado bancario.','review')+(isExogenaCase()?'':comparison())+exoView;
  if(!isOwner())return top+`<section class="mvp-card"><h2>Contexto del titular</h2><ul class="mvp-context-list">${snap.notes.map(n=>`<li><strong>${contextKinds[n.kind]}</strong><span class="mvp-role">${n.outdated?'Evidencia anterior':n.superseded?'Sustituida por una propuesta posterior':'Evidencia actual'}</span><p>${esc(n.text)}</p></li>`).join('')||'<li>El titular aún no guardó contexto.</li>'}</ul></section>`+reviewerForm();
  return `${top}<section class="mvp-card"><h2 id="context-title" tabindex="-1">Lo que quieres contarle a tu contador</h2>${activeComparison().comparable&&!snap.prepared&&snap.notes.some(n=>n.kind==='proposal'&&n.outdated)?'<button class="button secondary" type="button" data-action="revalidate-proposal">Revisar propuesta con la evidencia actual</button><p>Revisa la propuesta anterior más abajo y guarda una nueva; no se copiará ni aprobará automáticamente.</p>':''}<p>Una solicitud pide información; una nota añade contexto. Solo una propuesta guardada con las fuentes de este cotejo comparables cambia el estado a preparado. Si cambia la exógena o cualquier soporte, la propuesta anterior pierde vigencia: revísala y guarda una nueva propuesta con la evidencia actual. Ninguna se envía ni aprueba la declaración.</p><form class="mvp-form" id="context-form" data-form="context"><label>Qué vas a guardar<select name="kind" id="context-kind"><option value="note">Nota de contexto</option><option value="request">Solicitud de información — no enviada</option>${snap.active_clarifications?.length?'<option value="response">Respuesta a una aclaración</option>':''}<option value="proposal" ${!activeComparison().comparable?'disabled':''}>Propuesta para revisión profesional</option></select></label>${snap.active_clarifications?.length?`<label id="clarification-selector" hidden>Solicitud que vas a responder<select name="response_to">${snap.active_clarifications.map(r=>`<option value="${esc(r.id)}">${esc(r.text)}</option>`).join('')}</select></label>`:''}<p class="mvp-notice" id="context-explanation">Añade una explicación o pregunta. Una nota no cambia el progreso de preparación.</p><label>Contexto o pregunta<textarea name="text" minlength="5" maxlength="4000" required placeholder="¿Qué explica la diferencia? ¿Qué necesitas confirmar?"></textarea></label><button class="button ${isExogenaCase()&&!activeComparison().comparable?'secondary':'primary lime'}" id="context-submit">Guardar nota de contexto</button></form><ul class="mvp-context-list">${snap.notes.map(n=>`<li><strong>${contextKinds[n.kind]}</strong><small> · ${new Date(n.created*1000).toLocaleString('es-CO')}${n.outdated?' · Evidencia anterior: revisar vigencia':n.superseded?' · Sustituida por una propuesta posterior':''}</small><p>${esc(n.text)}</p></li>`).join('')}</ul></section><div class="mvp-actions">${action('Ver resumen de preparación',href('resumen'),'secondary')}</div>`;
}
function summary(){
  const c=snap.comparison;
  return `${heading('Tu revisión, con contexto.','Preparación del titular, preguntas pendientes y registros de revisión, por separado.','result')}
  <section class="mvp-readiness"><h2>${snap.prepared?'1 de 1 asunto preparado':'0 de 1 asunto preparado'}</h2><p>${snap.prepared?'El titular guardó una propuesta para la evidencia actual. Preparado no significa aprobado.':'No hay una propuesta vigente guardada por el titular.'}</p><p>Revisión humana: <strong>${humanLabel()}</strong>. Declaración no presentada.</p><div class="mvp-actions">${action(snap.prepared?'Revisar propuesta y contexto':next()[0],snap.prepared?href('revisar'):next()[1])}${isOwner()?'<button type="button" class="button secondary" data-jump="sharing">Gestionar acceso de revisión</button>':''}</div></section>
  <div class="mvp-grid"><section class="mvp-card"><h2>Lo que sigue sin resolver</h2>${snap.unresolved?`<ul>${snap.unresolved.map(b=>`<li>${esc(b)}</li>`).join('')}</ul>`:c.comparable?`<p>${intDifference()}</p>`:`<ul>${c.blockers.map(b=>`<li>${esc(b)}</li>`).join('')}</ul>`}<p>Igualar saldos o registrar una revisión acotada no aprueba toda la declaración.</p></section>
  <section class="mvp-card"><div class="mvp-doc-header">${pictogram('folder')}<h2>Informe preliminar</h2></div><p>Exporta fuentes, campos confirmados, contexto y registros de revisión con sus autores anonimizados y su vigencia. No es una declaración ni un cálculo legal del impuesto.</p><div class="mvp-actions"><a class="button secondary" href="/api/cases/${snap.case.id}/report" target="_blank" rel="noopener">Abrir informe</a><a class="button primary lime" href="/api/cases/${snap.case.id}/package" download>Descargar paquete ZIP</a></div><small class="mvp-status">El paquete incluye los PDF actuales completos, notas y textos de revisión, además de la fila de exógena confirmada. Estos contenidos pueden contener datos sensibles. El Excel completo y borradores de solicitud no se incluyen.</small></section></div>
  <details class="mvp-card"><summary style="cursor:pointer;min-height:44px">Importes comparados (no es una estimación de impuesto)</summary>${isExogenaCase()?exogenaComparisonCard():comparison()}</details><details class="mvp-audit"><summary>Actividad guardada en el servidor</summary><ul>${snap.audit.map(a=>`<li>${esc(a.event.replaceAll('_',' '))} · ${new Date(a.created*1000).toLocaleString('es-CO')}</li>`).join('')}</ul></details><div class="mvp-notice"><strong>Desarrollo local, sin conexión DIAN</strong>La revisión compartida usa otra cuenta local; no verifica su condición profesional. Este cotejo usa los valores confirmados. La guía de «Mi año» responde preguntas cuando está disponible.</div>`;
}

function reviewSource(s){
  if(s.kind==='exogena')return `<div class="mvp-source-line"><div><strong>Información exógena · v${s.version}</strong><span>${s.balance!==null&&s.balance!==undefined?`Saldo ${money(s.balance)} · celda ${esc(s.cell)}`:'Sin saldo comparable al registrar'}</span></div>${isOwner()&&(snap.exogena_reports||[]).some(r=>r.id===s.id)?`<a class="mvp-link" href="/api/exogena/${s.id}/file" download>Descargar original revisado</a>`:'<small>Excel completo disponible solo para el titular</small>'}</div>`;
  return `<div class="mvp-source-line"><div><strong>${esc(kinds[s.kind])} · v${s.version}</strong><span>${!isOwner()&&!snap.versions.some(d=>d.id===s.id)?'Datos de versión anterior no compartidos':s.fields?.balance?`Saldo ${money(s.fields.balance.value)} COP · página ${s.fields.balance.page} · confirmación ${s.revision_id}`:'Sin campos confirmados al registrar'}</span></div>${snap.versions.some(d=>d.id===s.id)?`<button class="mvp-link quiet-button" data-source="${s.id}" data-page="${s.fields?.balance?.page??1}">Abrir original revisado</button>`:`<small>${isOwner()?'Original eliminado por el titular':'Original anterior no disponible para esta cuenta'}</small>`}</div>`;
}
function reviewHistory(){
  const events=snap.reviews??[];
  return `<section class="mvp-card mvp-review-history"><div class="mvp-doc-header">${pictogram('reviewer')}<div><h2>Revisión con trazabilidad</h2><span class="mvp-status">${humanLabel()} · declaración no presentada</span></div></div><p>Son registros de otra cuenta local, no una aprobación tributaria. La condición profesional no se verifica en este entorno.</p>${events.length?`<ol class="mvp-context-list">${events.map(r=>`<li class="${(r.outdated&&!r.response_received&&!r.response_pending)||r.access_revoked||r.superseded?'mvp-record-outdated':''}"><strong>${reviewKinds[r.kind]}</strong><small>${esc(r.author_email)} · ${new Date(r.created*1000).toLocaleString('es-CO')}</small><span class="mvp-role">${r.access_revoked?'Acceso revocado · registro histórico':r.superseded?'Sustituido por un registro posterior':r.response_pending?'Solicitud pendiente de respuesta':r.response_received?'Aclaración respondida · pendiente de nueva revisión':r.outdated?'Evidencia o contexto anterior':'Evidencia y contexto actuales'}</span><p>${esc(r.text)}</p><details class="mvp-audit"><summary>Fuentes y versión revisadas</summary>${r.sources.map(reviewSource).join('')}<small class="mvp-fingerprint">Evidencia: ${esc(r.revision)}<br>Contexto: ${esc(r.review_revision)}</small></details></li>`).join('')}</ol>`:'<p>Todavía no hay observaciones de otra cuenta revisora.</p>'}</section>`;
}
function reviewerForm(){
  return `<section class="mvp-card"><h2 id="review-title" tabindex="-1">Tu revisión, con alcance claro.</h2><p>Revisa las fuentes y el contexto del titular. Puedes pedir una aclaración sin cerrar la revisión; una revisión acotada no aprueba la declaración.</p><form class="mvp-form" id="review-form" data-form="review-event"><label>Qué vas a registrar<select name="kind" id="review-kind"><option value="comment">Observación</option><option value="request">Solicitar aclaración al titular</option>${snap.my_answered_clarifications?.length?'<option value="followup">Cerrar seguimiento de mi aclaración</option>':''}<option value="conclusion" ${!activeComparison().comparable?'disabled':''}>Registrar revisión acotada</option></select></label>${snap.my_answered_clarifications?.length?`<label id="followup-selector" hidden>Aclaración que vas a cerrar<select name="request_id">${snap.my_answered_clarifications.map(r=>`<option value="${esc(r.id)}">${esc(r.text)}</option>`).join('')}</select></label>`:''}<p class="mvp-notice" id="review-explanation">Una observación no completa la revisión ni modifica los importes.</p><label>Observación, pregunta o alcance revisado<textarea name="text" minlength="5" maxlength="4000" required placeholder="Qué observaste, qué falta aclarar y qué fuentes revisaste."></textarea></label><label class="checkbox-label" id="review-scope" hidden><input type="checkbox" name="ack_scope"><span>Revisé las fuentes y el contexto de este saldo individual. Este registro no acredita autenticidad, aprobación tributaria ni presentación de la declaración.</span></label><button class="button primary lime" id="review-submit">Guardar observación</button></form></section>`;
}
function sharing(){
  if(!isOwner())return '';
  const grants=snap.access??[];
  return `<section class="mvp-card mvp-sharing"><div class="mvp-doc-header">${pictogram('reviewer')}<h2 id="sharing" tabindex="-1">Compartir para una revisión</h2></div><p>Esta cuenta podrá leer y descargar los PDF actuales completos, consultar el contexto y el texto de las revisiones, y registrar su revisión. De la exógena verá solo la fila confirmada; no tendrá acceso al Excel completo. No verá borradores de solicitudes ni podrá modificar cifras o compartir el caso.</p><div class="mvp-notice"><strong>Solo cuentas de este servidor</strong>No se envía correo ni hay enlace público. Puedes revocar el acceso; los archivos que ya se hayan descargado no se pueden recuperar. Usa únicamente datos sintéticos en este entorno.</div><form class="mvp-form" data-form="share"><label>Correo de la cuenta revisora<input name="email" type="email" required autocomplete="off" maxlength="200" placeholder="cuenta-revisora@ejemplo.test"></label><label class="checkbox-label"><input type="checkbox" name="ack_access" required><span>Quiero dar acceso a esta cuenta y entiendo qué podrá consultar y descargar.</span></label><button class="button primary lime">Dar acceso al caso</button></form>${grants.length?`<ul class="mvp-context-list">${grants.map(g=>`<li><strong>${esc(g.email)}</strong><span class="mvp-role">${g.revoked!==null?'Acceso revocado':'Acceso activo · persona revisora'}</span>${g.revoked===null?`<button class="mvp-link quiet-button" data-action="revoke-access" data-id="${g.id}" data-email="${esc(g.email)}">Revocar acceso</button>`:''}</li>`).join('')}</ul>`:''}</section>`;
}

function eraseCaseForm(){
  return `<details class="mvp-card">
    <summary>Eliminar este caso</summary>
    <p>Se eliminan sus soportes, versiones, notas y accesos de este servidor. Las copias y archivos ya descargados se administran por separado.</p>
    <form class="mvp-form" data-form="erase-case">
      <label>Escribe ELIMINAR para confirmar<input name="confirmation" required pattern="ELIMINAR" autocomplete="off"></label>
      <button class="button secondary" type="submit">Eliminar caso definitivamente</button>
    </form>
  </details>`;
}

async function render(focus=true){
  const current=++renderId;
  try{
    const parts=path();
    if(!session.user){isaChat=null;app.innerHTML=auth();renderedRoute=location.hash;if(focus){const title=document.querySelector('.mvp-card h2');title.setAttribute('tabindex','-1');title.focus();}return;}
    if(parts[0]!=='caso'){
      cases=(await api('/api/cases')).cases;
      if(current!==renderId)return;
      snap=null;isaChat=null;app.innerHTML=caseList();
    }else{
      const data=await api('/api/cases/'+parts[1]);
      if(current!==renderId)return;
      snap=data;syncIsa();const view=parts[2]||'inicio';
      const content={inicio:overview,'mi-anio':()=>annualPage(parts),revisar:review,documentos:()=>documents(parts[3]),resumen:summary,campos:()=>fieldsPage(parts[3])}[view]||overview;
      const owner=isOwner();
      let html=content();
      if(view==='revisar')html+=reviewHistory();
      if(view==='resumen')html+=reviewHistory()+sharing()+(owner?eraseCaseForm():'');
      app.innerHTML=shell(html,view==='campos'?'documentos':view);
      if(!owner){
        const notice=document.createElement('div');notice.className='mvp-notice mvp-access-banner';notice.innerHTML='<strong>Estás revisando un caso compartido.</strong>Puedes consultar y registrar observaciones. Solo el titular cambia documentos, cifras y preparación.';app.querySelector('main').prepend(notice);
      }
    }
    renderedRoute=location.hash;
    if(focus){
      const id=supportHeading(parts);
      const section=id?document.getElementById(id):null;
      if(section){
        section.focus({preventScroll:true});
        section.scrollIntoView({block:'start'});
      }else{
        window.scrollTo(0,0);
        document.querySelector('h1')?.focus({preventScroll:true});
      }
    }
  }catch(error){if(dialog.open)dialog.close();dialog.innerHTML='';snap=null;isaChat=null;app.innerHTML=shell(`<h1>No pudimos abrir este espacio.</h1><p class="mvp-error" role="alert">${esc(error.message)}</p><a class="mvp-link" href="#/casos">Volver a mis casos</a>`);}
}

async function askIsa(form,question,focus){
  if(!form||form.dataset.pending==='yes'||app.querySelector('#evidence-changed'))return;
  const chat=syncIsa();
  if(!chat)return;
  const panel=form.closest('.isa-dialog'),pick=panel.querySelector('#isa-goal');
  const field=form.elements.question,button=form.querySelector('button[type=submit]');
  const output=panel.querySelector('.isa-status'),input=field.value;
  const conversation=panel.querySelector('.isa-conversation'),thread=panel.querySelector('.isa-thread');
  const suggestions=panel.querySelector('.isa-suggestions');
  const keepFocus=panel.contains(document.activeElement)&&document.activeElement!==field;
  const caseId=snap.case.id;
  thread.querySelector('.isa-failed')?.remove();
  panel.querySelector('.isa-intro').hidden=true;
  thread.insertAdjacentHTML('beforeend',`<li class="isa-turn" tabindex="-1"><p class="isa-question">${esc(question)}</p>
    <div class="isa-answer isa-pending"><span class="isa-activity" aria-hidden="true"></span> Consultando tu caso…</div></li>`);
  const turn=thread.lastElementChild;
  if(keepFocus)turn.focus({preventScroll:true});
  conversation.scrollTop=conversation.scrollHeight;
  form.dataset.pending='yes';
  button.disabled=true;
  pick.disabled=true;
  suggestions.inert=true;
  output.textContent='Isa está consultando tu caso.';
  try{
    const result=await api('/api/cases/'+caseId+'/guide-question',{
      question,goal:chat.goal,focus,previous_topic:chat.turns.at(-1)?.result.topic,
      previous_amount:chat.turns.at(-1)?.result.amount,
      previous_guidance:chat.turns.at(-1)?.result.guidance?.id,
    });
    if(!form.isConnected||chat!==isaChat||path()[1]!==caseId)return;
    if(JSON.stringify(result.evidence)!==annualStamp(snap.annual)||result.revision!==snap.revision){
      turn.remove();
      await refreshEvidence();
      toast('Tus soportes cambiaron. Vuelve a preguntar con los datos actualizados.');
      return;
    }
    chat.turns.push({question,result});
    if(chat.turns.length>4){chat.turns.shift();thread.firstElementChild.remove();}
    const atEnd=conversation.scrollHeight-conversation.scrollTop-conversation.clientHeight<32;
    turn.innerHTML=isaReply(question,result);
    turn.classList.add('isa-arrived');
    suggestions.innerHTML=isaSuggestions(Number(panel.dataset.stage),chat.goal,result.topic,result.simplified,result.followup,Boolean(result.guidance),panel.hasAttribute('data-sign-page'));
    if(panel.open&&atEnd&&!dialog.open){
      conversation.scrollTop+=turn.getBoundingClientRect().top-conversation.getBoundingClientRect().top-12;
    }
    output.textContent=[result.orientation,result.text,result.amount==null?'':money(result.amount)].filter(Boolean).join(' ');
    if(!focus&&field.value===input&&input.trim()===question)field.value='';
  }catch(error){
    if(!form.isConnected||chat!==isaChat||path()[1]!==caseId)return;
    if(error.status===409){turn.remove();await refreshEvidence();toast(error.message);}
    else{
      const detail=error.status?error.message:'No pude consultar el caso en este momento.';
      turn.classList.add('isa-failed');
      turn.querySelector('.isa-answer').outerHTML=`<div class="isa-answer"><p>${esc(detail)}</p>
        <button type="button" class="mvp-link quiet-button" data-isa-question="${esc(question)}"${focus?` data-isa-topic="${focus}"`:''}>Reintentar pregunta</button></div>`;
      conversation.scrollTop=conversation.scrollHeight;
      output.textContent=detail;
    }
  }finally{
    form.dataset.pending='no';
    button.disabled=false;
    pick.disabled=false;
    suggestions.inert=false;
  }
}

function fileBase64(file){
  return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(new Error('No pudimos leer el archivo.'));reader.readAsDataURL(file);});
}

async function uploadFile(kind,file,caseId,form,details={}){
  if(!file || file.size>10*1024*1024 || !file.name.toLowerCase().endsWith('.pdf'))throw new Error('Selecciona un PDF de hasta 10 MiB.');
  const base64=await fileBase64(file);
  const payload={kind,name:file.name,base64,...details},url='/api/cases/'+caseId+'/upload';
  return form?submitOnce(form,url,payload):api(url,payload);
}

async function advanceAnnual(form,page='mi-anio'){
  form.dataset.dirty='no';
  form.dataset.pending='no';
  authChannel?.postMessage('evidence');
  if(location.hash!==href(page))location.hash=href(page);
  else{
    await render(false);
    document.querySelector('#annual-task-title')?.focus();
  }
}

async function renderSignStep(form){
  if(form)form.dataset.dirty='no';
  await render(false);
  const title=app.querySelector('#annual-task-title');
  title?.scrollIntoView({block:'start'});
  title?.focus({preventScroll:true});
}

function keepSignEdits(draft,form){
  if(!form)return;
  const data=new FormData(form);
  draft.facts=data.getAll('fact');
  if(!form.hasAttribute('data-sign-readings')){
    draft.raw=Object.fromEntries([...signAmountKeys,'balance_kind'].map(key=>[key,data.get(key)??'']));
  }
}

app.addEventListener('submit',async event=>{
  const form=event.target;if(!form.matches('[data-form]'))return;
  if(form.dataset.pending==='yes'){event.preventDefault();return;}
  const caseId=snap?.case.id, evidenceRevision=snap?.revision,reviewRevision=snap?.review_revision,grantId=snap?.grant_id;
  event.preventDefault();
  const type=form.dataset.form;
  if(type==='guide-question'){await askIsa(form,form.elements.question.value.trim());return;}
  if(type==='sign-start'){
    const draft=syncSign(),method=new FormData(form).get('method');
    if(!draft||!['pdf','manual'].includes(method))return;
    draft.lastMethod=method;
    draft.mode=method;
    if(method==='pdf')draft.notice=null;
    await renderSignStep(form);
    return;
  }
  if(type==='sign-upload'){
    const draft=syncSign(),file=new FormData(form).get('file'),btn=form.querySelector('[data-f210-read]');
    if(!draft)return;
    if(!file?.name.toLowerCase().endsWith('.pdf')||file.size>10*1024*1024){
      formError(form,new Error('Selecciona un PDF de hasta 10 MiB.'));
      return;
    }
    form.querySelector('.mvp-error')?.remove();
    form.dataset.pending='yes';
    btn.disabled=true;btn.textContent='Leyendo PDF…';
    const isCurrent=()=>form.isConnected&&signDraft===draft&&path()[1]===caseId&&path()[3]==='antes-de-firmar';
    try{
      const base64=await fileBase64(file);
      if(!isCurrent())return;
      const parsed=await api(`/api/cases/${caseId}/inspect-f210`,{name:file.name,base64});
      if(!isCurrent())return;
      if(parsed.anio_coincide===false||parsed.titular_coincide===false){
        throw new Error(parsed.anio_coincide===false?`Este PDF es de ${parsed.anio}. Elige un borrador de ${snap.case.year}.`:'La identificación del PDF no coincide con la de este caso.');
      }
      if(parsed.state!=='datos_extraidos'){
        draft.notice=parsed.notice||'No pudimos leer las cifras de esta copia. Escríbelas a mano.';
        draft.mode='manual';
      }else{
        // Start with this file's values only. Never mix figures from two drafts.
        draft.values=parsed.values;
        draft.raw=null;
        const complete=['gross','withholding','balance','balance_kind'].every(key=>draft.values[key]!=null);
        draft.mode=complete?'review':'manual';
        draft.notice=complete?null:'Leímos parte del PDF. Revisa las cifras y completa las que faltan.';
      }
      await renderSignStep(form);
    }catch(error){
      if(isCurrent())formError(form,error);
    }finally{
      form.dataset.pending='no';
      btn.disabled=false;btn.textContent='Leer PDF del borrador';
    }
    return;
  }
  if(type==='sign-check'){
    const draft=syncSign(),data=new FormData(form);
    if(!draft)return;
    try{
      if(!form.hasAttribute('data-sign-readings')){
        const values={balance_kind:data.get('balance_kind')};
        for(const key of signAmountKeys){
          try{values[key]=pesos(data.get(key));}
          catch(error){
            const input=form.elements[key],details=input.closest('details');
            if(details)details.open=true;
            input.focus();
            throw error;
          }
        }
        if(['gross','withholding','balance','balance_kind'].some(key=>values[key]==null))throw new Error('Completa las cifras principales antes de comparar.');
        draft.values=values;
      }
      draft.raw=null;draft.facts=data.getAll('fact');draft.compared=true;
    }catch(error){formError(form,error);return;}
    await renderSignStep(form);
    return;
  }
  const button=event.submitter||form.querySelector('button[type=submit]')||form.querySelector('button:not([type=button])'),old=button.textContent;
  button.disabled=true;button.textContent=['upload','annual-upload'].includes(type)?'Leyendo el PDF…':
    type==='annual-exogena'?'Leyendo el Excel…':'Guardando…';
  form.dataset.pending='yes';
  try{
    const values=new FormData(form);
    form.querySelector('.mvp-error')?.remove();
    if(type==='register'||type==='login'){
      session=await api('/api/auth/'+type,{email:values.get('email'),password:values.get('password')});form.dataset.dirty='no';authChannel?.postMessage('changed');location.hash='/casos';await render();
    }else if(type==='forgot'){
      const result=await api('/api/auth/forgot',{email:values.get('email')});toast(result.message);
    }else if(type==='reset'){
      await api('/api/auth/reset',{token:values.get('token'),password:values.get('password')});form.dataset.dirty='no';session={user:null,csrf:null};authChannel?.postMessage('changed');location.hash='/login';toast('Contraseña actualizada. Inicia sesión de nuevo.');
    }else if(type==='case'){
      const data=Object.fromEntries(values);
      data.label=data.label.trim()||'Mi renta '+data.year;
      const result=await submitOnce(form,'/api/cases',data);form.dataset.dirty='no';location.hash='/caso/'+result.id+'/'+caseHome(data);
    }else if(type==='annual-profile'){
      await submitOnce(form,'/api/cases/'+caseId+'/annual-profile',{employments:values.get('employments')});
      await advanceAnnual(form);
    }else if(type==='annual-tax'){
      await submitOnce(form,'/api/cases/'+caseId+'/annual-answers',{
        group:form.dataset.group,answers:Object.fromEntries(values),revision:snap.annual.tax_revision,
      });
      await advanceAnnual(form,'mi-anio/calculo');
      toast('Guardamos tus respuestas.');
    }else if(type==='annual-receipt'){
      await uploadFile(receiptKind,values.get('file'),caseId,form,{ack_receipt:values.get('receipt')==='on'});
      await advanceAnnual(form,'mi-anio/constancia');
    }else if(type==='annual-upload'){
      await uploadFile(form.dataset.kind,values.get('file'),caseId,form);
      await advanceAnnual(form);
    }else if(type==='annual-fields'){
      const doc=snap.annual.certificates.find(d=>d.id===form.dataset.doc);
      const fields=Object.fromEntries(Object.keys(employmentLabels).map(key=>[key,{
        value:values.get(key),page:values.get(key+'_page'),reason:values.get('reason')||'',
      }]));
      await submitOnce(form,'/api/documents/'+doc.id+'/confirm',{fields,expected_revision:doc.revision_id});
      await advanceAnnual(form,form.dataset.return==='calculo'?'mi-anio/calculo':'mi-anio');
    }else if(type==='upload'){
      const result=await uploadFile(form.dataset.kind,values.get('file'),caseId,form);form.dataset.dirty='no';toast(result.duplicate?'Ese archivo ya era la versión actual.':'Documento recibido. Ahora confirma los campos.');location.hash='/caso/'+caseId+'/campos/'+result.id;authChannel?.postMessage('evidence');await render();
    }else if(type==='exogena'||type==='annual-exogena'){
      const guided=type==='annual-exogena';
      const file=values.get('file');
      if(!file || file.size>10*1024*1024 || !file.name.toLowerCase().endsWith('.xlsx'))throw new Error('Selecciona un XLSX de hasta 10 MiB.');
      const base64=await fileBase64(file);
      const save=guided||button.value==='save';
      const payload={name:file.name,base64,save,expected_report_id:snap.exogena_reports?.[0]?.id??null,...(guided?{match_case:true}:{})};
      const result=await (save?submitOnce(form,'/api/cases/'+caseId+'/exogena',payload):api('/api/cases/'+caseId+'/exogena',payload));
      if(guided){await advanceAnnual(form);return;}
      if(save){form.dataset.dirty='no';authChannel?.postMessage('evidence');await render(path()[3]==='exogena');toast(result.duplicate?'Ese reporte ya era la versión actual.':'Reporte guardado. Revisa el saldo de tu cuenta.');return;}
      const output=document.querySelector('#exogena-results');
      if(!output || snap?.case.id!==caseId)return;
      output.innerHTML=`<h3>Reporte ${esc(result.anio)} · ${result.registros.length} registros</h3>${result.anio!==snap.case.year?'<p class="mvp-error" role="alert">El año del reporte no coincide con el del caso. No uses estas cifras como evidencia del caso.</p>':''}${result.titular_coincide===false?'<p class="mvp-error" role="alert">La identificación del reporte no coincide con la del caso. No uses estas cifras como evidencia del caso.</p>':result.titular_coincide===null?'<p class="mvp-notice">No se pudo contrastar la identificación del titular. Revísala en el Excel original.</p>':''}<p>Consulta temporal. Los importes no están confirmados ni se guardaron. El archivo sigue seleccionado si deseas guardarlo.</p><ul class="mvp-context-list">${result.registros.map(r=>`<li><strong>${esc(r.detalle)}</strong><p>${reportedMoney(r.valor)} · hoja ${esc(r.fuente.hoja)}, celda ${esc(r.fuente.valor)}</p><small>${r.reportante?'Reportante: '+esc(r.reportante)+'. ':'Reportante no indicado. '}${esc(r.informacion_adicional)}</small>${exogenaUsage(r)}</li>`).join('')}</ul>`;
      form.dataset.dirty='no';
    }else if(type==='erase-case'){
      const result=await api('/api/cases/'+caseId+'/erase',{confirm:values.get('confirmation')});
      form.dataset.dirty='no';
      clearPrivateView();
      authChannel?.postMessage('access');
      location.hash='/casos';
      await render();
      toast(result.cleanup_pending?'Caso eliminado. Quedan archivos por retirar al reiniciar el servidor.':'Caso eliminado de este servidor.');
    }else if(type==='exogena-confirm'){
      const report=snap.exogena_reports?.[0];
      await submitOnce(form,'/api/cases/'+caseId+'/exogena-confirm',{report_id:report.id,row_number:Number(values.get('row')),expected_confirmation:report.confirmation?.id??0,ack:values.get('ack')==='on'});
      form.dataset.dirty='no';authChannel?.postMessage('evidence');await render(path()[3]==='exogena');toast('Fila confirmada por ti. No es una revisión tributaria.');
    }else if(type==='fields'){
      const fields=Object.fromEntries(Object.keys(labels).map(key=>[key,{value:values.get(key),page:values.get(key+'_page'),reason:values.get(key+'_reason')}]));
      const doc=snap.documents.find(d=>d.id===form.dataset.doc);
      await submitOnce(form,'/api/documents/'+form.dataset.doc+'/confirm',{fields,expected_revision:doc.revision_id});form.dataset.dirty='no';toast('Lectura confirmada por ti. Sin verificación profesional.');location.hash='/caso/'+caseId+'/revisar';authChannel?.postMessage('evidence');await render();
    }else if(type==='context'){
      await submitOnce(form,'/api/cases/'+caseId+'/notes',{kind:values.get('kind'),text:values.get('text'),revision:evidenceRevision,review_revision:reviewRevision,response_to:values.get('response_to')});form.dataset.dirty='no';toast(values.get('kind')==='proposal'?'Propuesta guardada. Preparado no significa aprobado.':'Contexto guardado en el servidor.');authChannel?.postMessage('evidence');await render(false);
    }else if(type==='share'){
      const result=await submitOnce(form,'/api/cases/'+caseId+'/access',{email:values.get('email'),ack_access:values.get('ack_access')==='on'});form.dataset.dirty='no';toast(result.already_shared?'Esta cuenta ya tenía acceso al caso.':'Acceso otorgado a esa cuenta local. No se envió ningún correo.');authChannel?.postMessage('access');await render(false);
    }else if(type==='review-event'){
      await submitOnce(form,'/api/cases/'+caseId+'/reviews',{kind:values.get('kind'),text:values.get('text'),ack_scope:values.get('ack_scope')==='on',review_revision:reviewRevision,grant_id:grantId,request_id:values.get('request_id')});form.dataset.dirty='no';toast(values.get('kind')==='conclusion'?'Revisión acotada registrada. La declaración no está aprobada ni presentada.':'Registro guardado para el titular. No se envió ningún correo.');authChannel?.postMessage('review');await render(false);
    }
  }catch(error){
    if(error.status===404&&type==='review-event'){clearPrivateView();await render(false);toast('El caso ya no está disponible. No se guardó la revisión; el acceso pudo haberse revocado.');}
    else formError(form,error);
  }finally{form.dataset.pending='no';if(button.isConnected){button.disabled=false;button.textContent=old;}}
});
app.addEventListener('input',event=>{const form=event.target.closest('form');if(form&&form.dataset.form!=='guide-question')form.dataset.dirty='yes';});
app.addEventListener('change',event=>{
  if(event.target.matches('#isa-goal')){
    const chat=syncIsa(),goal=event.target.value;
    if(chat&&Object.hasOwn(isaGoals,goal)){
      chat.goal=goal;
      const panel=event.target.closest('.isa-dialog');
      panel.querySelector('.isa-suggestions').innerHTML=isaSuggestions(Number(panel.dataset.stage),goal,undefined,false,null,false,panel.hasAttribute('data-sign-page'));
    }
    return;
  }
  const form=event.target.closest('form');if(form&&form.dataset.form!=='guide-question')form.dataset.dirty='yes';
  if(event.target.matches('input[name$="_page"]')){
    const source=event.target.closest('.field-box')?.querySelector('[data-source]');
    if(source)source.dataset.page=event.target.value;
  }
  if(event.target.id==='context-kind'){
    const kind=event.target.value;
    const clarification=document.querySelector('#clarification-selector');if(clarification)clarification.hidden=kind!=='response';
    document.querySelector('#context-explanation').textContent={note:'Una nota añade contexto. No cambia el progreso de preparación.',request:'Una solicitud pide información. Se guarda como borrador; no se envía y no cambia el progreso.',proposal:'Una propuesta con evidencia actual cambia el asunto a preparado. No constituye aprobación ni revisión profesional.',response:'La respuesta queda vinculada a la solicitud y requiere una nueva revisión.'}[kind];
    document.querySelector('#context-submit').textContent={note:'Guardar nota de contexto',request:'Guardar borrador de solicitud',proposal:'Guardar propuesta y marcar preparado',response:'Guardar respuesta a la aclaración'}[kind];
  }
  if(event.target.id==='review-kind'){
    const kind=event.target.value,conclusion=kind==='conclusion',scope=document.querySelector('#review-scope');
    scope.hidden=!conclusion;scope.querySelector('input').required=conclusion;const followup=document.querySelector('#followup-selector');if(followup)followup.hidden=kind!=='followup';
    document.querySelector('#review-explanation').textContent={comment:'Una observación no completa la revisión ni modifica los importes.',request:'El titular verá tu pregunta en el caso. No se envía correo; el estado será requiere aclaración.',followup:'Cierra solo el seguimiento de tu aclaración respondida. No valida cifras ni aprueba la declaración.',conclusion:'Registra únicamente el alcance de los soportes y contexto revisados. Cambios posteriores dejarán este registro como anterior. No aprueba toda la declaración.'}[kind];
    document.querySelector('#review-submit').textContent={comment:'Guardar observación',request:'Guardar solicitud de aclaración',followup:'Cerrar seguimiento de la aclaración',conclusion:'Guardar revisión acotada'}[kind];
  }
});
app.addEventListener('click',async event=>{
  const routeLink=event.target.closest('a[href^="#/"]');
  if(routeLink&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey&&!event.altKey){
    event.preventDefault();
    if(routeLink.getAttribute('href')===location.hash){
      if(routeLink.hasAttribute('data-isa-task-route')){
        closeIsa();app.querySelector('#annual-task-title')?.focus();
      }
      return;
    }
    if(app.querySelector('form[data-pending="yes"]:not([data-form="guide-question"])'))return toast('Espera a que termine el envío antes de cambiar de vista.');
    if(dirtyForm())return askNavigation(routeLink.getAttribute('href'),routeLink);
    location.hash=routeLink.getAttribute('href');
    return;
  }
  const source=event.target.closest('[data-source]');
  if(source){openSource(source.dataset.source,Number(source.dataset.page)||1,source.dataset.key,source);return;}
  const jump=event.target.closest('[data-jump]');
  if(jump){
    const target=document.getElementById(jump.dataset.jump);
    target?.focus({preventScroll:true});
    target?.scrollIntoView({block:'start'});
    return;
  }
  const isaTrigger=event.target.closest('[data-isa-open],[data-isa-focus]');
  if(isaTrigger){
    const panel=openIsa(isaTrigger),topic=isaTrigger.dataset.isaFocus;
    if(panel&&topic)await askIsa(panel.querySelector('.isa-form'),isaQuestions[topic],topic);
    return;
  }
  if(event.target.closest('[data-isa-close]')){
    closeIsa();
    return;
  }
  const question=event.target.closest('[data-isa-question]');
  if(question){
    await askIsa(question.closest('.isa-dialog').querySelector('.isa-form'),question.dataset.isaQuestion,question.dataset.isaTopic);
    return;
  }
  if(event.target.closest('[data-isa-task]')){
    closeIsa();
    const task=app.querySelector('#annual-task-title');
    task?.focus({preventScroll:true});task?.scrollIntoView({block:'start'});
    return;
  }
  const signMode=event.target.closest('[data-sign-mode]');
  if(signMode){
    const draft=syncSign(),form=app.querySelector('.sign-form');
    if(!draft||form?.dataset.pending==='yes')return;
    if(form?.dataset.form==='sign-check')keepSignEdits(draft,form);
    draft.mode=signMode.dataset.signMode==='choose'?null:'manual';
    await renderSignStep(form);
    return;
  }
  if(event.target.closest('[data-sign-sample]')){
    const draft=syncSign();
    if(!draft)return;
    draft.values=Object.fromEntries(Object.entries(signSample).map(([key,value])=>[key,key==='balance_kind'?value:pesos(value)]));
    draft.mode='manual';draft.raw=null;draft.notice=null;
    await renderSignStep(app.querySelector('.sign-form'));
    return;
  }
  if(event.target.closest('[data-sign-edit]')){
    const draft=syncSign();
    if(draft){draft.compared=false;draft.mode='manual';await renderSignStep();}
    return;
  }
  if(event.target.closest('[data-sign-copy]')){
    try{await navigator.clipboard.writeText(document.querySelector('#sign-message-text').value);toast('Mensaje copiado. Tú decides a quién enviarlo.');}
    catch{toast('No pudimos copiar el mensaje. Selecciónalo y cópialo a mano.');}
    return;
  }
  const copy=event.target.closest('[data-isa-copy]');
  if(copy){
    const status=copy.closest('.isa-dialog').querySelector('.isa-status');
    try{await navigator.clipboard.writeText(copy.dataset.isaCopy);status.textContent=copy.textContent='Pregunta copiada';}
    catch{status.textContent=copy.textContent='Selecciona el texto para copiarlo';}
    return;
  }
  const button=event.target.closest('[data-action]');if(!button)return;
  try{
    const action=button.dataset.action;
    if(action==='revalidate-proposal'){const select=document.querySelector('#context-kind'), field=document.querySelector('#context-form textarea');if(select&&field){select.value='proposal';select.dispatchEvent(new Event('change',{bubbles:true}));field.focus();field.scrollIntoView({block:'center'});}return;}
    if(action==='refresh-evidence'){
      if(dirtyForm()){
        dialog.innerHTML='<h2 id="source-title">¿Actualizar la evidencia?</h2><p>Lo guardado en el servidor se conserva. Los cambios sin guardar de esta vista se descartarán; cópialos si quieres conservarlos.</p><div class="mvp-actions"><button class="button secondary" data-close>Conservar mis cambios</button><button class="button primary lime" data-refresh-confirm>Actualizar y descartar cambios sin guardar</button></div>';returnFocus=button;dialog.showModal();
      }else await render(false);
    }
    if(action==='logout'){
      if(app.querySelector('form[data-pending="yes"]:not([data-form="guide-question"])'))return toast('Espera a que termine el envío antes de salir.');
      if(dirtyForm())return askNavigation('logout',button);
      await logout();
    }
    if(action==='samples'){
      const caseId=snap.case.id;
      if(snap.case.identity!=='1000000001'||snap.case.year!=='2025')throw new Error('Las muestras usan identificación 1000000001 y año 2025. Crea un caso sintético con esos datos.');
      const missing=['draft','bank'].filter(kind=>!snap.documents.some(d=>d.kind===kind));
      if(!missing.length)throw new Error('Las muestras no reemplazan tus archivos. Usa un caso nuevo para probar.');
      button.disabled=true;button.textContent='Cargando y extrayendo PDFs sintéticos…';
      for(const kind of missing){
        const response=await fetch('/samples/'+kind+'.pdf');
        if(!response.ok)throw new Error('No encontramos la muestra. Puedes cargar tu propio PDF compatible.');
        await uploadFile(kind,new File([await response.blob()],kind+'-sintetico.pdf',{type:'application/pdf'}),caseId);
      }
      toast('PDFs sintéticos recibidos. Falta confirmar los campos.');await render(false);
    }
    if(action==='delete'){
      const receipt=button.dataset.id===snap.annual?.receipt?.id;
      const labor=snap.annual?.certificates.some(doc=>doc.id===button.dataset.id);
      const impact=receipt?'Se retirará la constancia de este expediente.':
        labor?'El borrador se actualizará con los certificados que queden en el caso.':
        'Las propuestas y revisiones sobre esa evidencia quedarán desactualizadas. Las notas y registros conservan su trazabilidad histórica.';
      dialog.innerHTML=`<h2 id="source-title">¿Eliminar este soporte?</h2><p>Se eliminarán el archivo y todas sus versiones. ${impact}</p><div class="mvp-actions"><button class="button secondary" data-close>Cancelar</button><button class="button primary" data-delete="${button.dataset.id}">Eliminar todas las versiones</button></div>`;returnFocus=button;dialog.showModal();
    }
    if(action==='delete-exogena'){
      dialog.innerHTML='<h2 id="source-title">¿Eliminar los reportes de exógena?</h2><p>Se eliminarán todas las versiones y confirmaciones del caso. Las notas y revisiones se conservarán como anteriores. Los archivos ya descargados o incluidos en paquetes no se eliminan.</p><div class="mvp-actions"><button class="button secondary" data-close>Cancelar</button><button class="button primary" data-delete-exogena>Eliminar todas las versiones</button></div>';returnFocus=button;dialog.showModal();
    }
    if(action==='revoke-access'){
      dialog.innerHTML=`<h2 id="source-title">¿Revocar el acceso de esta cuenta?</h2><p><strong>${esc(button.dataset.email)}</strong> dejará de abrir este caso, sus originales e informes y de guardar revisiones. Sus registros se conservarán como históricos. No se pueden recuperar archivos ya descargados.</p><div class="mvp-actions"><button class="button secondary" data-close>Conservar acceso</button><button class="button primary lime" data-revoke="${button.dataset.id}">Revocar acceso al caso</button></div>`;returnFocus=button;dialog.showModal();
    }
  }catch(error){toast(error.message);if(button.isConnected){button.disabled=false;if(button.dataset.action==='samples')button.textContent='Cargar ambos archivos de prueba';}}
});

let viewer=null;
async function logout(){
  await api('/api/auth/logout',{});session={user:null,csrf:null};snap=null;isaChat=null;signDraft=null;cases=[];dialog.innerHTML='';authChannel?.postMessage('changed');location.hash='/login';await render();
}
function openSource(id,page=1,key,button){
  const doc=snap.versions.find(d=>d.id===id)??snap.annual?.certificates.find(d=>d.id===id)??
    (snap.annual?.receipt?.id===id?snap.annual.receipt:null);
  if(!doc)return toast('Esta fuente ya no está disponible.');
  if(!Number.isInteger(page)||page<1||page>doc.extracted.pages.length)return toast('Indica una página existente del documento.');
  viewer={doc,page,key,zoom:1};returnFocus=button;drawSource();dialog.showModal();dialog.querySelector('[data-close]').focus();
}
function drawSource(){
  const {doc,page,key}=viewer,field=key?doc.extracted.fields[key]:null,confirmed=key?doc.confirmed?.[key]:null,dimensions=doc.extracted.pages[page-1];
  const fieldLabel=employmentKinds.includes(doc.kind)?employmentLabels[key]:labels[key];
  const corrected=confirmed&&(confirmed.value!==field?.value||confirmed.page!==field?.page);
  const box=field?.page===page&&!corrected?field.bbox:null;
  const highlight=box?`<span class="source-highlight" aria-hidden="true" style="left:${100*Math.max(0,box[0]-4)/dimensions.width}%;top:${100*Math.max(0,box[1]-5)/dimensions.height}%;width:${100*(box[2]-box[0]+8)/dimensions.width}%;height:${100*(box[3]-box[1]+10)/dimensions.height}%"></span>`:'';
  dialog.innerHTML=`<div class="mvp-viewer-header"><div><h2 id="source-title">${esc(kinds[doc.kind])} · versión ${doc.version}</h2><p class="mvp-status">${esc(doc.name)} · Documento recibido, no verificado profesionalmente</p></div><button class="button secondary" data-close aria-label="Cerrar documento">✕</button></div><div class="mvp-viewer-controls"><button class="button secondary" data-page-change="-1" ${page===1?'disabled':''}>Anterior</button><strong>Página ${page} de ${doc.extracted.pages.length}</strong><button class="button secondary" data-page-change="1" ${page===doc.extracted.pages.length?'disabled':''}>Siguiente</button><a class="mvp-link" href="/api/documents/${doc.id}/file" download>Descargar PDF original</a></div>${key?`<div class="mvp-notice"><strong>${esc(fieldLabel)}</strong>Original extraído: ${esc(field?.raw||'No detectado')}. ${confirmed?'Lectura confirmada por ti: '+esc(['balance','wages','withholding'].includes(key)?money(confirmed.value):confirmed.value)+' · p. '+confirmed.page+'.':'Aún sin confirmación.'}${corrected?' Valor corregido/transcrito por ti: se muestra la página indicada sin inventar una ubicación exacta.':''}</div>`:''}<div class="mvp-page-image"><img src="/api/documents/${doc.id}/page/${page}" alt="Página ${page} del PDF original ${esc(doc.name)}">${highlight}</div><small class="mvp-status" style="overflow-wrap:anywhere">SHA-256: ${doc.sha}. La imagen proviene de este PDF; el marco solo localiza texto extraído, no valida su contenido.</small>`;
  if(!isOwner()&&key){const notice=dialog.querySelector('.mvp-notice');notice.innerHTML=notice.innerHTML.replaceAll('por ti:','por el titular:');}
  const chrome=document.createElement('div');chrome.className='source-chrome';
  const zoom=document.createElement('button');zoom.className='button secondary';zoom.dataset.zoom='toggle';
  zoom.textContent=viewer.zoom===1?'Ampliar':'Reducir';zoom.setAttribute('aria-label',viewer.zoom===1?'Ampliar página':'Reducir página');
  dialog.querySelector('.mvp-viewer-controls').append(zoom);
  chrome.append(dialog.querySelector('.mvp-viewer-header'),dialog.querySelector('.mvp-viewer-controls'));
  dialog.prepend(chrome);
  const image=dialog.querySelector('.mvp-page-image'),scroll=document.createElement('div');scroll.className='mvp-page-scroll';
  scroll.setAttribute('tabindex','0');scroll.setAttribute('role','region');scroll.setAttribute('aria-label','Página original: usa las flechas para desplazarte');
  image.before(scroll);scroll.append(image);
  if(viewer.zoom>1){image.style.width='200%';image.style.maxWidth='none';}
}
dialog.addEventListener('click',async event=>{
  if(event.target.closest('[data-leave-unsaved]')){
    const destination=pendingNavigation,pending=dirtyForm();if(pending?.dataset)pending.dataset.dirty='no';app.querySelectorAll('form[data-dirty="yes"]').forEach(form=>{if(form.dataset)form.dataset.dirty='no';});dialog.close();
    if(destination==='logout'){try{await logout();}catch(error){toast(error.message);}}
    else location.hash=destination;
    return;
  }
  if(event.target.closest('[data-refresh-confirm]')){dialog.close();await render(false);return;}
  if(event.target.closest('[data-close]'))dialog.close();
  const revoke=event.target.closest('[data-revoke]');
  if(revoke){try{revoke.disabled=true;await api('/api/cases/'+snap.case.id+'/access/'+revoke.dataset.revoke+'/revoke',{confirm:'revocar'});dialog.close();authChannel?.postMessage('access');await render(false);toast('Acceso revocado. Los registros anteriores se conservan sin mostrar una revisión vigente.');}catch(error){toast(error.message);revoke.disabled=false;}}
  const pageButton=event.target.closest('[data-page-change]');
  if(pageButton){const delta=Number(pageButton.dataset.pageChange);viewer.page+=delta;drawSource();dialog.querySelector(`[data-page-change="${delta}"]`)?.focus();}
  if(event.target.closest('[data-zoom]')){viewer.zoom=viewer.zoom===1?2:1;drawSource();dialog.querySelector('[data-zoom]').focus();}
  const remove=event.target.closest('[data-delete]');
  if(remove){try{
    remove.disabled=true;
    const annualView=path()[2]==='mi-anio';
    await api('/api/documents/'+remove.dataset.delete+'/delete',{confirm:'eliminar'});
    dialog.close();authChannel?.postMessage('evidence');await render(false);
    toast(annualView?'Soporte y versiones retirados del caso.':'Soporte y versiones eliminados. Revisa la vigencia de tus propuestas.');
  }catch(error){toast(error.message);remove.disabled=false;}}
  const removeExo=event.target.closest('[data-delete-exogena]');
  if(removeExo){try{removeExo.disabled=true;await api('/api/cases/'+snap.case.id+'/exogena-delete',{confirm:'eliminar',expected_report_id:snap.exogena_reports[0].id});dialog.close();authChannel?.postMessage('evidence');await render(false);toast('Reportes eliminados del caso. Revisa las notas anteriores.');}catch(error){toast(error.message);removeExo.disabled=false;}}
});
dialog.addEventListener('close',()=>{viewer=null;dialog.innerHTML='';if(returnFocus?.isConnected)returnFocus.focus();returnFocus=null;});
app.addEventListener('focusin',event=>{
  const nav=document.querySelector('.mobile-nav');
  if(!nav||!matchMedia('(max-width:760px)').matches||!event.target.closest('main')||event.target.matches('h1,main')||event.target.closest('.isa-dialog'))return;
  const box=event.target.getBoundingClientRect(),bar=nav.getBoundingClientRect();
  if(box.bottom>bar.top-12||box.top<12)event.target.scrollIntoView({block:'center',behavior:'instant'});
});
document.querySelector('.skip-link').addEventListener('click',event=>{
  event.preventDefault();const main=document.querySelector('#main-content');
  main.setAttribute('tabindex','-1');main.focus();main.scrollIntoView({block:'start'});
});
window.addEventListener('hashchange',()=>{
  if(restoreHash){restoreHash=false;return;}
  const unsaved=app.querySelector('form[data-dirty="yes"]');
  if(unsaved&&renderedRoute&&location.hash!==renderedRoute){
    const destination=location.hash;restoreHash=true;location.hash=renderedRoute;
    if(unsaved.dataset.pending==='yes')toast('Espera a que termine el envío antes de cambiar de vista.');
    else askNavigation(destination);
    return;
  }
  if(dialog.open)dialog.close();closeIsa();render();
});
window.addEventListener('beforeunload',event=>{if(dirtyForm()){event.preventDefault();event.returnValue='';}});
window.addEventListener('error',()=>toast('La interfaz encontró un error. Actualiza la página antes de continuar.'));
window.addEventListener('unhandledrejection',()=>toast('No pudimos completar la acción. Actualiza la página antes de continuar.'));
try{session=await api('/api/auth/session');await render(Boolean(supportHeading(path())));}catch(error){app.innerHTML=`<main><h1>No hay conexión con tu espacio.</h1><p role="alert">${esc(error.message)}</p><button class="button primary" id="retry">Intentar de nuevo</button></main>`;document.querySelector('#retry').onclick=()=>location.reload();}
