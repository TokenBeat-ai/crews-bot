"""Private My Day store shared by the dashboard and the local capture skill."""
import json
import os
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ZONE = ZoneInfo('Asia/Hong_Kong')
DIGITS = '\u96f6\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d'
NUMBER = r'[\u96f6\u3007\u4e00\u4e8c\u4e24\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341\d]{1,3}'
TIME = re.compile(rf'(\u51cc\u6668|\u65e9\u4e0a|\u65e9\u6668|\u4e0a\u5348|\u4e2d\u5348|\u4e0b\u5348|\u665a\u4e0a|\u508d\u665a)?\s*({NUMBER})(?:[\u70b9\u65f6](\u534a|\u4e00\u523b|\u4e09\u523b|{NUMBER}\u5206?)?|[:\uff1a](\d\d)|(?=\s*[ap]m\b)|(?=\s*(?:\u5230|\u81f3)\s*{NUMBER}\u70b9))\s*([ap]m)?', re.I)
TASK = re.compile(r'(?<![A-Za-z0-9])T\d{8}-\d+(?![\d-])', re.I)
DAY = re.compile(r'\u4eca\u5929|\u4eca\u65e5|\u660e\u5929|\u660e\u65e9|\u540e\u5929|\u6628\u5929|today|tomorrow|\d{4}-\d\d-\d\d', re.I)
EDIT = re.compile(r'\u6539\u5230|\u6539\u6210|\u6539\u4e3a|\u6539\u5728|\u63a8\u8fdf\u5230|\u79fb\u5230|\u8c03\u6574\u5230|\u632a\u5230|\u6362\u5230|\u53d6\u6d88|\u5220\u6389|\u5220\u9664|\b(?:move|reschedule|cancel)\b', re.I)


def number(s):
    s = s.replace('\u4e24','\u4e8c').replace('\u3007','\u96f6').rstrip('\u5206')
    if s.isdigit():
        return int(s)
    if '\u5341' in s:
        tens, units = s.split('\u5341', 1)
        return number(tens or '\u4e00') * 10 + number(units or '\u96f6')
    return int(''.join(str(DIGITS.index(c)) for c in s))


def minute(match, afternoon=False):
    part, hour, suffix, colon, ampm = match.groups()
    h = number(hour)
    m = {'\u534a':30, '\u4e00\u523b':15, '\u4e09\u523b':45}.get(suffix)
    if m is None:
        m = number(suffix or colon or '0')
    period = (ampm or part or '').lower()
    if h > 23 or m > 59:
        raise ValueError('Check the time.')
    if h < 12 and (period in ('pm','\u4e0b\u5348','\u665a\u4e0a','\u508d\u665a') or
                   (period == '\u4e2d\u5348' and h < 6) or (not period and afternoon)):
        h += 12
    if h == 12 and period in ('am','\u51cc\u6668'):
        h = 0
    return h*60+m


def key(text):
    return re.sub(r'[\W_]+','',text.casefold())


