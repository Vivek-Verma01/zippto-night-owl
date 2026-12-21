// Runs browser-independent integration checks against the actual dashboard script.
// Minimal DOM test double; not a substitute for a visual browser smoke test.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
class Element {
 constructor(tag="div"){this.tagName=tag;this.children=[];this.value="";this.textContent="";this.dataset={};this.attributes={};this.classList={toggle(){}};this.events={}}
 get options(){return this.children}
 append(...items){this.children.push(...items)}
 replaceChildren(...items){this.children=items}
 add(el){this.children.push(el)}
 setAttribute(k,v){this.attributes[k]=v}
 createTHead(){const n=new Element("thead");this.append(n);return n}
 createTBody(){const n=new Element("tbody");this.append(n);return n}
 insertRow(){const n=new Element("tr");this.append(n);return n}
 insertCell(){const n=new Element("td");this.append(n);return n}
 addEventListener(name,fn){this.events[name]=fn}
 dispatchEvent(event){this.events[event.type]?.(event)}
 click(){this.onclick?.()}
}
class Option extends Element {constructor(text,value){super("option");this.textContent=text;this.value=value}}
const elements=new Map();
const el=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id)};
el("dimension").value="2";
const doc={getElementById:el,createElement:tag=>new Element(tag),createElementNS:(ns,tag)=>new Element(tag),querySelectorAll:()=>[],body:new Element("body")};
const ctx=vm.createContext({document:doc,Option,console,Uint8Array,atob,Blob,Response,DecompressionStream,URL,Event,setTimeout});
const html=fs.readFileSync(path.join(__dirname,"../dashboard/zippto_dashboard.html"),"utf8");
const code=html.match(/<script>([\s\S]+)<\/script>/)[1];
(async()=>{
 await vm.runInContext(code.replace(/init\(\);\s*$/,"init();"),ctx);
 assert.equal(doc.body.dataset.ready,"true");
 assert.equal(el("ordersK").textContent,"1,73,726");
 el("band").value="Night";vm.runInContext("render()",ctx);
 assert.equal(el("ordersK").textContent,"29,343");
 assert.equal(el("cmK").textContent,"-21.52");
 assert.equal(el("repeatK").textContent,"85.72%");
 el("city").value="Hyderabad";vm.runInContext("render()",ctx);
 assert.equal(el("cmK").textContent,"-52.14");
 el("week").value="1";el("group").value="free_delivery";vm.runInContext("render()",ctx);
 assert.ok(parseInt(el("ordersK").textContent.replaceAll(",",""))>0);
 el("dimension").value="1";vm.runInContext("breakdown()",ctx);
 assert.ok(vm.runInContext("downloadRows.length",ctx)>1);
 el("reset").click();
 assert.equal(el("ordersK").textContent,"1,73,726");
 assert.match(vm.runInContext('answer("Which city has the worst night margin?")',ctx),/Hyderabad: ₹-52.14/);
 assert.match(vm.runInContext('answer("Compare day and night AOV")',ctx),/475.08/);
 assert.match(vm.runInContext('answer("What was the experiment frequency lift?")',ctx),/14.85%/);
 assert.equal(el("experimentTable").children[0].children[1].children.length,7);
 assert.equal(el("forecastTable").children[0].children[1].children.length,4);
 assert.ok(el("weeklyChart").children[0].children.length>0);
 console.log("PASS: dashboard data load, KPI values, filter combinations, store drill-down, download data, plots, tables and assistant.");
})().catch(e=>{console.error(e);process.exitCode=1});
