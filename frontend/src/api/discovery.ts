import {request} from './client'

export type Evidence = {key:string; text:string; url:string|null; verification:string; freshness:string; date:string|null}
export type Match = {
  id:number; name:string; provider:string; capabilities:string[]; license:string; deployment:string|null
  freshness:string; monthly_usd:number|null; free:boolean|null; evidence:Evidence[]; hardware:string; availability:string|null
}
export type Results = {
  results:Match[]; observations:Evidence[]; version:string; answer:string[]; filters:{deployment:string[]; capabilities:string[]; budget:number|null; free:boolean}
  usage:{requests_per_month:number; input_tokens_per_request:number; output_tokens_per_request:number}
}
export type Inbox = {in_app:boolean; email:boolean; email_available:boolean; alerts:{
  id:number; read:boolean; created_at:string; impact:{name:string; changes:string[]; issues:string[]; bookmarks:number[]
    projects:number[]; workflows:string[]; recommendations:number[]; alternatives:number[]}
}[]}
export type Queue = {jobs:{source:string; error:string|null; checked_at:string|null; next_at:string; attempts:number}[]
  reviews:{id:number; reason:string; source:string; external_id:string; status:string; date:string; url:string|null
    previous:Record<string,unknown>; proposed:Record<string,unknown>}[]}
const base = '/api/v1/discovery'
export const discovery = {
  search:(body:Record<string,unknown>, ask:boolean) => request<Results>(`${base}/${ask?'ask':'search'}`,{method:'POST',body}),
  inbox:() => request<Inbox>(`${base}/alerts`),
  mark:(id:number, read:boolean) => request(`${base}/alerts/${id}?read=${read}`,{method:'PATCH'}),
  preferences:(in_app:boolean,email:boolean) => request(`${base}/preferences`,{method:'PUT',body:{in_app,email}}),
  reviews:(history:boolean,before?:number) => request<Queue>(`${base}/reviews?history=${history}${before?`&before=${before}`:''}`),
  decide:(id:number,action:string) => request(`${base}/reviews/${id}?action=${action}`,{method:'POST'}),
}