def parse(raw, today):
    raw=re.sub(r'^(?:\u7b2c[\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u53410-9]+(?:\u4ef6\u4e8b|\u4ef6|\u4e2a)?|[0-9]+[.)])[:\uff1a\u3001 ]*','',raw)
    text = re.sub(r'^(?:\u8bf7|\u5e2e\u6211|\u9ebb\u70e6|\u8bb0\u4e00\u4e0b|\u8bb0\u4e0b|\u63d0\u9192\u6211|\u6211\u8981|\u6211\u8fd8\u8981|\u8fd8\u5f97|\u7136\u540e|\u8fd8\u6709|\u53e6\u5916|\u8bf7\u5e2e\u6211|add\s+)+','',raw,flags=re.I)
    text = re.sub('\u4e2d\u5348(?=\u524d|\u4e4b\u524d|\u622a\u6b62)', '12:00', text).replace('\u660e\u65e9','\u660e\u5929\u4e0a\u5348')
    text = re.sub(r'\bnoon\b','12:00',text,flags=re.I)
    if len(TASK.findall(text))>1:
        raise ValueError('Which task? Use a single task ID.')
    task = TASK.search(text)
    text = TASK.sub('',text)
    weekday = re.search(r'(\u4e0b|\u672c|\u8fd9)?(?:\u5468|\u661f\u671f)([\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u65e5\u5929])',text)
    if weekday:
        i='\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u65e5'.index(weekday[2].replace('\u5929','\u65e5'))
        delta=i-today.weekday()
        if weekday[1]=='\u4e0b' or (delta<0 and not weekday[1]):
            delta+=7
        text=text.replace(weekday[0],(today+timedelta(days=delta)).isoformat())
    if re.search(r'\u4e0b\u5468|\u4e0b\u4e2a\u6708|\u4e0b\u6708|\u5468\u672b|\u6708\u5e95|\u4e0b\u661f\u671f|next week|next month',text,re.I):
        raise ValueError('Which date? Include the item and a date.')
    text=re.sub(r'(\d{1,2})\u6708(\d{1,2})[\u65e5\u53f7]',lambda m:date(today.year,int(m[1]),int(m[2])).isoformat(),text)
    if len(DAY.findall(text))>1:
        raise ValueError('Which date? Specify one date for this item.')
    d = DAY.search(text)
    day = None
    if d:
        token = d[0].lower()
        day = (date.fromisoformat(token) if '-' in token else today+timedelta(days={'\u660e\u5929':1,'tomorrow':1,'\u540e\u5929':2,'\u6628\u5929':-1}.get(token,0))).isoformat()
    text=DAY.sub('',text)
    duration = re.search(r'(?:\u7559|\u7528|\u82b1|\u9884\u7559|\u5b89\u6392)?(\u534a\u5c0f\u65f6|'+NUMBER+r'\u4e2a?\u5c0f\u65f6|'+NUMBER+r'\u5206\u949f)',text)
    length = None
    if duration:
        v = duration[1]
        length = 30 if v=='\u534a\u5c0f\u65f6' else number(re.match(NUMBER,v)[0])*(60 if '\u5c0f\u65f6' in v else 1)
        text = text.replace(duration[0],'')
    matches = list(TIME.finditer(text))
    deadline = bool(re.search(r'\u4e4b\u524d|\u70b9\u524d|\u523b\u524d|\u5206\u524d|\u534a\u524d|\d\u524d|\u622a\u6b62|\u6700\u665a|\b(?:due|by|before)\b',text,re.I))
    if not matches and re.search(r'\u51e0\u70b9|\u4ec0\u4e48\u65f6\u5019|\u65e9\u4e0a|\u665a\u4e0a|\u4e0b\u5348|\u4e0a\u5348|\u4e2d\u5348',text) and not re.search('\u6709\u7a7a',text):
        raise ValueError('What time? Repeat the item with a time or say it without a time.')
    if len(matches)>2 or (deadline and len(matches)>1):
        raise ValueError('Separate the work time and deadline into two notes.')
    a = minute(matches[0], bool(re.search('\u63a5\u5b69\u5b50|\u63a5\u5a03|\u63a5\u5c0f\u5b69',text)) and len(matches[0][2])==1) if matches else None
    b = minute(matches[1],a>=720) if len(matches)>1 else a+length if a is not None and length else None
    edit = EDIT.search(text)
    cancel = bool(re.search('\u53d6\u6d88|\u5220\u6389|\u5220\u9664|cancel',text,re.I))
    title = DAY.sub('',TIME.sub('',EDIT.sub('',TASK.sub('',text))))
    title = re.sub(r'\b(?:at|from|to|by|before|due|on)\b|\u6709\u7a7a(?:\u65f6|\u7684\u65f6\u5019)?|\u6700\u665a|\u622a\u6b62|\u4e4b\u524d|\u5173\u8054\u4efb\u52a1|\u5173\u8054|\u4e0b\u5348|\u4e0a\u5348|\u665a\u4e0a','',title,flags=re.I)
    title = re.sub(r'^[\s\u5230\u81f3\u628a\u5c06\u524d\u7684\u5728\uff1a:\uff0c\u3001\-]+|[\s\u524d\u7684\u5728\uff1a:\uff0c\u3001\-]+$','',title).strip()
    title = re.sub('^(?:\u7ed9\u6211|\u5e2e\u6211|\u6211\u60f3|\u6211\u9700\u8981|\u6211\u5f97|\u6211\u8fd8\u8981|\u6211\u8981|\u8981|\u9700\u8981|\u5f97)','',title)
    if len(matches)==2:
        title=title.rstrip('\u5230\u81f3')
    return dict(name=title,day=day,a=a,b=b,deadline=deadline,edit=bool(edit),cancel=cancel,
                task=task[0].upper() if task else None,note=raw[:240])


