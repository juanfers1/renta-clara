// Unit harness for production handlers, not a browser or end-to-end test.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';

const source=readFileSync(new URL('./mvp.js',import.meta.url),'utf8').replace(/^import .*;\n/,'');
const handlers=source.slice(0,source.lastIndexOf("try{session=await api('/api/auth/session')"));
function harness(respond){
  const listeners={},windowListeners={},dialogListeners={},panels=[{hidden:false},{hidden:false}],notice=[];
  const button={disabled:false,textContent:'Crear caso',isConnected:true};
  const form={dataset:{form:'case'},matches:()=>true,querySelector:selector=>selector==='.mvp-error'?null:button,values:{label:'Sintético',identity:'1000000001',year:'2025'}};
  const app={innerHTML:'Borrador pendiente',inert:false,addEventListener:(type,fn)=>listeners[type]=fn,
    querySelector:selector=>selector.startsWith('form[')?(form.dataset.dirty==='yes'||form.dataset.pending==='yes'?form:null):{prepend:el=>notice.push(el)},querySelectorAll:selector=>selector.includes('.mvp-context-list')?[]:panels};
  const dialog={open:false,innerHTML:'Fuente privada anterior',addEventListener:(type,fn)=>dialogListeners[type]=fn,close(){this.open=false;},showModal(){this.open=true;},querySelector:()=>({focus(){}})};
  const reauth={...dialog,showModal(){this.open=true;},querySelector:()=>({focus(){}})};
  const message={};
  const context=vm.createContext({crypto:webcrypto,AbortController,FormData:class{
    constructor(form){this.values=form.values;}[Symbol.iterator](){return Object.entries(this.values)[Symbol.iterator]();}
  },fetch:respond,setTimeout:()=>1,clearTimeout(){},setInterval(){},location:{hash:'#/caso/test/revisar'},window:{addEventListener:(type,fn)=>windowListeners[type]=fn,scrollTo(){}},
    document:{querySelector:selector=>({'#app':app,'#source-dialog':dialog,'#reauth-dialog':reauth,'#message':message}[selector]|| (selector==='#evidence-changed'?null:{addEventListener(){}})),
      addEventListener(){},createElement:()=>({setAttribute(){}})},brandMark:'Marca',pictogram:()=>'',compactNavIcon:()=>''});
  vm.runInContext(handlers,context);
  const run=code=>vm.runInContext(code,context);
  run("session={user:{id:'owner',email:'owner@example.test'},csrf:'csrf'}");
  return {run,app,reauth,dialog,form,button,panels,notice,listeners,windowListeners,dialogListeners};
}
const response=(status,body)=>({status,ok:status<400,json:async()=>body});

