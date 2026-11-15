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
test('pending bank comparison leads to the exact source and the confirmed row keeps its cell',()=>{
  const h=harness(async()=>response(200,{}));
  h.run(sharedSnapshot+`snap.role='owner';snap.case.workflow='exogena';
    snap.exogena_comparison={comparable:false,reason:'Pendiente'};
    snap.exogena_reports=[{id:'e',version:1,name:'demo.xlsx',confirmation:null,
      extracted:{anio:'2025',titular_coincide:true,registros:[{detalle:'Saldo cuentas bancarias (Titular Principal)',
        valor:'42805000',reportante:'Banco ficticio',reportante_nit:'900123456',fuente:{fila:20,hoja:'Reporte',valor:'F20'}}]}}];`);
  assert.match(h.run('exogenaComparisonCard(true)'),/documentos\/exogena.*Confirmar el saldo de la Exógena/s);
  const support=h.run("documents('exogena')");
  assert.match(support,/id="soporte-exogena" tabindex="-1"/);
  assert.match(support,/Banco ficticio · \$ 42\.805\.000/);
  assert.match(support,/Celda F20/);
  assert.equal((support.match(/class="button primary lime"/g)||[]).length,1);
  h.run('snap.exogena_reports[0].confirmation={row_number:20}');
  assert.match(h.run('exogenaComparisonCard()'),/documentos\/bank.*Cargar el certificado bancario/s);
  h.run("snap.documents=[{id:'pdf',kind:'bank',confirmed:null}]");
  assert.match(h.run('exogenaComparisonCard()'),/campos\/pdf.*Confirmar campos del certificado bancario/s);
  h.run("snap.role='reviewer'");
  const shared=h.run('exogenaCard()');
  assert.match(shared,/Fila 20 · celda F20/);
  assert.doesNotMatch(shared,/data-form=|\/api\/exogena\/|Eliminar reporte/);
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

test('the situation questions are option cards and the shell reports the review status of the open case',()=>{
  const h=harness(async()=>response(200,{}));
  h.run(`snap={case:{id:'example',year:'2025',label:'Caso sintético'},human_review:'requiere_aclaracion'};`);
  const form=h.run("annualTaxForm('contexto',{facts:{resident:'yes'}})");
  assert.doesNotMatch(form,/<select/);
  assert.equal(form.match(/type="radio"/g).length,12);
  assert.match(form,/name="resident" value="yes" required checked/);
  assert.doesNotMatch(form,/name="iva" value="(yes|no|unknown)" required checked/);
  const shell=h.run("shell('contenido','mi-anio')");
  assert.match(shell,/Revisión humana<strong>Requiere aclaración<\/strong>/);
  assert.match(shell,/Sin conexión con la DIAN/);
  h.run('snap=null');
  assert.doesNotMatch(h.run("shell('contenido')"),/Revisión humana/);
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

test('Isa offers questions for the current step, selected path and previous answer',()=>{
  const h=harness(async()=>response(200,{}));
  assert.match(h.run("isaSuggestions(0,'preparar')"),/¿Qué es la Exógena\?/);
  assert.match(h.run("isaSuggestions(3,'preparar')"),/¿Cómo se calculó mi saldo estimado\?/);
  assert.match(h.run("isaSuggestions(0,'contador')"),/¿Qué me falta para compartir el avance\?/);
  assert.match(h.run("isaSuggestions(3,'preparar','resultado')"),/¿De dónde salen mis retenciones\?/);
  assert.doesNotMatch(h.run("isaSuggestions(3,'preparar','resultado')"),/¿Cómo se calculó mi saldo estimado\?/);
});

test('Isa renders fact cards, cited DIAN sources, and escaped followup suggestions',()=>{
  const h=harness(async()=>response(200,{}));
  const payload=JSON.stringify({
    topic:'obligacion',
    text:'Explicación conectada a tu caso.',
    reference:'https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/abc/',
    facts:[
      {label:'Certificados laborales',value:'1 confirmado',state:'confirmado',source:'Certificados'},
      {label:'Residencia <script>',value:'Marcada «No sé»',state:'por_aclarar',source:'Situación'},
      {label:'Presentación DIAN',value:'Pendiente',state:'pendiente'},
    ],
    guidance:{
      id:'rut_y_firma',
      title:'RUT y firma <img onerror=alert(1)>',
      scope:'personas naturales AG2025',
      reviewed_on:'2026-11-14',
      summary:'Resumen oficial breve.',
      sources:[
        {title:'Portal DIAN',section:'Sección RUT',url:'https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/abc/'},
        {title:'Malo',section:'XSS',url:'javascript:alert(1)'},
      ],
    },
    followup:'¿Cómo activo mi firma electrónica en la DIAN?',
  });
  const html=h.run(`isaReply('¿Necesito RUT?', ${payload})`);
  assert.match(html,/class="isa-case-facts"/);
  assert.match(html,/isa-state-confirmado[\s\S]*Confirmado/);
  assert.match(html,/isa-state-por_aclarar[\s\S]*Por aclarar/);
  assert.doesNotMatch(html,/<script>|<img onerror=|javascript:alert/);
  assert.match(html,/Referencia DIAN · personas naturales AG2025 · Revisado 2026-11-14/);
  assert.match(html,/Portal DIAN · Sección RUT/);
  // Exact matching result.reference should not duplicate the guidance source link.
  assert.doesNotMatch(html,/Ver referencia de la DIAN/);

  const chips=h.run("isaSuggestions(1,'preparar','resultado',false,'¿Qué pasa si tuve <script> pensión?')");
  assert.match(chips,/¿Qué pasa si tuve &lt;script&gt; pensión\?/);
  assert.match(chips,/Explícamelo más fácil/);

  const exoHtml=h.run(`isaReply('¿Qué es la Exógena?', ${JSON.stringify({
    topic:'exogena',
    text:'Datos reportados por terceros.',
    facts:[{label:'Exógena DIAN',value:'Datos de terceros',state:'recibido',source:'Excel DIAN'}],
  })})`);
  assert.match(exoHtml,/isa-state-recibido[\s\S]*Recibido\/Reportado/);

  const conceptChips=h.run("isaSuggestions(3,'preparar','otra',false,'¿Qué diferencia hay?',true)");
  assert.match(conceptChips,/Explícamelo más fácil/);
});

test('refreshEvidence preserves selected Isa goal while clearing turns on dirty forms',async()=>{
  const h=harness(async()=>response(200,{revision:'new',annual:{profile:'one',certificates:[],intake:{state:'pendiente'},tax:{step:'contexto'}}}));
  h.form.dataset.dirty='yes';
  h.run(`snap={case:{id:'first'},revision:'original',annual:{profile:'one',certificates:[]}};
    syncIsa();isaChat.goal='contador';isaChat.turns.push({question:'Pregunta anterior'});`);
  const before=h.run('isaChat');
  await h.run('refreshEvidence()');
  assert.notEqual(h.run('isaChat'),before);
  assert.equal(h.run('isaChat.turns.length'),0);
  h.run("snap={case:{id:'first'},revision:'new',annual:{profile:'one',certificates:[]}};syncIsa()");
  assert.equal(h.run('isaChat.goal'),'contador');
  assert.equal(h.run('isaChat.turns.length'),0);
  const panel=h.run('isaPanel(0)');
  assert.match(panel,/<option value="contador" selected>/);
  assert.match(panel,/¿Qué me falta para compartir el avance\?/);
});

test('signCheck and signTask refuse to confirm incomplete or duplicate certificates when server withholds totals',()=>{
  const h=harness(async()=>response(200,{}));
  const draft="{values:{gross:'7000000000',contributions:'560000000',withholding:'120000000',balance:'120000000',balance_kind:'a_favor'},facts:[],compared:true}";
  const incomplete="{profile:'two',totals:null,issue:null,certificates:[{id:'c1',kind:'employment_first',confirmed:{issuer_nit:{value:'9001'},gross:{value:'7000000000'},health:{value:'280000000'},pension:{value:'280000000'},withholding:{value:'120000000'}}}]}";
  const incompleteRes=h.run(`signCheck(${draft}, ${incomplete})`);
  assert.equal(incompleteRes.counts.coincide,0);
  assert.equal(incompleteRes.counts.sin_soporte,4);
  assert.equal(incompleteRes.message,'');

  const duplicate="{profile:'one',totals:null,issue:'Hay dos certificados cargados. Revisa cuántas empresas te pagaron durante el año.',certificates:[{id:'c1',kind:'employment_first',confirmed:{issuer_nit:{value:'9001'},gross:{value:'3500000000'},health:{value:'140000000'},pension:{value:'140000000'},withholding:{value:'60000000'}}},{id:'c2',kind:'employment_second',confirmed:{issuer_nit:{value:'9001'},gross:{value:'3500000000'},health:{value:'140000000'},pension:{value:'140000000'},withholding:{value:'60000000'}}}]}";
  const dupRes=h.run(`signCheck(${draft}, ${duplicate})`);
  assert.equal(dupRes.counts.coincide,0);
  assert.equal(dupRes.message,'');

  h.run(`snap={case:{id:'example',year:'2025'},annual:${duplicate}};syncSign().compared=true;`);
  const taskHtml=h.run('signTask()');
  assert.match(taskHtml,/Hay dos certificados cargados/);
  assert.doesNotMatch(taskHtml,/las cifras que revisé coinciden/);

  const valid="{profile:'one',totals:{wages:'7000000000',withholding:'120000000'},issue:null,tax:{estimate:{kind:'a_favor',amount:'120000000'}},certificates:[{id:'c1',kind:'employment_first',confirmed:{issuer_nit:{value:'9001'},gross:{value:'7000000000'},health:{value:'280000000'},pension:{value:'280000000'},withholding:{value:'120000000'}}}]}";
  const validRes=h.run(`signCheck(${draft}, ${valid})`);
  assert.equal(validRes.counts.coincide,4);
  assert.match(validRes.message,/las cifras que revisé coinciden/);
});

test('pesos parses Colombian pesos formatting and rejects invalid inputs',()=>{
  const h=harness(async()=>response(200,{}));
  assert.equal(h.run("pesos('70.000.000')"),'7000000000');
  assert.equal(h.run("pesos('$ 1.200.000,50')"),'120000050');
  assert.equal(h.run("pesos('')"),null);
  assert.throws(()=>h.run("pesos('abc')"),/Escribe los valores en pesos/);
});

test('Antes de firmar detects missing-employer withholding, explains balance delta, and sets Isa stage',()=>{
  const h=harness(async()=>response(200,{}));
  h.run(`snap={
    case:{id:'example',identity:'1000000001',year:'2025',label:'Caso sintético',role:'owner'},
    documents:[],exogena_comparison:{comparable:false},
    annual:{
      profile:'two',
      totals:{wages:'7000000000',withholding:'120000000'},
      issue:null,
      tax_revision:1,
      tax:{step:'resultado',facts:{},screening:{status:'ok',criteria:[]},estimate:{kind:'a_favor',amount:'120000000'},reason:null},
      intake:{payroll:[
        {name:'Norte Ejemplo SAS',nit:'9001',rows:[{cents:'4000000000'}]},
        {name:'Nube Ejemplo SAS',nit:'9002',rows:[{cents:'3000000000'}]}
      ]},
      certificates:[
        {id:'c1',kind:'employment_first',confirmed:{issuer_nit:{value:'9001'},gross:{value:'4000000000'},health:{value:'160000000'},pension:{value:'160000000'},withholding:{value:'40000000'}}},
        {id:'c2',kind:'employment_second',confirmed:{issuer_nit:{value:'9002'},gross:{value:'3000000000'},health:{value:'120000000'},pension:{value:'120000000'},withholding:{value:'80000000'}}}
      ]
    }
  };`);

  assert.match(h.run('signForm(syncSign())'),/data-sign-sample/);
  const stage3Html=h.run("annualPage(['caso','example','mi-anio','antes-de-firmar'])");
  assert.match(stage3Html,/id="isa-dialog"[^>]*data-stage="3"/);
  assert.match(stage3Html,/¿Cómo se calculó mi saldo estimado\?/);

  h.run("Object.assign(syncSign(),{values:{gross:'7000000000',contributions:'560000000',withholding:'40000000',balance:'40000000',balance_kind:'a_favor'},facts:['dependientes','compras'],compared:true});");
  const explained=h.run('signCheck(signDraft,snap.annual)');
  assert.equal(explained.counts.coincide,2);
  assert.equal(explained.counts.difiere,2);
  assert.equal(explained.counts.sin_soporte,0);
  const by=Object.fromEntries(explained.lines.map(line=>[line.key,line]));
  assert.equal(by.gross.reported,7000000000n);
  assert.equal(by.withholding.missing,1);
  assert.equal(by.withholding.delta,-80000000n);
  assert.equal(by.balance.explained,true);
  assert.equal(explained.questions.length,3);
  assert.match(explained.message,/tengo 3 preguntas/);
  assert.match(explained.message,/Nube Ejemplo SAS/);
  assert.match(explained.message,/dependientes económicos/);
  assert.match(explained.message,/beneficio del 1 %/);

  const resHtml=h.run('signResult(signDraft)');
  assert.match(resHtml,/2 cifras coinciden · 2 no coinciden/);
  assert.match(resHtml,/Salarios reportados a la DIAN<\/dt><dd>\$ 70\.000\.000<\/dd>/);
  assert.match(resHtml,/Nube Ejemplo SAS/);
  assert.match(resHtml,/Con menos retenciones, el saldo a pagar sube/);
  assert.match(resHtml,/El saldo cambia en el mismo valor que las retenciones que faltan/);
  assert.match(resHtml,/id="sign-message-text"/);

  h.run("signDraft.values.balance='50000000';signDraft.values.balance_kind='a_pagar';");
  const unexplained=h.run('signCheck(signDraft,snap.annual)');
  const unexplainedBy=Object.fromEntries(unexplained.lines.map(line=>[line.key,line]));
  assert.equal(unexplainedBy.balance.explained,false);
  assert.equal(unexplained.questions.length,4);
  assert.match(unexplained.message,/¿Qué otros conceptos se incluyeron\?/);

  h.run("snap.case.identity='1000000099';snap.annual.tax.estimate=null;");
  assert.doesNotMatch(h.run('signForm(syncSign())'),/data-sign-sample/);
  assert.match(h.run("annualPage(['caso','example','mi-anio','antes-de-firmar'])"),/id="isa-dialog"[^>]*data-stage="2"/);
});

test('all-unknown answers keep stage 2 active, show where to get each datum, and restore the path back to contexto',()=>{
  const h=harness(async()=>response(200,{}));
  h.run(`snap={
    case:{id:'example',year:'2025',label:'Caso sintético',role:'owner'},
    documents:[],exogena_comparison:{comparable:false},
    annual:{
      profile:'one',
      intake:{state:'pendiente',bank_rows:0},
      totals:{wages:'2000000000',withholding:'0'},
      tax_revision:1,
      certificates:[{id:'doc',kind:'employment_first',confirmed:{wages:{page:1},withholding:{page:1}}}],
      tax:{
        step:'revisar',
        facts:{resident:'unknown',iva:'unknown',first:'unknown',other:'unknown'},
        screening:{status:'pendiente',criteria:[]},
        estimate:null,
        reason:'Confirma tu residencia fiscal.',
        guidance:[
          {key:'resident',kind:'por_confirmar',title:'Confirma tu residencia fiscal <script>',where:'Regla 183 días.',action:'Marca Sí.',route:'contexto'},
          {key:'iva',kind:'por_confirmar',title:'Verifica IVA en RUT',where:'Casilla 53 del RUT en la DIAN.',action:'Marca Sí o No.',route:'contexto'}
        ]
      }
    }
  };`);
  const page=h.run("annualPage(['caso','example','mi-anio'])");
  assert.match(page,/aria-current="step">.*?<span class="annual-step-name">Tu situación/);
  assert.match(page,/Falta confirmar datos para continuar/);
  assert.doesNotMatch(page,/<script>/);
  assert.match(page,/Casilla 53 del RUT en la DIAN/);
  assert.match(page,/class="button primary lime"[^>]*href="#\/caso\/example\/mi-anio\/calculo\/contexto"[^>]*>Ya tengo los datos: completar mis respuestas/);
  assert.equal(page.match(/class="button primary lime"/g).length,1);

  h.run(`snap.annual.profile=null;snap.annual.totals=null;snap.annual.certificates=[];`);
  const intakePage=h.run("annualPage(['caso','example','mi-anio'])");
  assert.match(intakePage,/Dónde y cómo descargar tu Excel en la DIAN/);
  assert.match(intakePage,/Consultar información exógena/);

  h.run(`snap.annual.profile='one';`);
  const certPage=h.run("annualPage(['caso','example','mi-anio'])");
  assert.match(certPage,/Dónde conseguir tu Formulario 220/);
  assert.match(certPage,/portal de nómina/);
});

test('revisar step renders exogena obligation badge, numbered action steps, and single contexto link',()=>{
  const h=harness(async()=>response(200,{}));
  h.run(`snap={
    case:{id:'example',year:'2025',label:'Caso sintético',role:'owner'},
    documents:[],exogena_comparison:{comparable:false},
    annual:{
      profile:'one',
      intake:{state:'disponible',bank_rows:1},
      totals:{wages:'2000000000',withholding:'0'},
      tax_revision:2,
      certificates:[{id:'doc',kind:'employment_first',confirmed:{wages:{page:1},withholding:{page:1}}}],
      tax:{
        step:'revisar',
        facts:{resident:'yes',iva:'no',first:'no',other:'yes'},
        screening:{
          status:'pendiente',
          exogena_met:true,
          criteria:[{key:'deposits',label:'Consignaciones, depósitos e inversiones',value:null,reported:'9500000000',reported_met:true,limit:'6971900000',met:null}]
        },
        estimate:null,
        reason:'Una declaración anterior puede cambiar los saldos y el anticipo.',
        guidance:[
          {key:'deposits_gap',kind:'aclarar',title:'Justifica el origen de tus movimientos bancarios ($ 95.000.000)',where:'Supera el tope.',action:'Guarda los extractos de todo 2025.',route:null},
          {key:'first',kind:'fuera_de_alcance',title:'Descarga tu declaración de renta anterior',where:'Patrimonio previo.',action:'Descarga el Formulario 210.',route:'contexto'},
          {key:'wages_rounding',kind:'nota',title:'Diferencia menor por aproximación a miles',where:'Diferencia de $ 450.',action:'No requiere corrección.',route:null}
        ]
      }
    }
  };`);
  const page=h.run("annualPage(['caso','example','mi-anio'])");
  assert.match(page,/Reportado en Exógena/);
  assert.match(page,/95\.000\.000/);
  assert.match(page,/<ol class="annual-guidance-list">/);
  assert.match(page,/class="annual-step-num"[^>]*>1</);
  assert.match(page,/Tu ruta paso a paso/);
  assert.match(page,/Actualizar mis respuestas/);
  assert.doesNotMatch(page,/Revisar mis respuestas/);
  assert.doesNotMatch(page,/Dónde consultarlo \/ qué revisar/);
  assert.doesNotMatch(page,/Una declaración anterior puede cambiar los saldos/);
});

test('annual page renders concrete self-filing Formulario 210 draft guide on out-of-scope cases',()=>{
  const h=harness(async()=>response(200,{}));
  h.run(`snap={
    case:{id:'example',year:'2025',identity:'123456',label:'Caso sintético',role:'owner',workflow:'exogena'},
    documents:[],exogena_comparison:{comparable:false},
    annual:{
      profile:'one',
      intake:{state:'disponible',bank_rows:1},
      totals:{wages:'2000000000',withholding:'50000000'},
      tax_revision:2,
      certificates:[{id:'doc',kind:'employment_first',confirmed:{wages:{page:1},withholding:{page:1}}}],
      tax:{
        step:'revisar',
        facts:{resident:'yes',iva:'no',first:'no',other:'yes'},
        screening:{
          status:'pendiente',
          exogena_met:true,
          criteria:[{key:'deposits',label:'Consignaciones, depósitos e inversiones',value:null,reported:'9500000000',reported_met:true,limit:'6971900000',met:null}]
        },
        estimate:null,
        reason:'Tus otros ingresos o beneficios ajustan casillas puntuales; abajo tienes el borrador base.',
        draft_guide:{
          status:'ready',
          route:null,
          title:'Tu borrador base para el Formulario 210 (para llenar en MUISCA)',
          summary:'Impuesto laboral base (casilla 129): $ 0 · retenciones confirmadas (casilla 132): $ 500.000.',
          disclaimer:'Borrador de trabajo armado con F220 y Exógena.',
          lines:[
            {casilla:'29',label:'Patrimonio bruto al 31 de diciembre',value:'8500000000',source:'Referencia Exógena',note:'Actualízalo al cierre.'},
            {casilla:'32',label:'Ingresos brutos por rentas de trabajo',value:'2400000000',source:'Confirmado F220',note:'Salarios y prestaciones.'},
            {casilla:'129',label:'Impuesto laboral base',value:'0',source:'Calculado base',note:'Menor a 1.090 UVT.'}
          ],
          adjustments:[
            {casillas:'28',title:'Deducción del 1 % por compras con factura electrónica',value:'10000000',detail:'Calculado sobre compras reportadas.'}
          ]
        },
        guidance:[
          {key:'other',kind:'fuera_de_alcance',title:'Otros ingresos, deducciones o beneficios por revisar',where:'En Exógena.',action:'Ajusta en MUISCA.',route:'contexto'}
        ]
      }
    }
  };`);
  const page=h.run("annualPage(['caso','example','mi-anio'])");
  assert.match(page,/Sin contador · Base parcial/);
  assert.match(page,/Tu borrador base para el Formulario 210/);
  assert.match(page,/>C29</);
  assert.match(page,/>C32</);
  assert.match(page,/>C129</);
  assert.match(page,/Casilla 28/);
  assert.match(page,/Ajustar en MUISCA/);
  assert.doesNotMatch(page,/Revisar con contador/);
  assert.equal(page.match(/class="button primary lime"/g).length,1);
});

test('Antes de firmar detects double-sum on casilla 32, DIAN 1000 rounding, patrimony drop, and non-labor casillas',()=>{
  const h=harness(async()=>response(200,{}));
  assert.equal(h.run("pesos('250,420.55')"),'25042055');
  assert.equal(h.run("pesos('4,120,310.99')"),'412031099');
  assert.throws(()=>h.run("pesos('42,850,000')"),/Escribe los valores en pesos/);

  const annual=`{
    profile:'one',totals:{wages:'7000000000',withholding:'0'},issue:null,
    intake:{topes:{gross:'7000000000'},signals:{prior_assets:'9500000000',prior_refund:'1500000'},payroll:[]},
    tax:{step:'resultado',facts:{assets:'8500000000',debts:'420088700'},screening:{status:'ok',criteria:[]},estimate:{kind:'a_favor',amount:'0'},reason:null},
    certificates:[{id:'c1',kind:'employment_first',confirmed:{issuer_nit:{value:'9001'},gross:{value:'7000000000'},health:{value:'280000000'},pension:{value:'280000000'},withholding:{value:'0'}}}]
  }`;
  // Caso 1: doble suma en casilla 32 (bruto + salud/pensión) + redondeo DIAN en deudas 30 + casillas no laborales 74/77 + saldo 131=137
  const doubleDraft=`{
    values:{
      gross:'7560000000',contributions:'560000000',withholding:'0',balance:'1500000',balance_kind:'a_favor',
      assets:'6000000000',debts:'420100000',non_labor:'1850000000',non_labor_costs:'1200000000',prior_refund:'1500000'
    },
    facts:[],meta:{state:'datos_extraidos',formulario:'2110000000001',anio:'2024',anio_coincide:false,titular_coincide:false,values:{gross:'7560000000'}},
    compared:true
  }`;
  const res=h.run(`signCheck(${doubleDraft}, ${annual})`);
  const byKey=Object.fromEntries(res.allLines.map(line=>[line.key,line]));
  assert.equal(byKey.gross.double_sum,true);
  assert.equal(byKey.debts.status,'coincide');
  assert.equal(byKey.debts.rounded,true);
  assert.equal(byKey.assets.patrimony_drop,true);
  assert.equal(byKey.non_labor.status,'alerta');
  assert.equal(byKey.non_labor_costs.status,'alerta');
  assert.equal(byKey.balance.prior_refund_explained,true);
  assert.equal(res.counts.alerta,2);
  assert.match(res.message,/sumaron esos aportes encima del total bruto/);
  assert.match(res.message,/rentas no laborales \(casilla 74\)/);
  assert.match(res.message,/bancarización \(art\. 771-5 E\.T\.\)/);
  assert.match(res.message,/arrastrado del año anterior en casilla 131/);

  h.run(`snap={case:{id:'example',identity:'1000000001',year:'2025',role:'owner'},user:{id:'u1'},revision:1,review_revision:1,documents:[],annual:${annual}};session={user:{id:'u1'}};`);
  const formHtml=h.run(`signForm(${doubleDraft})`);
  assert.match(formHtml,/data-f210-input/);
  assert.match(formHtml,/data-f210-read/);
  assert.match(formHtml,/No coincide.*cédula|identificación del PDF no coincide/i);
  assert.match(formHtml,/El año del PDF \(2024\) no coincide/);
  const resultHtml=h.run(`signResult(${doubleDraft})`);
  assert.match(resultHtml,/Coincide · redondeo DIAN/);
  assert.match(resultHtml,/sumado encima del total de ingresos brutos/);
  assert.doesNotMatch(resultHtml,/activar revisión DIAN|suele venir bruto/);
  assert.match(resultHtml,/casilla 131 \(año anterior\)/);

  // Caso 2: guideBalance suma casilla 133 (anticipo), omite saldo si 133 falta, corrige plural en casilla 30 y no cuenta $0 en 74/77 como coincidencia.
  const advanceAnnual=`{
    profile:'one',totals:{wages:'7000000000',withholding:'20000000'},issue:null,
    intake:{topes:{gross:'7000000000'},signals:{},payroll:[]},
    tax:{
      step:'revisar',facts:{resident:'yes',iva:'no',first:'yes',other:'yes',debts:'0'},
      screening:{status:'ok',criteria:[]},estimate:null,reason:null,
      draft_guide:{status:'ready',lines:[
        {casilla:'129',value:'50000000'},{casilla:'131',value:'0'},
        {casilla:'132',value:'20000000'},{casilla:'133',value:'10000000'}
      ]}
    },
    certificates:[{id:'c1',kind:'employment_first',confirmed:{issuer_nit:{value:'9001'},gross:{value:'7000000000'},health:{value:'280000000'},pension:{value:'280000000'},withholding:{value:'20000000'}}}]
  }`;
  const advanceDraft=`{
    values:{gross:'7000000000',contributions:'560000000',withholding:'20000000',balance:'40000000',balance_kind:'a_pagar',
      debts:'1000000',non_labor:'0',non_labor_costs:'0'},
    facts:[],meta:null,compared:true
  }`;
  const advRes=h.run(`signCheck(${advanceDraft}, ${advanceAnnual})`);
  const advByKey=Object.fromEntries(advRes.allLines.map(line=>[line.key,line]));
  assert.equal(advByKey.balance.status,'coincide');
  assert.equal(advByKey.non_labor.status,'sin_novedad');
  assert.equal(advByKey.non_labor_costs.status,'sin_novedad');
  assert.equal(advRes.counts.coincide,4);
  assert.match(advRes.message,/las deudas \(casilla 30\) son/);

  const pendingAdvanceAnnual=advanceAnnual.replace("{casilla:'133',value:'10000000'}","{casilla:'133',value:null}");
  const pendingRes=h.run(`signCheck(${advanceDraft}, ${pendingAdvanceAnnual})`);
  assert.equal(Object.fromEntries(pendingRes.allLines.map(line=>[line.key,line])).balance.status,'sin_soporte');
});

test('inline transcription UI shows PDF preview, F220 hints, and general reason fallback',async()=>{
  const h=harness(async()=>response(200,{ok:true}));
  const f220Doc=`{
    id:'emp1',kind:'employment_first',version:1,name:'certificado-220.pdf',history:[],confirmed:null,
    extracted:{state:'requiere_transcripcion',pages:[{width:609,height:791}],
      fields:Object.fromEntries(Object.keys(employmentLabels).map(k=>[k,{raw:'',value:null,page:null,method:'no_detectado'}]))}
  }`;
  const annualHtml=h.run(`snap={case:{id:'c1',year:'2025'},versions:[],documents:[],annual:{profile:'one',certificates:[${f220Doc}],receipt:null}};annualFields(${f220Doc},false,false)`);
  assert.match(annualHtml,/data-inline-viewer="emp1"/);
  assert.match(annualHtml,/Casilla 36/);
  assert.match(annualHtml,/Por transcribir/);
  assert.match(annualHtml,/name="reason"[^>]*required/);

  const bankHtml=h.run(`snap={case:{id:'c1',year:'2025'},role:'owner',versions:[],documents:[{
    id:'bank1',kind:'bank',version:1,name:'extracto.pdf',history:[],confirmed:null,
    extracted:{state:'requiere_transcripcion',pages:[{width:612,height:792},{width:612,height:792}],
      fields:Object.fromEntries(Object.keys(labels).map(k=>[k,k==='balance'?{raw:'42.850.000,00',value:'4285000000',page:1,bbox:[40,350,200,370],method:'texto_pdf'}:{raw:'',value:null,page:null,method:'no_detectado'}]))}
  }]};fieldsPage('bank1')`);
  assert.match(bankHtml,/data-inline-viewer="bank1"/);
  assert.match(bankHtml,/name="general_reason"/);
  assert.match(bankHtml,/Detectado · p\. 1/);
  assert.match(bankHtml,/Por transcribir/);
  assert.match(bankHtml,/datalist id="dl-concept"/);

  let sent=null;
  const submitH=harness(async(url,options)=>{
    if(url.includes('/confirm')){sent=JSON.parse(options.body);return response(200,{ok:true,revision_id:2});}
    return response(200,{case:{id:'test',label:'Caso sintético',year:'2025'},role:'owner',human_review:'no_iniciada',revision:'r2',review_revision:'rr1',documents:[],versions:[],notes:[],reviews:[],prepared:false,comparison:{comparable:false,blockers:[]},audit:[],access:[],exogena_reports:[],exogena_comparison:{comparable:false,reason:''}});
  });
  submitH.run(`snap={case:{id:'test',year:'2025'},role:'owner',documents:[{id:'bank1',kind:'bank',revision_id:1,extracted:{pages:[{width:612,height:792}],fields:{}}}],versions:[]};`);
  submitH.form.dataset={form:'fields',doc:'bank1',pending:'no'};
  submitH.form.values=Object.assign(
    {general_reason:'Transcrito directamente del extracto en PDF',balance_reason:'Confirmado con el saldo final'},
    Object.fromEntries(Object.keys(submitH.run('labels')).flatMap(k=>[[k,k==='balance'?'42.850.000,00':'COP'],[k+'_page','1']]))
  );
  await submitH.listeners.submit({target:submitH.form,preventDefault(){}});
  assert.equal(sent.fields.identity.reason,'Transcrito directamente del extracto en PDF');
  assert.equal(sent.fields.balance.reason,'Confirmado con el saldo final');
});

test('inline panel goto and hints stay synced when changing field page and identifying F220 year vs casilla 5',()=>{
  const h=harness(async()=>response(200,{}));
  assert.doesNotMatch(h.run('employmentFieldHints.year'),/Casilla 5/);
  assert.match(h.run('employmentFieldHints.issuer_nit'),/Casilla 5/);

  let gotoButton,sourceButton,pageInput,pane,frame,pageLabel,prevBtn,nextBtn,openBtn;
  frame={innerHTML:'',style:{}};
  pageLabel={textContent:'2'};
  prevBtn={disabled:false};
  nextBtn={disabled:true};
  openBtn={dataset:{page:'2',key:'balance'}};
  pane={
    dataset:{inlineViewer:'bank1',inlinePage:'2',inlineTotal:'2',inlineKey:'balance',inlineZoom:'1'},
    scrollIntoView(){},
    querySelector:selector=>({'[data-inline-frame]':frame,'[data-inline-page-label]':pageLabel,'[data-inline-page-change="-1"]':prevBtn,'[data-inline-page-change="1"]':nextBtn,'[data-inline-zoom]':null,'[data-source]':openBtn}[selector]||null),
  };
  sourceButton={dataset:{source:'bank1',key:'balance',page:'2'}};
  gotoButton={dataset:{inlineGoto:'balance',page:'2'},closest:s=>s==='[data-inline-goto]'?gotoButton:s==='.field-page,.annual-field-page'?{querySelector:q=>q==='input[name$="_page"]'?pageInput:null}:null};
  const fieldBox={querySelector:s=>s==='[data-source]'?sourceButton:s==='[data-inline-goto]'?gotoButton:null};
  pageInput={
    name:'balance_page',
    value:'1',
    matches:s=>s==='input[name$="_page"]',
    closest:s=>s==='form'?h.form:s==='.field-box,.annual-field'?fieldBox:null,
  };
  h.app.querySelector=selector=>selector==='[data-inline-viewer]'?pane:null;
  h.run(`snap={case:{id:'c1',year:'2025'},documents:[{id:'bank1',kind:'bank',name:'extracto.pdf',extracted:{pages:[{width:612,height:792},{width:612,height:792}],fields:{balance:{page:2,bbox:[40,350,200,370]}}}}],versions:[]};`);

  h.listeners.change({target:pageInput});
  assert.equal(pane.dataset.inlinePage,'1');
  assert.equal(gotoButton.dataset.page,'1');
  assert.equal(sourceButton.dataset.page,'1');

  pane.dataset.inlinePage='2';
  pageInput.value='1';
  h.listeners.click({target:{closest:s=>s==='[data-inline-goto]'?gotoButton:null}});
  assert.equal(pane.dataset.inlinePage,'1');
  assert.equal(pageLabel.textContent,'1');
  assert.match(frame.innerHTML,/\/api\/documents\/bank1\/page\/1/);
});
