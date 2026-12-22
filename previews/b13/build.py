"""Build three standalone review documents using only repository assets."""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
DASH = HERE.parents[1] / 'dashboard'
STAMP = '2026-04-15T08:00:00Z'
CASES = [
    ('review', 'Editorial', '潮间带摄影展 · Final captions', '核对十二张展签中的署名和拍摄日期。'),
    ('running', 'Research', 'Spring birding map', 'Check the boundary references with the field team.'),
    ('not_started', 'Research', '海岸线档案数字化', '确认扫描规格后开始。'),
    ('review', 'Audio', 'Island Radio · Opening script', 'Review the spoken introduction. No attachment required.'),
    ('running', 'Editorial', 'Lighthouse open day · 志愿者手册与访客路线说明', 'Verify the meeting point and accessible route.'),
    ('done', 'Research', 'Coral field guide index', 'Second edition accepted.'),
]


def fixtures():
    tasks, chats = [], {}
    for n, (status, category, title, step) in enumerate(CASES, 1):
        key = f'T20260415-{n:02}'
        cid = f'00000000-0000-4000-8000-{n:012}'
        links = [dict(id=cid, display_name=title, kind='chat', primary=True,
                      provider='codex', host='local', role='execution',
                      activity='running' if status == 'running' else 'idle',
                      context=category, purpose=step, evidence='Field notebook')]
        if n == 1:
            links.append(dict(links[0], id='source-check', primary=False,
                              display_name='Credits', role='reference'))
        tasks.append(dict(id=key, title=title, next=step, work_type=category,
                          main_status=status, host='codex', thread_id=cid,
                          evidence='Field notebook · '+category, artifact=None,
                          chat_view=dict(links=links, confirmed_count=len(links),
                                         unresolved_count=0)))
        if status != 'not_started':
            usage = dict(total_tokens=2700*n, input_tokens=2200*n,
                         cached_input_tokens=300*n, output_tokens=500*n)
            chats[cid] = dict(task_ids=[key], snapshot=dict(usage=usage,
                captured_at=STAMP, warnings=[], model_complete=True, models=['Field model']))
    tasks[0]['review_view'] = dict(submitted=True, policy=dict(human_required=True), requests=[], artifacts=[dict(name='Captions-v2.md')],
        history=[dict(artifacts=[dict(name='Captions-v1.md')])])
    pricing = dict(models={'Field model':dict(name='Field model', input=2, cache=0.2, output=10)})
    data = dict(tasks=tasks, usage_pricing=pricing, updated_at=STAMP, usage=dict(state='saved', chats=chats),
                workspace_id='fictional-coast', snapshot_revision='coast-1')
    workflows = [dict(id='WF-01', name='Caption review', category='Editorial',
                      purpose='Check credits and dates against the field notebook.',
                      path='exhibit/captions.md', source='created', availability='ready',
                      verified_at=STAMP, content='Match each caption to a photograph. List missing credits.')]
    return data, workflows


def documents():
    data, workflows = fixtures()
    page = (DASH / 'template.html').read_text(encoding='utf-8')
    for name in ('agents_ui', 'chat_ui', 'skills_ui', 'materials_ui'):
        page = page.replace('__'+name.upper()+'__', (DASH / (name+'.js')).read_text(encoding='utf-8'))
    for name, obj in [('TASK', data), ('WORKFLOW', workflows)]:
        page = page.replace('__'+name+'_DATA__', json.dumps(obj).replace('<', r'\u003c'))
    mock = (HERE/'fixtures.js').read_text(encoding='utf-8')
    page = page.replace('<script', '<script>'+mock+'</script><script', 1)
    page += '<script>'+(DASH/'schedules.js').read_text(encoding='utf-8')+'</script>'
    for letter, version in [('A','original'), ('B','v13.3'), ('C','v13.4')]:
        out = page
        for extension, tag in [('css','style'), ('js','script')]:
            path = HERE / (version+'.'+extension)
            if path.exists():
                out += f'<{tag}>'+path.read_text(encoding='utf-8')+f'</{tag}>'
        yield letter, out.replace('<title>', '<title>'+letter+' · ', 1)


if __name__ == '__main__':
    dest = Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'dist'
    dest.mkdir(parents=True, exist_ok=True)
    for letter, html in documents():
        file = dest/(letter+'.html')
        file.write_text(html, encoding='utf-8')
        print(file.resolve().as_uri())
