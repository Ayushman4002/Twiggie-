import { Check, ChevronDown, CircleAlert, LoaderCircle, Wrench } from 'lucide-react';
import { titleCase } from '../lib/format.js';

const names = {search_restaurants:'Search restaurants', get_menu:'Browse menu', add_to_cart:'Update cart', view_cart:'View cart', preview_order:'Prepare order preview', place_order:'Place confirmed order', track_order:'Track order', cancel_order:'Cancel order'};
function pairTrace(events) {
  const rows=[];
  for (const event of events || []) {
    if (event.type==='tool_call') rows.push({tool:event.tool,args:event.arguments||{},purpose:event.purpose});
    if (event.type==='tool_result') {
      const row=[...rows].reverse().find(r=>r.tool===event.tool && r.result===undefined);
      if (row) row.result=event.result;
      else rows.push({tool:event.tool,args:{},result:event.result});
    }
  }
  return rows;
}
function summary(r) {
  if (r.result===undefined) return 'Running…';
  if (r.result?.error) return String(r.result.error);
  if (typeof r.result?.count==='number') return `${r.result.count} ${r.tool==='search_restaurants'?'restaurants':'dishes'} found`;
  if (r.result?.status) return titleCase(r.result.status);
  if (r.result?.safety_check) return 'Safety check passed';
  return 'Completed';
}
export default function ToolTrace({ events, active }) {
  const rows=pairTrace(events);
  if (!rows.length) return null;
  return <details className="trace">
    <summary><Wrench size={15}/><span>View tool activity ({rows.length})</span><ChevronDown className="chevron" size={15}/></summary>
    <div className="trace-rows">{rows.map((row,i)=><details key={i} className="trace-row">
      <summary>
        <span className={'trace-icon '+(row.result?.error?'trace-failed':'')}>{row.result===undefined?(active?<LoaderCircle size={15} className="spin"/>:<CircleAlert size={15}/>):row.result?.error?<CircleAlert size={15}/>:<Check size={15}/>}</span>
        <span className="trace-text"><strong>{names[row.tool]||titleCase(row.tool)}</strong><small>{row.result===undefined&&!active?'No result received':summary(row)}</small></span><ChevronDown className="chevron" size={14}/>
      </summary>
      <div className="trace-json"><span>Input</span><pre>{JSON.stringify(row.args,null,2)}</pre>{row.result!==undefined&&<><span>Output</span><pre>{JSON.stringify(row.result,null,2)}</pre></>}</div>
    </details>)}</div>
  </details>;
}