def check_slot(blocks, item, previous=None):
    start, end = item['a'], item.get('b')
    if not (0<=start<1440 and (end is None or start<end<1440)):
        raise ValueError('Check the start and end times on the same day.')
    for old in blocks:
        if old is previous or old['date']!=item['date']:
            continue
        if old['a'] < (end or start+1) and start < (old.get('b') or old['a']+1):
            raise ValueError('Time conflict. Give a different time for this item.')


def apply(state, p, tasks, today):
    rows, blocks = state['todos'], state['blocks']
    name, tid, a, b = p['name'],p['task'],p['a'],p['b']
    if tid and tid not in tasks:
        raise ValueError('Choose an accessible open task ID.')
    if name and not key(name):
        raise ValueError('What should I add?')
    if not name and not tid and not p['edit']:
        raise ValueError('What should I add?')
    matches = [t for t in rows if (tid and t.get('task')==tid) or
               (not tid and name and key(t['name'])==key(name))]
    events = [x for x in blocks if not x.get('id') and name and key(x['name'])==key(name)]
    if not p['edit'] and p['day'] and events:
        events=[x for x in events if x['date']==p['day']]
    if p['edit'] and not matches and not events and name=='\u51fa\u95e8':
        events=[x for x in blocks if not x.get('id') and re.search('\u51fa\u95e8|\u63a5\u5b69\u5b50|\u63a5\u5a03',x['name'])]
    if p['edit'] and not matches and not events:
        def fits(x):
            return not name or key(name) in key(x['name']) or key(x['name']) in key(name)
        matches = [t for t in rows if fits(t) and (name or t.get('due') is not None or any(x.get('id')==t['id'] for x in blocks))]
        events = [x for x in blocks if not x.get('id') and fits(x)]
    if p['edit'] and not name and a is not None and not tid and not p['deadline']:
        scheduled=[t for t in matches if any(x.get('id')==t['id'] for x in blocks)]
        if scheduled or events:
            matches=scheduled
    if len(matches)+len(events)>1 or (p['edit'] and not (matches or events)):
        raise ValueError('Which item? Repeat its title with the change.')
    row = matches[0] if matches else None
    event = events[0] if events else None
    if p['cancel']:
        if event:
            blocks.remove(event)
        elif row.get('source'):
            row['done']=True
        else:
            rows.remove(row)
            blocks[:]=[x for x in blocks if x.get('id')!=row['id']]
        return
    if p['edit'] and a is None and not p['day']:
        raise ValueError('What is the new date or time?')
    if not row and not tid and not event:
        exact=[k for k,t in tasks.items() if key(t['title'].removeprefix(k).strip('- '))==key(name)]
        if len(exact)>1:
            raise ValueError('Several tasks have this title. Specify a task ID.')
        if len(exact)==1:
            tid=exact[0]
            row=next((r for r in rows if r.get('source')==tid),None)
    if tid and row and row.get('source')!=tid:
        raise ValueError('Confirm the task ID before linking.')
    if tid and not row:
        existing=next((t for t in rows if t.get('source')==tid),None)
        if existing:
            row=existing
            row['task']=tid
    if tid and not row:
        row=dict(id='TD-'+tid,source=tid,task=tid,name=tid)
        rows.insert(0,row)
    if not row and not event and (a is None or p['deadline'] or re.search('\u5ba1|\u5199|\u51c6\u5907|\u5904\u7406|\u6bd4\u8f83|\u6574\u7406|\u56de\u590d|review|write|prepare',name,re.I)):
        row=dict(id='TD-'+uuid.uuid4().hex[:12],name=name,note=p['note'])
        rows.insert(0,row)
    if row and row.get('source') and p['cancel'] is False and tid:
        row['task']=tid
    if row and (p['deadline'] or (p['edit'] and row.get('due') is not None and not any(x.get('id')==row['id'] for x in blocks))):
        due = a if a is not None else row.get('due')
        day = p['day'] or row.get('dueDate') or today.isoformat()
        if not p['edit'] and row.get('due') is not None and (row['due'],row['dueDate'])!=(due,day):
            raise ValueError('A deadline already exists. Say “move” to change it.')
        if due is not None and any(x.get('id')==row['id'] and
                (x['date'],x.get('b') or x['a'])>(day,due) for x in blocks):
            raise ValueError('The planned work would finish after this deadline.')
        row.update(due=due,dueDate=day)
        return
    if row and a is None and not p['edit']:
        if p['day']:
            row['plannedDate']=p['day']
        return
    prior = events if event else [x for x in blocks if row and x.get('id')==row['id']]
    if len(prior)>1:
        raise ValueError('Several time blocks match. Choose one in Calendar.')
    old=prior[0] if prior else {}
    day=p['day'] or old.get('date') or today.isoformat()
    if a is None:
        if not old and row:
            row['plannedDate']=day
            return
        a=old['a']
    if old and p['edit'] and a<720 and old['a']>=720 and not re.search(r'\u4e0a\u5348|\u51cc\u6668|\u65e9|am|:',p['note'],re.I):
        a+=720
        if b is not None and b<720:
            b+=720
    if b is None and old.get('b') is not None:
        b=a+old['b']-old['a']
    if old and not p['edit'] and (old['date'],old['a'],old.get('b'))!=(day,a,b):
        raise ValueError('Already scheduled. Say “move” or add another block in Calendar.')
    if row and row.get('due') is not None and (day,b or a)>(row['dueDate'],row['due']):
        raise ValueError('This time is past the deadline.')
    item=dict(id=row['id'] if row else '',name='' if row else old.get('name',name),date=day,a=a,b=b)
    if not row:
        item['note']=old.get('note',p['note'])
    check_slot(blocks,item,old)
    if old:
        old.update(item)
    else:
        blocks.append(item)


