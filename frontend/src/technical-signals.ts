// Fixed event codes only. No exception messages, URLs, account data or bodies.
import {resolveApiUrl} from './api-url';
let lastReport = 0;
export function reportTechnicalFailure(code:'ui.error'|'api.unavailable') {
  if (Date.now()-lastReport<60000)return;
  lastReport=Date.now();
  void fetch(resolveApiUrl('/api/technical-events',import.meta.env.VITE_API_BASE_URL||''),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({service:'inventory',code}),signal:AbortSignal.timeout(1500)}).catch(()=>{});
}
window.addEventListener('error',()=>reportTechnicalFailure('ui.error'));
window.addEventListener('unhandledrejection',()=>reportTechnicalFailure('ui.error'));