test('retrying identical form data keeps one operation key; changed data gets another',async()=>{
  const payloads=[];
  const h=harness(async(url,options)=>{payloads.push(JSON.parse(options.body));return response(201,{id:'saved'});});
  h.run('var formForTest={};');
  await h.run("submitOnce(formForTest,'/api/cases',{label:'A'})");
  await h.run("submitOnce(formForTest,'/api/cases',{label:'A'})");
  await h.run("submitOnce(formForTest,'/api/cases',{label:'B'})");
  assert.match(payloads[0].operation_id,/^[a-f0-9]{32}$/);
  assert.equal(payloads[0].operation_id,payloads[1].operation_id);
  assert.notEqual(payloads[1].operation_id,payloads[2].operation_id);
});
test('expired session locks the screen and retains unsaved form DOM for reauthentication',async()=>{
  const h=harness(async()=>response(401,{error:'Inicia sesión para continuar.'}));
  await assert.rejects(h.run("api('/api/cases',{})"),/Inicia sesión/);
  assert.equal(h.app.innerHTML,'Borrador pendiente');
  assert.equal(h.app.inert,true);assert.equal(h.reauth.open,true);
  assert.match(h.reauth.innerHTML,/no actualices ni cierres/);
});
test('lost connection and truncated response explain safe retry rather than parser errors',async()=>{
  const offline=harness(async()=>{throw new Error('network');});
  await assert.rejects(offline.run("api('/api/cases',{})"),/mismo envío no se guardará dos veces/);
  const truncated=harness(async()=>({status:200,ok:true,json:async()=>{throw new SyntaxError('partial');}}));
  await assert.rejects(truncated.run("api('/api/cases',{})"),/respuesta se interrumpió/);
});
test('changed evidence hides old conclusions without erasing dirty form inputs',async()=>{
  const h=harness(async()=>response(200,{revision:'new'}));
  h.form.dataset.dirty='yes';h.run("snap={case:{id:'test'},revision:'old'}");
  await h.run('refreshEvidence()');
  assert.ok(h.panels.every(panel=>panel.hidden));assert.equal(h.app.innerHTML,'Borrador pendiente');
  assert.match(h.notice[0].innerHTML,/Ocultamos las conclusiones anteriores/);
  assert.equal(h.run('snap.revision'),'old'); // Stale writes retain their old precondition and are rejected.
});
test('account switch discards the previous account snapshot and unsaved DOM',async()=>{
  const h=harness(async url=>url.endsWith('/session')?response(200,{user:{id:'other',email:'other@example.test'},csrf:'new'}):url==='/api/cases/test'?response(404,{error:'Recurso no disponible.'}):response(200,{cases:[]}));
  h.run("snap={case:{id:'private-owner-case'},revision:'old'}");
  await h.run('refreshSession()');
  assert.equal(h.run('snap'),null);assert.equal(h.run('session.user.id'),'other');
  assert.doesNotMatch(h.app.innerHTML,/private-owner-case|Borrador pendiente|owner@example/);
  assert.equal(h.dialog.innerHTML,'');assert.equal(h.reauth.innerHTML,'');
});
test('two submit events while the first is pending make only one request',async()=>{
  let resolve,calls=0;
  const h=harness(()=>{calls++;return new Promise(done=>resolve=done);});
  const event={target:h.form,preventDefault(){}};
  const pending=h.listeners.submit(event);
  await h.listeners.submit(event);assert.equal(calls,1);
  resolve(response(201,{id:'case'}));await pending;
  assert.equal(h.form.dataset.pending,'no');assert.equal(h.button.disabled,false);
});
test('no-text PDF fields stay empty and explain the no-OCR, no-inference limitation',()=>{
  const h=harness(async()=>response(200,{}));
  const html=h.run(`snap={case:{id:'test',label:'Sintético',year:'2025'},documents:[{id:'doc',kind:'bank',version:1,name:'sin-texto.pdf',history:[],confirmed:null,extracted:{state:'requiere_transcripcion',pages:[{}],fields:Object.fromEntries(Object.keys(labels).map(key=>[key,{raw:'',page:null,method:'no_detectado'}]))}}]};fieldsPage('doc')`);
  assert.match(html,/Este corte no usa OCR ni infiere importes/);
  assert.match(html,/Un dato no detectado no equivale a cero/);
  assert.match(html,/name="balance" value=""/);
  assert.match(html,/name="balance_page"[^>]*value=""[^>]*required/);
  assert.match(html,/La página no se detectó: búscala en el documento e indícala/);
});
test('detected and previously confirmed fields retain their real source page',()=>{
  const h=harness(async()=>response(200,{}));
  const html=h.run(`snap={case:{id:'test'},documents:[{id:'doc',kind:'bank',version:1,name:'sintetico.pdf',history:[],confirmed:null,extracted:{state:'requiere_transcripcion',pages:[{},{}],fields:Object.fromEntries(Object.keys(labels).map(key=>[key,key==='balance'?{raw:'1.000,00',page:2,method:'texto_pdf'}:{raw:'',page:null,method:'no_detectado'}]))}}]};fieldsPage('doc')`);
  assert.match(html,/name="balance_page"[^>]*value="2"/);
  assert.match(html,/data-key="balance" data-page="2"/);
});
test('support upload describes the current document and encryption limits',()=>{
  const h=harness(async()=>response(200,{}));
  h.run("snap={case:{id:'test'},role:'owner',documents:[],versions:[]}");
  const html=h.run('documents()');
  assert.match(html,/Formulario 210 completo y el patrimonio total no se interpretan automáticamente/);
  assert.match(html,/PDF cifrado o con restricciones/);
});
test('incomplete case export description does not promise two original PDFs',()=>{
  const h=harness(async()=>response(200,{}));
  const html=h.run("snap={case:{id:'test',label:'Sintético',year:'2025'},prepared:false,documents:[],comparison:{comparable:false,blockers:['Faltan soportes']},audit:[]};summary()");
  assert.match(html,/PDF actuales completos/);
  assert.match(html,/Excel completo y borradores de solicitud no se incluyen/);
  assert.doesNotMatch(html,/los dos originales/);
});

