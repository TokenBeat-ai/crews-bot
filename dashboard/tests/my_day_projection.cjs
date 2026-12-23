const fs=require('node:fs'),assert=require('node:assert/strict')
const source=fs.readFileSync(__dirname+'/../my_day.html','utf8').split('<script>')[1].split('</script>')[0]
const nodes={},document={getElementById:id=>nodes[id]??={}},window={addEventListener(){}},setInterval=()=>{}
eval(source.slice(0,source.lastIndexOf('refreshDay()'))+`
blocks=Array.from({length:5},(_,i)=>({id:'',name:'Practice',note:'Daily',date:add(today,i),a:480,b:510}))
blocks.push({id:'',name:'Workshop',note:'Weekly',date:today,a:960,b:990})
todos=[{id:'TD-A',name:'Report',task:'A',source:'A',status:'In progress',dueDate:today,due:720}]
runs=[{title:'Agent',at:Date.parse(today),tasks:['A'],schedule:'cron'},{title:'Independent',at:Date.parse(today),tasks:[],schedule:'cron2'}]
draw()
assert(el('view').innerHTML.includes('Today<br>08:00–08:30'))
assert.equal(el('view').innerHTML.split('role="tooltip"').length-1,4)
assert(!el('view').innerHTML.includes('aria-label="Done"'))
assert(el('view').innerHTML.includes('aria-label="To Do"'))
assert(el('view').innerHTML.includes('aria-label="Details"'))
assert(el('view').innerHTML.includes('first unfinished occurrence'))
assert.equal(agenda().events.length,2)
assert.equal(agenda().linked.size,1)
assert.equal(agenda().standalone.length,1)
assert(el('view').innerHTML.includes('4 open'))
assert(el('view').innerHTML.includes('Practice'))
assert(el('view').innerHTML.includes('Workshop'))
blocks[0].done=true;draw()
assert.equal(agenda().events.find(x=>!x.b.done&&x.b.name==='Practice').b.date,add(today,1))
assert(el('view').innerHTML.includes('Completed · 1'))
showDay(today)
assert(el('view').innerHTML.includes('Due · 12:00 Report'))
assert(el('view').innerHTML.includes('Schedule · 08:00 Agent'))
assert.equal(todos.length,1)
assert.equal(blocks.length,6)
`)
eval(source.slice(0,source.lastIndexOf('refreshDay()'))+`
series=[{uid:'example',name:'Practice',days:[0,1,2,3,4],date:'2026-12-24',repeat:'weekdays',skip:[],done:[],a:480,b:510}]
today='2026-12-24';day='2028-01-03';tab=1
draw()
assert.equal(blocks.length,6)
assert.equal(agenda().events.length,1)
assert.equal(agenda().events[0].b.date,today)
assert.equal(snapshot().blocks.length,0)
assert(el('view').innerHTML.includes('Practice'))
day='2026-12-28';week=true;draw()
assert(el('view').innerHTML.includes('Dec 28, 2026 – Jan 3, 2027'))
series[0].skip.push(today);draw()
assert.equal(agenda().events[0].b.date,'2026-12-25')
`)
