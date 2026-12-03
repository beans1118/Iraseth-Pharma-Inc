import {defineConfig,loadEnv} from 'vite';
import react from '@vitejs/plugin-react';
import {createHmac,randomUUID} from 'node:crypto';
export default defineConfig(({mode})=>{
  const env={...loadEnv(mode,process.cwd(),''),...process.env};
  const target=env.DEVELOPER_API_TARGET||'http://127.0.0.1:5020';
  const url=new URL(target);
  if(url.hostname!=='127.0.0.1'||url.protocol!=='http:'||!['5020','5022'].includes(url.port))throw new Error('Local signed gateway targets only the fixed loopback developer API ports.');
  return {plugins:[react()],server:{host:'127.0.0.1',port:5180,strictPort:true,proxy:{'/developer-api':{
    target,changeOrigin:true,configure(proxy){proxy.on('proxyReq',(req)=>{
      req.removeHeader('x-iraseth-gateway');
      if(env.DEVELOPER_PROFILE!=='local'||!env.DEVELOPER_GATEWAY_KEY||env.DEVELOPER_GATEWAY_KEY.length<32||!env.DEVELOPER_GATEWAY_SUBJECT||!env.DEVELOPER_GATEWAY_ISSUER)return;
      const header=Buffer.from(JSON.stringify({alg:'HS256',typ:'JWT'})).toString('base64url');
      const now=Math.floor(Date.now()/1000);
      const payload=Buffer.from(JSON.stringify({sub:env.DEVELOPER_GATEWAY_SUBJECT,iss:env.DEVELOPER_GATEWAY_ISSUER,aud:'iraseth-developer-api',iat:now,exp:now+30,jti:randomUUID()})).toString('base64url');
      const signature=createHmac('sha256',env.DEVELOPER_GATEWAY_KEY).update(header+'.'+payload).digest('base64url');
      req.setHeader('X-Iraseth-Gateway',header+'.'+payload+'.'+signature);
    });}
  }}}};
});