def occurs(rule, day):
    stamp = day.isoformat()
    if stamp < rule['date'] or stamp in rule.get('skip', []):
        return False
    if rule['repeat'] == 'monthly':
        return day.day == int(rule['date'][-2:])
    return day.weekday() in rule['days']


def validate_repeat(rule):
    start = date.fromisoformat(rule['date'])
    if (rule['repeat'] not in ('daily','weekdays','weekly','monthly','custom')
            or not isinstance(rule['name'],str) or not rule['name'].strip()
            or not re.fullmatch('[a-f0-9]{32}',rule['uid'])
            or start.isoformat()!=rule['date']):
        raise ValueError('Invalid repeat rule.')
    expected={'daily':list(range(7)), 'weekdays':list(range(5)),
              'weekly':[start.weekday()], 'monthly':[]}
    if rule['days']!=expected.get(rule['repeat'],rule['days']) or (
            rule['repeat']!='monthly' and not rule['days']):
        raise ValueError('Select the repeat days.')
    if any(type(x)!=int or x not in range(7) for x in rule['days']):
        raise ValueError('Invalid repeat day.')
    for stamp in rule.get('skip',[])+rule.get('done',[]):
        if date.fromisoformat(stamp).isoformat()!=stamp:
            raise ValueError('Invalid occurrence.')
    check_slot([],rule)


def check_rules(state):
    rules=state.get('series',[])
    if len({r['uid'] for r in rules})!=len(rules):
        raise ValueError('Duplicate series.')
    for i,r in enumerate(rules):
        validate_repeat(r)
        for b in state['blocks']:
            if occurs(r,date.fromisoformat(b['date'])):
                check_slot([b],dict(r,date=b['date']))
        for other in rules[:i]:
            if r['a'] >= (other.get('b') or other['a']+1) or other['a'] >= (r.get('b') or r['a']+1):
                continue
            if 'monthly' not in (r['repeat'],other['repeat']) and not set(r['days']).intersection(other['days']):
                continue
            if r['repeat']==other['repeat']=='monthly' and r['date'][-2:]!=other['date'][-2:]:
                continue
            # A recurring collision remains a collision even if the first date is skipped.
            raise ValueError('Overlaps another recurring event. Choose a different time.')


