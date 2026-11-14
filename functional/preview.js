const query=new URLSearchParams(location.search),frame=document.querySelector('#device'),holder=document.querySelector('#holder');
const width=[320,390,768,1440].includes(Number(query.get('width')))?Number(query.get('width')):390;
const height=width<768?844:960;
document.body.classList.toggle('capture',query.get('capture')==='yes');
frame.width=width;frame.height=height;frame.src='/'+location.hash;
function size(){const scale=Math.min(1,innerWidth/width,(innerHeight-document.querySelector('header').offsetHeight)/height);frame.style.transform=`scale(${scale})`;holder.style.width=width*scale+'px';holder.style.height=height*scale+'px';}
size();window.addEventListener('resize',size);
document.querySelector('#top').onclick=()=>frame.contentWindow.scrollTo(0,0);
document.querySelector('#bottom').onclick=()=>frame.contentWindow.scrollTo(0,frame.contentDocument.body.scrollHeight);
document.querySelector('#comparison').onclick=()=>frame.contentDocument.querySelector('.mvp-comparison,.mvp-readiness')?.scrollIntoView({block:'start'});
document.querySelector('#measure').onclick=()=>{
  const doc=frame.contentDocument,win=frame.contentWindow,nav=doc.querySelector('.mobile-nav'),style=el=>win.getComputedStyle(el);
  const visible=el=>el.getClientRects().length&&style(el).display!=='none'&&!el.closest('details:not([open])');
  const result={heading:doc.querySelector('h1')?.textContent,currentNavigation:[...doc.querySelectorAll('nav a[aria-current]')].map(e=>e.textContent),viewport:doc.documentElement.clientWidth,content:doc.documentElement.scrollWidth,overflow:doc.documentElement.scrollWidth>doc.documentElement.clientWidth,
    instructions:[...doc.querySelectorAll('.mvp-next,.mvp-form input,.mvp-form textarea')].filter(visible).map(e=>({text:e.textContent.slice(0,40),font:style(e).fontSize})),
    buttons:[...doc.querySelectorAll('.button')].filter(visible).map(e=>({text:e.textContent.trim(),height:e.getBoundingClientRect().height})),
    mobileNav:nav&&visible(nav)?{top:nav.getBoundingClientRect().top,height:nav.getBoundingClientRect().height}:null,
    focus:{text:doc.activeElement.textContent.slice(0,70),role:doc.activeElement.tagName},
    brandFacesOutsideBrand:doc.querySelectorAll('.brand-person:not(.brand .brand-person):not(.mobile-brand .brand-person)').length};
  document.querySelector('#report').textContent=JSON.stringify(result,null,2);
};
