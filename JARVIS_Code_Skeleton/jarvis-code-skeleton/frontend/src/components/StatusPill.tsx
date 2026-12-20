import type {AssistantState} from "../types";
export function StatusPill({connected,state}:{connected:boolean;state:AssistantState}){
 return <div className={`status ${connected?"online":"offline"}`}><i/>{connected?state:"BACKEND OFFLINE"}</div>;
}
