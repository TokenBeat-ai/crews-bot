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
eval(source.slice(0,source.lastIndexOf('refreshDay()'))+`
day=today='2026-12-28'
todos=[{id:'one',name:'First unscheduled'},{id:'two',name:'Next unscheduled'},
 {id:'three',name:'Manual'},{id:'four',name:'Linked',task:'A',status:'In review'},
 {id:'five',name:'Timed deadline',dueDate:today,due:630},{id:'six',name:'Date only',plannedDate:today}]
blocks=[{id:'three',date:today,a:540,b:585},{id:'',name:'Tomorrow',date:add(today,1),a:900,b:930}]
runs=[{title:'Review',schedule:'w',at:Date.parse(today+'T09:00:00+08:00'),next:true,rule:'FREQ=WEEKLY;BYDAY=MO;BYHOUR=9;BYMINUTE=0',tasks:['A']},
 {title:'Agent job',schedule:'m',at:Date.parse(today+'T12:00:00+08:00'),next:true,rule:'FREQ=MONTHLY;BYMONTHDAY=28;BYHOUR=12',tasks:[]}]
draw()
const list=el('view').innerHTML
assert(list.includes('aria-label="Schedule"'))
assert(!list.includes('Plan time'))
for(const [i,name] of ['Manual','Linked','Timed deadline','Agent job','Date only','Tomorrow','First unscheduled','Next unscheduled'].entries())
 assert(list.includes('<span>'+(i+1)+'.</span>'+name),name)
assert(list.includes('Agent run</small>Today<br>09:00'))
assert.equal((list.match(/class="todoRow"/g)||[]).length,8)
runs.push({title:'Previous run',schedule:'w',at:Date.parse(today+'T06:00:00+08:00'),tasks:['A']})
draw()
assert(!el('view').innerHTML.includes('Previous run'))
assert.equal(agenda().linked.get('four').length,1)
const original=JSON.stringify(snapshot())
for(const mode of [true,false]){
 tab=1;week=mode;draw()
 const [head,grid]=el('view').innerHTML.split('class="ticks"')
 assert(head.includes('Date only')&&!head.includes('Timed deadline')&&!head.includes('Review'))
 assert(grid.includes('Due · 10:30 Timed deadline'))
 assert(grid.includes('Schedule · 09:00 Review'))
 assert(grid.includes('top:540px')&&grid.includes('width:calc(50% - 4px)'))
 assert(grid.includes('Schedule · 12:00 Agent job'))
 agent=false;draw()
 assert(!el('view').innerHTML.includes('09:00 Review'))
 assert(el('view').innerHTML.includes('Timed deadline'))
 agent=true
}
day='2027-01-04';draw()
assert(el('view').innerHTML.includes('09:00 Review (estimated)'))
day='2027-01-28';draw()
assert(el('view').innerHTML.includes('12:00 Agent job (estimated)'))
assert.equal(JSON.stringify(snapshot()),original)
week=true;day=today;draw()
assert(el('view').innerHTML.includes('Dec 28, 2026 – Jan 3, 2027'))
`)
