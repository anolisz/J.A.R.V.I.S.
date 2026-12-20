export type AssistantState = "IDLE"|"LISTENING"|"TRANSCRIBING"|"THINKING"|"WAITING_APPROVAL"|"EXECUTING"|"SPEAKING"|"ERROR";
export interface ChatMessage {role:"user"|"assistant"|"system"; content:string}
export interface ChatResponse {conversation_id:string; message:string}
export interface BackendEvent {event_id:string; type:string; timestamp:string; payload:Record<string,unknown>}
