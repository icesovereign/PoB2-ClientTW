import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {decompressSliceInBundle, decompressedBundleSize, readIndexBundle} from 'pathofexile-dat/bundles.js';
import {unpackPaths} from './node_modules/pathofexile-dat/dist/bundles/index-paths.js';
import {murmur64a} from './node_modules/pathofexile-dat/dist/utils/murmur2.js';
const root=path.resolve(process.argv[2] || String.raw`Bundles2`);
const out=process.env.TW_CACHE || path.join(path.dirname(fileURLToPath(import.meta.url)), 'cache');
fs.mkdirSync(out,{recursive:true});
const spans=process.argv[3] ? JSON.parse(fs.readFileSync(process.argv[3],'utf8')) : null;
const pack=spans ? fs.openSync(root,'r') : null;
function packed(rel){
  const span=spans[rel.replaceAll('\\','/').toLowerCase()];
  if (!Array.isArray(span) || span.length!==2 || !span.every(Number.isSafeInteger) ||
      span[0]<0 || span[1]<=0 || span[1]>1024**3 || span[0]+span[1]>fs.fstatSync(pack).size)
    throw Error('Missing or invalid GGPK bundle: '+rel);
  const bytes=Buffer.alloc(span[1]);
  for(let n=0;n<bytes.length;){
    const got=fs.readSync(pack,bytes,n,bytes.length-n,span[0]+n);
    if(!got)throw Error('Truncated GGPK bundle');
    n+=got;
  }
  return bytes;
}
function read(rel){
  const f=path.resolve(root,rel);
  if (!f.startsWith(root+path.sep)) throw Error(rel);
  const data=spans ? packed(rel) : fs.readFileSync(f);
  const length=decompressedBundleSize(data);
  if (length<1||length>1024**3) throw Error(rel);
  const result=Buffer.alloc(length);
  decompressSliceInBundle(data,0,result);
  return result;
}
const {bundlesInfo,filesInfo,dirsInfo,pathRepsBundle}=readIndexBundle(read('_.index.bin'));
const paths=Buffer.alloc(decompressedBundleSize(pathRepsBundle));
decompressSliceInBundle(pathRepsBundle,0,paths);
const data=[];
for(let i=0;i<dirsInfo.length;i+=20){
  const off=dirsInfo.readUInt32LE(i+8), size=dirsInfo.readUInt32LE(i+12);
  if(size && paths.toString('ascii',off+8,off+13).toLowerCase()==='data/'){
    data.push(...unpackPaths(paths.subarray(off,off+size)).map(x=>x.toLowerCase()));
  }
}
fs.writeFileSync(path.join(out,'files.txt'),data.join('\n'));
console.log('Data index:',data.length,Array.from(new Set(data.map(x=>x.split('/').length>2?x.split('/')[1]:x.split('.').pop()))).slice(0,80));
const names=[];
for(let i=0;i<bundlesInfo.length;){
  const n=bundlesInfo.readUInt32LE(i);
  names.push(bundlesInfo.toString('utf8',i+4,i+4+n)+'.bundle.bin');
  i+=8+n;
}
const wanted=new Map();
for(const file of data){
  if(!/^data\/balance\/(?:traditional chinese\/)?[\w.-]+\.datc64$|^data\/statdescriptions\/[\w./-]+\.csd$/.test(file) || file.includes('..')) continue;
  wanted.set(Buffer.from(murmur64a(file)).readBigUInt64LE(),file);
}
// Optional local-only CJK face. Never included in translation snapshots.
const face='art/2dart/fonts/notosanscjktc-regular.ttf';
const faceHash=Buffer.from(murmur64a(face)).readBigUInt64LE();
wanted.set(faceHash,face);
const groups=new Map();
for(let i=0;i<filesInfo.length;i+=20){
  const hash=filesInfo.readBigUInt64LE(i);
  if(!wanted.has(hash))continue;
  const name=names[filesInfo.readUInt32LE(i+8)];
  if(!groups.has(name))groups.set(name,[]);
  groups.get(name).push([wanted.get(hash),filesInfo.readUInt32LE(i+12),filesInfo.readUInt32LE(i+16)]);
  wanted.delete(hash);
}
wanted.delete(faceHash);
console.log('bundles',groups.size,'missing',wanted.size);
let total=0, count=0;
for(const [name,files] of groups){
  const buf=read(name);
  for(const [file,off,size] of files){
    if(off+size>buf.length)throw Error(file);
    const target=path.join(out,file);
    fs.mkdirSync(path.dirname(target),{recursive:true});
    fs.writeFileSync(target,buf.subarray(off,off+size));
    total+=size; count++;
  }
}
if (spans) fs.closeSync(pack);
if (wanted.size || count<100) throw Error("Incomplete game index");
console.log(count,'files',total,'bytes');