def repeat_capture(state, raw, today):
    token=re.search(r'\u6bcf\u5468\u4e00\u81f3\u5468\u4e94|\u6bcf\u5468\u4e00\u5230\u5468\u4e94|\u6bcf\u4e2a?\u5de5\u4f5c\u65e5|\u6bcf\u5929|\u6bcf\u65e5|\u6bcf\u5468[\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u65e5\u5929]|\u6bcf\u6708\d{1,2}[\u65e5\u53f7]|every weekday|every day|daily|weekly|monthly|every (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)',raw,re.I)
    if not token:
        if re.search('\u6bcf\u5468|\u6bcf\u6708|\u6bcf\u661f\u671f|\u9694\u5468',raw):
            raise ValueError('Choose the repeating days in Calendar → Repeat.')
        return False
    keyname=token[0].lower()
    text=raw[:token.start()]+raw[token.end():]
    p=parse(text.strip().replace('–','\u5230').replace('—','\u5230'),today)
    if p['edit'] or p['deadline'] or p['task'] or p['a'] is None or not p['name']:
        raise ValueError('Use Calendar to edit a series. New events need a title and start time.')
    start=date.fromisoformat(p['day']) if p['day'] else today
    if keyname in ('\u6bcf\u5929','\u6bcf\u65e5','daily','every day'):
        mode,days='daily',list(range(7))
    elif '\u5de5\u4f5c\u65e5' in keyname or '\u5468\u4e94' in keyname[3:] or keyname=='every weekday':
        mode,days='weekdays',list(range(5))
    elif keyname.startswith('\u6bcf\u6708') or keyname=='monthly':
        mode,days='monthly',[]
        if keyname.startswith('\u6bcf\u6708'):
            n=int(keyname[2:-1])
            if not 1<=n<=31:
                raise ValueError('Invalid monthly date.')
            while start.day!=n:
                start+=timedelta(days=1)
    else:
        if keyname.startswith('\u6bcf\u5468'):
            weekday='\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u65e5'.index(keyname[-1].replace('\u5929','\u65e5'))
        elif keyname.startswith('every '):
            weekday='monday tuesday wednesday thursday friday saturday sunday'.split().index(keyname[6:])
        else:
            weekday=start.weekday()
        mode,days='weekly',[weekday]
    if days:
        while start.weekday() not in days:
            start+=timedelta(days=1)
    rule=dict(uid=uuid.uuid4().hex,name=p['name'],date=start.isoformat(),repeat=mode,
              days=days,a=p['a'],b=p['b'],skip=[],done=[],note=raw[:240])
    for old in state.get('series',[]):
        if all(old[k]==rule[k] for k in ('name','repeat','days','a','b')) and (
                mode!='monthly' or old['date'][-2:]==rule['date'][-2:]):
            return True
    state.setdefault('series',[]).append(rule)
    return True


