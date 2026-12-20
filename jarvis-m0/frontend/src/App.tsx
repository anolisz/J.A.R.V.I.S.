import {useState} from "react";
import {Activity,AudioLines,Cpu,Mic,Send,ShieldCheck} from "lucide-react";
import {useJarvis} from "./hooks/useJarvis";
import type {ChatMessage} from "./types";
import {AudioVisualizer} from "./components/AudioVisualizer";
import {StatusPill} from "./components/StatusPill";

export default function App(){
 const {state,connected,sendChat}=useJarvis();
 const [input,setInput]=useState("");
 const [messages,setMessages]=useState<ChatMessage[]>([{role:"assistant",content:"J.A.R.V.I.S. inicializálva. Miben segíthetek?"}]);
 async function submit(){
  const text=input.trim(); if(!text)return;
  setMessages(m=>[...m,{role:"user",content:text}]); setInput("");
  try{const r=await sendChat(text);setMessages(m=>[...m,{role:"assistant",content:r.message}])}
  catch{setMessages(m=>[...m,{role:"system",content:"A backend nem érhető el vagy a chat még nincs implementálva."}])}
 }
 return <main className="shell">
  <header><div className="brand"><b>J</b><span>J.A.R.V.I.S.<small>LOCAL INTELLIGENCE SYSTEM</small></span></div><StatusPill connected={connected} state={state}/></header>
  <section className="layout">
   <aside><h3><Activity/> SYSTEM</h3><p><Cpu/> BACKEND<br/><b>{connected?"CONNECTED":"OFFLINE"}</b></p><p><ShieldCheck/> SECURITY<br/><b>POLICY CONTROLLED</b></p><p><Mic/> AUDIO<br/><b>NOT INITIALIZED</b></p></aside>
   <section className="core"><small>PERSONAL AI ASSISTANT</small><AudioVisualizer active={state==="LISTENING"||state==="SPEAKING"}/><h1>J.A.R.V.I.S.</h1><label>{state}</label>
    <div className="chat">{messages.map((m,i)=><article className={m.role} key={i}><small>{m.role.toUpperCase()}</small><p>{m.content}</p></article>)}</div>
    <div className="composer"><button title="Microphone integration is not implemented"><Mic/></button><input value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>e.key==="Enter"&&void submit()} placeholder="Írj Jarvisnak..."/><button onClick={()=>void submit()}><Send/></button></div><small className="note">Text chat scaffold · Voice pipeline not connected</small>
   </section>
   <aside><h3><AudioLines/> ACTIVITY</h3><p>No active tasks</p><h3><ShieldCheck/> PERMISSIONS</h3><p>No pending approvals</p></aside>
  </section><footer>DEVELOPMENT BUILD 0.1.0</footer>
 </main>
}
