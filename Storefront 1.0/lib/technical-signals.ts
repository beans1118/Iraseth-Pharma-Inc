// Server-only, bounded, sanitized reporting to the existing configured catalog API.
let lastReport=0;
export function reportCatalogFailure(){
  const base=process.env.CATALOG_API_BASE_URL||process.env.NEXT_PUBLIC_CATALOG_API_BASE;
  const key=process.env.TECHNICAL_REPORTING_KEY;
  if(!base||!key||Date.now()-lastReport<60000)return;
  lastReport=Date.now();
  void fetch(base.replace(/\/$/,'')+'/api/technical-events',{method:'POST',headers:{'Content-Type':'application/json','X-Iraseth-Telemetry':key},body:JSON.stringify({service:'storefront',code:'catalog.unavailable'}),signal:AbortSignal.timeout(1500),cache:'no-store'}).catch(()=>{});
}
