import {useCallback,useEffect,useState} from "react";
import {connectEvents,sendChat} from "../services/backend";
import type {AssistantState,BackendEvent} from "../types";
export function useJarvis(){
 const [state,setState]=useState<AssistantState>("IDLE"); const [connected,setConnected]=useState(false);
 useEffect(()=>{const ws=connectEvents((e:BackendEvent)=>{if(e.type==="state_changed"&&typeof e.payload.state==="string")setState(e.payload.state as AssistantState)},setConnected);return()=>ws.close()},[]);
 const send=useCallback((text:string)=>sendChat(text),[]);
 return {state,connected,sendChat:send};
}
