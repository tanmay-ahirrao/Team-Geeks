"""T9 browser check of the offline queue (stand-in server, no backend needed). Needs: pip install playwright; playwright install chromium.
Run: python scripts/t9_queue_check.py"""
import json, base64, hashlib, pathlib, sys, io
from email import policy
from email.parser import BytesParser
from playwright.sync_api import sync_playwright
ROOT=pathlib.Path(__file__).resolve().parents[1]/'app'/'static'
tok=lambda u: 'x.'+base64.urlsafe_b64encode(json.dumps({'sub':u}).encode()).decode().rstrip('=')+'.y'
class S:
    def __init__(s): s.db={}; s.photos={}; s.mode='ok'; s.join_ok=True; s.items=[]; s.log=[]
    def handle(s,route):
        r=route.request; p=r.url.split('app.test')[1].split('?')[0]
        if not p.startswith('/api/'):
            f=ROOT/('app/index.html' if p=='/' else p.removeprefix('/static/') if p.startswith('/static/') else 'app'+p)
            if not f.is_file(): return route.fulfill(status=404,body='')
            ct={'.js':'application/javascript','.css':'text/css','.html':'text/html'}.get(f.suffix,'application/octet-stream')
            return route.fulfill(body=f.read_bytes(),content_type=ct)
        J=lambda d,c=200,h=None: route.fulfill(status=c,json=d,headers=h or {})
        if p=='/api/grievances/similar': return J({'items':s.items})
        if p.endswith('/photo') and r.method=='POST':
            if s.mode=='offline': return route.abort()
            ref=p.split('/')[-2]; s.photos[ref]=s.photos.get(ref,0)+1; return J({'analysis':{'ok':True}})
        if p=='/api/grievances/submit':
            if s.mode=='offline': return route.abort()
            user=r.headers['authorization'].split('.')[1]
            msg=BytesParser(policy=policy.HTTP).parsebytes(b'Content-Type: '+r.headers['content-type'].encode()+b'\r\n\r\n'+r.post_data_buffer)
            m={}
            for part in msg.iter_parts():
                n=part.get_param('name',header='content-disposition'); b=part.get_payload(decode=True)
                m[n]=hashlib.sha256(b).hexdigest() if n=='photo' else b.decode()
            key=m.pop('idempotency_key'); h=json.dumps(m,sort_keys=True); prior=s.db.get((user,key))
            if prior and prior['h']!=h: res=(409,{'detail':'idempotency_key_conflict'})
            elif prior: res=(200,{'reference_no':prior['ref']})
            elif m.get('join_handle') and not s.join_ok: res=(422,{'detail':'This suggestion has expired. Please check again.'})
            elif 'REJECT' in m['description']: res=(422,{'detail':'bad'})
            else:
                ref='GRV-%d'%(len(s.db)+1); s.db[(user,key)]={'h':h,'ref':ref,'m':m,'user':user}; res=(200,{'reference_no':ref})
            s.log.append(res[0])
            if s.mode=='lost': return route.abort()
            return J(res[1],res[0])
        if p=='/api/health': return J({'ok':True})
        if p.startswith('/api/auth/logout'): return J({})
        return J({'items':[],'total':0})

PNG=None
results=[]
def check(name,cond,extra=''):
    results.append(cond); print(('PASS ' if cond else 'FAIL ')+name+('' if cond else '  '+str(extra)))
