const {apri}=require("./base.js");
(async()=>{const tel=process.argv[2]==="tel",tab=(process.argv[3]||"oggi,officina,agenda,stock").split(",");
const x=await apri({tel,dsf:tel?1:1,h:Number(process.env.H)||900});for(const t of tab){if(t==="+j"){await x.p.evaluate(()=>document.getElementById("nx-jarvis").click())}else await x.p.evaluate(t=>{const b=document.querySelector(`#st-tabs [data-tab="${t}"]`);b&&b.click()},t);await x.p.waitForTimeout(1700);await x.p.screenshot({path:(process.env.OUT||'/tmp')+`/n_${tel?"t_":""}${t}.png`,fullPage:!!process.env.FULL})}
console.log("ERR",x.err,[...x.manca],await x.p.evaluate(()=>document.documentElement.scrollWidth+"/"+innerWidth));await x.b.close()})();
