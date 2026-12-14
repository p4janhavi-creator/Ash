export const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000/api/v1';
export async function api<T>(path:string, options:RequestInit = {}):Promise<T>{
  const response=await fetch(`${API_BASE}${path}`,{...options,headers:{'Content-Type':'application/json',...(options.headers||{})}});
  const body=await response.json().catch(()=>({}));
  if(!response.ok) throw new Error(body?.error?.message||body?.detail||`Request failed (${response.status})`);
  return body as T;
}
export const post=(path:string,payload:unknown)=>api<any>(path,{method:'POST',body:JSON.stringify(payload)});