def capture(state, text, tasks, today):
    errors=[]
    if not isinstance(text,str) or len(text)>2000:
        raise ValueError('Use up to 2,000 characters.')
    # System dictation can omit commas or insert one between a time and its object.
    text=re.sub(r'(?<=[\u70b9\u534a\u523b])[\uff0c,]\s*(?=\u5f00\u4f1a|\u89c1\u5ba2\u6237|\u89c1\u9762|\u63a5\u5b69\u5b50|\u51fa\u95e8|\u5ba1\u6838|\u56de\u62a5\u4ef7|\u53bb\u533b\u9662)','',text)
    # Only split a new time cue after a clause that already contains an action.
    def boundary(match):
        left=re.split(r'[\uff0c,\u3002\uff1b;\u3001\uff01!\n]',text[:match.start()])[-1]
        if re.search(r'(\u5230|\u81f3|\u6539\u6210|\u6539\u4e3a|\u6539\u5728|\u5b89\u6392\u5728|\u79fb\u5230|\u632a\u5230|\u63a8\u8fdf\u5230|\u4eca\u5929|\u660e\u5929|\u540e\u5929|\u5468[\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u65e5\u5929])$',left):
            return ''
        parsed=TIME.sub('',DAY.sub('',left))
        return '\uff0c' if TIME.search(left) and len(key(parsed))>=2 else ''
    text=re.sub(r'(?<=[\u4e00-\u9fff])(?=\u4eca\u5929|\u660e\u5929|\u540e\u5929|\u6709\u7a7a|\u65e9\u4e0a|\u4e0a\u5348|\u4e0b\u5348|\u4e2d\u5348|\u665a\u4e0a)',boundary,text)
    intro=re.match(r'^(?:\u5e2e\u6211\u8bb0\u4e00\u4e0b|\u6211)?(\u4eca\u5929|\u660e\u5929)?\u6709[\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u53410-9]+\u4ef6\u4e8b[\uff1a:\uff0c, ]*',text)
    context=None
    if intro:
        if intro[1]:
            context=(today+timedelta(days=int(intro[1]=='\u660e\u5929'))).isoformat()
        text=text[intro.end():]
    for raw in re.split(r'[\uff0c,\u3002\uff1b;\u3001\uff01!\n]+|\s+and\s+|\u7136\u540e|\u8fd8\u6709|\u53e6\u5916',text,flags=re.I):
        if not raw.strip():
            continue
        trial=json.loads(json.dumps(state))
        try:
            if repeat_capture(trial,raw.strip(),today):
                check_rules(trial)
                state.update(trial)
                continue
            parsed=parse(raw.strip(),today)
            if parsed['edit'] and any(r['name'] in raw for r in trial.get('series',[])):
                raise ValueError('Choose the occurrence or the series in Calendar.')
            if parsed['day']:
                context=parsed['day']
            elif parsed['a'] is not None and not parsed['edit']:
                parsed['day']=context
            apply(trial,parsed,tasks,today)
            check_rules(trial)
        except ValueError as exc:
            errors.append(raw[:80]+' — '+str(exc))
        else:
            state.update(trial)
    return errors


def change_rule(state, request):
    rules=state.setdefault('series',[])
    uid=request.get('uid')
    old=next((r for r in rules if r['uid']==uid),None)
    if uid and not old:
        raise ValueError('Unknown calendar series.')
    if request['op']=='remove_series':
        rules.remove(old)
        return
    start=date.fromisoformat(request['date'])
    if request['op']=='skip':
        if not old or not occurs(old,start):
            raise ValueError('No such occurrence.')
        old['skip'].append(start.isoformat())
        old['done']=[d for d in old['done'] if d!=start.isoformat()]
        return
    def minutes(v):
        if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',v):
            raise ValueError('Use 24-hour HH:MM.')
        return int(v[:2])*60+int(v[3:])
    mode=request['repeat']
    days={'daily':list(range(7)), 'weekdays':list(range(5)),
          'weekly':[start.weekday()], 'monthly':[]}.get(mode,sorted(set(request.get('days',[]))))
    fields=dict(name=request['name'].strip(),date=start.isoformat(),repeat=mode,days=days,
                a=minutes(request['start']),b=minutes(request['end']) if request.get('end') else None)
    if old:
        old.update(fields)
    elif not any(all(r[k]==v for k,v in fields.items()) for r in rules):
        rules.append(dict(fields,uid=uuid.uuid4().hex,skip=[],done=[]))


def calendar_range(state, start, end):
    span=(end-start).days
    if not 0<=span<=366:
        raise ValueError('Choose a date range of at most 367 days.')
    entries=[b for b in state['blocks'] if start.isoformat()<=b['date']<=end.isoformat()]
    for r in state.get('series',[]):
        for i in range(span+1):
            d=start+timedelta(days=i)
            if occurs(r,d):
                entries.append(dict(series=r['uid'],date=d.isoformat(),name=r['name'],
                                    a=r['a'],b=r['b'],done=d.isoformat() in r['done']))
    return sorted(entries,key=lambda b:(b['date'],b['a']))