const sharedSnapshot=`snap={case:{id:'test',label:'Caso sintético',year:'2025'},role:'reviewer',grant_id:'grant',review_revision:'context-v1',revision:'evidence-v1',human_review:'requiere_aclaracion',documents:[],versions:[],notes:[],reviews:[],prepared:false,comparison:{comparable:false,blockers:['Falta confirmar']},audit:[],access:[]};`;
test('shared support screen has source viewing but no upload, confirmation or deletion form',()=>{
  const h=harness(async()=>response(200,{}));h.run(sharedSnapshot);
  h.run("snap.documents=[{id:'doc',kind:'bank',name:'certificado.pdf',version:1,confirmed:null}];snap.versions=snap.documents");
  const html=h.run('documents()');
  assert.match(html,/Inspeccionar PDF actual/);assert.match(html,/Solo el titular/);
  assert.doesNotMatch(html,/data-form="upload"|data-action="delete"|\/campos\//);
});
test('reviewer sees a distinct review form, not owner notes or proposals',()=>{
  const h=harness(async()=>response(200,{}));h.run(sharedSnapshot);
  const html=h.run('review()');
  assert.match(html,/id="review-form"/);assert.match(html,/data-form="review-event"/);
  assert.match(html,/value="conclusion" disabled/);
  assert.doesNotMatch(html,/data-form="context"|Guardar nota de contexto|Guardar propuesta/);
  assert.match(h.run("fieldsPage('doc')"),/Solo el titular confirma/);
});
test('reviewer can explicitly close only an answered clarification without approval',()=>{
  const h=harness(async()=>response(200,{}));h.run(sharedSnapshot);
  assert.doesNotMatch(h.run('reviewerForm()'),/value="followup"/);
  h.run("snap.my_answered_clarifications=[{id:'request1',text:'Pregunta ficticia'}]");
  const html=h.run('reviewerForm()');
  assert.match(html,/value="followup"/);
  assert.match(html,/Aclaración que vas a cerrar/);
  assert.match(html,/una revisión acotada no aprueba la declaración/);
});
test('owner sharing requires acknowledgement and explains downloads, local accounts and revocation',()=>{
  const h=harness(async()=>response(200,{}));h.run(sharedSnapshot+"snap.role='owner';");
  const html=h.run('sharing()');
  assert.match(html,/ack_access" required/);assert.match(html,/ya se hayan descargado no se pueden recuperar/);
  assert.match(html,/No se envía correo ni hay enlace público/);
  h.run("snap.role='reviewer'");assert.equal(h.run('sharing()'),'');
});
test('summary reports actual review status without claiming a connected DIAN service or approval',()=>{
  const h=harness(async()=>response(200,{}));h.run(sharedSnapshot);
  const html=h.run('summary()');
  assert.match(html,/Requiere aclaración/);assert.match(html,/Declaración no presentada/);
  assert.doesNotMatch(html,/Revisión humana: no iniciada|IA y revisión profesional no conectadas/);
});
test('review history hides earlier amount from reviewers and escapes reviewer text',()=>{
  const h=harness(async()=>response(200,{}));h.run(sharedSnapshot);
  h.run(`snap.reviews=[{kind:'conclusion',author_email:'revisor@example.test',created:1,text:'<script>falso</script>',outdated:true,access_revoked:false,revision:'old',review_revision:'old-context',sources:[{id:'old-doc',kind:'bank',version:1,revision_id:8,fields:{balance:{value:'4285000000',page:2}}}]}];`);
  let html=h.run('reviewHistory()');
  assert.doesNotMatch(html,/42\.850\.000/);assert.match(html,/Datos de versión anterior no compartidos/);assert.match(html,/Evidencia o contexto anterior/);
  assert.match(html,/&lt;script&gt;/);assert.doesNotMatch(html,/<script>/);
  assert.match(html,/Original anterior no disponible para esta cuenta/);
  h.run("snap.versions=[{id:'old-doc'}]");html=h.run('reviewHistory()');assert.match(html,/data-page="2"/);
  h.run("snap.role='owner';snap.versions=[]");html=h.run('reviewHistory()');assert.match(html,/42\.850\.000/);assert.match(html,/página 2/);
});
test('revocation clears private markup and source dialog when evidence refresh returns 404',async()=>{
  const h=harness(async url=>url==='/api/cases/test'?response(404,{error:'Recurso no disponible.'}):response(200,{cases:[]}));
  h.run(sharedSnapshot);await h.run('refreshEvidence()');
  assert.equal(h.run('snap'),null);assert.equal(h.dialog.innerHTML,'');
  assert.doesNotMatch(h.app.innerHTML,/Caso sintético|context-v1/);
});
test('a superseded reviewer request is visibly historical rather than presented as current',()=>{
  const h=harness(async()=>response(200,{}));h.run(sharedSnapshot);
  h.run(`snap.reviews=[{kind:'request',author_email:'revisor@example.test',created:1,text:'Pregunta anterior',outdated:false,access_revoked:false,superseded:true,revision:'v1',review_revision:'c1',sources:[]}];`);
  const html=h.run('reviewHistory()');
  assert.match(html,/Sustituido por un registro posterior/);assert.match(html,/mvp-record-outdated/);
  assert.doesNotMatch(html,/Evidencia y contexto actuales/);
});
test('a pending clarification remains visibly pending after context changes',()=>{
  const h=harness(async()=>response(200,{}));h.run(sharedSnapshot);
  h.run(`snap.reviews=[{kind:'request',author_email:'Otra persona revisora',created:1,text:'Pregunta pendiente',outdated:true,response_pending:true,access_revoked:false,superseded:false,revision:'v1',review_revision:'c1',sources:[]}];`);
  const html=h.run('reviewHistory()');
  assert.match(html,/Solicitud pendiente de respuesta/);
  assert.doesNotMatch(html,/Evidencia o contexto anterior/);
});
test('reviewer is told when a proposal is superseded',()=>{
  const h=harness(async()=>response(200,{}));h.run(sharedSnapshot);
  h.run("snap.notes=[{kind:'proposal',text:'Anterior',outdated:false,superseded:true}]");
  assert.match(h.run('review()'),/Sustituida por una propuesta posterior/);
});
test('owner sees why an exogenous report with no balance cannot be confirmed',()=>{
  const h=harness(async()=>response(200,{}));h.run(sharedSnapshot+"snap.role='owner';snap.exogena_reports=[{id:'e',version:1,name:'demo.xlsx',sha:'sha',confirmation:null,extracted:{anio:'2025',titular_coincide:true,registros:[]}}]");
  const html=h.run('exogenaCard()');
  assert.match(html,/no incluye filas con el concepto/);
  assert.doesNotMatch(html,/data-form="exogena-confirm"/);
});
test('context-only changes hide previous conclusions while keeping a typed review',async()=>{
  const h=harness(async()=>response(200,{revision:'evidence-v1',review_revision:'context-v2'}));
  h.run(sharedSnapshot);h.form.dataset.dirty='yes';
  await h.run('refreshEvidence()');assert.ok(h.panels.every(p=>p.hidden));
  assert.equal(h.app.innerHTML,'Borrador pendiente');assert.match(h.notice[0].innerHTML,/contexto cambió/);
  assert.equal(h.run('snap.review_revision'),'context-v1');
});
test('shared case list separates ownership from explicit reviewer access',()=>{
  const h=harness(async()=>response(200,{}));h.run("cases=[{id:'mine',role:'owner',label:'Propio',year:'2025',identity:'1000000001'},{id:'shared',role:'reviewer',label:'Compartido',year:'2025',identity:'1000000002'}]");
  const html=h.run('caseList()');assert.match(html,/Compartidos conmigo/);assert.match(html,/Acceso como persona revisora/);
  assert.match(html,/Titular del caso/);
});
test('hash navigation with unsaved text restores the original route and offers an explicit choice',()=>{
  const h=harness(async()=>response(200,{}));h.form.dataset.dirty='yes';h.run("location.hash='#/casos'");
  h.windowListeners.hashchange();assert.equal(h.run('location.hash'),'#/caso/test/revisar');
  assert.equal(h.dialog.open,true);assert.match(h.dialog.innerHTML,/Tienes cambios sin guardar/);
  assert.equal(h.app.innerHTML,'Borrador pendiente');assert.equal(h.run('pendingNavigation'),'#/casos');
});
test('discarding unsaved navigation changes does not submit or delete saved server data',async()=>{
  let requests=0;const h=harness(async()=>{requests++;return response(200,{});});
  h.form.dataset.dirty='yes';h.run("askNavigation('#/casos')");
  await h.dialogListeners.click({target:{closest:selector=>selector==='[data-leave-unsaved]'?{}:null}});
  assert.equal(h.form.dataset.dirty,'no');assert.equal(h.run('location.hash'),'#/casos');assert.equal(requests,0);
});
test('before-unload protection applies only to unsaved or pending forms',()=>{
  const h=harness(async()=>response(200,{}));let blocked=false;const event={preventDefault(){blocked=true;}};
  h.windowListeners.beforeunload(event);assert.equal(blocked,false);
  h.form.dataset.dirty='yes';h.windowListeners.beforeunload(event);assert.equal(blocked,true);assert.equal(event.returnValue,'');
});

test('the guided journey offers a handoff when the user is unsure of the employment profile',()=>{
  const h=harness(async()=>response(200,{}));
  h.run(`snap={case:{id:'example',year:'2025',label:'Caso sintético'}, documents:[],
    exogena_comparison:{comparable:false},annual:{profile:'other',certificates:[],intake:{state:'disponible'}}};`);
  const html=h.run("annualPage(['caso','example','mi-anio'])");
  assert.match(html,/Reúne lo que ya tienes/);
  assert.match(html,/\/annual-package/);
  assert.doesNotMatch(html,/data-form="annual-profile"/);
  h.run("snap.annual.intake.state='pendiente'");
  const empty=h.run("annualPage(['caso','example','mi-anio'])");
  assert.match(empty,/Ir a los soportes/);
  assert.doesNotMatch(empty,/\/annual-package/);
});

test('the progress steps name the stage that is actually open and the result closes with what comes next',()=>{
  const h=harness(async()=>response(200,{}));
  const current=html=>html.match(/aria-current="step">.*?<span class="annual-step-name">([^<]+)/)[1];
  h.run(`snap={case:{id:'example',year:'2025',label:'Caso sintético'},documents:[],exogena_comparison:{comparable:false},
    annual:{profile:'one',totals:{wages:'3840000000',withholding:'120000000'},tax_revision:0,
      tax:{step:'contexto',facts:{},screening:{status:'pendiente',criteria:[]},estimate:null,reason:null},
      certificates:[{id:'doc',kind:'employment_first',confirmed:{wages:{page:1},withholding:{page:1}}}]}};`);
  const checkpoint=h.run("annualPage(['caso','example','mi-anio'])");
  assert.match(checkpoint,/Lo que dicen tus certificados/);
  assert.equal(current(checkpoint),'Certificados');
  assert.doesNotMatch(checkpoint,/¿Qué sigue\?/);
  assert.equal(current(h.run("annualPage(['caso','example','mi-anio','calculo'])")),'Tu situación');
  h.run("snap.annual.tax_revision=1;snap.annual.tax.step='resultado'");
  const result=h.run("annualPage(['caso','example','mi-anio'])");
  assert.equal(current(result),'Resultado');
  assert.equal(result.match(/paso completado/g).length,3);
  assert.match(result,/¿Qué sigue\?/);
  assert.match(result,/Guardar constancia/);
  assert.equal(result.match(/class="button primary lime"/g).length,1);
  h.run("snap.annual.receipt={id:'receipt',name:'constancia.pdf'}");
  assert.match(h.run("annualPage(['caso','example','mi-anio'])"),/La presentación está sin comprobar/);
});

test('Isa preserves the intent within a case and clears earlier turns when evidence or account changes',()=>{
  const h=harness(async()=>response(200,{}));
  h.run(`snap={case:{id:'first'},revision:'original',annual:{profile:'one',certificates:[]}};
    syncIsa();isaChat.goal='contador';isaChat.turns.push({question:'Pregunta del caso'});`);
  assert.equal(h.run('syncIsa().turns.length'),1);
  h.run("snap.revision='replacement';syncIsa()");
  assert.equal(h.run('isaChat.goal'),'contador');
  assert.equal(h.run('isaChat.turns.length'),0);
  h.run("isaChat.turns.push({question:'Otra pregunta'});session.user.id='other';syncIsa()");
  assert.equal(h.run('isaChat.goal'),'preparar');
  assert.equal(h.run('isaChat.turns.length'),0);
});
