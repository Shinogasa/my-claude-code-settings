"""セッションログ(jsonl)から、人の発言・AskUserQuestionの問いと回答・AI本文を抽出する。
AI本文は学習まわりの印があれば全文、無ければ先頭300字に切る。"""
import json, sys, re, glob, os
from datetime import datetime
LEARN = re.compile(r'★|コード学習:|Predict|Delta|learning-store|学習モード|学習イベント|cap_reached')
STRIP = [re.compile(p, re.S) for p in (
    r'<system-reminder>.*?</system-reminder>', r'<local-command-caveat>.*?</local-command-caveat>',
    r'<local-command-stdout>.*?</local-command-stdout>', r'<command-message>.*?</command-message>',
    r'<task-notification>.*?</task-notification>', r'<agent-message.*?</agent-message>')]
def clean(s):
    for p in STRIP: s = p.sub('', s)
    return s.strip()
def texts(cont):
    if isinstance(cont, str): return [cont]
    return [x.get('text','') for x in cont or [] if isinstance(x, dict) and x.get('type')=='text']
def run(path, out_dir, label):
    rows, ask = [], {}
    first = last = None
    for line in open(path, encoding='utf-8', errors='ignore'):
        try: o = json.loads(line)
        except Exception: continue
        t, ts = o.get('type'), o.get('timestamp')
        if t not in ('user','assistant') or o.get('isSidechain'): continue
        first = first or ts; last = ts or last
        cont = (o.get('message') or {}).get('content')
        if t == 'user':
            if isinstance(cont, list):
                for x in cont:
                    if isinstance(x, dict) and x.get('type')=='tool_result' and x.get('tool_use_id') in ask:
                        r = x.get('content'); r = r if isinstance(r,str) else ' '.join(texts(r))
                        rows.append((ts, 'ANSWER', r[:1500]))
            if o.get('isMeta') or o.get('toolUseResult'): continue
            s = clean('\n'.join(texts(cont)))
            if s and not s.startswith('Base directory for this skill'): rows.append((ts, 'USER', s[:3000]))
        else:
            for x in cont or []:
                if not isinstance(x, dict): continue
                if x.get('type')=='tool_use' and x.get('name')=='AskUserQuestion':
                    ask[x.get('id')] = 1
                    qs = x.get('input',{}).get('questions',[])
                    rows.append((ts, 'ASK', json.dumps([{'q':q.get('question'),'opts':[op.get('label') for op in q.get('options',[])]} for q in qs], ensure_ascii=False)))
                elif x.get('type')=='tool_use' and x.get('name') in ('Skill',):
                    rows.append((ts, 'SKILL', str(x.get('input',{}).get('skill'))))
                elif x.get('type')=='text':
                    s = x.get('text','').strip()
                    if s: rows.append((ts, 'AI', s if LEARN.search(s) else s[:300] + ('…' if len(s)>300 else '')))
    if not any(r[1]=='USER' for r in rows): return 0
    name = f"{(first or 'x')[:10]}_{label}_{os.path.basename(path)[:8]}.md"
    with open(os.path.join(out_dir, name), 'w', encoding='utf-8') as f:
        f.write(f"# session {os.path.basename(path)} ({label}) {first} – {last}\n\n")
        for ts, k, s in rows: f.write(f"[{(ts or '')[:16]}] {k}: {s}\n\n")
    return os.path.getsize(os.path.join(out_dir, name))
if __name__ == '__main__':
    # 使い方: extract.py <出力先> <ラベル>=<会話記録のディレクトリ> ...
    # ラベルは出力のファイル名に入る（repoごとに分けて読むため）
    out = sys.argv[1]; total = 0; n = 0
    for arg in sys.argv[2:]:
        label, _, d = arg.partition('=')
        for p in sorted(glob.glob(d + '/*.jsonl')):
            s = run(p, out, label)
            if s: total += s; n += 1
    print(n, 'sessions', total, 'bytes')