def store(path, request, sources, today=None):
    today=today or datetime.now(ZONE).date()
    tasks={t['id']:t for t in sources if t.get('status') not in ('done','cancelled') and t.get('main_status')!='done'}
    op=request['op']
    fd=os.open(path,os.O_CREAT|os.O_RDWR,0o600)
    os.close(fd)
    with closing(sqlite3.connect(path,timeout=5)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS versions (rev INTEGER PRIMARY KEY, body TEXT, previous INTEGER)')
        db.execute('BEGIN IMMEDIATE')
        rev,body,prev=db.execute('SELECT * FROM versions ORDER BY rev DESC LIMIT 1').fetchone() or (0,'{"todos":[],"blocks":[]}',None)
        if op not in ('view','range') and request.get('rev')!=rev:
            raise ValueError('My Day changed. Reload before editing.')
        state=json.loads(body)
        def prune(record):
            record['todos']=[t for t in record['todos'] if not t.get('source') or t['source'] in tasks]
            ids={t['id'] for t in record['todos']}
            record['blocks']=[b for b in record['blocks'] if not b.get('id') or b['id'] in ids]
        prune(state)
        original=json.loads(json.dumps(state))
        errors=[]
        if op=='range':
            return dict(rev=rev,events=calendar_range(state,date.fromisoformat(request['start']),date.fromisoformat(request['end'])))
        if op=='undo' and prev is not None:
            state,prev=db.execute('SELECT body,previous FROM versions WHERE rev=?',(prev,)).fetchone()
            state=json.loads(state)
            prune(state)
        elif op in ('capture','save','series','skip','remove_series'):
            if op in ('series','skip','remove_series'):
                change_rule(state,request)
            elif op=='save':
                state=request['state']
                if original.get('series') and 'series' not in state:
                    raise ValueError('Reload My Day to preserve repeating events.')
            elif request['text'].strip():
                errors=capture(state,request['text'],tasks,today)
            if state!=original:
                prev=rev
                if not rev:
                    db.execute('INSERT INTO versions VALUES(0,?,NULL)',(body,))
        elif op!='view':
            raise ValueError('Nothing to undo.')
        if state!=original or op=='undo':
            validate(state,tasks)
            rev+=1
            db.execute('INSERT INTO versions VALUES(?,?,?)',(rev,json.dumps(state),prev))
            db.execute('UPDATE versions SET previous=NULL WHERE previous<=?',(rev-30,))
            db.execute('DELETE FROM versions WHERE rev<=?',(rev-30,))
        return dict(rev=rev,state=state,undo=prev is not None,errors=errors)


def validate(state,tasks):
    check_rules(state)
    ids=set()
    for t in state['todos']:
        if not re.fullmatch(r'TD-[A-Za-z0-9%_.-]+',t['id']) or t['id'] in ids:
            raise ValueError('Invalid to-do ID.')
        ids.add(t['id'])
        if t.get('task') and t['task'] not in tasks:
            raise ValueError('Task no longer available. Refresh the dashboard.')
        if not isinstance(t['name'],str) or not t['name'].strip():
            raise ValueError('Missing title.')
        for field in ('dueDate','plannedDate'):
            if t.get(field):
                date.fromisoformat(t[field])
        if t.get('source') and (t['source'] not in tasks or t['id']!='TD-'+t['source']):
            raise ValueError('Invalid task source.')
        if t.get('due') is not None and not 0<=t['due']<1440:
            raise ValueError('Invalid deadline.')
    for x in state['blocks']:
        if date.fromisoformat(x['date']).isoformat()!=x['date']:
            raise ValueError('Invalid date.')
        if not isinstance(x.get('name'),str) or type(x['a'])!=int or (x.get('b') is not None and type(x['b'])!=int):
            raise ValueError('Invalid calendar block.')
        if x.get('id') and x['id'] not in ids:
            raise ValueError('Unknown to-do.')
        check_slot(state['blocks'],x,x)


if __name__=='__main__':
    import argparse,sys
    cli=argparse.ArgumentParser()
    cli.add_argument('--dashboard',type=Path,required=True)
    args=cli.parse_args()
    snapshot=args.dashboard.read_text()
    sources=json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>',snapshot,re.S)[1])['tasks']
    request=json.load(sys.stdin)
    if request.get('op') not in ('capture','view','undo','range','series','skip','remove_series'):
        cli.error('Unsupported personal planning action.')
    result=store(args.dashboard.with_suffix('.myday.sqlite'),request,sources)
    print(json.dumps(result,ensure_ascii=False))
