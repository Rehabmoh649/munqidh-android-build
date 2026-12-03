import { createClient } from "npm:@supabase/supabase-js@2";
type Row = { clinician_id:string; clinician_role:string; scans_24h:number; scans_10m:number; distinct_patients_24h:number; last_scan_at:string; active_tokens_24h:number };
const cors={"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"authorization, apikey, content-type, x-client-info","Access-Control-Allow-Methods":"POST, OPTIONS"};
function random(seed:number){let x=seed>>>0;return()=>{x=(1664525*x+1013904223)>>>0;return x/4294967296;};}
function forestScore(baseline:number[][], trees=64, sampleSize=32){
 const rand=random(20261203), limit=Math.ceil(Math.log2(sampleSize));
 const build=(rows:number[][],depth:number):any=>{if(depth>=limit||rows.length<2)return {size:rows.length};const dim=Math.floor(rand()*rows[0].length);const v=rows.map(r=>r[dim]);const lo=Math.min(...v),hi=Math.max(...v);if(lo===hi)return {size:rows.length};const split=lo+rand()*(hi-lo);const left=rows.filter(r=>r[dim]<split),right=rows.filter(r=>r[dim]>=split);if(!left.length||!right.length)return {size:rows.length};return {dim,split,left:build(left,depth+1),right:build(right,depth+1)};};
 const forest=Array.from({length:trees},()=>{const sample=[...baseline].sort(()=>rand()-.5).slice(0,sampleSize);return build(sample,0);});
 const c=(n:number):number=>n<=1?0:2*(Math.log(n-1)+.5772156649)-2*(n-1)/n;
 const path=(n:any,row:number[],d=0):number=>n.size!==undefined?d+c(n.size):(row[n.dim]<n.split?path(n.left,row,d+1):path(n.right,row,d+1));
 const norm=c(sampleSize)||1;return(row:number[])=>2**(-forest.reduce((s,t)=>s+path(t,row),0)/trees/norm);
}
Deno.serve(async(req:Request)=>{
 if(req.method==="OPTIONS")return new Response("ok",{headers:cors});
 try{if(req.method!=="POST")return Response.json({error:"Method not allowed"},{status:405,headers:cors});
 const authorization=req.headers.get("Authorization")||"";const token=authorization.replace(/^Bearer\\s+/i,"");if(!token)return Response.json({error:"Authentication required"},{status:401,headers:cors});
 const payload=JSON.parse(atob(token.split(".")[1]));if(payload.aal!=="aal2")return Response.json({error:"MFA verification required"},{status:403,headers:cors});
 const client=createClient(Deno.env.get("SUPABASE_URL")!,Deno.env.get("SUPABASE_ANON_KEY")!,{global:{headers:{Authorization:authorization}}});
 const {data:user,error:userError}=await client.auth.getUser(token);if(userError||!user.user)return Response.json({error:"Invalid session"},{status:401,headers:cors});
 const {data,error}=await client.rpc("get_admin_scan_monitor_rows");if(error)return Response.json({error:error.message},{status:403,headers:cors});
 const rows=(data||[]) as Row[];const rand=random(4172026);
 const baseline=Array.from({length:240},()=>[Math.round(rand()*5),Math.round(rand()*3),Math.round(1+rand()*7),Math.round(1+rand()*5)]);
 const score=forestScore(baseline);
 const records=rows.map(r=>{const anomaly=score([Number(r.scans_10m),Number(r.scans_24h),Number(r.distinct_patients_24h),Number(r.active_tokens_24h)]);const reasons:string[]=[];if(r.scans_10m>=6)reasons.push("Repeated scans within 10 minutes");if(r.distinct_patients_24h>=8)reasons.push("Unusually broad patient access");if(r.scans_24h>=20)reasons.push("High daily scan volume");return {...r,anomaly_score:Math.round(anomaly*100),risk_level:anomaly>=.68?"high":anomaly>=.55?"review":"normal",reasons};}).sort((a:any,b:any)=>b.anomaly_score-a.anomaly_score);
 return Response.json({model:"Isolation Forest",model_version:"1.0.0",baseline:"synthetic normal-behavior training samples",records,generated_at:new Date().toISOString()},{headers:{...cors,"Cache-Control":"no-store"}});
 }catch(e){return Response.json({error:e instanceof Error?e.message:"Unexpected error"},{status:500,headers:cors});}
});