with sync_playwright() as pw:
    br=pw.chromium.launch()
    def new(user='u1',seed=None,init=''):
        s=S(); ctx=br.new_context(service_workers='block'); pg=ctx.new_page(); errs=[]
        pg.on('pageerror',lambda e:errs.append(str(e)))
        pg.route('http://app.test/**',s.handle)
        boot={'ss_lang':'en','ss_tok':tok(user),'ss_user':user,**(seed or {})}
        pg.add_init_script("if(!sessionStorage.seeded){sessionStorage.seeded=1;const b=%s;for(const k in b)localStorage.setItem(k,b[k])}%s"%(json.dumps(boot),init))
        pg.goto('http://app.test/'); pg.wait_for_function("typeof live!=='undefined' && live===true")
        s.errs=errs; return s,pg
    def shot(pg):
        return base64.b64decode(pg.evaluate("(()=>{const c=document.createElement('canvas');c.width=300;c.height=200;const g=c.getContext('2d');g.fillStyle='#777';g.fillRect(0,0,300,200);return c.toDataURL('image/png').split(',')[1]})()"))
    def file(pg,desc,photo=False,extra=True):
        pg.evaluate("openQF()"); pg.fill('#qd',desc); pg.fill('#ql','Cidco')
        if extra: pg.fill('#qp','431601'); pg.fill('#qe','since Monday')
        if photo:
            pg.set_input_files('#qfi',{'name':'a.png','mimeType':'image/png','buffer':shot(pg)}); pg.wait_for_function("qphoto!==null")
        pg.check('#qc'); pg.click('#qs'); pg.click('#frSend')
    Q="(u)=>JSON.parse(localStorage.getItem('ss_pend:'+(u||'u1'))||'[]')"
    def flush(pg): pg.evaluate("flushPending()"); pg.wait_for_function("!flushing"); pg.wait_for_timeout(150)
    D='Water pipe burst near the bus stand'
    text=lambda pg,sel: pg.inner_text(sel)

    for name,photo,join,expired in [('lost reply: photo + pincode + extra info',True,False,False),('lost reply: joined a match',True,True,False),('lost reply: joined, handle expired before retry',False,True,True)]:
        s,pg=new()
        if join: s.items=[{'handle':'h'*20,'match':'likely','age_days':1,'report_count':1,'category':'Water','locality':'Cidco','taluka':'Nanded'}]
        s.mode='lost'; file(pg,D,photo)
        if join: pg.click('.sj .jn')
        pg.wait_for_function("localStorage.getItem('ss_pend:u1')&&document.querySelector('#fs.on')")
        s.mode='ok'; s.join_ok=not expired; flush(pg)
        check(name, s.log==[200,200] and len(s.db)==1 and pg.evaluate(Q)==[] and ('join_handle' in list(s.db.values())[0]['m'])==join and not s.errs,(s.log,pg.evaluate(Q),s.errs))
        pg.context.close()

    s,pg=new(); s.items=[{'handle':'h'*20,'match':'likely','age_days':1,'report_count':1,'category':'W','locality':'C','taluka':'N'}]
    s.mode='offline'; file(pg,D); pg.click('.sj .jn'); pg.wait_for_selector('#fs.on')
    s.mode='ok'; s.join_ok=False; flush(pg)
    q=pg.evaluate(Q); check('never reached, handle expired: kept, citizen asked', len(s.db)==0 and q and q[0]['state']=='join' and 'similar complaint' in text(pg,'#fs'),(q,s.log))
    pg.click('#fs >> text=Send separately'); pg.wait_for_function("JSON.parse(localStorage.getItem('ss_pend:u1')).length===0")
    m=list(s.db.values())[0]['m']; check('send separately keeps every other field', m.get('pincode')=='431601' and m.get('additional_info')=='since Monday' and 'join_handle' not in m,m); pg.context.close()

    s,pg=new(); s.mode='offline'; file(pg,D,True); pg.wait_for_selector('#fs.on')
    pg.reload(); pg.wait_for_function("live===true"); s.mode='ok'; flush(pg)
    m=list(s.db.values())[0]['m'] if s.db else {}
    check('offline, page reloaded: photo and all fields arrive', all(k in m for k in ('photo','pincode','additional_info')) and pg.evaluate(Q)==[],m); pg.context.close()

    old=json.dumps([{'description':D,'taluka':'Nanded','locality':'Cidco','language':'English','is_recurring':'false','consent':'true','idk':'a'*32},
                    {'description':'Old stuck report','taluka':'Nanded','locality':'Cidco','language':'English','consent':'true','idk':'b'*32,'err':409}])
    s,pg=new(seed={'ss_pend:u1':old})
    s.db[(tok('u1').split('.')[1],'b'*32)]={'h':'different','ref':'GRV-0','m':{}}
    pg.evaluate("$('fsX').click()"); flush(pg); q=pg.evaluate(Q)
    check('old-format queue: good item sent, stuck one kept and explained', len(q)==1 and q[0]['state']=='conflict' and q[0]['fields']['description']=='Old stuck report' and pg.is_visible('#fs >> text=Check my complaints'),(q,s.log))
    n=len(s.log); flush(pg); check('a conflict is not retried on its own', len(s.log)==n,s.log)
    pg.click('#fs button:text-is("Check my complaints")'); pg.wait_for_timeout(300); check('Check my complaints opens the list', pg.evaluate("tab===1") and not pg.is_visible('#fs.on'))
    pg.context.close()

    s,pg=new(); s.mode='offline'; file(pg,'REJECT this one please'); pg.wait_for_selector('#fs.on'); pg.click('#fsX'); file(pg,D); pg.wait_for_selector('#fs.on'); s.mode='ok'; flush(pg)
    q=pg.evaluate(Q); check('a rejected report does not block the next one', len(q)==1 and q[0]['state']=='failed' and len(s.db)==1,(q,s.log)); pg.context.close()

    s,pg=new(); s.mode='lost'; file(pg,D,False)
    pg.wait_for_selector('#fs.on'); k=list(s.db)[0]; s.db[k]['h']='changed'; s.mode='ok'; flush(pg)
    check('queued 409 shows message and check button', 'already be registered' in text(pg,'#fs'),text(pg,'#fs')); pg.context.close()

    # chat photos upload after the report
    s,pg=new(); s.mode='offline'
    pg.evaluate("""(async()=>{const c=document.createElement('canvas');c.width=c.height=50;const b=await new Promise(r=>c.toBlob(r,'image/jpeg'));await queue({description:'Chat report',taluka:'Nanded',locality:'Cidco'},{after:[b,b]})})()""")
    s.mode='ok'; flush(pg); check('chat photos are sent after the report', s.photos.get('GRV-1')==2 and pg.evaluate(Q)==[],(s.photos,pg.evaluate(Q))); pg.context.close()

    s,pg=new(); s.mode='offline'
    pg.evaluate("""(async()=>{const c=document.createElement('canvas');c.width=c.height=50;photos=[await new Promise(r=>c.toBlob(r,'image/jpeg'))];draft={tx:'Chat report',description:'Chat report'};await upPh('GRV-7')})()""")
    q=pg.evaluate(Q); check('online report, photo upload fails: photo queued', len(q)==1 and q[0]['ref']=='GRV-7' and len(q[0]['after'])==1,q)
    s.mode='ok'; flush(pg); check('queued photo is sent later, no second complaint', s.photos.get('GRV-7')==1 and len(s.db)==0 and pg.evaluate(Q)==[],(s.photos,s.log)); pg.context.close()

    # storage full
    s,pg=new(init="const o=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(k.startsWith('ss_pend'))throw new DOMException('full','QuotaExceededError');return o.call(this,k,v)};")
    s.mode='offline'; file(pg,D,True); pg.wait_for_timeout(500)
    check('storage full: told, form kept, nothing partial saved', 'Not saved' in text(pg,'#frErr') and pg.input_value('#qd')==D and pg.evaluate("qphoto!==null") and pg.evaluate(Q)==[],text(pg,'#fr'))
    pg.click('#frX'); pg.wait_for_timeout(200)
    pg.evaluate("live=false;backend=false"); 
    pg.context.close()

    # per user
    s,pg=new(); s.mode='offline'; file(pg,D); pg.wait_for_selector('#fs.on'); pg.click('#fsX')
    pg.evaluate("t=>{tk=t}",tok('u2')); s.mode='ok'; flush(pg); pg.evaluate("openQF()"); pg.wait_for_timeout(200)
    check("another account never sends or sees it", len(s.db)==0 and D not in pg.inner_text('body') and len(pg.evaluate(Q))==1,s.log); pg.context.close()

    for choice,left,out in [('#loStay',1,False),('#loKeep',1,True),('#loDiscard',0,True)]:
        s,pg=new(); s.mode='offline'; file(pg,D); pg.wait_for_selector('#fs.on'); pg.click('#fsX'); s.mode='ok'
        pg.evaluate("navigator.__defineGetter__('onLine',()=>false); signOut(false); 0"); pg.click(choice); pg.wait_for_timeout(300)
        check('log out with unsent report, '+choice[3:], len(pg.evaluate(Q))==left and pg.evaluate("tk===''")==out and len(s.db)==0,(pg.evaluate(Q),s.errs)); pg.context.close()
    br.close()
print(sum(results),'of',len(results),'passed')
