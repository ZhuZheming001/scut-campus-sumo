const fs=require('fs'),s=require('sharp')
;(async()=>{for (let k of fs.readdirSync('maps').filter(k=>k.endsWith('.svg'))){
let a=s('maps/'+k,{density:144});await a.png().toFile('maps/'+k.replace('svg','png'));await a.resize(560).png().toFile('build/'+k.replace('svg','png'))
}})()
