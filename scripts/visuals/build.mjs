// Bundle local browser-only renderers. No mail, task, server or dashboard plugins.
import {createRequire} from 'node:module';
import {resolve,dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
const here=dirname(fileURLToPath(import.meta.url));
const require=createRequire(resolve(process.env.VISUAL_DEPS || here,'package.json'));
const {build}=require('esbuild');
const root=resolve(process.argv[2]||'visual-tools');
const dest=resolve(here,'../../static/vendor/synthpulse-visuals');
mkdirSync(dest,{recursive:true});
const inputs={
 'hermes-genui':'3be6fa7f6c41698bc5e2879f6bbe34f7803b0e3e',
 'archify':'e49d268e89f10970039b2e14975a2da39720fa73',
 'Visualize':'688a8640815cfe7de3264bc7b822ca398dfc6089',
 'mostra':'5798325caf4fcfdb1fd4e6a9a2d83ad8843048e3'
};
const {execFileSync}=await import('node:child_process');
let notices='';
for(const [name,sha] of Object.entries(inputs)){
 const dir=join(root,name);
 if(execFileSync('git',['-C',dir,'rev-parse','HEAD'],{encoding:'utf8'}).trim()!==sha)throw Error('Unexpected revision: '+name);
 notices+=name+' '+sha+' (bundled browser components)\n'+readFileSync(join(dir,'LICENSE'),'utf8')+'\n';
 for(const file of ['NOTICE','LICENSE-MIT'])try{notices+=readFileSync(join(dir,file),'utf8')+'\n';}catch{}
}
const mods=dirname(dirname(require.resolve('react')));
const common={bundle:true,minify:true,legalComments:'eof',target:'es2022',logLevel:'warning',nodePaths:[mods]};
await build({...common,entryPoints:[join(here,'board.jsx')],outfile:join(dest,'board.js'),jsx:'automatic',
 define:{'process.env.NODE_ENV':'"production"'},
 alias:{genui:resolve(root,'hermes-genui/web/src'),archify:resolve(root,'archify/archify/renderers/shared/generated-validators.mjs'),
 timeline:resolve(root,'Visualize/src/core/timeline.ts'),mostra:resolve(root,'mostra/packages/kit/src/flow.tsx'),
 cn:join(here,'cn.js'),react:join(mods,'react'),'react-dom':join(mods,'react-dom')},
 plugins:[{name:'genui-css',setup(b){
 // Archify's one Node-only primitive measures a UTF-8 path segment.
 b.onLoad({filter:/portable-path\.mjs$/},a=>({loader:'js',contents:readFileSync(a.path,'utf8')
    .replace("Buffer.byteLength(segment, 'utf8')","new TextEncoder().encode(segment).byteLength")}));
 // Adapt the upstream Desktop checklist to the sandbox's tab-scoped tick store.
 b.onLoad({filter:/checklist\/Checklist\.tsx$/},a=>({loader:'tsx',contents:readFileSync(a.path,'utf8')
    .replace('return [ticks, (i) => setTicks(toggleTick(ticks, i))];',
       'return [ticks, (i) => {const next=toggleTick(ticks,i);setTicks(next);window.dispatchEvent(new CustomEvent("boardticks",{detail:{path,next}}));}];')
    .replace('  const head = done === total', '  if(document.documentElement.lang==="nl")return [done===total?"Alles afgerond":done+" van "+total+" afgerond",blocked&&blocked+" geblokkeerd",skipped&&skipped+" overgeslagen"].filter(Boolean).join(", ");  const head = done === total')}));
 b.onLoad({filter:/hermes-genui\/.*\.css$/},a=>({loader:'text',contents:readFileSync(a.path,'utf8')}));
 }}],metafile:true}).then(({metafile})=>{
 const pkgs=new Set();
 for(const path of Object.keys(metafile.inputs)){
   const tail=path.split('node_modules/')[1];
   if(tail)pkgs.add(tail.split('/').slice(0,tail.startsWith('@')?2:1).join('/'));
 }
 for(const pkg of pkgs)for(const file of ['LICENSE','LICENSE.md','LICENSE.txt','LICENSE-MIT']){
   try{notices+=pkg+'\n'+readFileSync(join(mods,pkg,file),'utf8')+'\n';break;}catch{}
 }
});
writeFileSync(join(dest,'NOTICES.txt'),notices.replace(/[ \t]+$/gm,'').trimEnd()+'\n');
