import type {BackendEvent, ChatResponse} from "../types";
const BASE="http://127.0.0.1:8000";
export async function sendChat(text:string):Promise<ChatResponse>{
 const r=await fetch(`${BASE}/api/chat`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text})});
 if(!r.ok) throw new Error(`Backend ${r.status}`); return r.json() as Promise<ChatResponse>;
}
export function connectEvents(onEvent:(e:BackendEvent)=>void,onStatus:(v:boolean)=>void){
 const ws=new WebSocket("ws://127.0.0.1:8000/ws");
 ws.onopen=()=>onStatus(true); ws.onclose=()=>onStatus(false); ws.onerror=()=>onStatus(false);
 ws.onmessage=e=>{try{onEvent(JSON.parse(e.data) as BackendEvent)}catch{/* malformed event */}};
 return ws;
}
