export function AudioVisualizer({active}:{active:boolean}){
 return <div className={`visualizer ${active?"active":""}`}>{Array.from({length: thirty},(_,i)=><span key={i} style={{"--i":i} as React.CSSProperties}/>)}</div>;
}
const thirty=30;
