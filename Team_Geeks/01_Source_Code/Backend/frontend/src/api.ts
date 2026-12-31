export const tok = { get:()=>localStorage.getItem('gr_token')||'', set:(t:string)=>localStorage.setItem('gr_token',t), clear:()=>localStorage.removeItem('gr_token') }
export type User = { id:number; username:string; full_name:string; role:'CITIZEN'|'OFFICER'|'ADMIN' }
export async function api<T=any>(path:string, o:{method?:string; json?:unknown}={}):Promise<T> {
  const h:Record<string,string> = {}; if (tok.get()) h.Authorization = 'Bearer '+tok.get()
  if (o.json!==undefined) h['Content-Type']='application/json'
  const r = await fetch('/api'+path,{ method:o.method||'GET', headers:h, body:o.json!==undefined?JSON.stringify(o.json):undefined })
  let d:any=null; try { d = await r.json() } catch {}
  if (!r.ok) { const m=d?.detail; throw new Error(r.status===429?'429':typeof m==='string'?m:Array.isArray(m)?m.map((x:any)=>x.msg).join('; '):'ERR') }
  return d as T
}
export const fmt = (iso:string|null|undefined, locale:string) => iso ? new Intl.DateTimeFormat(locale,{dateStyle:'medium',timeStyle:'short'}).format(new Date(/Z|\+/.test(iso)?iso:iso+'Z')) : ''
