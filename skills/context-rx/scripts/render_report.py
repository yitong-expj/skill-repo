#!/usr/bin/env python3
# 版本：7.6 ｜ 更新时间：2026-12-16
"""体检报告：算等级、和业界比、改完预计，出一份离线 HTML（和同名 JSON），终端只打几行摘要。
只读日志，只写报告文件。只数 token 和次数，不折算钱。

报告有两页：“体检结论”和“数据分析”（按天、按小时、模型、子代理、token 种类）。体检结论分几种：
  体检（默认）：待做清单里有项 → 问题版；没有项 → 没问题版。
  --init：初始化版，待做清单里带草稿（drafts）。
  --before 改前报告.json：改后复查版，带改前、现在。改完马上出时，时间段里还混着改前的会话：
    会话长度、压缩、缓存、子代理这几项不打分，写复查日期（改前报告那天 + 7 天）；
    到日子复查时加 --from <改前报告那天>，只看改完之后的会话。
  --data-only：只出数据分析页。

用法：
  python3 render_report.py --agent claude <项目路径> [--plan 待做.json | --plan -] [--out 报告.html] [--open]
  python3 render_report.py --agent claude <项目路径> --init --plan - [--open]
  python3 render_report.py --agent claude <项目路径> --before 改前报告.json [--from 改前报告那天] [--open]
  python3 render_report.py --agent claude <项目路径> --data-only [--from 2026-11-20] [--to 2026-12-06] [--open]
  python3 render_report.py --agent codex  <项目路径> [...]

--from／--to：只写日期（2026-11-20）按本机时区的整天算，--to 那天算在内；写完整时间（2026-11-20T08:00:00）按 UTC。
  只给 --from 时到现在；都不给时是最近 --days 天（默认 30）。
--out：默认 ~/.local/state/context-rx/reports/<项目>-<YYYYMMDD-HHMMSS>.html。
--lang zh|en：报告和终端摘要的语言。不给时按系统语言（LC_ALL、LC_MESSAGES、LANG，macOS 再看系统首选语言）：zh 开头用中文，其余用英文。
--which-lang：单独使用，只打印按系统语言选出的 zh 或 en。
报告不连外网，不含会话正文：只有数字、模型名、项目名和待做清单里的文字。
"""
import argparse, glob, html, importlib.util, json, math, os, re, statistics, subprocess, sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location('ur', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'usage_report.py'))
ur = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ur)

def _skill_version():
    """报告页脚的版本取 SKILL.md 的 metadata.version，免得两处对不上。"""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'SKILL.md'), encoding='utf-8') as fh:
            m = re.search(r'^\s+version:\s*"?([0-9.]+)"?', fh.read(), re.M)
        return m.group(1) if m else '?'
    except OSError:
        return '?'

VERSION = _skill_version()

# ---------------- 语言 ----------------
# 只有中文、英文两套。main() 按 --lang 或系统语言定下 LANG，之后所有给用户看的字都经过 L()。
LANG = 'zh'

def L(zh, en):
    return en if LANG == 'en' else zh

def draft_tok(x):
    """一份草稿约多少 token：按原文加权字数 ÷ 4 算（中文等非 ASCII 字符按 3.7 个算，同 usage_report.wlen）；没有原文时用清单写的 tokens。"""
    t = x.get('text') or ''
    if not t:
        return int(x.get('tokens') or 0)
    n = len(t) - len(t.encode('ascii', 'ignore'))
    return round((len(t) - n + 3.7 * n) / 4)

def is_shared(x):
    return (x.get('name') or '').replace('\\', '/').endswith('.config/agents/AGENTS.md')

SHARED_BLOCK = re.compile(r'<!-- 共用文件 .*?<!-- 共用文件 结束 -->', re.S)

def init_add(plan):
    """初始化写完后每次开会话多读多少，按草稿原文算。这次起草了共用文件 ~/.config/agents/AGENTS.md 时，它只算一次：
    各 Agent 守则里嵌进去的共用段（标记段，写全了或省略了都一样）先去掉再数，免得重复算或少算。没有草稿时，才用清单里各项的 add 相加。"""
    drafts = plan.get('drafts') or []
    if not drafts:
        return sum(int(i.get('add') or 0) for i in plan.get('items', []))
    shared = any(is_shared(x) for x in drafts)
    return sum(draft_tok({'text': SHARED_BLOCK.sub('', x['text'])}) if shared and not is_shared(x) and x.get('text') else draft_tok(x)
               for x in drafts)

def PL(n, one, many):
    """英文按单复数取词：PL(1, 'to-do', 'to-dos') 得 '1 to-do'。"""
    return f'{n} {one if n == 1 else many}'

def sys_lang():
    for k in ('LC_ALL', 'LC_MESSAGES', 'LANG'):
        v = os.environ.get(k)
        if v and v not in ('C', 'POSIX') and not v.startswith('C.'):
            return 'zh' if v.lower().startswith('zh') else 'en'
    if sys.platform == 'darwin':
        try:
            out = subprocess.run(['defaults', 'read', '-g', 'AppleLanguages'], capture_output=True, text=True, timeout=5).stdout
            m = re.search(r'"?([A-Za-z-]+)', out.replace('(', ' ', 1))
            if m:
                return 'zh' if m.group(1).lower().startswith('zh') else 'en'
        except (OSError, subprocess.SubprocessError):
            pass
    return 'en'

def J(xs):
    """列举：中文用顿号，英文用逗号。"""
    return L('、', ', ').join(xs)

def first_sentence(t):
    """第一句和其余：中文按句号分，英文按“. ”分。"""
    i, j = t.find('。'), t.find('. ')
    if i >= 0 and (j < 0 or i < j):
        return t[:i], t[i + 1:]
    if j >= 0:
        return t[:j], t[j + 2:]
    return t.rstrip('.'), ''

def sentences(t):
    return [x.strip() for x in re.split(r'。|\.\s+|\.$', t or '') if x.strip()]

LTZ = datetime.now().astimezone().tzinfo   # 本机时区：按天、按小时都按它分

def P(t):
    """解析时间；不带时区的按 UTC（窗口边界都按 UTC 写，不带时区）。"""
    d = ur.ts(t)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

def tsec(t):
    return P(t).timestamp()

def loc(t):
    return P(t).astimezone(LTZ)

# ---------------- 计算：Claude Code ----------------

def claude_measure(files, since, to):
    """一组会话日志在窗口内的数字：会话、上下文、压缩、命中率、缓存重写、只读通用型子代理。只数 token 和次数。"""
    win = lambda q: since <= q['t'] < to
    mains = {f: ur.load_reqs(f) for f in files}
    metas = {f: ur.session_meta(f) for f in files}
    nbreak, xbreak = Counter(), Counter()
    ctx, days, sessions, ncomp, comp_sess = [], set(), 0, 0, 0
    read = write = inp = 0
    for f in files:
        prev, any_in, f_comp = None, False, False
        for q in mains[f]:
            if not win(q):
                prev = q
                continue
            any_in = True
            days.add(q['t'][:10])
            ctx.append(q['i'] + q['r'] + q['w5'] + q['w1'])
            read += q['r']; write += q['w5'] + q['w1']; inp += q['i']
            ncomp += q['compacted']
            f_comp = f_comp or bool(q['compacted'])
            if prev is not None and not q['compacted']:
                pctx = prev['r'] + prev['w5'] + prev['w1']
                w = q['w5'] + q['w1']
                if w >= 20000 and q['r'] < 0.9 * pctx:
                    gap = tsec(q['t']) - tsec(prev['t'])
                    cause = 'short' if gap <= 300 else 'mid' if gap <= 3600 else 'long'
                    nbreak[cause] += 1
                    xbreak[cause] += min(w, pctx - q['r'])
            prev = q
        sessions += any_in
        comp_sess += f_comp
    sub_info = [ur.subagent_info(sf) for f in files for sf in ur.subagent_files(f)]
    ro = [i for i in sub_info if i['start'] and since <= i['start'] < to and i['first'] and ur.readonly_general(i)]
    keep_set = ur.ro_whitelist(ro)[0] if ro else set()
    n = len(ctx)
    rows = [metas[f] for f in files if metas[f]['base'] and metas[f]['start'] and since <= metas[f]['start'] < to]
    rows.sort(key=lambda r: r['start'])
    cli = [r['base'] for r in rows if r['entrypoint'] == 'cli'][-5:]
    anyb = [r['base'] for r in rows][-5:]
    res = {
        'sessions': sessions, 'days': len(days), 'requests': n,
        'base': min(cli or anyb) if (cli or anyb) else None, 'base_from': 'cli' if cli else ('sdk-cli' if anyb else None),
        'ctx': statistics.mean(ctx) if ctx else None, 'ctx_med': statistics.median(ctx) if ctx else None,
        'comp_sess': comp_sess, 'compact_n': ncomp,
        'hit': read / (read + write + inp) * 100 if n and (read + write + inp) else None,
        'break_n': dict(nbreak), 'break_x': dict(xbreak),
        'ro_n': sum(1 for i in ro if ur.ro_target(i, keep_set)),
    }
    kind, first1h = ur.status_1h(files, mains, win)
    res['status_1h'], res['first1h'] = kind, first1h
    if kind != 'on' and n:
        cnt, xs, _ = ur.predict_1h_num(files, mains, win)
        res['pred_1h'] = {'n': cnt, 'x': xs}
    return res

KINDS = ('cr', 'cw', 'i', 'o')   # 读缓存、写缓存、输入（没走缓存）、输出

def _z():
    return {'req': 0, 'cr': 0, 'cw': 0, 'i': 0, 'o': 0}

def _add(b, q):
    b['req'] += 1
    b['cr'] += q['r']; b['cw'] += q['w5'] + q['w1']; b['i'] += q['i']; b['o'] += q['o']

def _days(since, to):
    d, end, out = loc(since).date(), (loc(to) - timedelta(seconds=1)).date(), []
    while d <= end:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out

def claude_analysis(files, since, to):
    """数据分析页：按天、按小时（本机时区）、按模型、按子代理类型的请求数和 token（分四种）。
    同一请求号只算一次；子代理按它在窗口里第一次请求的那天计数。"""
    day = {k: {'main': _z(), 'sub': _z(), 'sess': set(), 'agents': 0} for k in _days(since, to)}
    hour = {h: {'main': _z(), 'sub': _z()} for h in range(24)}
    model = defaultdict(lambda: {'main': _z(), 'sub': _z()})
    atype = defaultdict(lambda: dict(_z(), n=0, first=[]))
    seen = set()
    for f in files:
        for q in ur.load_reqs(f):
            if not (since <= q['t'] < to) or q['rid'] in seen:
                continue
            seen.add(q['rid'])
            lt = loc(q['t'])
            dk = lt.date().isoformat()
            if dk not in day:
                continue
            for b in (day[dk]['main'], hour[lt.hour]['main'], model[q['model'] or '?']['main']):
                _add(b, q)
            day[dk]['sess'].add(f)
        for sf in ur.subagent_files(f):
            try:
                at = json.load(open(sf[:-len('.jsonl')] + '.meta.json')).get('agentType') or L('不明', 'unknown')
            except (OSError, ValueError):
                at = L('不明', 'unknown')
            first = None
            for q in ur.load_reqs(sf, sub=True):
                if not (since <= q['t'] < to) or q['rid'] in seen:
                    continue
                seen.add(q['rid'])
                lt = loc(q['t'])
                dk = lt.date().isoformat()
                if dk not in day:
                    continue
                for b in (day[dk]['sub'], hour[lt.hour]['sub'], model[q['model'] or '?']['sub'], atype[at]):
                    _add(b, q)
                if first is None:
                    first = q['i'] + q['r'] + q['w5'] + q['w1']
                    day[dk]['agents'] += 1
                    atype[at]['n'] += 1
            if first is not None:
                atype[at]['first'].append(first)
    for v in day.values():
        v['sess'] = len(v['sess'])
    for v in atype.values():
        v['first'] = int(statistics.median(v['first'])) if v['first'] else 0
    return {'day': day, 'hour': hour, 'model': dict(model), 'atype': dict(atype)}

def claude_project_files(path):
    return [f for d in ur.claude_dirs(path) for f in glob.glob(os.path.join(d, '*.jsonl'))]

def case_of(m):
    if not m or not m['requests']:
        return 'new'
    if m['sessions'] >= 5 and m['days'] >= 7 and m['requests'] >= 300:
        return 'old'
    return 'few'

# ---------------- 计算：Codex ----------------

def codex_groups(since, to):
    """按会话 cwd 分组的 Codex 请求记录。"""
    groups = {}
    for f in glob.glob(os.path.expanduser('~/.codex/sessions/*/*/*/rollout-*.jsonl')):
        if os.path.getmtime(f) < tsec(since):
            continue
        cwd, base, recs = None, None, []
        for line in ur.jl(f):
            if cwd is None and '"session_meta"' in line:
                try:
                    cwd = (json.loads(line).get('payload') or {}).get('cwd') or ''
                except ValueError:
                    pass
                continue
            if '"token_usage_record"' in line:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get('type') != 'token_usage_record':
                    continue
                u = (o.get('payload') or {}).get('usage') or {}
                if base is None:
                    base = u.get('input_tokens', 0)
                if since <= o.get('timestamp', '') < to:
                    recs.append((o['timestamp'], u))
        if cwd and recs:
            groups.setdefault(os.path.realpath(cwd), []).append({'base': base, 'recs': recs})
    return groups

def codex_measure(sess):
    recs = [r for s in sess for r in s['recs']]
    if not recs:
        return None
    inp = sum(u.get('input_tokens', 0) for _, u in recs)
    cached = sum(u.get('cached_input_tokens', 0) for _, u in recs)
    bases = [s['base'] for s in sess if s['base']][-5:]
    return {'sessions': len(sess), 'days': len({t[:10] for t, _ in recs}), 'requests': len(recs),
            'base': min(bases) if bases else None, 'base_from': 'codex',
            'ctx': inp / len(recs), 'ctx_med': statistics.median(u.get('input_tokens', 0) for _, u in recs),
            'hit': cached / inp * 100 if inp else None}

def codex_analysis(sess, since, to):
    """Codex 只有按天、按小时：读缓存＝cached_input_tokens，输入＝其余输入，输出＝output_tokens；没有写缓存、子代理。"""
    day = {k: {'main': _z(), 'sub': _z(), 'sess': set(), 'agents': 0} for k in _days(since, to)}
    hour = {h: {'main': _z(), 'sub': _z()} for h in range(24)}
    for n, s in enumerate(sess):
        for t, u in s['recs']:
            c = u.get('cached_input_tokens', 0)
            q = {'r': c, 'w5': 0, 'w1': 0, 'i': max(u.get('input_tokens', 0) - c, 0), 'o': u.get('output_tokens', 0)}
            lt = loc(t)
            dk = lt.date().isoformat()
            if dk not in day:
                continue
            _add(day[dk]['main'], q)
            _add(hour[lt.hour]['main'], q)
            day[dk]['sess'].add(n)
    for v in day.values():
        v['sess'] = len(v['sess'])
    return {'day': day, 'hour': hour, 'model': {}, 'atype': {}}

# ---------------- 预计 ----------------
SAVE_KINDS = ('rules', 'memory', 'skills', 'tool', 'mcp')   # 省“每次开会话先读”的

def adv(i):
    a = str(i.get('advice', ''))   # advice 是固定代码，不随语言变；英文也认 You do
    return 'ok' if a.startswith('✅') else 'bad' if a.startswith('❌') else 'self' if a.startswith(('你来做', 'You do')) else 'you'

def effect(items, m):
    """一组待做项相加的效果：开会话少读多少、每个子代理少读多少、少几次缓存重写。"""
    base_cut = sum(int(i.get('save') or 0) for i in items if i.get('kind') in SAVE_KINDS)
    sub_cut = sum(int(i.get('save') or 0) for i in items if i.get('kind') == 'subagent')
    n1h = ((m or {}).get('pred_1h') or {}).get('n') if any(i.get('kind') == 'cache1h' for i in items) else None
    base = (m or {}).get('base')
    return {'base_cut': base_cut, 'sub_cut': sub_cut, 'n1h': n1h, 'base_after': base - base_cut if base and base_cut else None}

MIN_SAVE = 500   # 每次省不到这么多的项不列为待做（report.md）
SMALL_KINDS = ('memory', 'tool', 'mcp', 'skills')   # rules 不在内：分层、指路的项可以省得少

def drop_small(plan):
    """把每次省不到 500 token 的项移出待做，写进 checked。返回移走的项。
    12-13 实测：规则只写在文字里时，模型把“每次省 400”的项照样列成了待做。"""
    if not plan or not plan.get('items'):
        return []
    small = [i for i in plan['items'] if i.get('kind') in SMALL_KINDS and 0 <= int(i.get('save') or 0) < MIN_SAVE]
    if small:
        plan['items'] = [i for i in plan['items'] if i not in small]
        plan.setdefault('checked', [])
        plan['checked'] += [{'state': '⚠️', 'scope': str(i.get('what', '')),
                             'result': L(f'每次约省 {int(i.get("save") or 0):,}，不到 {MIN_SAVE}，不值得改',
                                         f'saves about {int(i.get("save") or 0):,} per session, under {MIN_SAVE}, not worth it')} for i in small]
    return small

# ---------------- 体检分 ----------------
# 每条消息超出基准值的部分 = max(这个会话开会话先读超出基准值的量, 这条消息整条超出会话长度基准值的量)，不超过这条消息本身。
# 体检分 = 100 − 先读扣分 − 会话扣分（各自四舍五入，加起来对得上）。基准值和卡片上的一致，不另定权重。
SCORE_REF = {'claude': (30000, 126000), 'codex': (24000, 116000)}
# 分档：95 / 80 / 50 沿用单项的 5% / 20% / 50%；65 把 50–80 分成两段（12-16 本机 54 个会话里约 70% 落在 50–80，不分就看不出改进）
SCORE_MIN, SCORE_FEW = 50, 300   # 消息少于 50 条不打分；少于 300 条（和“数据少”同一条线）照打，写“只当参考”
GRADES = ((95, ('很省', 'Lean'), '🟢', 'g0'), (80, ('还行', 'Fair'), '🔵', 'g1'), (65, ('偏多', 'Heavy'), '🟡', 'g2'),
          (50, ('浪费', 'Wasteful'), '🟠', 'g3'), (0, ('严重浪费', 'Very wasteful'), '🔴', 'g4'))

def _score(pairs, agent):
    """pairs：(这个会话开会话先读, 这条消息的上下文)。"""
    rb, rc = SCORE_REF[agent]
    tot = wb = wc = n = 0
    for b, c in pairs:
        if not c:
            continue
        a, x = min(c, max(0, (b or 0) - rb)), max(0, c - rc)
        tot += c; n += 1; wb += a; wc += max(0, min(c, max(a, x)) - a)
    if not tot:
        return None
    pb, pc = round(wb / tot * 100), round(wc / tot * 100)
    return {'v': 100 - pb - pc, 'base': pb, 'ctx': pc, 'n': n, 'ref': [rb, rc]}

def score_claude(files, since, to, started=None):
    """started：复查时只算这个时间（UTC）之后开的会话。之前开的会话还带着改前的固定内容，算进来会拉低“现在”。"""
    pairs = []
    for f in files:
        me = ur.session_meta(f)
        if started and (me.get('start') or '') < started:
            continue
        b = me.get('base')
        pairs += [(b, q['i'] + q['r'] + q['w5'] + q['w1']) for q in ur.load_reqs(f) if since <= q['t'] < to]
    return _score(pairs, 'claude')

def score_codex(sess, since, to, started=None):
    sess = [s for s in sess if not started or (s['recs'] and s['recs'][0][0] >= started)]
    return _score([(s.get('base'), u.get('input_tokens', 0)) for s in sess for t, u in s['recs'] if since <= t < to], 'codex')

def grade(v):
    g = next(g for g in GRADES if v >= g[0])
    return (g[0], L(*g[1]), g[2], g[3])

def score_advice(sc):
    """一句话：按分档定口气，按扣分大头说改哪里。"""
    g = grade(sc['v'])
    if g[0] == 95:
        return L('保持现状，不用改。', 'Keep it as it is. Nothing to change.')
    lead = {80: L('有小的改进余地。', 'There is a little room to improve. '),
            65: L('值得改一改。', 'Worth fixing. '),
            50: L('浪费不少，先做扣分最多的那块。', 'A lot is wasted. Fix the part that loses the most points first. '),
            0: L('一半以上白花了，先处理这个。', 'Over half is wasted. Fix this first. ')}[g[0]]
    if sc['base'] >= sc['ctx']:
        return lead + L('扣分主要来自开会话先读太多：照待做改，体检能直接改这一块。',
                        'Most points are lost to what loads at session start. The checkup can fix this part: follow the to-do list.')
    return lead + L('扣分主要来自会话太长：做完一段工作就开新会话，只带结论过去。这一块要改用法，体检改不了。',
                    'Most points are lost to long sessions. When you finish a piece of work, start a new session and bring only the conclusions. '
                    'This needs a change in how you work; the checkup cannot fix it.')

def predict(m, plan):
    items = (plan or {}).get('items', [])
    ok = [i for i in items if adv(i) == 'ok']
    every = [i for i in items if adv(i) in ('ok', 'you')]
    return {'ok': effect(ok, m), 'all': effect(every, m), 'n_ok': len(ok), 'n_all': len(every),
            'no_ok': [i.get('no') for i in ok], 'no_all': [i.get('no') for i in every]}

# ---------------- 基准值出处（2026-12-01 查，原文在工作区 standards.md；报告不展示，留作依据） ----------------

CASE_TEXT = {
    'old': (('老项目', 'Existing project'), ('', '')),
    'few': (('数据少', 'Little data'), ('会话少于 5 个、用了不到 7 天或消息少于 300 条：数字照列，但一两次意外就能让它跳很多，只当参考。',
                                     'Fewer than 5 sessions, under 7 days of use, or fewer than 300 messages. The numbers are shown, '
                                     'but one or two unusual sessions can move them a lot. Use them only as a rough guide.')),
    'new': (('新项目', 'New project'), ('还没有会话日志：只查了文件。用满 5 个会话、7 天后再体检。',
                                    'No session logs yet, so only files were checked. Run the checkup again after 5 sessions and 7 days.')),
    'stale': (('老项目，最近没用', 'Existing project, not used lately'), ('最近没有会话，改看最后一次使用往前的这段时间。',
                                                                   'No recent sessions. The report uses the period before the last use instead.')),
}

def case_text(k):
    n, t = CASE_TEXT[k]
    return L(*n), L(*t)
TOK = lambda v: f'{round(v):,}'

# ---------------- 静态检查：规则文件、MEMORY.md、常驻 MCP ----------------

MEM_CHARS = 24000   # MEMORY.md 读得进的字数：官方写 25KB，12-06 实测 Claude Code 2.1.337 按字数截，中文在 24,288 字处截断
TOK_PER_CHAR = 1 / 2.86   # 工具说明（JSON）按字符估 token，只用来分轻重，写“约”

def _lines(p):
    """行数、字节数、字数。"""
    try:
        with open(p, 'rb') as fh:
            b = fh.read()
        return b.count(b'\n') + (1 if b and not b.endswith(b'\n') else 0), len(b), len(b.decode('utf-8', 'ignore'))
    except OSError:
        return None, None, None

def claude_static(root, files):
    """开会话读到的规则文件、MEMORY.md 和常驻 MCP 工具。有日志取最近一个会话实际读到的；没有就按默认位置找。"""
    paths, mcp = None, None
    if files:
        latest = max(files, key=lambda f: ur.session_meta(f)['start'] or '')
        fl, tl, _ = ur.latest_session_parts(latest)
        paths = [p for p, _ in fl or []] or None
        if tl is not None:
            mcp = [(t.get('name'), len(json.dumps(t, ensure_ascii=False))) for t in tl
                   if (t.get('name') or '').startswith('mcp__') and not t.get('defer_loading')]
    if paths is None:
        home = os.path.expanduser('~')
        own = [os.path.join(root, n) for n in ('CLAUDE.md', '.claude/CLAUDE.md', 'CLAUDE.local.md')]
        own = [p for p in own if os.path.isfile(p) and os.path.getsize(p) > 0]
        paths = [p for p in [os.path.join(home, '.claude', 'CLAUDE.md')] if os.path.isfile(p)] + own
        agents = os.path.join(root, 'AGENTS.md')
        if os.path.isfile(agents) and (not own or any('@AGENTS.md' in open(p, encoding='utf-8', errors='ignore').read() for p in own)):
            paths.append(agents)
        for d in ur.claude_dirs(root):
            mp = os.path.join(d, 'memory', 'MEMORY.md')
            if os.path.isfile(mp):
                paths.append(mp)
    out = []
    for p in paths:
        n, b, c = _lines(p)
        if n is not None:
            out.append({'path': p, 'lines': n, 'bytes': b, 'chars': c, 'memory': os.path.basename(p) == 'MEMORY.md'})
    return out, mcp

def codex_static(root):
    """Codex 从项目根（往上第一个有 .git 的目录）到当前目录，每层一个 AGENTS.override.md 或 AGENTS.md。"""
    top, d = root, root
    while True:
        if os.path.exists(os.path.join(d, '.git')):
            top = d
            break
        nd = os.path.dirname(d)
        if nd == d:
            break
        d = nd
    chain, d = [], root
    while True:
        for n in ('AGENTS.override.md', 'AGENTS.md'):
            p = os.path.join(d, n)
            if os.path.isfile(p):
                chain.append(p)
                break
        if d == top or os.path.dirname(d) == d:
            break
        d = os.path.dirname(d)
    return sum(os.path.getsize(p) for p in chain), chain

# ---------------- 检查项 ----------------

def short_path(p, root):
    home = os.path.expanduser('~')
    if ur.under(p, root):
        return os.path.relpath(p, root)
    return p.replace(home, '~', 1)

def tier(v, ref):
    """token 量这类越少越好的项：超出基准值 5% 以内算正常（会话之间本来就有约 3% 的波动），
    5%–20% 轻微，20%–50% 中等，50% 以上严重。命中率、压缩比例、文件上限不用这套。"""
    k = v / ref
    return 'ok' if k <= 1.05 else 'mild' if k <= 1.2 else 'high' if k <= 1.5 else 'high2'

def row(key, title, okt, value, text, desc, flag, refv=None, reftxt='', refname='', refs=(), unit='', now=None, extra=None):
    """一项检查。title：有问题时的标题；okt：正常时的标题。unit='%' 的按百分比画条。"""
    r = {'key': key, 'title': title, 'okt': okt, 'value': value, 'text': text, 'desc': desc, 'flag': flag,
         'refv': refv, 'reftxt': reftxt, 'refname': refname, 'refs': list(refs), 'unit': unit, 'now': now or L('现在', 'Now')}
    r.update(extra or {})
    return r

def claude_rows(m, static, mcp, pr, root, days):
    has = bool(m and m.get('requests'))
    R = []
    if has and m.get('base'):
        b = m['base']
        R.append(row('base', L('开会话先读太多', 'Too much loaded at session start'), L('开会话先读', 'Loaded at session start'), b, f'{TOK(b)} token' + L('', 's'),
                     L('你还没说话，AI 先读的固定内容：系统说明、工具说明、规则文件、记忆、技能清单。之后每条消息都带着它。',
                       'Fixed content the AI reads before you say anything: system prompt, tool descriptions, rule files, memory, skill list. Every later message carries it.'),
                     'great' if b < 15000 else tier(b, 30000),
                     30000, '≤ 30,000', L('基准值', 'Baseline'), ['startup', 'empty'], extra={'after': pr['ok']['base_after']}))
    else:
        R.append(row('base', L('开会话先读', 'Loaded at session start'), L('开会话先读', 'Loaded at session start'), None, '—', '', 'nodata',
                     reftxt='≤ 30,000', refname=L('基准值', 'Baseline'), refs=['startup']))
    if has:
        c = m['ctx_med']
        R.append(row('ctx', L('会话太长', 'Sessions too long'), L('会话长度', 'Session length'), c, f'{TOK(c)} token' + L('', 's'),
                     L('每条消息带的上下文（中位）。越长越贵，也越容易漏看前面的要求。',
                       'Context carried by each message (median). Longer costs more and makes earlier instructions easier to miss.'),
                     tier(c, 126000), 126000, '126,000', L('基准值', 'Baseline'), ['tracelab']))
        p = m['comp_sess'] / m['sessions'] * 100 if m['sessions'] else 0
        R.append(row('compact', L('几乎每个会话都被压缩', 'Almost every session is compacted') if p >= 80 else L('会话常被压缩', 'Sessions are often compacted'),
                     L('被压缩的会话', 'Compacted sessions'), p, f'{p:.0f}%',
                     L(f'{m["comp_sess"]}/{m["sessions"]} 个会话压缩过，共 {m["compact_n"]} 次。压缩会丢细节，缓存也要重建。',
                       f'{m["comp_sess"]} of {m["sessions"]} sessions were compacted, {m["compact_n"]} times in total. Compaction loses detail and rebuilds the cache.'),
                     'ok' if p <= 4.5 else 'high', 4.5, '4.5%', L('基准值', 'Baseline'), ['tracelab'], unit='%'))
        h = m['hit']
        R.append(row('hit', L('缓存命中率偏低', 'Low cache hit rate'), L('缓存命中率', 'Cache hit rate'), h, f'{h:.1f}%',
                     L(f'AI 每读 100 个 token，有 {h:.0f} 个直接从缓存读。', f'Of every 100 tokens the AI reads, {h:.0f} come straight from the cache.'),
                     'low' if h < 93.4 else 'ok' if h < 98.1 else 'great', 93.4, '93.4%', L('基准值', 'Baseline'), ['wokey'], unit='%'))
        bn, bx = m.get('break_n') or {}, m.get('break_x') or {}
        nb, mid, st = sum(bn.values()), bn.get('mid', 0), m.get('status_1h')
        d = L(f'停顿太久，缓存过期，整段对话要重新写入。约每 {m["requests"] / nb:.0f} 条消息 1 次，共约 {TOK(sum(bx.values()))} token；其中隔 5–60 分钟回来的 {mid} 次。',
              f'After a long pause the cache expires and the whole conversation is written again. About once every {m["requests"] / nb:.0f} messages, '
              f'about {TOK(sum(bx.values()))} tokens in total; {mid} of them after a 5–60 minute pause. ') if nb else ''
        if not nb:
            f = 'ok'
        elif st == 'on' and mid:
            f, d = 'fixed', d + L('1 小时缓存已开，这些多半发生在开之前，下次体检看有没有变少。',
                                  'The 1-hour cache is on. Most of these probably happened before it was turned on. The next checkup will show whether they dropped.')
        elif st != 'on' and mid >= 10:
            f, d = 'high', d + L('开 1 小时缓存，这部分就能直接读。', 'With the 1-hour cache on, this part can be read from the cache.')
        else:
            f = 'na'
        R.append(row('breaks', L('缓存过期重写', 'Cache expired and rewritten'), L('缓存过期重写', 'Cache expired and rewritten'), nb,
                     L(f'{nb} 次', f'{nb} times'), d, f, refs=['cache'], now=L(f'{days} 天', f'{days} days')))
        if st == 'on':
            R.append(row('ttl', L('1 小时缓存', '1-hour cache'), L('1 小时缓存', '1-hour cache'), None, L('已开', 'On'), '', 'ok'))
        elif st == 'stripped':
            R.append(row('ttl', L('1 小时缓存被中转删掉', '1-hour cache removed by the proxy'), L('1 小时缓存', '1-hour cache'), None,
                         L('请求了，但被中转删掉', 'Requested, but removed by the proxy'),
                         L('请求里写了 1 小时，写入却全按 5 分钟：中转把设置删了。要改中转才能用。',
                           'Requests ask for 1 hour, but every write uses 5 minutes: the proxy removes the setting. The proxy must be changed first.'),
                         'high', refs=['cache']))
        n = m.get('ro_n') or 0
        R.append(row('sub', L('子代理带得太多', 'Subagents carry too much'), L('只读的子代理', 'Read-only subagents'), n, L(f'{n} 个', f'{n}'),
                     L(f'{n} 个子代理只做审查、查资料这类只读的活，却用通用类型，每个都带着全套工具说明。',
                       f'{n} subagents only did read-only work such as review or research, but used the general type, so each carried the full tool descriptions.') if n else '',
                     'na' if n >= 10 else 'ok', refs=['multi'], now=L(f'{days} 天', f'{days} days')))
    for x in static:
        sp = short_path(x['path'], root)
        if x['memory']:
            over = x['lines'] > 200 or x['chars'] > MEM_CHARS
            near = x['lines'] > 180 or x['chars'] > MEM_CHARS * 0.9
            R.append(row('memory', L('MEMORY.md 被截断', 'MEMORY.md is cut off') if over else L('MEMORY.md 快到上限', 'MEMORY.md is near its limit'), 'MEMORY.md',
                         x['chars'], L(f'{x["lines"]} 行 · {x["chars"]:,} 字', f'{x["lines"]} lines · {x["chars"]:,} chars'),
                         L('开会话只读前 200 行或约 24,000 字，后面的 AI 看不到。', 'Only the first 200 lines or about 24,000 characters load at session start. The AI cannot see the rest.') if over
                         else L('再加几行就会被截掉。', 'A few more lines and it will be cut off.') if near else '',
                         'over' if over else 'high' if near else 'ok', MEM_CHARS, L('24,000 字', '24,000 chars'), L('上限', 'Limit'), ['memory']))
        else:
            R.append(row('rule:' + sp, L(f'{sp} 太长', f'{sp} is too long'), f'{sp}', x['lines'], L(f'{x["lines"]} 行', f'{x["lines"]} lines'),
                         L('越长越占上下文，也越不容易被遵守。', 'The longer it is, the more context it takes and the less likely it is followed.'),
                         'high' if x['lines'] > 200 else 'ok', 200, L('200 行', '200 lines'), L('建议', 'Suggested'), ['memory']))
    if mcp is not None:
        n, tok = len(mcp), round(sum(c for _, c in mcp) * TOK_PER_CHAR)
        names = J(sorted({re.sub(r'^mcp__([^_]+(?:_[^_]+)*?)__.*$', r'\1', k) for k, _ in mcp}))
        R.append(row('mcp', L('MCP 工具一直带着', 'MCP tools always loaded'), L('常驻的 MCP 工具', 'Always-loaded MCP tools'), n,
                     L(f'{n} 个 · 约 {TOK(tok)} token', f'{n} · about {TOK(tok)} tokens') if n else L('0 个', '0'),
                     L(f'工具搜索默认让 MCP 用到才加载；这 {n} 个仍每次都带着（{names}）。多半是服务自己要求常驻，或工具搜索被关了。',
                       f'Tool search normally loads MCP tools only when needed, but these {n} still load every time ({names}). '
                       'Usually the server asks to stay loaded, or tool search is turned off.') if n else '',
                     'ok' if tok < 2000 else 'high', 0, L('0 个', '0'), L('默认', 'Default'), ['tools'], extra={'tok': tok}))
    return R

def codex_rows(m, agents_bytes, chain, root):
    has = bool(m and m.get('requests'))
    R = []
    if has and m.get('base'):
        b = m['base']
        R.append(row('base', L('开会话先读太多', 'Too much loaded at session start'), L('开会话先读', 'Loaded at session start'), b, f'{TOK(b)} token' + L('', 's'),
                     L('Codex 第一次请求的输入，含缓存。', 'Input of the first Codex request, cache included.'),
                     'ok' if b <= 24000 else 'high', 24000, '≤ 24,000', L('常规', 'Typical'), ['codex-start']))
    else:
        R.append(row('base', L('开会话先读', 'Loaded at session start'), L('开会话先读', 'Loaded at session start'), None, '—', '', 'nodata'))
    if chain:
        f = 'over' if agents_bytes > 32768 else 'high' if agents_bytes > 29491 else 'ok'
        R.append(row('agents', L('AGENTS.md 被截断', 'AGENTS.md is cut off') if f == 'over' else L('AGENTS.md 快到上限', 'AGENTS.md is near its limit'),
                     L('AGENTS.md 合计', 'AGENTS.md total'), agents_bytes, L(f'{agents_bytes:,} 字节', f'{agents_bytes:,} bytes'),
                     J(short_path(p, root) for p in chain) + (L('：超出的部分 Codex 读不到。', ': Codex cannot read the part over the limit.') if f == 'over' else ''),
                     f, 32768, '32 KiB', L('上限', 'Limit'), ['codex']))
    if has and m.get('hit') is not None:
        h = m['hit']
        R.append(row('hit', L('缓存命中率偏低', 'Low cache hit rate'), L('缓存命中率', 'Cache hit rate'), h, f'{h:.1f}%',
                     L(f'每读 100 个 token，有 {h:.0f} 个直接从缓存读。', f'Of every 100 tokens read, {h:.0f} come straight from the cache.'),
                     'low' if h < 94.1 else 'ok' if h < 96.2 else 'great', 94.1, '94.1%', L('基准值', 'Baseline'), ['wokey'], unit='%'))
    if has:
        c = m['ctx_med']
        R.append(row('ctx', L('会话太长', 'Sessions too long'), L('会话长度', 'Session length'), c, f'{TOK(c)} token' + L('', 's'),
                     L('每条消息带的上下文（中位）。', 'Context carried by each message (median).'),
                     'ok' if c <= 116000 else 'high', 116000, '116,000', L('基准值', 'Baseline'), ['tracelab']))
    R.append(row('codex-na', L('压缩、子代理、缓存重写', 'Compaction, subagents, cache rewrites'), L('压缩、子代理、缓存重写', 'Compaction, subagents, cache rewrites'),
                 None, L('量不了', 'Not measurable'), L('Codex 的日志里没有这些记录。', 'Codex logs do not record these.'), 'nodata'))
    return R

# ---------------- 汇总 ----------------

def fmt_value(key, v):
    """改前报告和这次语言不同时，按这次的语言重写改前的数（改前报告里的文字是另一种语言）。"""
    if v is None:
        return '—'
    k = key.split(':')[0]
    if k in ('base', 'ctx'):
        return f'{TOK(v)} token' + L('', 's')
    if k in ('compact', 'hit'):
        return f'{v:.0f}%' if k == 'compact' else f'{v:.1f}%'
    if k == 'breaks':
        return L(f'{round(v)} 次', f'{round(v)} times')
    if k == 'memory':
        return L(f'{round(v):,} 字', f'{round(v):,} chars')
    if k == 'rule':
        return L(f'{round(v)} 行', f'{round(v)} lines')
    if k == 'agents':
        return L(f'{round(v):,} 字节', f'{round(v):,} bytes')
    return L(f'{round(v):,} 个', f'{round(v):,}')

def build(agent, root, since, to, m, case, plan, before, days, A, static=None, mcp=None, agents_bytes=0, chain=None):
    pr = predict(m, plan)
    rows = claude_rows(m, static or [], mcp, pr, root, days) if agent == 'claude' else codex_rows(m, agents_bytes, chain or [], root)
    if before:
        old = {r['key']: r for r in before.get('rows', [])}
        same = before.get('lang', 'zh') == LANG   # 35.1 及以前的报告没记语言，都是中文
        for r in rows:
            if r['key'] in old:
                r['before'] = old[r['key']].get('value')
                r['before_text'] = old[r['key']].get('text') if same else fmt_value(r['key'], r['before'])
    return {'lang': LANG, 'agent': agent, 'project': os.path.basename(root), 'root': root, 'since': since, 'to': to, 'days': days,
            'case': case, 'generated': datetime.now().strftime('%Y-%m-%d %H:%M'), 'rows': rows, 'version': VERSION,
            'plan': plan or {}, 'predict': pr, 'before_generated': (before or {}).get('generated'), 'analysis': A,
            'measure': {k: v for k, v in (m or {}).items() if k in ('sessions', 'days', 'requests', 'base', 'base_from', 'ctx_med', 'status_1h', 'first1h', 'break_n', 'compact_n', 'pred_1h')}}

# ---------------- HTML ----------------
E = html.escape
SEV_W = {'s3': ('严重', 'Severe'), 's2': ('中等', 'Moderate'), 'sm': ('轻微', 'Minor'), 'na': ('关注', 'Watch'), 'fx': ('已处理，待复查', 'Fixed, recheck later'),
         'ok': ('正常', 'Normal'), 'great': ('优秀', 'Excellent'), 'nodata': ('还没有数据', 'No data yet')}
_SEV = {'high2': ('s3', 's3', 'p3', 0), 'over': ('s3', 's3', 'p3', 0), 'high': ('s2', 's2', 'p2', 1), 'low': ('s2', 's2', 'p2', 1),
        'off': ('s2', 's2', 'p2', 1), 'mild': ('sm', 'sm', 'pm', 1.5), 'na': ('s1', 'na', 'p1', 2), 'fixed': ('fx', 'fx', 'p1', 3),
        'ok': ('s0', 'ok', 'p0', 4), 'great': ('s0', 'great', 'p0', 4), 'nodata': ('s1', 'nodata', 'p1', 5)}

class _Sev(dict):
    """SEV[flag] = (样式类, 当前语言的名称, 卡片类, 排序)。"""
    def __getitem__(self, k):
        c, w, p, o = _SEV[k]
        return c, L(*SEV_W[w]), p, o

SEV = _Sev(_SEV)
BAD = ('high2', 'over', 'high', 'low', 'off', 'mild')
CARD = ('high2', 'over', 'high', 'low', 'off', 'mild', 'na', 'fixed')
BASE_WORD = {'great': ('很精简', 'very lean'), 'ok': ('在基准值以内', 'within the baseline'), 'mild': ('略高于基准值', 'a little above the baseline'),
             'high': ('高于基准值', 'above the baseline'), 'high2': ('远高于基准值', 'far above the baseline')}

# 品牌：圆角方底（蓝→青→绿渐变）上一枚白色圆环硬币（token），中间一条脉搏线（体检）；字标是文字 Token 体检
LOGO_SVG = ('<svg viewBox="0 0 48 48" aria-hidden="true"><defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1">'
            '<stop offset="0" stop-color="#2F5BFF"/><stop offset=".55" stop-color="#00B4FF"/><stop offset="1" stop-color="#22E3A1"/></linearGradient>'
            '<radialGradient id="lh" cx=".3" cy=".2" r=".8"><stop offset="0" stop-color="#fff" stop-opacity=".28"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>'
            '<rect width="48" height="48" rx="13" fill="url(#lg)"/><rect width="48" height="48" rx="13" fill="url(#lh)"/>'
            '<g fill="none" stroke="#fff" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="24" cy="24" r="14"/><path d="M10 24h7l3-6 5 13 3-7h10"/></g></svg>')
def wordmark():
    return L('<span class="wm">Token<b>体检</b></span>', '<span class="wm">Token<b>Checkup</b></span>')

ICONS = ('<svg width="0" height="0" style="position:absolute" aria-hidden="true">'
         '<symbol id="alert" viewBox="0 0 24 24"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/></symbol>'
         '<symbol id="check" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/></symbol>'
         '<symbol id="minus" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M8 12h8"/></symbol>'
         '<symbol id="bolt" viewBox="0 0 24 24"><path d="M13 2 4 14h7l-1 8 9-12h-7z"/></symbol>'
         '<symbol id="hand" viewBox="0 0 24 24"><circle cx="12" cy="7" r="4"/><path d="M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1"/></symbol>'
         '<symbol id="clock" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></symbol>'
         '<symbol id="msg" viewBox="0 0 24 24"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></symbol>'
         '<symbol id="clip" viewBox="0 0 24 24"><rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="m9 14 2 2 4-4"/></symbol>'
         '<symbol id="folder" viewBox="0 0 24 24"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></symbol>'
         '<symbol id="arrow" viewBox="0 0 24 24"><path d="M5 12h14"/><path d="m13 6 6 6-6 6"/></symbol>'
         '<symbol id="chart" viewBox="0 0 24 24"><path d="M3 3v18h18"/><path d="M8 17V11"/><path d="M13 17V7"/><path d="M18 17v-4"/></symbol>'
         '<symbol id="chev" viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></symbol></svg>')

def ico(name, style=''):
    st = ' style="' + style + '"' if style else ''
    return f'<svg class="i"{st}><use href="#{name}"/></svg>'

def chev():
    return '<svg class="i chev"><use href="#chev"/></svg>'

def big(n):
    if LANG == 'en':   # 英文按千、百万、十亿
        for u, k in (('B', 1e9), ('M', 1e6), ('K', 1e3)):
            if n >= k:
                v = n / k
                return f'{v:.1f}{u}' if v < 100 else f'{v:,.0f}{u}'
        return f'{round(n):,}'
    if n >= 1e8:
        return f'{n / 1e8:.1f} 亿' if n >= 1e9 else f'{n / 1e8:.2f} 亿'
    if n >= 1e4:
        return f'{n / 1e4:,.0f} 万'
    return f'{round(n):,}'

def pct(a, b):
    p = a / b * 100 if b else 0
    return '&lt;0.1%' if 0 < p < 0.1 else f'{p:.1f}%'

def T(b):
    return b['cr'] + b['cw'] + b['i'] + b['o']

def nos(ns):
    ns = [str(n) for n in ns]
    if len(ns) >= 3 and all(x.isdigit() for x in ns) and [int(x) for x in sorted(ns, key=int)] == list(range(int(min(ns, key=int)), int(max(ns, key=int)) + 1)):
        return L(f'第 {min(ns, key=int)}–{max(ns, key=int)} 项', f'items {min(ns, key=int)}–{max(ns, key=int)}')
    return L('第 ' + '、'.join(ns) + ' 项', ('item ' if len(ns) == 1 else 'items ') + ', '.join(ns))

class Sec:
    """章节编号：缺哪节就顺延。"""
    def __init__(self):
        self.n = 0
    def __call__(self, title, sub=''):
        self.n += 1
        return (f'<section id="s{self.n}"><div class="ch"><div><h2>{E(title)}</h2>'
                + (f'<p>{E(sub)}</p>' if sub else '') + '</div></div>')

def vs_before(r):
    """复查版：和改前比。返回 (变好了吗, “比改前少 34%”)；没有改前的数或几乎没变时返回 None。"""
    b, v = r.get('before'), r.get('value')
    if b is None or v is None or not b or abs(v - b) < max(abs(b) * 0.01, 0.5):
        return None
    good = (v > b) if r['key'] == 'hit' else (v < b)
    word = L('少', 'lower') if v < b else L('多', 'higher')
    t = (L(f'比改前{word} {abs(v - b):.1f} 个百分点', f'{abs(v - b):.1f} points {word} than before') if r['unit'] == '%'
         else L(f'比改前{word} {abs(v - b) / b * 100:.0f}%', f'{abs(v - b) / b * 100:.0f}% {word} than before'))
    return good, t

def bars_of(r):
    v, rv = r.get('value'), r.get('refv')
    bars = ''
    gap = gap_txt(r) if r['flag'] in BAD else ''
    vb = vs_before(r)
    stamp = f'<em class="stamp{" up" if vb[0] else ""}">{E(vb[1])}</em>' if vb else (f'<em class="stamp">{E(gap)}</em>' if gap else '')
    if v is not None:
        if rv is not None:
            b = r.get('before') if vb else None
            top = 100 if r['unit'] == '%' else max(v, rv, b or 0) * (1.4 if stamp else 1.15) or 1
            nw, rw = min(v / top * 100, 100) if rv else 100, rv / top * 100
            nb = f' style="left:calc({nw:.1f}% + 8px);color:var(--text-2)"' if nw < 15 else ''
            rb = ' style="left:10px;color:var(--card)"' if rw > 70 else (' style="left:8px"' if rw == 0 else '')
            old = ''
            if b is not None:   # 复查版：先画改前那条（灰），再画现在、基准值
                ow = min(b / top * 100, 100)
                bt = r.get('before_text') or ''
                bs = re.split(r'\s*[（(]', bt)[0]   # 条里只放数字，括号里的说明放悬停提示，免得字跑出灰条看不清
                ob = (' style="left:calc({:.1f}% + 8px);color:var(--text-2)"'.format(ow) if ow < 15 else '') + (f' title="{E(bt)}"' if bs != bt else '')
                old = (f'<div class="r old"><span>{L("改前", "Before")}</span><div class="bar"><i style="width:{ow:.1f}%"></i>'
                       f'<b class="num"{ob}>{E(bs)}</b></div></div>')
            bars = old + (f'<div class="r now{" over" if vb and gap else ""}{" st" if stamp else ""}"><span>{E(r["now"])}</span><div class="bar"><i style="width:{nw:.1f}%"></i><b class="num"{nb}>{E(r["text"])}</b>{stamp}</div></div>'
                    f'<div class="r ref"><span>{E(r["refname"])}</span><div class="bar" style="--w:{rw:.1f}%">'
                    + (f'<i style="width:{rw:.1f}%"></i>' if rw else '') + f'<b class="num"{rb}>{E(r["reftxt"])}</b></div></div>')
        else:
            bars = f'<div class="r now{" st" if stamp else ""}"><span>{E(r["now"])}</span><div class="bar"><i style="width:50%"></i><b class="num">{E(r["text"])}</b>{stamp}</div></div>'
    return bars

def card(r, desc=None, fix='', pn=None):
    sev, word, cls, _ = SEV[r['flag']]
    title = r['okt'] if r['flag'] in ('ok', 'great', 'nodata') else r['title']
    d = r['desc'] if desc is None else desc
    vb = vs_before(r)
    if vb and vb[0]:   # 复查版、比改前好：标签写“已好转”，标题不写成问题；还没到基准值的，说明里补一句
        sev, word, cls, title = 's0', L('已好转', 'Improved'), 'p0', r['okt']
        gap = gap_txt(r) if r['flag'] in BAD else ''
        if gap:
            d = (d or '') + L(f'还{gap}，属{SEV[r["flag"]][1]}。', f' Still {gap} ({SEV[r["flag"]][1].lower()}).')
    bars = bars_of(r)
    pid = f' id="p{pn}"' if pn else ''
    pnt = f'<span class="pn">{L("问题", "Problem")} {pn}</span>' if pn else ''
    return (f'<article class="card prob {cls}"{pid}><div><div class="t">{pnt}<span class="sev {sev}">{E(word)}</span><h3>{E(title)}</h3></div>'
            + (f'<p class="d">{E(d)}</p>' if d else '') + f'</div><div class="vs">{bars}</div>{fix}</article>')

def gap_txt(r):
    """差多少：和参考值比，用大白话写。不到 2 倍写百分比，到 2 倍写倍数；命中率越高越好，写差几个百分点。"""
    v, rv, name = r.get('value'), r.get('refv'), r.get('refname') or L('基准值', 'Baseline')
    if v is None or not rv:
        return ''
    nm = name.lower()
    if r['key'] == 'hit':
        return L(f'比{name}低 {rv - v:.1f} 个百分点', f'{rv - v:.1f} points below the {nm}') if v < rv else ''
    if v <= rv:
        return ''
    k = v / rv
    if k < 2:
        return L(f'比{name}多 {(k - 1) * 100:.0f}%', f'{(k - 1) * 100:.0f}% above the {nm}')
    return L(f'是{name}的约 {k:.0f} 倍', f'about {k:.0f}× the {nm}') if k >= 10 else L(f'是{name}的 {k:.1f} 倍', f'{k:.1f}× the {nm}')

def oklist(rows, checked, open_=False):
    """其余各项：正常的检查项，加待做清单里的 checked（查过的范围）。"""
    li, nwarn, nok, nnone = [], 0, 0, 0
    for c in checked or []:
        st = str(c.get('state', ''))
        t = E(f'{c.get("scope", "")}{L("：", ": ")}{c.get("result", "")}'.strip('： '))
        if st.startswith('⚠'):
            nwarn += 1
            li.append(f'<li>{ico("alert", "color:var(--warn)")}{t}</li>')
        elif st.startswith('➖'):
            nnone += 1
            li.append(f'<li class="none">{ico("minus")}{t}</li>')
        else:
            nok += 1
            li.append(f'<li>{ico("check")}{t}</li>')
    for r in rows:
        ref = L(f'（{r["refname"]} {r["reftxt"]}）', f' ({r["refname"].lower()} {r["reftxt"]})') if r.get('reftxt') and r['flag'] != 'nodata' else ''
        sep = L('：', ': ')
        if r['flag'] == 'nodata':
            nnone += 1
            li.append(f'<li class="none">{ico("minus")}{E(r["okt"])}{sep}{E(r["text"] if r["text"] != "—" else L("还没有数据", "no data yet"))}</li>')
        else:
            nok += 1
            li.append(f'<li>{ico("check")}{E(r["okt"])}{sep}{E(r["text"])}{E(ref)}</li>')
    if not li:
        return ''
    head = (L(f'<span class="sev s1">轻微</span>{nwarn} 项小问题 · ', f'<span class="sev s1">Minor</span>{PL(nwarn, "small issue", "small issues")} · ') if nwarn else '') \
        + (L(f'<span class="sev s0">正常</span>{nok} 项', f'<span class="sev s0">Normal</span>{PL(nok, "item", "items")}') if nok else '') \
        + (L(f' · 没查到 {nnone} 项', f' · {nnone} not measured') if nnone else '')
    return (f'<details class="card okd"{" open" if open_ else ""}><summary>{head}{chev()}</summary>'
            f'<ul class="oklist">{"".join(li)}</ul></details>')

SCOPE = [('base', ('开会话先读多少', 'what loads at session start')), ('ctx', ('会话多长', 'session length')), ('compact', ('压缩', 'compaction')),
         ('hit', ('缓存', 'cache')), ('sub', ('子代理开法', 'how subagents are started')), ('rule', ('规则文件', 'rule files')),
         ('memory', ('记忆', 'memory')), ('mcp', ('MCP', 'MCP'))]

def scope_words(d):
    keys = {r['key'].split(':')[0] for r in d['rows']}
    keys |= {'hit'} if keys & {'ttl', 'breaks'} else set()
    w = [L(*t) for k, t in SCOPE if k in keys]
    if any('技能' in str(x) or 'skill' in str(x).lower() for x in ((d.get('plan') or {}).get('checked') or [])):
        w.append(L('技能', 'skills'))
    return J(w)

def subagents(d):
    return sum(int(v.get('n') or 0) for v in ((d.get('analysis') or {}).get('atype') or {}).values())

def subject(d, mode):
    """体检对象：项目和 Agent，放在报告名称同一行，用胶囊样式和名称区分。"""
    agent = 'Claude Code' if d['agent'] == 'claude' else 'Codex'
    return (f'<span class="obj"><span class="olab">{L("统计对象", "Usage for") if mode == "data" else L("体检对象", "Checkup for")}</span>'
            f'<span class="cap"><span class="proj">{ico("folder")}<b>{E(d["project"])}</b></span><span class="agent">{E(agent)}</span></span></span>')

def facts(d):
    me = d.get('measure') or {}
    a, b = loc(d['since']), loc(d['to']) - timedelta(seconds=1)
    cells = [(L('时间范围', 'Period'), L(f'{a:%Y-%m-%d} 至 {b:%m-%d}', f'{a:%Y-%m-%d} to {b:%m-%d}'), L(f'{d["days"]} 天，按本机时间', f'{d["days"]} days, local time'))]
    if me.get('sessions'):
        cells.append((L('会话', 'Sessions'), L(f'{me["sessions"]} 个', f'{me["sessions"]}'),
                      L(f'主会话 {TOK(me["requests"])} 条消息', f'{TOK(me["requests"])} main-session messages') if me.get('requests') else ''))
        n = subagents(d)
        if n:
            cells.append((L('子代理', 'Subagents'), L(f'{n} 个', f'{n}'), L('会话里开的', 'started in sessions')))
    else:
        cells.append((L('会话', 'Sessions'), L('还没有', 'None yet'), L('这段时间没有会话日志', 'No session logs in this period')))
    return '<dl class="pfacts">' + ''.join(f'<div><dt>{E(k)}</dt><dd class="num">{E(v)}</dd>' + (f'<small>{E(x)}</small>' if x else '') + '</div>'
                                           for k, v, x in cells) + '</dl>'

def intro(d, kind, conclusion=''):
    """前言：这份报告做了什么。不同报告职责不同。kind = check / recheck / init / data。"""
    me = d.get('measure') or {}
    agent = 'Claude Code' if d['agent'] == 'claude' else 'Codex'
    n = subagents(d)
    path = f'<code>{E(d["root"])}</code>' if d.get('root') else ''
    where = f'<span class="where"><span class="wl">{L("项目位置：", "Project folder: ")}</span><wbr>{path}</span>' if path else ''
    logs = (L(f'这段时间里，这个项目的全部 {agent} 会话日志' + ('（含子代理）' if n else '') + '。',
              f'All {agent} session logs of this project in this period' + (' (subagents included)' if n else '') + '. ')) if me.get('sessions') else ''
    case = 'stale' if d.get('stale') else d['case']
    D = L('数据', 'Data')
    if kind == 'data':
        name, duty = L('用量数据', 'Usage data'), L('只统计 token 用量，按天、小时、模型、子代理拆开。不查问题，不给建议。',
                                                 'Token usage only, split by day, hour, model and subagent. No checks and no advice.')
        rows = [(D, (logs or L('这段时间没有会话日志。', 'No session logs in this period. ')) + where)]
    elif kind == 'init':
        name, duty = L('新项目起草', 'New project draft'), L('这个项目还没有规则文件。先起草规则文件，并预计写完后每次开会话先读多少。只起草，不写入，写不写由你定。',
                                                        'This project has no rule file yet. This drafts one and estimates what each new session will load. '
                                                        'Nothing is written; you decide whether to write it.')
        rows = [(D, L('项目里的文件', 'Project files') + (L('；', '; ') + logs if logs else L('，还没有会话日志。', '. No session logs yet. ')) + where)]
    elif kind == 'recheck':
        name, duty = L('改后复查', 'Recheck after changes'), L('对比改动前后的数字，看改动有没有起效。', 'Compares the numbers before and after the changes to see whether they worked.')
        rows = [(D, (logs or L('项目里的文件。', 'Project files. ')) + where),
                (L('对比', 'Compared with'), E(L(f'上一次体检（{d.get("before_generated") or "上次"}）。', f'The last checkup ({d.get("before_generated") or "previous"}).')))]
    else:
        name, duty = L('体检', 'Checkup'), L('找出白花的 token：每个问题写清现象和原因，列出待做，算出收益。只查不改，做哪几项由你定。',
                                           'Finds wasted tokens. For each problem it shows what happens and why, lists the to-dos and estimates the savings. '
                                           'It only checks and changes nothing; you choose what to do.')
        rows = [(D, ((logs + L('另外读了项目的规则文件、记忆和配置。', 'It also read the project rule files, memory and settings. ')) if logs
                     else L('项目里的规则文件、记忆和配置。还没有会话日志。', 'Project rule files, memory and settings. No session logs yet. ')) + where)]
        if scope_words(d):
            rows.append((L('查了', 'Checked'), E(scope_words(d) + L('。', '.'))))
    if case_text(case)[1] and kind not in ('data', 'init'):
        rows.append((L('注意', 'Note'), E(case_text(case)[1])))
    if conclusion:
        rows.append((L('结论', 'Result'), conclusion))
    dl = ''.join(f'<div><dt>{E(k)}</dt><dd>{v}</dd></div>' for k, v in rows)
    return f'<header class="preface" aria-label="{E(name)}"><p class="duty">{E(duty)}</p>{facts(d)}<dl class="pdl">{dl}</dl></header>'


def gain(i, d, init=False):
    k, s = i.get('kind'), int(i.get('save') or 0)
    per = L('每次开会话', 'per new session')
    if init:
        if i.get('add') is None:
            return '—'
        a = int(i.get('add') or 0)
        return (L(f'<span class="v">多读约 <b class="num">{TOK(a)}</b> token</span>', f'<span class="v">About <b class="num">{TOK(a)}</b> more tokens</span>')
                + f'<small>{per}</small>' if a else L('<span class="v">不多读</span>', '<span class="v">No extra load</span>'))
    if k == 'subagent' and s:
        return L(f'<span class="v">少读 <b class="num">{TOK(s)}</b> token</span><small>每个子代理开工时</small>',
                 f'<span class="v"><b class="num">{TOK(s)}</b> fewer tokens</span><small>per subagent start</small>')
    if k == 'cache1h':
        n = ((d.get('measure') or {}).get('pred_1h') or {}).get('n')
        return (L(f'<span class="v">少重写 <b class="num">{n}</b> 次</span><small>按这 {d["days"]} 天算</small>',
                  f'<span class="v"><b class="num">{n}</b> fewer rewrites</span><small>over these {d["days"]} days</small>') if n
                else L('<span class="v">不好预测</span><small>改完再体检看</small>', '<span class="v">Hard to predict</span><small>check again after the change</small>'))
    if s:
        return L(f'<span class="v">少读 <b class="num">{TOK(s)}</b> token</span>', f'<span class="v"><b class="num">{TOK(s)}</b> fewer tokens</span>') + f'<small>{per}</small>'
    return (L('<span class="v">不好预测</span><small>看以后怎么用</small>', '<span class="v">Hard to predict</span><small>depends on future use</small>') if k == 'compact'
            else L('<span class="v">不直接省 token</span>', '<span class="v">No direct token saving</span>'))


# 改法管哪几张问题卡（按 kind）；卡的键 rule:xxx 按 rule 算
FIX_KEYS = {'memory': ('base', 'memory'), 'rules': ('base', 'rule'), 'tool': ('base',), 'mcp': ('base', 'mcp'), 'skills': ('base',),
            'cache1h': ('hit', 'breaks', 'ttl'), 'compact': ('ctx', 'compact'), 'subagent': ('sub',)}
# 没有改法、或改完还不够时的默认说法；清单 fixes 里写了就用清单的
def fix_text():
    use = L('一个任务开一个会话；换任务前先 /clear。这个靠用法，改文件解决不了。',
            'Use one session per task; run /clear before switching tasks. This depends on how you work; editing files cannot fix it.')
    away = L('离开久了再回来，先 /clear 或新开会话，别让整段对话重新写入。',
             'After a long break, run /clear or start a new session first, so the whole conversation is not written again.')
    return {'base': L('这个项目里能改的都查过了。剩下的来自 Claude Code 自带的说明和全局配置（全局规则、技能、MCP），要改全局配置才能再降。',
                      'Everything changeable in this project was checked. The rest comes from Claude Code\'s own prompts and global settings '
                      '(global rules, skills, MCP). Only global changes can lower it further.'),
            'ctx': use, 'compact': use, 'hit': away, 'breaks': away,
            'sub': L('只读、审查类的子代理改用只读类型，少带工具说明。', 'Use the read-only type for read-only and review subagents, so they carry fewer tool descriptions.'),
            'memory': L('MEMORY.md 只留每次都要用的索引，过时的删掉。', 'Keep only the index entries needed every time in MEMORY.md; delete outdated ones.'),
            'mcp': L('30 天没用过的 MCP 停掉，或只在用它的项目里开。', 'Turn off MCP servers unused for 30 days, or enable them only in the projects that use them.'),
            'rule': L('规则文件只留每次都要用的，细节放进别的文件，留一行指路。', 'Keep only rules needed every time in the rule file; move details to other files and leave a one-line pointer.')}

def rkey(r):
    return r['key'].split(':')[0]

def linked(r, items):
    return [i for i in items if rkey(r) in FIX_KEYS.get(i.get('kind'), ())]

def fix_short(i, d):
    k, s = i.get('kind'), int(i.get('save') or 0)
    if k == 'subagent' and s:
        return L(f'每个子代理少读 {TOK(s)}', f'{TOK(s)} fewer per subagent')
    if k == 'cache1h':
        n = ((d.get('measure') or {}).get('pred_1h') or {}).get('n')
        return L(f'少重写 {n} 次', f'{n} fewer rewrites') if n else ''
    return L(f'每次开会话少读 {TOK(s)}', f'{TOK(s)} fewer per session') if s else ''

# 查过的范围里，哪几项属于“开会话先读”（结果里写了“没查”的，写进待做）
BASE_SCOPES = ('技能', 'mcp', '内置工具', '全局', 'skill', 'built-in', 'global')   # 小写比
NOT_CHECKED = ('没查', 'not checked')
# 原因的默认说法；清单 causes 里写了就用清单的（模型按这个项目写）
def cause_text():
    return {'base': L('固定内容由几块组成：Claude Code 自带的系统说明和工具说明、规则文件、记忆、技能清单、MCP。哪一块多了都会推高。',
                      'The fixed content has several parts: Claude Code\'s own system prompt and tool descriptions, rule files, memory, the skill list and MCP. '
                      'Any part that grows pushes it up.'),
            'sub': L('只读的活（审查、查资料）用了通用类型的子代理，每个都带着全套工具说明和规则。',
                     'Read-only work (review, research) used general subagents, and each carried the full tool descriptions and rules.'),
            'memory': L('MEMORY.md 每次开会话都整份读进来，过时的索引也一直带着。', 'MEMORY.md loads in full at every session start, outdated entries included.'),
            'mcp': L('MCP 的工具说明每次都带着，用不用都占地方。', 'MCP tool descriptions load every time and take space whether used or not.'),
            'rule': L('规则文件每次开会话都整份读进来。', 'Rule files load in full at every session start.')}

def cause_of(r, pn_of, d, causes):
    k, me = rkey(r), d.get('measure') or {}
    t = causes.get(r['key']) or causes.get(k)
    if t:
        return t
    if k == 'ctx' and me.get('sessions') and me.get('requests'):
        return L(f'这 {d["days"]} 天 {me["sessions"]} 个会话发了 {TOK(me["requests"])} 条消息，平均每个会话约 {me["requests"] / me["sessions"]:.0f} 条。'
                 '一个会话里做的事越多，后面每条消息要重读的越多。',
                 f'In these {d["days"]} days, {me["sessions"]} sessions sent {TOK(me["requests"])} messages, about {me["requests"] / me["sessions"]:.0f} per session. '
                 'The more one session does, the more every later message has to reread.')
    if k == 'compact':
        n = pn_of.get('ctx')
        return (L(f'会话太长（问题 {n}）。上下文装满后，Claude Code 会自动把前面的对话压成摘要。',
                  f'Sessions are too long (problem {n}). When the context is full, Claude Code summarizes the earlier conversation.') if n
                else L('会话长到上下文装不下时，Claude Code 会自动把前面的对话压成摘要。',
                       'When a session no longer fits in the context, Claude Code summarizes the earlier conversation.'))
    if k in ('breaks', 'hit'):
        t = L('缓存有有效期。停顿超过有效期再发消息，整段对话要重新写入。',
              'The cache expires. A message sent after a pause longer than that writes the whole conversation again. ')
        f1 = (me.get('first1h') or '')[:10]
        if me.get('status_1h') == 'on' and f1:
            t += L(f'{f1[5:]} 以前缓存只保 5 分钟，离开一会儿再回来就要重写。',
                   f'Before {f1[5:]} the cache lasted only 5 minutes, so even a short break meant a rewrite.')
        return t
    return cause_text().get(k, '')

def plan_todos(probs, items, fixes, checked, d):
    """待做：清单里的项（改文件）＋用法（你来做）＋全局（你定）＋复查。返回 (待做列表, 每个问题的解决思路片段)。"""
    todos, idea, habit, recheck = [], {}, {}, None
    by_no = {}
    for pn, r in enumerate(probs, 1):
        k = rkey(r)
        fx = fixes.get(r['key']) or fixes.get(k)
        how = fx.get('how') if isinstance(fx, dict) else None
        text = fx.get('text') if isinstance(fx, dict) else fx
        seg = []
        if r['flag'] == 'fixed' or how == 'done':
            if recheck is None:
                recheck = {'kind': 'recheck', 'probs': []}
            recheck['probs'].append(pn)
            seg += [(L('已处理：', 'Done: ') + (text or L('已经改过。', 'Already changed. ')) + L('下次体检看效果，见', 'The next checkup will show the effect; see '), ), recheck]
            idea[pn] = seg
            continue
        mine = linked(r, items)
        for i in mine:
            t = by_no.get(id(i))
            if not t:
                t = by_no[id(i)] = {'kind': 'file', 'item': i, 'probs': []}
                todos.append(t)
            t['probs'].append(pn)
            sh = fix_short(i, d)
            seg += [(i.get('what', '') + (L(f'（{sh}）', f' ({sh})') if sh else '') + L('，见', '; see '),), t, (L('。', '. '),)]
        if k == 'base':
            after = (r.get('value') or 0) - sum(int(i.get('save') or 0) for i in mine if i.get('kind') in SAVE_KINDS)
            if not mine or after > (r.get('refv') or 0):
                glob = [c for c in (checked or []) if any(w in c.get('result', '').lower() for w in NOT_CHECKED)
                        and any(w in c.get('scope', '').lower() for w in BASE_SCOPES)]
                t = {'kind': 'glob', 'text': L('清理全局配置（全局规则、技能、MCP）', 'Clean up global settings (global rules, skills, MCP)'),
                     'detail': text or ''.join(L(f'{c["scope"]}：{c["result"]}。', f'{c["scope"]}: {c["result"]}. ') for c in glob), 'probs': [pn]}
                todos.append(t)
                head = L(f'改完约 {TOK(after)}，仍高于基准值。', f'About {TOK(after)} after the changes, still above the baseline. ') if mine \
                    else L('项目里没有值得删的。', 'Nothing in the project is worth deleting. ')
                seg += [(head + L('要再降，得清理全局配置，见', 'To go lower, clean up global settings; see '),), t, (L('。', '. '),)]
        elif text or fix_text().get(k):
            tx = text or fix_text()[k]
            t = habit.get(tx)
            if not t:
                act, rest_ = first_sentence(tx)   # 待做标题只留第一句动作，其余放说明
                t = habit[tx] = {'kind': 'glob' if how == 'glob' else 'use', 'text': act, 'detail': rest_.strip(), 'probs': [], 'key': k,
                                 'steps': fx.get('steps') if isinstance(fx, dict) else None}
                todos.append(t)
            t['probs'].append(pn)
            seg += [(tx + L('见', ' See '),), t, (L('。', '. '),)]
        if not seg:
            seg = [(L('暂时没有能直接做的，下次体检再看。', 'Nothing to do directly for now. Check again next time.'),)]
        idea[pn] = seg
    for i in items:
        if id(i) not in by_no:
            todos.append({'kind': 'file', 'item': i, 'probs': []})
    if recheck:
        todos.append(recheck)
    # 编号：清单里的项用清单编号，其余接着往后排
    nxt = max([int(i.get('no') or 0) for i in items] + [0]) + 1
    for t in todos:
        if t['kind'] == 'file':
            t['no'] = t['item'].get('no', '')
        else:
            t['no'], nxt = nxt, nxt + 1
    return todos, idea

def idea_html(seg):
    return ''.join(f'<a href="#todo-{E(str(x["no"]))}">{L("待做第 ", "to-do ")}{E(str(x["no"]))}{L(" 项", "")}</a>' if isinstance(x, dict) else E(x[0]) for x in seg)

def phen_of(r, d):
    """现象：写这个项目实际发生了什么（用日志数字），不写指标的定义。"""
    k, v = rkey(r), r.get('value')
    if not v:
        return ''
    if k == 'base':
        return L(f'每开一个新会话，你还没说话，AI 已经先读了 {TOK(v)} token（系统说明、工具说明、规则文件、记忆、技能清单）。'
                 '之后每发一条消息，这些都要再读一遍。',
                 f'In every new session the AI reads {TOK(v)} tokens before you say anything (system prompt, tool descriptions, rule files, memory, skill list). '
                 'Every message after that reads it all again.')
    if k == 'ctx':
        return L(f'这 {d["days"]} 天，一半的消息发出时，AI 要连带重读 {TOK(v)} token 以上的对话。会话越长，每条越贵，也越容易漏看前面的要求。',
                 f'In these {d["days"]} days, half of all messages made the AI reread {TOK(v)} tokens or more of conversation. '
                 'The longer the session, the more each message costs and the easier it is to miss earlier instructions.')
    return ''

def ana_card(r, pn, desc, cause, idea):
    sev, word, cls, _ = SEV[r['flag']]
    rows = (f'<div class="ar"><b>{L("现象", "What happens")}</b><div>' + (f'<p>{E(desc)}</p>' if desc else '') + f'<div class="vs">{bars_of(r)}</div></div></div>'
            + (f'<div class="ar"><b>{L("原因", "Why")}</b><p>{E(cause)}</p></div>' if cause else '')
            + f'<div class="ar"><b>{L("解决思路", "How to fix")}</b><p>{idea}</p></div>')
    return (f'<article class="card prob ana {cls}" id="p{pn}"><div class="t"><span class="pn">{L("问题", "Problem")} {pn}</span>'
            f'<span class="sev {sev}">{E(word)}</span><h3>{E(r["title"])}</h3></div>{rows}</article>')

# 你来执行的项：默认步骤（按问题键）；清单 fixes 里给了 steps 就用清单的。{cmd} 换成当前 Agent 清空对话的命令。
USE_STEPS = {
    'ctx': [('一件事做完，在输入框输入 {cmd} 并回车，清空对话，再开始下一件。',
             'When one task is done, type {cmd} and press Enter to clear the conversation, then start the next task.'),
            ('一件事还没做完、对话已经很长：先让 Agent 把进度写进一个文件，再输入 {cmd}，然后让它读这个文件接着做。',
             'If a task is not done but the conversation is already long: ask the agent to write its progress to a file, type {cmd}, then ask it to read the file and continue.')],
    'hit': [('离开超过 1 小时再回来，先输入 {cmd} 并回车，或关掉重开一个会话。',
             'When you come back after more than 1 hour, type {cmd} and press Enter first, or close and start a new session.'),
            ('要接着之前的活：离开前让 Agent 把进度写进文件；回来后在新会话里让它读这个文件。',
             'To pick up earlier work: before you leave, ask the agent to write its progress to a file; when you come back, ask it to read that file in a new session.')],
}
USE_STEPS['compact'] = USE_STEPS['ctx']
USE_STEPS['breaks'] = USE_STEPS['hit']
TODO_TYPE = {   # 类型：(样式类, 名称, 图标)
    'auto': ('ty-auto', ('自动执行', 'Agent does it'), 'bolt'),
    'user': ('ty-user', ('你来执行', 'You do it'), 'hand'),
    'sched': ('ty-sched', ('定时任务', 'Scheduled'), 'clock'),
}

def todo_type(t):
    if t['kind'] == 'recheck':
        return 'sched'
    if (t['kind'] == 'use' and t.get('key') in USE_STEPS) or (t['kind'] == 'file' and adv(t.get('item') or {}) == 'self'):
        return 'user'
    return 'auto'

def cmd_html(x):
    """把 /clear 这类命令标成代码样式。"""
    return re.sub(r'(?<![\w/.~])(/[a-z][a-z-]*)', r'<code>\1</code>', E(x))

def todo_html(todos, probs, d):
    """待做分三类：自动执行、你来执行（写清步骤）、定时任务（写明日期）。细节在“分析”的解决思路里。"""
    cmd = '/clear' if d['agent'] == 'claude' else '/new'
    agent = 'Claude Code' if d['agent'] == 'claude' else 'Codex'
    when = (datetime.strptime(d['generated'][:10], '%Y-%m-%d') + timedelta(days=d['days'])).date() if d.get('generated') else None
    groups = {'auto': [], 'user': [], 'sched': []}
    for t in todos:
        i = t.get('item') or {}
        ty = todo_type(t)
        g, risk, steps, note, bad = '', '', [], '', False
        if t['kind'] == 'file':
            h = i.get('what', '')
            g = gain(i, d)
            g = g if 'class="num"' in g else ''
            risk = i.get('risk') or ''
            if ty == 'user':
                steps = i.get('steps') or sentences(i.get('detail') or i.get('why') or '')
            elif adv(i) == 'bad':
                bad = True
        elif t['kind'] == 'glob':
            h = t.get('text')
            note = L('Agent 先查全局配置，列出要删的给你看，你同意再删。',
                     'The agent checks the global settings first and shows you what it would delete. It deletes only after you agree.')
        elif t['kind'] == 'use':
            h = t.get('text')
            steps = t.get('steps') or [L(*x).format(cmd=cmd) for x in USE_STEPS.get(t.get('key'), [])] or ([t['detail']] if t.get('detail') else [])
        else:
            h = L(f'{d["days"]} 天后再体检一次', f'Run the checkup again in {d["days"]} days')
            steps = [(L(f'到 {when:%Y-%m-%d} 前后，在这个项目里打开 {agent}，说“做一次 token 体检”。',
                        f'Around {when:%Y-%m-%d}, open {agent} in this project and say "run a token checkup".') if when
                      else L(f'{d["days"]} 天后，在这个项目里说“做一次 token 体检”。', f'In {d["days"]} days, say "run a token checkup" in this project.')),
                     L('新报告会对比这次的数字，看问题有没有好转。', 'The new report compares against these numbers to show whether the problems improved.')]
        sol = ''.join(f'<a href="#p{n}">{L("问题", "Problem")} {n} · {E(probs[n - 1]["title"])}</a>' for n in t['probs'])
        date = f'<span class="tdate">{ico("clock")}{when:%Y-%m-%d}</span>' if ty == 'sched' and when else ''
        groups[ty].append(
            f'<li class="todo" id="todo-{t["no"]}"><span class="tno num">{t["no"]}</span><div class="tbd">'
            f'<h4>{E(h)}{date}' + (f'<span class="tnote">{L("不建议", "Not advised")}</span>' if bad else '') + '</h4>'
            + (f'<p class="tdesc">{E(note)}</p>' if note else '')
            + (f'<ol class="steps">{"".join(f"<li><span>{cmd_html(x.strip())}</span></li>" for x in steps)}</ol>' if steps else '')
            + (f'<p class="risk">{ico("alert")}{E(risk)}</p>' if risk else '')
            + (f'<p class="tsol"><span>{L("解决", "Fixes")}</span>{sol}</p>' if sol else '')
            + '</div>' + (f'<div class="tg">{g}</div>' if g else '') + '</li>')
    out = []
    for ty in ('auto', 'user', 'sched'):
        if groups[ty]:
            cls, name, icon = TODO_TYPE[ty]
            out.append(f'<div class="card tgrp {cls}"><div class="tgh">{ico(icon)}<b>{L(*name)}</b><span class="tcnt">{L(f"{len(groups[ty])} 项", str(len(groups[ty])))}</span></div>'
                       f'<ol class="todos">{"".join(groups[ty])}</ol></div>')
    return ''.join(out)

def todo_rows(todos, d):
    """终端待做表：编号、做什么、省多少、类型，和 HTML 待做一致。"""
    out = []
    for t in sorted(todos, key=lambda t: int(t['no']) if str(t['no']).isdigit() else 999):
        i = t.get('item') or {}
        ty = L(*TODO_TYPE[todo_type(t)][1])
        if t['kind'] == 'file':
            what, g = i.get('what', ''), gain_txt(i, d)
            ty += {'bad': L('（不建议）', ' (not advised)'), 'you': L('（你定）', ' (your call)')}.get(adv(i), '')
        elif t['kind'] == 'recheck':
            what, g = L(f'{d["days"]} 天后再体检一次', f'Run the checkup again in {d["days"]} days'), '—'
        else:
            what, g = t.get('text', ''), '—'
        out.append({'no': t['no'], 'what': what, 'gain': g, 'type': ty})
    return out

def exec_nos(todos):
    """能让 Agent 执行的待做编号：自动执行一类，去掉不建议的。"""
    return [t['no'] for t in todos if todo_type(t) == 'auto' and not (t['kind'] == 'file' and adv(t.get('item') or {}) == 'bad')]

def next_lines(d):
    """终端“下一步”：只给执行的选项，编号和 HTML 待做一致。"""
    nums = d.get('exec_nos')
    if nums is None:
        return []
    if not nums:
        return [L('这次没有要我改的。你来执行的项，照报告里的步骤做。', 'Nothing for me to change this time. For the "You do it" items, follow the steps in the report.')]
    if len(nums) == 1:
        return [L(f'回 **执行 {nums[0]}**：我改第 {nums[0]} 项。改前备份，改完再出一份报告给你对比。',
                  f'Reply **apply {nums[0]}**: I change item {nums[0]}. I back up first and give you a new report to compare afterwards.')]
    j = J(map(str, nums))
    return [L(f'1. 回 **执行** 加编号，例如“执行 {nums[0]}”：我只改你点的项。改前备份，改完再出一份报告给你对比。',
              f'1. Reply **apply** plus numbers, for example "apply {nums[0]}": I change only those items. I back up first and give you a new report to compare afterwards.'),
            L(f'2. 回 **全部执行**：我改 {j}。', f'2. Reply **apply all**: I change {j}.')]

def cta():
    """下一步：回到 Agent 对话。单独一块，醒目；具体说法在终端给。"""
    nx = L('下一步', 'Next step')
    return (f'<section class="cta" aria-label="{nx}"><span class="cti">{ico("msg")}</span><div><span class="ceb">{nx}</span>'
            f'<h3>{L("回到 Agent 对话", "Go back to the agent chat")}</h3></div></section>')

TAG = {'ok': ('go', ('建议', 'Advised')), 'you': ('you', ('你定', 'Your call')), 'self': ('you', ('你来做', 'You do it')), 'bad': ('no', ('不建议', 'Not advised'))}

def acts(items, d, init=False):
    return f'<div class="card grp">{act_rows(items, d, init)}</div>'

def act_rows(items, d, init=False, solve=''):
    order = {'ok': 0, 'you': 1, 'self': 2, 'bad': 3}
    items = sorted(items, key=lambda i: (order[adv(i)], -int(i.get('add' if init else 'save') or 0)))
    out = []
    for n, i in enumerate(items, 1):
        i.setdefault('no', n)
        cls, word = TAG[adv(i)]
        word = L(*word)
        p = E(i.get('detail') or i.get('why') or '')
        risk = f'<p class="risk">{ico("alert")}{E(i["risk"])}</p>' if i.get('risk') else ''
        out.append(f'<div class="act" id="todo-{E(str(i.get("no", "")))}"><div><h4><span class="no">{L("第 ", "Item ")}{E(str(i.get("no", "")))}{L(" 项", "")}</span>{E(i.get("what", ""))}<span class="tag {cls}">{word}</span></h4>'
                   + (f'<p>{p}</p>' if p else '') + f'{risk}{solve}</div><div class="gain">{gain(i, d, init)}</div></div>')
    return ''.join(out)

def benefit(d):
    pr = d['predict']
    if not pr['n_all']:
        return ''
    base = (d.get('measure') or {}).get('base')

    def cells(e):
        c = {}
        if e['base_cut']:
            c['base'] = (f'<b class="num">{TOK(e["base_after"])}</b><span class="d">{L("少", "−")} {e["base_cut"] / base * 100:.0f}%</span>' if base and e['base_after']
                         else f'<b class="num">−{TOK(e["base_cut"])}</b><span class="d">{L("每次", "per session")}</span>')
        if e['sub_cut']:
            c['sub'] = L(f'<b>少读 <span class="num">{TOK(e["sub_cut"])}</span> token</b><span class="d">每个子代理开工时</span>',
                         f'<b><span class="num">{TOK(e["sub_cut"])}</span> fewer tokens</b><span class="d">per subagent start</span>')
        if e['n1h']:
            c['cache'] = L(f'<b>少重写 <span class="num">{e["n1h"]}</span> 次</b><span class="d">按这 {d["days"]} 天算</span>',
                           f'<b><span class="num">{e["n1h"]}</span> fewer rewrites</b><span class="d">over these {d["days"]} days</span>')
        return c
    cols = []
    if pr['n_ok'] and pr['n_ok'] < pr['n_all']:
        cols.append((L('只做“建议”', 'Only "Advised"') + f'<small>{nos(pr["no_ok"])}</small>', cells(pr['ok'])))
    cols.append((L('全部做', 'All') + f'<small>{nos(pr["no_all"])}</small>', cells(pr['all'])))
    names = [('base', L('开会话先读', 'Loaded at session start')), ('sub', L('子代理开工先读', 'Loaded at subagent start')),
             ('cache', L('缓存过期重写', 'Cache expired and rewritten'))]
    used = [(k, n) for k, n in names if any(k in c for _, c in cols)]
    if not used:
        return ''
    o = []
    for k, n in used:
        if k == 'base' and base:
            # 开会话先读：现在一根满条，每种做法一根按比例缩短的条
            o.append(f'<div class="gb"><h4>{n}</h4><div class="gr"><span>{L("现在", "Now")}</span><div class="gbar"><i class="was" style="width:100%"></i></div><b class="num">{TOK(base)}</b></div>')
            for (h, c), e in zip(cols, ([pr['ok']] if len(cols) == 2 else []) + [pr['all']]):
                lab = h.split('<small>')[0]
                if e['base_cut'] and e['base_after']:
                    w = e['base_after'] / base * 100
                    o.append(f'<div class="gr"><span>{lab}</span><div class="gbar"><i style="width:{w:.1f}%"></i></div>'
                             f'<b class="num">{TOK(e["base_after"])}<em>{L("少", "−")} {e["base_cut"] / base * 100:.0f}%</em></b></div>')
                else:
                    o.append(f'<div class="gr"><span>{lab}</span><div class="gbar"><i class="was" style="width:100%"></i></div><b class="num">{L("不变", "No change")}</b></div>')
            o.append('</div>')
        else:
            o.append(f'<div class="gb"><h4>{n}</h4><div class="gx">' + ''.join(
                f'<span><small>{h.split("<small>")[0]}</small>{c.get(k, "<b class=num>" + L("不变", "No change") + "</b>")}</span>' for h, c in cols) + '</div></div>')
    return (''.join(o) + '<p class="note">' + L(f'按过去 {d["days"]} 天的用量估算，各项相加；改完再体检一次才算数。',
                                                f'Estimated from the last {d["days"]} days of use, items added together. Only a checkup after the changes gives real numbers.') + '</p>')

def benefit_todo(d, todos, probs):
    """收益：每条消息都要重读“开会话先读”和前面的对话，所以按每条消息要重读多少来算，按待做逐项叠加。
    改文件按删掉的量算；改全局、改用法按降到基准值算（是目标，不是预测）。"""
    me = d.get('measure') or {}
    ctx, base, req = me.get('ctx_med'), me.get('base'), me.get('requests')
    if not (ctx and base and req):
        return benefit(d) if d['predict']['n_all'] else ''
    rows = {r['key']: r for r in d['rows']}
    steps, files = [], 0
    for t in todos:
        i = t.get('item') or {}
        if t['kind'] == 'file' and i.get('kind') in SAVE_KINDS and int(i.get('save') or 0):
            files += int(i['save'])
            steps.append((t['no'], i.get('what', ''), int(i['save']), False))
    for t in todos:
        if t['kind'] == 'glob' and rows.get('base', {}).get('refv'):
            c = max(0, base - files - rows['base']['refv'])
            if c:
                steps.append((t['no'], L('开会话先读降到基准值', 'session-start load down to the baseline'), c, True))
        if t['kind'] == 'use' and rows.get('ctx', {}).get('refv') and any(rkey(probs[n - 1]) == 'ctx' for n in t['probs']):
            c = max(0, ctx - sum(x[2] for x in steps) - rows['ctx']['refv'])
            if c:
                steps.append((t['no'], L('会话长度降到基准值', 'session length down to the baseline'), c, True))
    if not steps:
        return benefit(d) if d['predict']['n_all'] else ''
    steps.sort(key=lambda x: int(x[0]) if str(x[0]).isdigit() else 99)
    total = sum(x[2] for x in steps)
    top = max(steps, key=lambda x: x[2])
    d['_gain'] = (total / ctx * 100, top[0])
    A = (d.get('analysis') or {}).get('day') or {}
    used = sum(v['main'][k] for v in A.values() for k in ('cr', 'cw', 'i', 'o'))
    whole = L(f'（这 {d["days"]} 天主会话共用约 {big(used)}）', f' (main sessions used about {big(used)} in these {d["days"]} days)') if used else ''
    o = [L(f'<p class="bhead">全做到，每条消息少重读约 <b class="num">{total / ctx * 100:.0f}%</b>。'
           f'按这 {d["days"]} 天 {TOK(req)} 条消息算，约少 <b class="num">{big(total * req)}</b> token{whole}。'
           f'省得最多的是待做第 {top[0]} 项，占 {top[2] / total * 100:.0f}%。</p>',
           f'<p class="bhead">If you do everything, each message rereads about <b class="num">{total / ctx * 100:.0f}%</b> less. '
           f'Over the {TOK(req)} messages of these {d["days"]} days, that is about <b class="num">{big(total * req)}</b> fewer tokens{whole}. '
           f'To-do {top[0]} saves the most: {top[2] / total * 100:.0f}% of it.</p>'),
         f'<div class="gb"><h4>{L("每条消息要重读多少（中位数）", "Tokens reread per message (median)")}</h4><div class="gr"><span>{L("现在", "Now")}</span>'
         f'<div class="gbar"><i class="was" style="width:100%"></i></div><b class="num">{TOK(ctx)}</b></div>']
    left = ctx
    for n, (no, what, c, target) in enumerate(steps):
        left -= c
        lab = L(f'{"做" if n == 0 else "再做"}第 {no} 项', f'{"Do" if n == 0 else "Then"} item {no}')
        o.append(f'<div class="gr"><span>{E(lab)}<small>{E(what)}</small></span><div class="gbar"><i style="width:{left / ctx * 100:.1f}%"></i></div>'
                 f'<b class="num">{TOK(left)}<em>{L("少", "−")} {c / ctx * 100:.1f}%</em></b></div>')
    o.append('</div>')
    tg = [str(x[0]) for x in steps if x[3]]
    pr = d['predict']['all']
    extra = L(f'另外，每个子代理开工时少读 {TOK(pr["sub_cut"])} token，没算进上面。',
              f'Each subagent also starts with {TOK(pr["sub_cut"])} fewer tokens; that is not counted above.') if pr.get('sub_cut') else ''
    note = (L(f'第 {"、".join(tg)} 项是目标，不是预测。', f'{nos(tg).capitalize()}: target, not prediction. ') if tg else '') + L(f'只算主会话。{extra}', f'Main sessions only. {extra}')
    return ''.join(o) + f'<p class="note">{E(note)}</p>'


LATER = ('ctx', 'compact', 'hit', 'breaks', 'sub')   # 要用一段时间才看得出的项
RECHECK_DAYS = 7

def recheck_due(d):
    """改后报告的时间段里还混着改之前的会话时，返回复查日期（改前报告那天 + 7 天）；否则 None。"""
    bg = d.get('before_generated')
    if not bg or not any(r.get('before') is not None for r in d['rows']):
        return None
    b0 = datetime.strptime(bg[:10], '%Y-%m-%d').date()
    return b0 + timedelta(days=RECHECK_DAYS) if loc(d['since']).date() < b0 else None

def pend_html(d, pend, due):
    """待复查：定时任务样式，写日期、怎么复查、复查哪几项（改前的数和基准值）。"""
    agent = 'Claude Code' if d['agent'] == 'claude' else 'Codex'
    li = ''.join(f'<li><b>{E(r["okt"])}</b><span>{L("改前", "Before")} {E(r.get("before_text") or "—")}</span>'
                 + (f'<span>{E(r.get("refname") or L("基准值", "Baseline"))} {E(r["reftxt"])}</span>' if r.get('reftxt') else '<span></span>') + '</li>' for r in pend)
    steps = [L(f'{due:%Y-%m-%d} 后，在这个项目里打开 {agent}，说“token 体检复查”。', f'After {due:%Y-%m-%d}, open {agent} in this project and say "token checkup recheck".'),
             L('新报告只看改完之后的会话，给下面几项打分。', 'The new report looks only at sessions after the changes and rates the items below.')]
    return (f'<div class="card tgrp ty-sched"><div class="tgh">{ico("clock")}<b>{L("定时任务", "Scheduled")}</b>'
            f'<span class="tcnt">{L(f"{len(pend)} 项待复查", f"{len(pend)} to recheck")}</span></div>'
            f'<ol class="todos"><li class="todo"><span class="tno num">1</span><div class="tbd">'
            f'<h4>{L(f"{due:%m-%d} 后复查", f"Recheck after {due:%m-%d}")}<span class="tdate">{ico("clock")}{due:%Y-%m-%d}</span></h4>'
            f'<ol class="steps">{"".join(f"<li><span>{E(x)}</span></li>" for x in steps)}</ol>'
            f'<ul class="pend">{li}</ul></div></li></ol></div>')

def compare(d):
    """改后复查：只列变了的项。token 类写百分比，其余写差值。"""
    body = []
    for r in d['rows']:
        b, v = r.get('before'), r.get('value')
        if r['key'] in d.get('_pend', ()) or b is None or v is None or abs(v - b) < max(abs(b) * 0.01, 0.5):
            continue
        lo = L('少', '−') if v < b else L('多', '+')
        if r['key'] in ('base', 'ctx', 'memory') and b:
            ch = f'{lo} {abs(v - b) / b * 100:.0f}%'
        elif r['unit'] == '%':
            ch = L(f'{lo} {abs(v - b):.1f} 个百分点', f'{lo}{abs(v - b):.1f} points')
        else:
            ch = L(f'{lo} {abs(v - b):,.0f}' + (' 次' if r['key'] == 'breaks' else ''), f'{lo}{abs(v - b):,.0f}' + (' times' if r['key'] == 'breaks' else ''))
        good = (v < b) != (r['key'] == 'hit')
        body.append(f'<tr><td>{E(r["okt"])}</td><td class="num">{E(r.get("before_text") or "")}</td><td class="num"><b>{E(r["text"])}</b></td>'
                    f'<td class="num {"t-ok" if good else "t-bad"}">{E(ch)}</td></tr>')
    if not body:
        return '<p>' + L('主要数字都还没变：改动要新开会话后才看得出。', 'The main numbers have not changed yet. Changes show only in new sessions.') + '</p>'
    return (f'<div class="tw"><table class="tb"><thead><tr><th>{L("项目", "Item")}</th><th>{L("改前", "Before")}</th><th>{L("现在", "Now")}</th>'
            f'<th>{L("变化", "Change")}</th></tr></thead><tbody>'
            + ''.join(body) + '</tbody></table></div>'
            f'<p class="note">{L("改前那份报告出于 ", "The before report was made on ")}{E(d.get("before_generated") or "")}{L("。", ".")}</p>')

def score_html(d):
    """体检分卡片：放在前言和分页之间，体检、复查、只看数据都有。没有会话日志就不出。"""
    sc, sb = d.get('score'), d.get('score_before')
    if not sc:
        return ''
    SN = L('体检分', 'Score')
    if sc['n'] < SCORE_MIN:
        b = L(f'改前 {sb["v"]} 分 {grade(sb["v"])[2]} {grade(sb["v"])[1]}。', f'Before: {sb["v"]} {grade(sb["v"])[2]} {grade(sb["v"])[1]}. ') if sb else ''
        why = L('改后新开的会话', 'Sessions started after the changes have') if sb else L('这段时间', 'This period has')
        tot = (d.get('measure') or {}).get('requests') or 0
        more = (L(f'这段时间共 {TOK(tot)} 条消息，其余的来自改动前就开着的会话：它们还带着改前的内容，不算。',
                  f'This period has {TOK(tot)} messages in total. The rest come from sessions opened before the changes; they still carry the old content, so they are not counted. ')
                if sb and tot > sc['n'] else '')
        return (f'<section class="card score gn" aria-label="{SN}"><div class="sc-num"><small>{SN}</small><b class="sc-none">{L("暂无", "N/A")}</b></div>'
                f'<div class="sc-body"><p class="sc-head"><span>{E(b)}'
                + L(f'{why}只有 {sc["n"]} 条消息，还打不了分（至少 {SCORE_MIN} 条）。', f'{why} only {sc["n"]} messages, too few to score (at least {SCORE_MIN} needed).')
                + f'</span></p><p class="note">{E(more)}'
                + (L('新开几个会话、用几天后再复查。', 'Start a few new sessions, use them for a few days, then recheck.') if sb else L('多用几天再看。', 'Use it for a few more days, then look again.'))
                + '</p></div></section>')
    v, g = sc['v'], grade(sc['v'])
    over = 100 - v
    mean = L('没有超出基准值。', 'Nothing above the baseline.') if not over else L(f'每 100 个 token 里，约 {over} 个超出基准值。', f'About {over} of every 100 tokens are above the baseline.')
    segs = ((0, 50, 'g4'), (50, 65, 'g3'), (65, 80, 'g2'), (80, 95, 'g1'), (95, 100, 'g0'))
    scale = ('<div class="sc-scale" aria-hidden="true"><div class="sc-bar">'
             + ''.join(f'<i class="{c}" style="flex-basis:{b - a}%"></i>' for a, b, c in segs)
             + f'</div><span class="sc-mark" style="left:{min(max(v, 1), 99)}%"></span>'
             + ''.join(f'<em style="left:{t}%">{t}</em>' for t in (50, 65, 80, 95)) + '</div>')
    def ded(name, k, how):
        pts = sc[k]
        pt = lambda x: L('不扣分', 'no loss') if not x else L(f'−{x} 分', f'−{x}')
        was = L(f'改前 {pt(sb[k])} · ', f'before {pt(sb[k])} · ') if sb else ''
        return (f'<li><span>{E(name)}</span><b class="num">{pt(pts)}</b>'
                f'<small>{E(was + how)}</small></li>')
    why = ('<ul class="sc-why">' + ded(L('开会话先读太多', 'Too much at session start'), 'base', L('体检能直接改', 'the checkup can fix this'))
           + ded(L('会话太长', 'Sessions too long'), 'ctx', L('要改用法', 'needs a change in how you work')) + '</ul>')
    cmp_ = ''
    if sb:
        dv, gb = v - sb['v'], grade(sb['v'])
        ch = L('没变', 'no change') if not dv else L(f'{"⬆️ 多" if dv > 0 else "⬇️ 少"} {abs(dv)} 分', f'{"⬆️ +" if dv > 0 else "⬇️ −"}{abs(dv)} points')
        cmp_ = (f'<p class="sc-cmp">{L("改前", "Before")} <b class="num">{sb["v"]}</b> {gb[2]} {E(gb[1])} → {L("现在", "now")} <b class="num">{v}</b> {g[2]} {E(g[1])}'
                f'<span class="{"t-ok" if dv > 0 else "t-bad" if dv < 0 else "muted"}">{L("（", " (")}{ch}{L("）", ")")}</span></p>')
    rb, rc = sc['ref']
    note = (L(f'体检分 = 100 − 超出基准值的 token 占比。每条消息只算超出的部分：开会话先读超出 {TOK(rb)}，或整条超出 {TOK(rc)}，取多的那个。',
              f'Score = 100 − the share of tokens above the baseline. Each message counts only the part above it: the session-start load above {TOK(rb)}, '
              f'or the whole message above {TOK(rc)}, whichever is larger. ')
            + (L(f'只算改后新开的会话，共 {TOK(sc["n"])} 条消息。', f'Only sessions started after the changes: {TOK(sc["n"])} messages.') if sb
               else L(f'按这 {d["days"]} 天 {TOK(sc["n"])} 条消息算。', f'Based on {TOK(sc["n"])} messages over {d["days"]} days.')))
    if sc['n'] < SCORE_FEW:
        note += L('消息少于 300 条，分数只当参考。', ' Fewer than 300 messages, so use the score only as a rough guide.')
    return (f'<section class="card score {g[3]}" aria-label="{SN}"><div class="sc-num"><small>{SN}</small><b class="num">{v}</b><span>/ 100</span></div>'
            f'<div class="sc-body"><p class="sc-head"><span class="sc-badge">{g[2]} {E(g[1])}</span><span>{E(mean)}</span></p>'
            f'{cmp_}{scale}{why}' + ('' if d.get('mode') == 'data' else f'<p class="sc-adv">{E(score_advice(sc))}</p>')   # 只看数据不给建议
            + f'<p class="note">{E(note)}</p></div></section>')

def stats_sec(d, sec):
    """“Token 花在哪”：每条消息要重读的 = 开头 + 前面聊过的；token 构成。"""
    me, A = d.get('measure') or {}, d.get('analysis')
    base, ctx = me.get('base'), me.get('ctx_med')
    if not base or not ctx:
        return ''
    s = sec(L('Token 花在哪', 'Where the tokens go'))
    hist = ctx - base
    pb = min(base / ctx * 100, 100)
    leg = f'<span><i class="dot" style="background:var(--c-base)"></i>{L("开会话固定先读", "Fixed load at session start")} <b class="num">{TOK(base)}</b>{L("（", " (")}{pb:.0f}%{L("）", ")")}</span>'
    bar = f'<div style="flex-basis:{pb:.2f}%;background:var(--c-base)"></div>'
    if hist > 0:
        leg += f'<span><i class="dot" style="background:var(--c-hist)"></i>{L("这次会话前面聊过的", "Earlier conversation in the session")} <b class="num">{TOK(hist)}</b>{L("（", " (")}{100 - pb:.0f}%{L("）", ")")}</span>'
        bar += f'<div style="flex-basis:{100 - pb:.2f}%;background:var(--c-hist)"></div>'
    s += ('<div class="card panel"><div class="ph"><h3>' + E(L(f'每发一条消息，AI 要重读 {TOK(ctx)} token', f'Each message makes the AI reread {TOK(ctx)} tokens')) + '</h3>'
          '<span class="muted">' + L(f'这 {d["days"]} 天的中位数', f'median over {d["days"]} days') + '</span></div>'
          f'<div class="stack">{bar}</div><div class="cmpleg">{leg}</div>'
          '</div>')
    if A:
        t = {k: sum(v['main'][k] + v['sub'][k] for v in A['day'].values()) for k in KINDS}
        tot = sum(t.values())
        if tot:
            r, w, o = t['cr'] / tot * 100, (t['cw'] + t['i']) / tot * 100, t['o'] / tot * 100
            s += ('<div class="card panel"><div class="ph"><h3>' + E(L(f'这 {d["days"]} 天的 token，{r:.0f}% 是在“重读”', f'{r:.0f}% of the tokens in these {d["days"]} days were rereads')) + '</h3></div>'
                  f'<div class="stack"><div style="flex-basis:{r:.2f}%;background:var(--c-read)"></div><div style="flex-basis:{max(w, 1):.2f}%;background:var(--c-write)"></div>'
                  f'<div style="flex-basis:{max(o, 1):.2f}%;background:var(--c-out)"></div></div>'
                  f'<div class="cmpleg"><span><i class="dot" style="background:var(--c-read)"></i>{L("重读之前的内容", "Rereading earlier content")} <b class="num">{r:.1f}%</b></span>'
                  f'<span><i class="dot" style="background:var(--c-write)"></i>{L("新内容第一次写入", "New content written for the first time")} <b class="num">{w:.1f}%</b></span>'
                  f'<span><i class="dot" style="background:var(--c-out)"></i>{L("AI 写出来的", "Written by the AI")} <b class="num">{o:.1f}%</b></span></div>'
                  '</div>')
    return s + '</section>'


def tab1_check(d):
    sec = Sec()
    rows, plan = d['rows'], d.get('plan') or {}
    items, notes = plan.get('items', []), plan.get('notes') or {}
    before = any(r.get('before') is not None for r in rows)
    cards = sorted([r for r in rows if r['flag'] in CARD], key=lambda r: SEV[r['flag']][3])
    rest = [r for r in rows if r['flag'] not in CARD]
    if not cards:   # 都正常：几项主要的照样画卡
        cards = [r for r in rest if r['key'] in ('base', 'ctx', 'compact', 'hit') and r['value'] is not None]
        rest = [r for r in rest if r not in cards]
    due = recheck_due(d) if before else None
    pend = []
    if due:
        pend = [r for r in cards + rest if r['key'] in LATER and r.get('before') is not None]
        cards = [r for r in cards if r not in pend]
        rest = [r for r in rest if r not in pend]
        d['_pend'] = [r['key'] for r in pend]
        d['_due'] = due.isoformat()
    if before:
        b = next((r for r in rows if r['key'] == 'base'), {})
        if b.get('before') and b.get('value'):
            ch = (1 - b['value'] / b['before']) * 100
            text = L(f'改后复查：每次开会话先读 {TOK(b["before"])} → <b class="num">{TOK(b["value"])}</b> token',
                     f'Recheck: session-start load {TOK(b["before"])} → <b class="num">{TOK(b["value"])}</b> tokens') + (
                L('（不变）。改动要新开会话后才看得出。', ' (no change). Changes show only in new sessions. ') if abs(ch) < 0.5
                else L(f'（{"少" if ch > 0 else "多"} <b class="num">{abs(ch):.0f}%</b>）。', f' ({"−" if ch > 0 else "+"}<b class="num">{abs(ch):.0f}%</b>). '))
        else:
            text = L('改后复查。', 'Recheck. ')
        if pend:
            text += L(f'另有 {len(pend)} 项要用一段时间才看得出，<b>{due:%m-%d}</b> 后复查。',
                      f'{len(pend)} more items need some time to show; recheck after <b>{due:%m-%d}</b>.')
    S = ['']
    S.append(stats_sec(d, sec))
    fixes, causes = plan.get('fixes') or {}, plan.get('causes') or {}
    probs = [] if before else [r for r in cards if r['flag'] in BAD + ('na', 'fixed')]
    pn_of = {rkey(r): n for n, r in enumerate(probs, 1)}
    todos, idea = plan_todos(probs, items, fixes, plan.get('checked'), d) if probs or items else ([], {})
    if before:
        S.append(sec(L('改前改后', 'Before and after')) + f'<div class="card panel">{compare(d)}</div></section>')
    s = sec(L('分析', 'Analysis')) if probs else sec(L('检查结果', 'Check results'))
    s += ''.join(ana_card(r, pn_of[rkey(r)], notes.get(r['key']) or phen_of(r, d) or r['desc'], cause_of(r, pn_of, d, causes), idea_html(idea[pn_of[rkey(r)]]))
                 if r in probs else card(r, notes.get(r['key'])) for r in cards) + oklist(rest, plan.get('checked')) + '</section>'
    S.append(s)
    if pend:
        S.append(sec(L('待复查', 'To recheck')) + pend_html(d, pend, due) + '</section>')
    elif before:
        pass
    elif todos:
        S.append(sec(L('待做', 'To-do')) + todo_html(todos, probs, d) + '</section>')
        bt = benefit_todo(d, todos, probs)
        gain_ = d.pop('_gain', None)
        if bt:
            S.append(sec(L('收益', 'Savings'))
                     + f'<div class="card result">{bt}</div></section>')
        nums = exec_nos(todos)
        d['exec_nos'] = nums
        d['todo_rows'] = todo_rows(todos, d)
        if nums:
            S.append(cta())
    else:
        S.append(sec(L('下一步', 'Next step')) + '<div class="card panel"><p>'
                 + L('这次不用改。建议 <b>30 天后</b>再体检一次。加了新的 MCP、技能或规则后，也可以马上体检。',
                     'Nothing to change this time. Run the checkup again in <b>30 days</b>, or right after you add a new MCP server, skill or rule.')
                 + '</p></div></section>')
    if not before:
        if probs:
            text = L(f'找到 <b class="num">{len(probs)}</b> 个问题，列了 <b class="num">{len(todos)}</b> 项待做。',
                     f'Found <b class="num">{len(probs)}</b> {"problem" if len(probs) == 1 else "problems"} and listed <b class="num">{len(todos)}</b> {"to-do" if len(todos) == 1 else "to-dos"}. ')
            if todos and gain_:
                text += L(f'全做到，每条消息少重读约 <b class="num">{gain_[0]:.0f}%</b>，省得最多的是待做第 {gain_[1]} 项。',
                          f'If you do everything, each message rereads about <b class="num">{gain_[0]:.0f}%</b> less; to-do {gain_[1]} saves the most.')
        else:
            text = L(f'查了 {len(rows)} 项，都正常，<b>这次不用改</b>。', f'Checked {len(rows)} items. All normal: <b>nothing to change this time</b>.')
    d['_intro'] = intro(d, 'recheck' if before else 'check', text)
    return ''.join(S)

def tab1_init(d):
    sec = Sec()
    plan, me = d.get('plan') or {}, d.get('measure') or {}
    items = plan.get('items', [])
    drafts = plan.get('drafts') or []
    add = init_add(plan)
    est = plan.get('estimate')
    src = ''
    if not est and me.get('base'):
        est, src = me['base'] + add, L(f'现在实测 {TOK(me["base"])}，加上新写的约 {TOK(add)}。', f'Measured now: {TOK(me["base"])}, plus about {TOK(add)} for the new text. ')
    elif not est and d['agent'] == 'claude':
        est, src = 18006 + add, L(f'空配置实测 18,006，加上新写的约 {TOK(add)}。', f'Measured with an empty setup: 18,006, plus about {TOK(add)} for the new text. ')
    flag = None if not est else 'great' if est < 15000 else tier(est, 30000)
    names = J(x.get('name', '') for x in drafts) or L('规则文件', 'the rule file')
    text = L(f'起草了 {E(names)}，约 <b class="num">{TOK(add)}</b> token。', f'Drafted {E(names)}, about <b class="num">{TOK(add)}</b> tokens. ')
    if est:
        text += L(f'写完后，每次开会话预计先读约 <b class="num">{TOK(est)}</b> token，{L(*BASE_WORD[flag])}。',
                  f'After writing, each session should start with about <b class="num">{TOK(est)}</b> tokens, {L(*BASE_WORD[flag])}.')
    S, d['_intro'] = [''], intro(d, 'init', text)
    s = sec(L('这次做什么', 'What this does')) + (acts(items, d, init=True) if items else '')
    for x in drafts:
        s += (f'<div class="card panel"><div class="ph"><h3>{E(x.get("name", ""))}{L(" 草稿", " draft")}</h3>'
              + (f'<span class="muted">{L("约", "about")} {TOK(draft_tok(x))} token</span>' if draft_tok(x) else '') + f'</div><pre class="draft">{E(x.get("text", ""))}</pre></div>')
    if plan.get('left_out'):
        s += f'<div class="card panel"><h3 class="h3">{L("没写进去的", "Left out")}</h3><ul class="dots">' + ''.join(f'<li>{E(t)}</li>' for t in plan['left_out']) + '</ul></div>'
    S.append(s + '</section>')
    if est:
        r = row('est', L('开会话先读（预计）', 'Loaded at session start (estimate)'), L('开会话先读（预计）', 'Loaded at session start (estimate)'), est,
                L(f'约 {TOK(est)}', f'about {TOK(est)}'), src + L('用一两周后再体检，看实际数。', 'Run a checkup after a week or two to see the real number.'), flag,
                30000, '≤ 30,000', L('基准值', 'Baseline'), now=L('预计', 'Estimate'))
        S.append(sec(L('写完后，开会话先读多少', 'Session-start load after writing')) + card(r) + '</section>')
    S.append(cta())
    return ''.join(S)

# ---------- 数据分析页 ----------

def nice(mx):
    """纵轴：刻度和单位。"""
    if LANG == 'en':
        unit, u = ('B', 1e9) if mx >= 1e9 else ('M', 1e6) if mx >= 1e6 else ('K', 1e3) if mx >= 1e3 else ('', 1)
    else:
        unit, u = ('亿', 1e8) if mx >= 1e8 else ('万', 1e4) if mx >= 1e4 else ('', 1)
    if mx <= 0:
        return 1, [0], unit, u
    raw = mx / 4
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    top = step * math.ceil(mx / step)
    return top, [top - k * step for k in range(int(round(top / step)) + 1)], unit, u

def chart(items, title, note, mark=None, every=7, sub=True):
    mx = max((T(v['main']) + T(v['sub']) for _, v in items), default=0)
    top, ticks, unit, u = nice(mx)
    o = [f'<div class="card panel"><div class="ph"><h3>{E(title)}</h3><span class="muted">{L("单位：", "Unit: ")}{unit} {L("token", "tokens")}</span></div><div class="cols">'
         '<div class="yax">' + ''.join(f'<span>{t / u:g}</span>' for t in ticks) + '</div><div class="plot">']
    for n, (k, v) in enumerate(items):
        mm, ss = T(v['main']), T(v['sub'])
        mk = ' mk' if k == mark else ''
        tip = L(f'{k}：主会话 {big(mm)}' + (f'，子代理 {big(ss)}' if sub else ''), f'{k}: main {big(mm)}' + (f', subagents {big(ss)}' if sub else ''))
        o.append(f'<div class="col{mk}" title="{E(tip)}"><i class="s" style="height:{ss / top * 100:.1f}%"></i><i class="m" style="height:{mm / top * 100:.1f}%"></i>'
                 + (f'<em>{E(k)}</em>' if n % every == 0 else '') + (f'<u>{L("开 1 小时缓存", "1-hour cache on")}</u>' if mk else '') + '</div>')
    o.append(f'</div></div><div class="leg"><span><i class="dot" style="background:var(--primary)"></i>{L("主会话", "Main sessions")}</span>'
             + (f'<span><i class="dot" style="background:var(--c-out)"></i>{L("子代理", "Subagents")}</span>' if sub else '') + f'</div><p class="note">{E(note)}</p></div>')
    return ''.join(o)

def tab2(d):
    A = d.get('analysis')
    if not A or not any(v['main']['req'] + v['sub']['req'] for v in A['day'].values()):
        return (f'<div class="card empty">{ico("chart")}<h3>{L("还没有数据", "No data yet")}</h3><p>'
                + L('这个时间段里没有会话日志。用一两周后再体检，这里会显示按天、按小时、模型和子代理的用量。',
                    'There are no session logs in this period. After a week or two of use, this page shows usage by day, hour, model and subagent.')
                + '</p></div>')
    days, hours, models, at = A['day'], A['hour'], A['model'], A['atype']
    claude = d['agent'] == 'claude'
    tot = sum(T(v['main']) + T(v['sub']) for v in days.values())
    req = sum(v['main']['req'] + v['sub']['req'] for v in days.values())
    nsub = sum(v['n'] for v in at.values())
    nd = len(days)
    o = ['<div class="kpis k3">' if claude else '<div class="kpis">']
    k4 = [(big(tot), L(f'{d["days"]} 天共读写 token', f'tokens read and written in {d["days"]} days')), (f'{req:,}', L('条请求', 'requests'))]
    k4 += ([(str(sum(1 for m in models.values() if T(m['main']) + T(m['sub']))), L('个模型', 'models'))] if claude
           else [(str(sum(v['sess'] for v in days.values())), L('个会话·天', 'session-days')), (str(sum(1 for v in days.values() if v['main']['req'])), L('个活跃日', 'active days'))])
    o += [f'<div class="card kpi"><b class="num">{v}</b><span>{E(l)}</span></div>' for v, l in k4]
    o.append('</div>')
    # A 按天
    items = [(k[5:], v) for k, v in days.items()]
    topd = max(items, key=lambda kv: T(kv[1]['main']) + T(kv[1]['sub']))
    me = d.get('measure') or {}
    mark = loc(me['first1h']).date().isoformat()[5:] if me.get('status_1h') == 'on' and me.get('first1h') else None
    every = 1 if nd <= 10 else 3 if nd <= 21 else 7
    o.append(f'<section class="an"><div class="ch"><div><h2>{L("按天", "By day")}</h2></div></div>')
    o.append(chart(items, L('每天用了多少', 'Usage per day'),
                   L(f'最多的一天 {topd[0]}，{big(T(topd[1]["main"]) + T(topd[1]["sub"]))}；平均每天 {big(tot / d["days"])}。',
                     f'Busiest day {topd[0]}: {big(T(topd[1]["main"]) + T(topd[1]["sub"]))}. Daily average: {big(tot / d["days"])}.'), mark, every, claude))
    act = [(k, v) for k, v in days.items() if v['main']['req'] + v['sub']['req']]
    o.append(f'<details class="card dt"><summary>{L(f"每天明细（{len(act)} 个活跃日）", f"Daily details ({len(act)} active days)")}{chev()}</summary>'
             f'<div class="tw"><table class="tb"><thead><tr><th>{L("日期", "Date")}</th><th>{L("会话", "Sessions")}</th>' + (f'<th>{L("子代理", "Subagents")}</th>' if claude else '')
             + f'<th>{L("请求", "Requests")}</th><th>{L("token", "Tokens")}</th>' + (f'<th>{L("子代理占", "Subagent share")}</th>' if claude else '') + '</tr></thead><tbody>')
    for k, v in act:
        t = T(v['main']) + T(v['sub'])
        o.append(f'<tr><td>{k[5:]}</td><td class="num">{v["sess"]}</td>' + (f'<td class="num">{v["agents"]}</td>' if claude else '')
                 + f'<td class="num">{v["main"]["req"] + v["sub"]["req"]:,}</td><td class="num">{big(t)}</td>'
                 + (f'<td class="num">{pct(T(v["sub"]), t)}</td>' if claude else '') + '</tr>')
    o.append('</tbody></table></div></details></section>')
    # B 按小时
    hitems = [(L(f'{h} 点', f'{h}:00'), hours[h]) for h in range(24)]
    th = max(hitems, key=lambda kv: T(kv[1]['main']) + T(kv[1]['sub']))
    zero = [h for h in range(24) if T(hours[h]['main']) + T(hours[h]['sub']) == 0]
    run, best = [], []
    for h in range(24):
        run = run + [h] if h in zero else []
        best = run if len(run) > len(best) else best
    quiet = L(f'{best[0]} 点到 {best[-1]} 点没有使用。', f'No use from {best[0]}:00 to {best[-1]}:00.') if len(best) >= 2 else ''
    off = loc(d['to']).strftime('%z')
    o.append(f'<section class="an"><div class="ch"><div><h2>{L("按小时", "By hour")}</h2></div></div>')
    o.append(chart(hitems, L('一天里哪几个小时用得多', 'Busiest hours of the day'),
                   L(f'最忙的是 {th[0]}，{big(T(th[1]["main"]) + T(th[1]["sub"]))}。{quiet}', f'Busiest hour {th[0]}: {big(T(th[1]["main"]) + T(th[1]["sub"]))}. {quiet}'),
                   None, 3, claude) + '</section>')
    if claude and models:
        # C 模型
        ms = sorted(models.items(), key=lambda kv: -(T(kv[1]['main']) + T(kv[1]['sub'])))
        ms = [(k, v) for k, v in ms if T(v['main']) + T(v['sub'])]
        o.append(f'<section class="an"><div class="ch"><div><h2>{L("用了哪些模型", "Models used")}</h2></div></div><div class="card panel"><div class="tw"><table class="tb">'
                 f'<thead><tr><th>{L("模型", "Model")}</th><th>{L("主会话请求", "Main requests")}</th><th>{L("子代理请求", "Subagent requests")}</th>'
                 f'<th>{L("token", "Tokens")}</th><th>{L("占比", "Share")}</th></tr></thead><tbody>')
        for k, v in ms:
            t = T(v['main']) + T(v['sub'])
            o.append(f'<tr><td>{E(k.replace("claude-", ""))}</td><td class="num">{v["main"]["req"]:,}</td><td class="num">{v["sub"]["req"]:,}</td><td class="num">{big(t)}</td>'
                     f'<td><div class="cell-bar"><i style="width:{max(t / tot * 100, 0.8):.1f}%"></i><b class="num">{pct(t, tot)}</b></div></td></tr>')
        mm = max(ms, key=lambda kv: T(kv[1]['main']))[0].replace('claude-', '')
        sm = max(ms, key=lambda kv: T(kv[1]['sub']))
        note = L(f'主会话主要用 {mm}' + (f'；子代理主要用 {sm[0].replace("claude-", "")}。' if T(sm[1]['sub']) else '。'),
                 f'Main sessions mostly use {mm}' + (f'; subagents mostly use {sm[0].replace("claude-", "")}.' if T(sm[1]['sub']) else '.'))
        o.append(f'</tbody></table></div><p class="note">{E(note)}</p></div></section>')
        # D 子代理
        o.append(f'<section class="an"><div class="ch"><div><h2>{L("开了多少子代理", "Subagents started")}</h2></div></div><div class="card panel">')
        if at:
            o.append(f'<div class="tw"><table class="tb"><thead><tr><th>{L("类型", "Type")}</th><th>{L("个数", "Count")}</th><th>{L("请求", "Requests")}</th>'
                     f'<th>{L("token", "Tokens")}</th><th>{L("开工先读（中位）", "Start load (median)")}</th></tr></thead><tbody>')
            for k, v in sorted(at.items(), key=lambda kv: -kv[1]['n']):
                o.append(f'<tr><td>{E(k)}</td><td class="num">{v["n"]}</td><td class="num">{v["req"]:,}</td><td class="num">{big(T(v))}</td><td class="num">{v["first"]:,}</td></tr>')
            o.append(f'<tr class="sum"><td>{L("合计", "Total")}</td><td class="num">{nsub}</td><td class="num">{sum(v["req"] for v in at.values()):,}</td>'
                     f'<td class="num">{big(sum(T(v) for v in at.values()))}</td><td></td></tr></tbody></table></div>')
            busy = max(days.items(), key=lambda kv: kv[1]['agents'])
            o.append('<p class="note">' + L(f'平均每天开 {nsub / d["days"]:.0f} 个，最多的一天 {busy[0][5:]} 开了 {busy[1]["agents"]} 个。',
                                            f'About {nsub / d["days"]:.0f} per day on average; the busiest day, {busy[0][5:]}, started {busy[1]["agents"]}.') + '</p>')
        else:
            o.append('<p>' + L('这段时间没有开子代理。', 'No subagents were started in this period.') + '</p>')
        o.append('</div></section>')
    # E token 分几种
    agg = lambda sel: {x: sum(b[x] for b in sel) for x in ('req',) + KINDS}
    R = [(L('主会话', 'Main sessions'), agg([v['main'] for v in days.values()]))]
    if claude:
        R.append((L('子代理', 'Subagents'), agg([v['sub'] for v in days.values()])))
        R += [(k.replace('claude-', ''), agg([v['main'], v['sub']])) for k, v in sorted(models.items(), key=lambda kv: -(T(kv[1]['main']) + T(kv[1]['sub'])))
              if T(v['main']) + T(v['sub']) > 1e6]
    o.append(f'<section class="an"><div class="ch"><div><h2>{L("token 分几种", "Token types")}</h2></div></div>'
             f'<div class="card panel"><div class="tw"><table class="tb"><thead><tr><th>{L("谁", "Who")}</th><th>{L("重读", "Reread")}</th><th>{L("首次写入", "First write")}</th>'
             f'<th>{L("没走缓存", "Uncached")}</th><th>{L("AI 写出", "AI output")}</th><th>{L("合计", "Total")}</th></tr></thead><tbody>')
    for n, (k, r) in enumerate(R):
        o.append(('<tr class="grp">' if n == 2 else '<tr>') + f'<td>{E(k)}</td>' + ''.join(f'<td class="num">{big(r[x])}</td>' for x in KINDS)
                 + f'<td class="num"><b>{big(T(r))}</b></td></tr>')
    note = (L('上两行按“谁在用”分，加起来是全部；下几行按模型分，用得很少的模型没列。',
              'The top two rows split by who used the tokens and add up to the total. The rows below split by model; rarely used models are left out.') if claude
            else L('Codex 日志里没有写缓存；子代理、模型分不出来。', 'Codex logs have no cache writes, and cannot split by subagent or model.'))
    o.append(f'</tbody></table></div><p class="note">{note}</p></div></section>')
    return ''.join(o)


def page(d, mode):
    me = d.get('measure') or {}
    head = f'<div class="meta"><span class="who"><span class="logo">{LOGO_SVG}</span>{wordmark()}</span><span class="sep"></span>{subject(d, mode)}</div>'
    if mode == 'data':
        body = head + intro(d, 'data') + score_html(d) + f'<div class="tp2 show">{tab2(d)}</div>'

    else:
        small = {'init': L('这次要写的文件', 'Files to write'),
                 'check': L('分析、待做、收益', 'Analysis, to-dos, savings') if any(r['flag'] in BAD for r in d['rows']) else L('检查结果', 'Check results')}[mode]
        if any(r.get('before') is not None for r in d['rows']):
            small = L('改前改后', 'Before and after')
        t1 = tab1_init(d) if mode == 'init' else tab1_check(d)
        T1, T2 = L('体检结论', 'Checkup'), L('数据分析', 'Usage data')
        go = f'<em class="go"><i class="on">{L("正在看", "Viewing")}</i><i class="off">{L("点击查看", "Open")}{ico("arrow")}</i></em>'
        body = (head + d.pop('_intro', '') + (score_html(d) if mode != 'init' else '')
                + f'<input type="radio" name="tab" id="t1" checked aria-label="{T1}"><input type="radio" name="tab" id="t2" aria-label="{T2}">'
                f'<div class="tabs"><label for="t1">{ico("clip")}<span><b>{T1}</b><small>{E(small)}</small></span>{go}</label>'
                f'<label for="t2">{ico("chart")}<span><b>{T2}</b><small>{L("按天、小时、模型、子代理的用量", "Usage by day, hour, model and subagent")}</small></span>{go}</label></div>'
                f'<div class="tp1">{t1}</div><div class="tp2">{tab2(d)}</div>')
    title = (L('Token 体检', 'Token Checkup') if mode != 'data' else L('用量数据', 'Usage data')) + f' · {d["project"]}'
    return (f'<!doctype html><html lang="{L("zh-CN", "en")}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{E(title)}</title><link rel="icon" href="{FAVICON}"><style>{CSS}</style></head><body>{ICONS}<div class="wrap">{body}'
            f'<footer><span>{L("Token 体检 · Context Rx（上下文体检）", "Token Checkup · Context Rx")} {VERSION} · {L("离线", "offline")}</span>'
            f'<span>{E(d["generated"])}</span></footer></div></body></html>')

FAVICON = 'data:image/svg+xml,' + quote(LOGO_SVG.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ', 1))

CSS = """
:root{--bg:#F1F5F9;--card:#FFFFFF;--line:#E2E8F0;--line-2:#CBD5E1;--text:#0F172A;--text-2:#475569;--text-3:#64748B;
--primary:#2563EB;--primary-soft:#DBEAFE;--primary-ink:#1E40AF;--bad:#DC2626;--bad-soft:#FEE2E2;--bad-ink:#991B1B;
--warn:#D97706;--warn-soft:#FEF3C7;--warn-ink:#92400E;--ok:#16A34A;--ok-soft:#DCFCE7;--ok-ink:#166534;--none:#94A3B8;--none-soft:#F1F5F9;
--c-read:#2563EB;--c-write:#64748B;--c-out:#0D9488;--c-base:#1E40AF;--c-hist:#93C5FD;--shadow:0 1px 2px rgba(15,23,42,.04),0 1px 3px rgba(15,23,42,.06);--radius:14px}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0B1120;--card:#111827;--line:#1F2937;--line-2:#334155;--text:#F1F5F9;--text-2:#CBD5E1;--text-3:#94A3B8;
--primary:#60A5FA;--primary-soft:#172554;--primary-ink:#BFDBFE;--bad:#F87171;--bad-soft:#3B1414;--bad-ink:#FECACA;--warn:#FBBF24;--warn-soft:#3A2A0A;--warn-ink:#FDE68A;
--ok:#4ADE80;--ok-soft:#0F2E1C;--ok-ink:#BBF7D0;--none:#64748B;--none-soft:#1E293B;--c-read:#60A5FA;--c-write:#64748B;--c-out:#2DD4BF;--c-base:#BFDBFE;--c-hist:#2563EB;--shadow:none}}
:root[data-theme="dark"]{--bg:#0B1120;--card:#111827;--line:#1F2937;--line-2:#334155;--text:#F1F5F9;--text-2:#CBD5E1;--text-3:#94A3B8;
--primary:#60A5FA;--primary-soft:#172554;--primary-ink:#BFDBFE;--bad:#F87171;--bad-soft:#3B1414;--bad-ink:#FECACA;--warn:#FBBF24;--warn-soft:#3A2A0A;--warn-ink:#FDE68A;
--ok:#4ADE80;--ok-soft:#0F2E1C;--ok-ink:#BBF7D0;--none:#64748B;--none-soft:#1E293B;--c-read:#60A5FA;--c-write:#64748B;--c-out:#2DD4BF;--c-base:#BFDBFE;--c-hist:#2563EB;--shadow:none}
*{box-sizing:border-box;margin:0;padding:0}
html{-webkit-text-size-adjust:100%}
body{background:var(--bg);color:var(--text);font:15px/1.65 -apple-system,BlinkMacSystemFont,"SF Pro Text","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;-webkit-font-smoothing:antialiased}
.num{font-family:"SF Pro Display",-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
.wrap{max-width:940px;margin:0 auto;padding:28px 24px 64px}
svg.i{width:18px;height:18px;flex:none;stroke:currentColor;fill:none;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow)}
.muted{color:var(--text-3)}
.nw{white-space:nowrap}
.note{font-size:12px;color:var(--text-3);margin-top:10px;line-height:1.6}
.score{--g0:#16A34A;--g1:#2563EB;--g2:#CA8A04;--g3:#EA580C;--g4:#DC2626;display:flex;gap:22px;align-items:flex-start;padding:20px 24px;margin-bottom:26px;border-left:6px solid var(--gc)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .score{--g0:#4ADE80;--g1:#60A5FA;--g2:#FACC15;--g3:#FB923C;--g4:#F87171}}
:root[data-theme="dark"] .score{--g0:#4ADE80;--g1:#60A5FA;--g2:#FACC15;--g3:#FB923C;--g4:#F87171}
.score.gn{--gc:var(--line-2)}.sc-num b.sc-none{font-size:26px;font-weight:800;color:var(--text-3);margin:8px 0}
.score.g0{--gc:var(--g0)}.score.g1{--gc:var(--g1)}.score.g2{--gc:var(--g2)}.score.g3{--gc:var(--g3)}.score.g4{--gc:var(--g4)}
.sc-num{display:flex;flex-direction:column;align-items:center;min-width:92px}
.sc-num small{font-size:12px;font-weight:700;color:var(--text-3)}
.sc-num b{font-size:56px;line-height:1;font-weight:800;color:var(--gc);margin:4px 0}
.sc-num span{font-size:12px;color:var(--text-3)}
.sc-body{flex:1;min-width:0}
.sc-head{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;font-size:16px;font-weight:600}
.sc-badge{font-size:14px;font-weight:800;color:var(--gc);background:color-mix(in srgb,var(--gc) 14%,transparent);border-radius:8px;padding:2px 10px}
.sc-cmp{margin-top:6px;font-size:14px}.sc-cmp span{margin-left:4px;font-weight:700}
.sc-scale{position:relative;margin:14px 0 22px}
.sc-bar{display:flex;height:8px;border-radius:4px;overflow:hidden;gap:2px}
.sc-bar i{display:block;opacity:.35}.sc-bar .g0{background:var(--g0)}.sc-bar .g1{background:var(--g1)}.sc-bar .g2{background:var(--g2)}.sc-bar .g3{background:var(--g3)}.sc-bar .g4{background:var(--g4)}
.sc-mark{position:absolute;top:-4px;width:4px;height:16px;margin-left:-2px;border-radius:2px;background:var(--gc);box-shadow:0 0 0 2px var(--card)}
.sc-scale em{position:absolute;top:12px;transform:translateX(-50%);font-style:normal;font-size:11px;color:var(--text-3)}
.sc-why{list-style:none;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.sc-why li{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px;padding:8px 12px;border-radius:10px;background:var(--none-soft);font-size:14px}
.sc-why b{font-size:15px}.sc-why small{flex-basis:100%;font-size:12px;color:var(--text-3)}
.sc-adv{margin-top:12px;font-weight:600}
@media (max-width:600px){.score{flex-direction:column;gap:10px;padding:16px}.sc-num{flex-direction:row;align-items:baseline;gap:8px}.sc-num b{font-size:44px}.sc-why{grid-template-columns:1fr}}
.meta{display:flex;align-items:center;justify-content:flex-start;gap:12px 24px;flex-wrap:wrap;margin-bottom:18px}
.meta .who{display:flex;align-items:center;gap:15px;min-width:0}
.meta .who .wm{display:block;font-size:30px;font-weight:800;letter-spacing:-.02em;line-height:1.15;color:var(--text)}
.meta .who .wm b{font-weight:800;margin-left:.22em;background:linear-gradient(90deg,#2F5BFF,#00A3E8 55%,#10B981);-webkit-background-clip:text;background-clip:text;color:transparent}
.meta .who small{display:block;font-size:14px;color:var(--text-2);font-weight:600;overflow-wrap:anywhere}
.meta .when{font-size:13px;color:var(--text-2);background:var(--card);border:1px solid var(--line);border-radius:999px;padding:5px 12px}
.logo{flex:none;width:60px;height:60px;filter:drop-shadow(0 6px 14px rgba(0,150,255,.35))}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .meta .who .wm b{background-image:linear-gradient(90deg,#5B7FFF,#22D3EE 55%,#34E3A8)}}
:root[data-theme="dark"] .meta .who .wm b{background-image:linear-gradient(90deg,#5B7FFF,#22D3EE 55%,#34E3A8)}
.logo svg{display:block;width:60px;height:60px}
#t1,#t2{position:absolute;opacity:0;pointer-events:none}
.tabs{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:6px;padding:6px;margin-bottom:22px;background:var(--card);border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow)}
.tabs label{min-width:0;display:flex;gap:14px;align-items:center;padding:12px 18px;border-radius:13px;cursor:pointer;transition:background .15s,box-shadow .15s}
.tabs label:hover{background:var(--none-soft)}
.tabs label svg.i{width:26px;height:26px;color:var(--primary)}
.tabs label>span{min-width:0}
.tabs label b{display:block;font-size:18px;font-weight:800;color:var(--text);line-height:1.3}
.tabs label small{display:block;font-size:12px;color:var(--text-3)}
#t1:checked~.tabs label[for=t1],#t2:checked~.tabs label[for=t2]{background:var(--primary);box-shadow:0 6px 16px -6px var(--primary)}
#t1:checked~.tabs label[for=t1] *,#t2:checked~.tabs label[for=t2] *{color:var(--card)}
#t1:focus-visible~.tabs label[for=t1],#t2:focus-visible~.tabs label[for=t2]{outline:3px solid var(--primary);outline-offset:3px}
.tp2{display:none}
#t2:checked~.tp1{display:none}
#t2:checked~.tp2,.tp2.show{display:block}
.meta .sep{width:2px;height:46px;background:var(--line-2);border-radius:2px;flex:none}
.obj{display:flex;flex-direction:column;align-items:flex-start;gap:4px;min-width:0}
.obj .olab{font-size:12px;font-weight:700;letter-spacing:.14em;color:var(--text-3)}
.cap{display:inline-flex;align-items:stretch;max-width:100%;border:2px solid var(--primary);border-radius:999px;overflow:hidden;background:var(--card);box-shadow:0 4px 14px -6px rgba(47,91,255,.45)}
.cap .proj{display:inline-flex;align-items:center;gap:8px;padding:4px 14px 4px 14px;min-width:0}
.cap .proj svg.i{width:24px;height:24px;color:var(--primary);flex:none}
.cap .proj b{font-size:26px;font-weight:800;line-height:1.2;color:var(--text);overflow-wrap:anywhere}
.cap .agent{display:inline-flex;align-items:center;padding:4px 16px;font-size:15px;font-weight:800;color:#fff;background:linear-gradient(90deg,#2F5BFF,#00A3E8);white-space:nowrap}
.preface{position:relative;margin-bottom:26px;padding:24px 28px 20px 34px;border-radius:var(--radius);background:linear-gradient(135deg,#EAF0FF,#E6FAF1);border:1px solid #CFDCFF}
.preface::before{content:"";position:absolute;left:0;top:20px;bottom:20px;width:5px;border-radius:0 4px 4px 0;background:linear-gradient(180deg,#2F5BFF,#00B4FF 55%,#22E3A1)}
.preface h1{font-size:24px;line-height:1.3;font-weight:800}
.preface .kind{font-size:13px;font-weight:800;color:var(--card);background:var(--primary);border-radius:8px;padding:2px 10px}
.preface .duty{font-size:17px;font-weight:600;margin:0 0 14px}
.pfacts{display:flex;flex-wrap:wrap;gap:12px 0;margin:0 0 12px;padding:12px 0;border-top:1px dashed #B9C9F5;border-bottom:1px dashed #B9C9F5}
.pfacts>div{padding:0 26px;border-left:1px solid #C9D6F7;min-width:0}
.pfacts>div:first-child{padding-left:0;border-left:0}
.pfacts dt{font-size:12px;color:var(--text-3);font-weight:600}
.pfacts dd{font-size:20px;font-weight:800;line-height:1.3}
.pfacts small{display:block;font-size:12px;color:var(--text-2)}
.pdl>div{display:grid;grid-template-columns:44px 1fr;gap:12px;padding:5px 0}
.pdl dt{font-weight:800;color:var(--primary)}
@media (min-width:601px){html[lang=en] .pdl>div{grid-template-columns:72px 1fr}html[lang=en] .prob.ana .ar{grid-template-columns:96px minmax(0,1fr)}}
@media (max-width:600px){html[lang=en] .pdl .where .wl{display:block}}
.pdl code{font:12.5px/1.6 ui-monospace,SFMono-Regular,Menlo,monospace;background:rgba(255,255,255,.7);border-radius:6px;padding:1px 6px;margin:0 3px;overflow-wrap:anywhere}
.pdl .where{display:block;margin-top:2px;font-size:13px;color:var(--text-2)}.pdl .where .wl{white-space:nowrap}.pdl .where code{display:inline-block;max-width:100%;margin-left:0}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .preface{background:linear-gradient(135deg,rgba(91,127,255,.16),rgba(52,227,168,.08));border-color:rgba(96,165,250,.28)}
:root:not([data-theme="light"]) .pfacts{border-color:rgba(96,165,250,.3)}:root:not([data-theme="light"]) .pfacts>div{border-color:rgba(96,165,250,.25)}
:root:not([data-theme="light"]) .pdl code{background:rgba(255,255,255,.07)}}
:root[data-theme="dark"] .preface{background:linear-gradient(135deg,rgba(91,127,255,.16),rgba(52,227,168,.08));border-color:rgba(96,165,250,.28)}
:root[data-theme="dark"] .pfacts{border-color:rgba(96,165,250,.3)}:root[data-theme="dark"] .pfacts>div{border-color:rgba(96,165,250,.25)}
:root[data-theme="dark"] .pdl code{background:rgba(255,255,255,.07)}

.tabs label{border:2px dashed var(--primary);background:var(--primary-soft)}
.tabs label:hover{background:var(--card);border-style:solid}
#t1:checked~.tabs label[for=t1],#t2:checked~.tabs label[for=t2]{border-style:solid}
.tabs label .go{margin-left:auto;flex:none;font-style:normal;font-size:13px;font-weight:800;border-radius:999px;padding:5px 12px;background:var(--primary);color:var(--card)}
.tabs label .go i{font-style:normal;display:inline-flex;align-items:center;gap:4px;white-space:nowrap}
.tabs label .go svg.i{width:16px;height:16px;color:inherit;animation:nudge 1.2s ease-in-out infinite}
.tabs label .go .on{display:none}
#t1:checked~.tabs label[for=t1] .go,#t2:checked~.tabs label[for=t2] .go{background:transparent;border:1px solid rgba(255,255,255,.55)}
#t1:checked~.tabs label[for=t1] .go .on,#t2:checked~.tabs label[for=t2] .go .on{display:inline-flex}
#t1:checked~.tabs label[for=t1] .go .off,#t2:checked~.tabs label[for=t2] .go .off{display:none}
@keyframes nudge{0%,100%{transform:translateX(0)}50%{transform:translateX(4px)}}
@media (prefers-reduced-motion:reduce){.tabs label .go svg.i{animation:none}}
.kpis.k3{grid-template-columns:repeat(3,minmax(0,1fr))}
section{margin-top:44px;scroll-margin-top:16px}
.ch{display:flex;gap:14px;align-items:center;margin-bottom:12px}
.ch{border-left:4px solid var(--primary);padding-left:12px}
.ch h2{font-size:22px;font-weight:800;line-height:1.3}
.ch p{font-size:14px;color:var(--text-2);margin-top:2px}
.panel{padding:22px 24px}
.card.panel+.card.panel{margin-top:12px}
.ph{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:14px}
.ph h3,.h3{font-size:15px;font-weight:700}
.ph .muted{font-size:12px}
.stack{display:flex;height:38px;border-radius:8px;overflow:hidden;gap:2px}
.cmpleg{display:flex;flex-wrap:wrap;gap:8px 18px;margin-top:12px}
.cmpleg span{display:flex;align-items:center;gap:6px;font-size:13px;color:var(--text-2)}
.cmpleg b{color:var(--text);font-weight:700}
.dot{width:10px;height:10px;border-radius:3px;display:inline-block;flex:none}
.sev{display:inline-flex;align-items:center;gap:5px;font-size:12px;font-weight:700;border-radius:999px;padding:3px 10px;white-space:nowrap}
.sev.s3{background:var(--bad);color:var(--card)}
.sev.s2{background:var(--warn-soft);color:var(--warn-ink)}
.sev.s1{background:var(--none-soft);color:var(--text-2);border:1px solid var(--line-2)}
.sev.sm{background:var(--card);color:var(--warn-ink);border:1px solid var(--warn)}
.sev.s0{background:var(--ok-soft);color:var(--ok-ink)}
.sev.fx{background:var(--primary-soft);color:var(--primary-ink)}
.prob{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:22px;padding:16px 20px;border-left:4px solid var(--line-2)}
.prob+.prob{margin-top:8px}
.prob.p3{border-left-color:var(--bad)} .prob.p2{border-left-color:var(--warn)} .prob.pm{border-left-color:var(--warn)} .prob.p1{border-left-color:var(--none)} .prob.p0{border-left-color:var(--ok)}
.prob .t{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px}
.prob h3{font-size:16px;font-weight:700}
.prob .d{font-size:13px;color:var(--text-2)}
.vs{display:grid;gap:10px;align-content:center}
.vs .r{display:grid;grid-template-columns:44px 1fr;gap:10px;align-items:center}
.vs .r>span{font-size:12px;color:var(--text-3);text-align:right}
.vs .bar{position:relative;height:22px;background:var(--none-soft);border-radius:6px}
.vs .bar i{position:absolute;left:0;top:0;bottom:0;border-radius:6px}
.vs .bar b{position:absolute;top:50%;transform:translateY(-50%);font-size:12px;font-weight:700;white-space:nowrap}
.vs .now i{background:var(--bad)} .vs .now b{left:10px;color:var(--card)}
.p2 .vs .now i{background:var(--warn)} .p1 .vs .now i{background:var(--none)} .p0 .vs .now i{background:var(--ok)}
.vs .ref i{background:var(--ok)}
.vs .ref b{left:calc(var(--w) + 8px);color:var(--ok-ink)}
.vs .r.st{margin-bottom:36px}   /* 章放在“现在”那条下面、靠右：放条右端时，英文或窄卡片会压住数字和上一行 */
.vs .stamp{position:absolute;right:0;top:calc(100% + 9px);font-style:normal;font-size:13px;font-weight:900;letter-spacing:.02em;white-space:nowrap;
color:var(--bad);background:var(--card);border:2px solid var(--bad);border-radius:7px;padding:0 8px;box-shadow:0 0 0 2px var(--card),0 0 0 3px var(--bad);opacity:.95;pointer-events:none}
.vs .stamp.up{color:var(--ok-ink);border-color:var(--ok);box-shadow:0 0 0 2px var(--card),0 0 0 3px var(--ok)}
.vs .old i{background:var(--none)} .vs .old b{left:10px;color:var(--card)}
.p0 .vs .now.over i{background:var(--warn)} .pm .vs .now i{background:var(--warn)}
.pm .vs .stamp:not(.up){color:var(--warn-ink);border-color:var(--warn);box-shadow:0 0 0 2px var(--card),0 0 0 3px var(--warn)}

details.okd{margin-top:10px}
details.okd>summary{list-style:none;cursor:pointer;display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:14px 22px;font-size:14px;font-weight:600;min-height:44px}
details>summary::-webkit-details-marker{display:none}
details .chev{margin-left:auto;transition:transform .2s;color:var(--text-3)}
details[open]>summary .chev{transform:rotate(180deg)}
details>summary:focus-visible{outline:2px solid var(--primary);outline-offset:-2px;border-radius:var(--radius)}
.oklist{display:grid;grid-template-columns:1fr 1fr;gap:6px 24px;padding:4px 22px 16px}
.oklist li{list-style:none;font-size:13px;color:var(--text-2);display:flex;gap:8px;align-items:baseline}
.oklist li svg.i{width:14px;height:14px;color:var(--ok);transform:translateY(2px)}
.oklist li.none,.oklist li.none svg.i{color:var(--text-3)}
.todos{list-style:none;padding:4px 0}
.tgrp{--tc:var(--primary);--ts:var(--primary-soft);--ti:var(--primary-ink);border-left:5px solid var(--tc);margin-bottom:14px;overflow:hidden}
.tgrp.ty-user{--tc:var(--warn);--ts:var(--warn-soft);--ti:var(--warn-ink)}
.tgrp.ty-sched{--tc:#7C3AED;--ts:#EDE9FE;--ti:#5B21B6;border-left-style:dashed}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .tgrp.ty-sched{--tc:#A78BFA;--ts:#2E1F5E;--ti:#DDD6FE}}
:root[data-theme="dark"] .tgrp.ty-sched{--tc:#A78BFA;--ts:#2E1F5E;--ti:#DDD6FE}
.tgh{display:flex;align-items:center;flex-wrap:wrap;gap:6px 10px;padding:12px 22px;background:var(--ts);color:var(--ti)}
.tgh svg.i{width:20px;height:20px;color:var(--tc)}
.tgh b{font-size:16px;font-weight:800}
.tgh .tcnt{font-size:12px;font-weight:800;color:var(--card);background:var(--tc);border-radius:999px;padding:1px 9px}
.tgh small{font-size:13px;color:var(--ti);opacity:.85}
.tgrp .todo .tno{background:var(--tc)}
.tgrp.ty-sched .todo .tno{background:transparent;color:var(--tc);border:2px dashed var(--tc)}
.todo .tdate{display:inline-flex;align-items:center;gap:4px;font-size:13px;font-weight:800;color:var(--ti);background:var(--ts);border-radius:6px;padding:1px 8px}
.todo .tdate svg.i{width:14px;height:14px;color:var(--tc)}
.todo .pend{list-style:none;margin:10px 0 0;padding:0;display:grid;gap:6px}
.todo .pend li{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:14px;align-items:center;font-size:13px;padding:8px 12px;border:1px solid var(--line);border-radius:10px}
.todo .pend li b{font-weight:700;color:var(--text)} .todo .pend li span{color:var(--text-2);text-align:right;white-space:nowrap}
@media (max-width:640px){.todo .pend li{grid-template-columns:minmax(0,1fr) auto;gap:4px 12px}.todo .pend li b{grid-column:1/-1}.todo .pend li span{text-align:left}}
.todo .tnote{font-size:12px;font-weight:700;color:var(--text-2);border:1px solid var(--line-2);border-radius:6px;padding:0 7px}
.todo .tdesc{font-size:13px;color:var(--text-2);margin-top:2px}
.todo .steps{list-style:none;counter-reset:st;margin:8px 0 2px;padding:10px 14px;background:var(--ts);border-radius:10px;display:grid;gap:6px}
.todo .steps li{counter-increment:st;display:grid;grid-template-columns:22px 1fr;gap:8px;font-size:14px;line-height:1.6;color:var(--text)}
.todo .steps li::before{content:counter(st);display:flex;align-items:center;justify-content:center;width:20px;height:20px;margin-top:2px;border-radius:50%;background:var(--tc);color:var(--card);font-size:12px;font-weight:800}
.todo code{font:13px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;font-weight:700;color:var(--ti);background:var(--card);border:1px solid var(--tc);border-radius:5px;padding:0 5px}
.todo{display:grid;grid-template-columns:34px minmax(0,1fr) auto;gap:14px;align-items:start;padding:14px 22px;border-bottom:1px solid var(--line);scroll-margin-top:16px;transition:background .3s}
.todo:last-child{border-bottom:0}.todo:target{background:var(--primary-soft)}
.todo .tno{display:flex;align-items:center;justify-content:center;width:30px;height:30px;border-radius:50%;background:var(--primary);color:var(--card);font-size:15px;font-weight:800}
.todo h4{font-size:16px;font-weight:700;line-height:1.5;display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-height:30px}
.todo .tsol{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:8px;font-size:13px}
.todo .tsol span{color:var(--text-3)}
.todo .tsol a{color:var(--primary);font-weight:700;text-decoration:none;background:var(--primary-soft);border-radius:6px;padding:1px 8px;white-space:nowrap}
.todo .tsol a:hover{text-decoration:underline}
.todo .risk{display:flex;gap:6px;align-items:flex-start;color:var(--bad);font-size:12px;margin-top:6px}
.todo .risk svg.i{width:14px;height:14px;margin-top:2px;flex:none}
.todo .tg{text-align:right;font-size:13px;color:var(--text-2);white-space:nowrap;line-height:1.4}
.todo .tg .v b{font-size:22px;font-weight:800;color:var(--ok)}
.todo .tg small{display:block;font-size:12px;color:var(--text-3)}
.cta{display:flex;gap:18px;align-items:center;margin:28px 0 8px;padding:26px 30px;border-radius:20px;color:#fff;
background:linear-gradient(120deg,#1E3A8A 0%,#2F5BFF 48%,#0891B2 100%);box-shadow:0 18px 40px -18px rgba(37,99,235,.7)}
.cta .cti{flex:none;display:flex;align-items:center;justify-content:center;width:56px;height:56px;border-radius:16px;background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.3)}
.cta .cti svg.i{width:28px;height:28px;color:#fff}
.cta .ceb{display:block;font-size:12px;font-weight:800;letter-spacing:.3em;color:rgba(255,255,255,.75)}
.cta h3{font-size:26px;font-weight:800;line-height:1.35;margin:2px 0 0}
.act{display:grid;grid-template-columns:minmax(0,1fr) 170px;gap:16px;align-items:start;padding:14px 20px;border-bottom:1px solid var(--line)}
.act:last-child{border-bottom:0}
.act .no{flex:none;font-size:12px;font-weight:700;color:var(--text-2);background:var(--none-soft);border:1px solid var(--line-2);border-radius:6px;padding:0 7px;line-height:20px}
.act{scroll-margin-top:16px;transition:background .3s}.act:target{background:var(--primary-soft)}
.prob .t .pn{flex:none;font-size:12px;font-weight:700;color:var(--text-2);background:var(--none-soft);border:1px solid var(--line-2);border-radius:6px;padding:0 7px;line-height:20px;white-space:nowrap}
.prob{scroll-margin-top:16px;transition:box-shadow .3s}.prob:target{box-shadow:0 0 0 2px var(--primary)}
.prob.ana{display:block;padding:0}
.prob.ana .t{padding:14px 20px;margin:0;border-bottom:1px solid var(--line)}
.prob.ana .ar{display:grid;grid-template-columns:72px minmax(0,1fr);gap:12px;padding:12px 20px;border-bottom:1px solid var(--line)}
.prob.ana .ar:last-child{border-bottom:0}
.prob.ana .ar>b{font-size:13px;font-weight:700;color:var(--text-2);padding-top:1px}
.prob.ana .ar p{font-size:14px;line-height:1.65;color:var(--text)}
.prob.ana .ar .vs{max-width:520px;margin-top:10px}
.prob.ana .ar a{color:var(--primary);font-weight:700;text-decoration:none;white-space:nowrap}
.prob.ana .ar a:hover{text-decoration:underline}
.act:target{background:var(--primary-soft)}
.tag.ok{background:var(--ok-soft);color:var(--ok-ink)}
.tag.use{background:var(--primary-soft);color:var(--primary)}
.act h4{font-size:15px;font-weight:700;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.act p{font-size:13px;color:var(--text-2);line-height:1.6;margin-top:4px}
.act p.risk{display:flex;gap:6px;align-items:flex-start;color:var(--bad);font-size:12px;margin-top:6px}
.act p.risk svg.i{width:14px;height:14px;margin-top:2px}
.tag{display:inline-flex;font-size:12px;font-weight:700;border-radius:6px;padding:2px 8px;white-space:nowrap}
.tag.go{background:var(--primary);color:var(--card)}
.tag.you{background:var(--warn-soft);color:var(--warn-ink)}
.tag.no{background:var(--none-soft);color:var(--text-2);border:1px solid var(--line-2)}
.gain{text-align:right}
.gain .v{display:block;font-size:13px;font-weight:600;color:var(--text-2);line-height:1.3;white-space:nowrap}
.gain .v b{font-size:22px;font-weight:800;color:var(--ok)}
.gain small{display:block;font-size:12px;color:var(--text-3);white-space:nowrap}
.result{padding:24px}
.gb+.gb{margin-top:18px;padding-top:18px;border-top:1px solid var(--line)}
.gb h4{font-size:14px;font-weight:700;margin-bottom:10px}
.gr{display:grid;grid-template-columns:72px minmax(0,1fr) 150px;gap:12px;align-items:center}
.gr+.gr{margin-top:8px}
.gr>span{font-size:13px;color:var(--text-2)}
.gr>span small{display:block;font-size:12px;color:var(--text-3);line-height:1.4}
.result .gr{grid-template-columns:200px minmax(0,1fr) 170px}
.bhead{font-size:15px;line-height:1.7;margin-bottom:18px;padding:12px 16px;background:var(--ok-soft);border-radius:10px;color:var(--text)}
.bhead b{font-size:18px;font-weight:800;color:var(--ok)}
.gbar{height:12px;background:var(--none-soft);border-radius:6px;overflow:hidden}
.gbar i{display:block;height:100%;border-radius:6px;background:var(--ok)}
.gbar i.was{background:var(--none)}
.gr b{font-size:16px;font-weight:800;white-space:nowrap}
.gr b em{font-style:normal;font-size:12px;font-weight:700;color:var(--ok);margin-left:8px}
.gx{display:flex;flex-wrap:wrap;gap:8px 28px}
.gx span{display:flex;flex-direction:column}
.gx small{font-size:12px;color:var(--text-3)}
.gx b{font-size:14px;font-weight:600}.gx b .num{font-size:16px;font-weight:800}
.gx .d{font-size:12px;color:var(--text-3)}
.draft{margin-top:4px;padding:16px 18px;border-radius:12px;background:var(--none-soft);border:1px solid var(--line);font:12.5px/1.5 "SF Mono",Menlo,monospace;color:var(--text-2);white-space:pre-wrap;overflow-x:auto}
ul.dots{margin-top:8px;display:grid;gap:6px}
ul.dots li{list-style:none;font-size:14px;color:var(--text-2);display:flex;gap:8px}
ul.dots li::before{content:"";flex:none;width:6px;height:6px;border-radius:50%;background:var(--primary);margin-top:9px}
.empty{padding:40px 24px;text-align:center}
.empty svg.i{width:40px;height:40px;color:var(--text-3)}
.empty h3{font-size:18px;margin:10px 0 6px}
.empty p{font-size:14px;color:var(--text-2);max-width:460px;margin:0 auto}
.t-ok,.tb td.t-ok{color:var(--ok);font-weight:700} .t-bad,.tb td.t-bad{color:var(--bad);font-weight:700}
footer{margin-top:28px;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:12px;color:var(--text-3)}
.an .ch{margin-bottom:14px}
.an .panel{margin-top:12px}
section.an{margin-top:32px}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.kpi{padding:14px 16px}
.kpi b{display:block;font-size:22px;font-weight:800;line-height:1.3}
.kpi span{font-size:12px;color:var(--text-3);line-height:1.5;display:block}
.an .leg{display:flex;flex-wrap:wrap;gap:8px 18px;margin-top:12px}
.an .leg span{display:flex;align-items:center;gap:6px;font-size:13px;color:var(--text-2)}
.cols{display:grid;grid-template-columns:22px minmax(0,1fr);gap:6px;height:200px;margin-top:22px}
.yax{display:flex;flex-direction:column;justify-content:space-between;font-size:11px;color:var(--text-3);text-align:right;padding-bottom:21px}
.yax span{height:0;display:flex;align-items:center;justify-content:flex-end}
.plot{position:relative;display:flex;align-items:stretch;gap:3px;border-bottom:1px solid var(--line-2);margin-bottom:20px}
.col{flex:1;min-width:0;position:relative;display:flex;flex-direction:column-reverse}
.col i{display:block;width:100%;position:relative;z-index:1}
.col i.m{background:var(--primary);border-radius:3px 3px 0 0}
.col i.s{background:var(--c-out)}
.col em{position:absolute;top:100%;left:0;margin-top:4px;font-size:10px;font-style:normal;color:var(--text-3);white-space:nowrap}
.col.mk::before{content:"";position:absolute;left:50%;top:-4px;bottom:0;border-left:1.5px dashed var(--warn);z-index:0}
.col.mk u{position:absolute;bottom:100%;left:50%;transform:translateX(-50%);margin-bottom:4px;text-decoration:none;font-size:11px;font-weight:600;color:var(--warn-ink);background:var(--warn-soft);padding:1px 7px;border-radius:6px;white-space:nowrap}
.tw{overflow-x:auto}
.tb{width:100%;border-collapse:collapse;font-size:13px;margin-top:10px}
.tb th{text-align:left;font-size:12px;font-weight:600;color:var(--text-3);padding:0 8px 8px 0;border-bottom:1px solid var(--line)}
.tb td{padding:8px 8px 8px 0;border-bottom:1px solid var(--line);color:var(--text-2)}
.tb tr:last-child td{border-bottom:0}
.tb td.num,.tb th:not(:first-child){text-align:right;white-space:nowrap}
.tb tr.sum td{font-weight:700;color:var(--text);border-top:1px solid var(--line-2)}
.tb tr.grp td{border-top:2px solid var(--line-2)}
.cell-bar{display:flex;align-items:center;gap:8px;justify-content:flex-end}
.cell-bar i{display:block;height:8px;border-radius:4px;background:var(--primary);max-width:90px;flex:none}
.cell-bar b{min-width:44px;text-align:right;font-weight:700;color:var(--text)}
.dt{margin-top:12px}
.dt summary{list-style:none;cursor:pointer;display:flex;align-items:center;justify-content:space-between;padding:16px 24px;font-size:14px;font-weight:700;min-height:44px}
.dt .tw{padding:0 24px 16px}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
@media (max-width:820px){
.prob{grid-template-columns:1fr;gap:10px}
.act{grid-template-columns:minmax(0,1fr) auto}}
@media (max-width:560px){
.wrap{padding:18px 16px 48px}
.meta .sep{display:none}.obj{width:100%}.cap .proj b{font-size:22px}.preface{padding:20px 16px 16px 20px}.preface h1{font-size:21px}.pfacts{display:grid;grid-template-columns:1fr 1fr;gap:10px}.pfacts>div{padding:0;border-left:0}.pfacts>div:first-child{grid-column:1/-1}.pdl>div{grid-template-columns:1fr;gap:0}.tabs label{display:grid;grid-template-columns:auto minmax(0,1fr);row-gap:10px}.tabs label .go{grid-column:1/-1;margin-left:0;text-align:center}.tabs label .go i{justify-content:center;width:100%}.kpis.k3{grid-template-columns:repeat(2,minmax(0,1fr))}.kpis.k3 .kpi:first-child{grid-column:1/-1}
.panel,.result{padding:18px 16px}.prob{padding:16px}
.prob.ana .t{padding:12px 16px}.prob.ana .ar{grid-template-columns:1fr;gap:4px;padding:12px 16px}
.oklist{grid-template-columns:1fr}
.act{grid-template-columns:minmax(0,1fr);gap:10px;padding:14px 16px}.todo{grid-template-columns:30px minmax(0,1fr);gap:12px;padding:14px 16px}.tgh{padding:12px 16px}.todo .steps{padding:10px 10px}.todo .tg{grid-column:2;text-align:left}.cta{gap:14px;padding:20px}.cta h3{font-size:20px}
.act .gain{text-align:left}
.gr,.result .gr{grid-template-columns:minmax(0,1fr) auto;gap:6px 10px}.gr .gbar{grid-column:1/-1;grid-row:2}.gr+.gr{margin-top:14px}
.tabs{gap:8px}.tabs label{padding:12px;gap:10px}.tabs label svg.i{width:22px;height:22px}
.tabs label b{font-size:16px}.tabs label small{font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dt summary{padding:14px 18px}.dt .tw{padding:0 18px 14px}
.cell-bar i{display:none}
.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.kpi b{font-size:19px}
.cols{height:170px}.plot{gap:2px}.tb{font-size:12px}}
@media print{body{background:#fff}.tabs{display:none}.tp2{display:block}}
"""

def conclusion(d, mode, opened, out_txt):
    """终端 📌 结论的两行，模型照抄。"""
    rows, plan = d['rows'], d.get('plan') or {}
    items = plan.get('items', [])
    base = next((r for r in rows if r['key'] == 'base'), {})
    line2 = L(f'📄 报告：{out_txt}', f'📄 Report: {out_txt}') + (L('（已在浏览器打开）', ' (opened in the browser)') if opened else '')
    if mode == 'data':
        A = d.get('analysis') or {'day': {}, 'atype': {}}
        tot = sum(T(v['main']) + T(v['sub']) for v in A['day'].values())
        req = sum(v['main']['req'] + v['sub']['req'] for v in A['day'].values())
        nsub = sum(v['n'] for v in A['atype'].values())
        a, b = loc(d['since']), loc(d['to']) - timedelta(seconds=1)
        parts = ([L('用量数据', 'Usage data'), L(f'{a:%m-%d} 至 {b:%m-%d}（{d["days"]} 天）', f'{a:%m-%d} to {b:%m-%d} ({PL(d["days"], "day", "days")})')] + score_part(d)
                 + [L(f'共 {big(tot)} token', f'{big(tot)} tokens'), L(f'{req:,} 条请求', f'{req:,} requests')] + ([L(f'{nsub} 个子代理', PL(nsub, 'subagent', 'subagents'))] if nsub else []))
        return f"**📌 {' · '.join(parts)}**", line2
    if mode == 'init':
        add = init_add(plan)
        names = J(x.get('name', '') for x in plan.get('drafts') or []) or L('规则文件', 'the rule file')
        parts = [L('新项目', 'New project'), L(f'起草 {names} 约 {add:,} token', f'drafted {names}, about {add:,} tokens')]
        est = next((r for r in rows if r['key'] == 'base'), {}).get('value')
        est = plan.get('estimate') or ((est or 0) + add if est else (18006 + add if d['agent'] == 'claude' else None))
        if est:
            parts.append(L(f'写完后每次开会话预计先读约 {round(est):,} token', f'each session should then start with about {round(est):,} tokens'))
        return f"**📌 {' · '.join(parts)}**", line2
    if any(r.get('before') is not None for r in rows):
        parts = [L('改后复查', 'Recheck')] + score_part(d)
        if base.get('before') and base.get('value'):
            ch = (1 - base['value'] / base['before']) * 100
            parts.append(L(f"每次开会话先读 {round(base['before']):,} → {round(base['value']):,} token", f"session start {round(base['before']):,} → {round(base['value']):,} tokens")
                         + (L('（不变）', ' (no change)') if abs(ch) < 0.5 else L('（', ' (') + f"{'🟢 ⬇️' if ch > 0 else '🔴 ⬆️'} {abs(ch):.0f}%" + L('）', ')')))
        if d.get('_due'):
            parts.append(L(f"{len(d.get('_pend') or [])} 项 {d['_due'][5:]} 后复查", f"{PL(len(d.get('_pend') or []), 'item', 'items')} to recheck after {d['_due'][5:]}"))
        return f"**📌 {' · '.join(parts)}**", line2
    sev = Counter(SEV[r['flag']][3] for r in rows if r['flag'] in BAD)   # 按排序号数，严重在前
    word = {0: SEV_W['s3'], 1: SEV_W['s2'], 1.5: SEV_W['sm']}
    pr = d['predict']
    parts = [case_text('stale' if d.get('stale') else d['case'])[0]] + score_part(d)
    parts.append(' · '.join(L(f'{word[k][0]} {v} 项', PL(v, word[k][1].lower() + ' problem', word[k][1].lower() + ' problems')) for k, v in sorted(sev.items())) if sev
                 else L('没有严重、中等问题', 'no severe or moderate problems'))
    nt = len(d.get('todo_rows') or [])
    parts.append(L(f'待做 {nt} 项', PL(nt, 'to-do', 'to-dos')) if nt else L('这次不用改', 'nothing to change'))
    if base.get('value'):
        t = L(f"每次开会话先读 {round(base['value']):,}", f"session start {round(base['value']):,}")
        e = pr['all']
        if e['base_after']:
            t += f" → {round(e['base_after']):,} token" + L('（', 's (') + f"🟢 ⬇️ {e['base_cut'] / base['value'] * 100:.0f}%" + L('）', ')')
        else:
            t += L(' token', ' tokens')
        parts.append(t)
    return f"**📌 {' · '.join(parts)}**", line2

def score_part(d):
    """终端结论里的体检分一段；复查时写改前 → 现在。"""
    sc, sb = d.get('score'), d.get('score_before')
    if not sc:
        return []
    g = grade(sc['v'])
    if sc['n'] < SCORE_MIN:
        return [L(f"体检分：改后新开的会话只有 {sc['n']} 条消息，还打不了分（改前 {sb['v']}）", f"score: only {sc['n']} messages in sessions started after the changes, too few to score (before {sb['v']})") if sb
                else L(f"体检分：只有 {sc['n']} 条消息，还打不了分", f"score: only {sc['n']} messages, too few to score")]
    if sb:
        dv = sc['v'] - sb['v']
        return [L('体检分', 'score') + f" {sb['v']} → {sc['v']} {g[2]} {g[1]}"
                + (L('（没变）', ' (no change)') if not dv else L('（', ' (') + f"{'🟢 ⬆️' if dv > 0 else '🔴 ⬇️'} " + L(f'{abs(dv)} 分', f'{abs(dv)} points') + L('）', ')'))]
    return [L('体检分', 'score') + f" {sc['v']} {g[2]} {g[1]}"]

def gain_txt(i, d):
    """终端“省多少”一格。"""
    k, s = i.get('kind'), int(i.get('save') or 0)
    if k == 'subagent' and s:
        return L(f'每个子代理 {s:,}', f'{s:,} per subagent')
    if k == 'cache1h':
        n = ((d.get('measure') or {}).get('pred_1h') or {}).get('n')
        return L(f'{d["days"]} 天少重写 {n} 次', f'{n} fewer rewrites in {d["days"]} days') if n else '—'
    return L(f'每次 {s:,}', f'{s:,} per session') if s else '—'

# ---------------- 入口 ----------------

def when(s, end=False):
    """只写日期按本机时区的整天（--to 那天算在内）；完整时间按 UTC。返回 UTC 的 ISO 字符串。"""
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', s):
        t = datetime.strptime(s, '%Y-%m-%d').replace(tzinfo=LTZ) + (timedelta(days=1) if end else timedelta())
        return t.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
    return P(s).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S') if re.search(r'[+-]\d\d:?\d\d$|Z$', s) else s

def main():
    if sys.argv[1:] == ['--which-lang']:   # 只打印按系统语言选出的 zh 或 en（用户只打了 /context-rx 时，开场用它定语言）
        print(sys_lang())
        return
    ap = argparse.ArgumentParser(description='体检报告（离线 HTML，只数 token 和次数）')
    ap.add_argument('--agent', choices=['claude', 'codex'], required=True)
    ap.add_argument('project', nargs='?', default='.')
    ap.add_argument('--plan', help='待做清单 JSON 文件；- 表示从标准输入读')
    ap.add_argument('--init', action='store_true', help='初始化版：待做清单里带 drafts（草稿）')
    ap.add_argument('--data-only', action='store_true', help='只出数据分析页')
    ap.add_argument('--before', help='改前那份报告的 JSON（改完后再出报告时用）')
    ap.add_argument('--out', help='报告路径（.html），同名 .json 一起写')
    ap.add_argument('--days', type=int, default=30)
    ap.add_argument('--from', dest='frm', help='起始：日期（本机时区）或 UTC 时间；给了就不用 --days')
    ap.add_argument('--to', help='结束：日期（本机时区，当天算在内）或 UTC 时间；默认现在')
    ap.add_argument('--open', action='store_true', help='生成后用系统浏览器打开（macOS）')
    ap.add_argument('--lang', choices=['zh', 'en'], help='报告和终端摘要的语言；不给时按系统语言')
    a = ap.parse_args()
    global LANG
    LANG = a.lang or sys_lang()
    mode = 'data' if a.data_only else 'init' if a.init else 'check'
    root = os.path.realpath(a.project)
    to = when(a.to, end=True) if a.to else datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
    since = when(a.frm) if a.frm else (P(to) - timedelta(days=a.days)).strftime('%Y-%m-%dT%H:%M:%S')
    if since >= to:
        sys.exit(L('起始时间要早于结束时间', '--from must be earlier than --to'))
    days = max(round((P(to) - P(since)).total_seconds() / 86400), 1)
    plan = None
    if a.plan:
        plan = json.load(sys.stdin if a.plan == '-' else open(a.plan, encoding='utf-8'))
    dropped = drop_small(plan) if mode == 'check' else []
    before = json.load(open(a.before, encoding='utf-8')) if a.before else None
    stale = False
    if a.agent == 'claude':
        files = claude_project_files(root)
        m = claude_measure(files, since, to) if files else None   # 只看数据也要量：前言的会话数、消息数从这里来（34.1 及以前漏了，前言总写“还没有”）
        if m and not m['requests'] and not a.frm and not a.to:
            last = max((q['t'] for f in files for q in ur.load_reqs(f) if q['t'] < to), default=None)
            if last:
                stale = True
                to = (P(last).astimezone(timezone.utc) + timedelta(seconds=1)).strftime('%Y-%m-%dT%H:%M:%S')
                since = (P(to) - timedelta(days=a.days)).strftime('%Y-%m-%dT%H:%M:%S')
                m = claude_measure(files, since, to)
        A = claude_analysis(files, since, to) if files else None
        if mode == 'data':
            d = build('claude', root, since, to, m, case_of(m), None, None, days, A)
        else:
            in_win = [f for f in files if (ur.session_meta(f)['start'] or '') < to]
            static, mcp = claude_static(root, in_win)
            d = build('claude', root, since, to, m, case_of(m), plan, before, days, A, static=static, mcp=mcp)
    else:
        groups = codex_groups(since, to)
        mine = [s for cwd, ss in groups.items() if ur.under(cwd, root) for s in ss]
        m = codex_measure(mine) if mine else None
        A = codex_analysis(mine, since, to) if mine else None
        ab, chain = codex_static(root)
        d = build('codex', root, since, to, m, case_of(m), plan, before, days, A, agents_bytes=ab, chain=chain)
    d['stale'] = stale
    d['mode'] = mode
    if mode != 'init':
        st = before.get('to') if before else None
        sc = (score_claude(files, since, to, st) if files else None) if a.agent == 'claude' else (score_codex(mine, since, to, st) if mine else None)
        d['score'] = sc
        if before and sc:
            sb = before.get('score')
            if not sb and before.get('since') and before.get('to'):   # 34.1 及以前的报告没打分：按那份报告的时间段从日志补算
                sb = (score_claude(files, before['since'], before['to']) if a.agent == 'claude'
                      else score_codex([s for cwd, ss in codex_groups(before['since'], before['to']).items() if ur.under(cwd, root) for s in ss], before['since'], before['to']))
            d['score_before'] = sb if sb and sb.get('n', 0) >= SCORE_MIN else None
    if a.before:
        d['before_path'] = os.path.abspath(a.before)
    out = a.out or os.path.expanduser(f'~/.local/state/context-rx/reports/{d["project"]}-{datetime.now().strftime("%Y%m%d-%H%M%S")}.html')
    out = os.path.abspath(out)   # --out 只写文件名时 dirname 是空串，makedirs 会报错
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as fh:
        fh.write(page(d, mode))
    with open(os.path.splitext(out)[0] + '.json', 'w', encoding='utf-8') as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
    home = os.path.expanduser('~')
    print(f"语言 lang: {LANG}" + ('' if a.lang else L('（按系统语言）', ' (from system language)')))
    if mode != 'data':
        print(L('情况: ', 'Case: ') + case_text('stale' if stale else d['case'])[0]
              + (L(f"（窗口改为 {since[:10]} 到 {to[:10]}）", f" (window moved to {since[:10]} – {to[:10]})") if stale else ''))
        for r in d['rows']:
            print(f"  {r['okt'] if r['flag'] in ('ok', 'great', 'nodata') else r['title']}: {r['text']}{L('（', ' (')}{SEV[r['flag']][1]}"
                  + (f"{L('；', '; ')}{r['refname']} {r['reftxt']}" if r.get('reftxt') else '') + L('）', ')'))
        for i in dropped:
            print(L(f"  移出待做 {i.get('no')}: 每次只省 {int(i.get('save') or 0):,}，不到 {MIN_SAVE}，已写进“查了什么”；终端待做表不列这一项",
                    f"  Removed from to-dos {i.get('no')}: saves only {int(i.get('save') or 0):,} per session, under {MIN_SAVE}; moved to the checked list and left out of the to-do table"))
    opened = bool(a.open and sys.platform == 'darwin')
    if opened:
        opened = subprocess.run(['open', out], check=False).returncode == 0
    print(L('报告: ', 'Report: ') + out.replace(home, '~'))
    print(L('终端结论（照抄这两行）:', 'Terminal summary (copy these two lines):'))
    for line in conclusion(d, mode, opened, out.replace(home, '~')):
        print(line)
    rows = d.get('todo_rows') or []
    if rows:
        print(L('终端待做（照抄这张表）:', 'Terminal to-do table (copy as is):'))
        print(L('| # | 做什么 | 省多少 | 类型 |', '| # | What | Saves | Type |'))
        print('|---|---|---|---|')
        for r in rows:
            print(f"| {r['no']} | {r['what']} | {r['gain']} | {r['type']} |")
    due = d.get('_due')
    if due:
        print(L('终端复查（照抄）:', 'Terminal recheck line (copy as is):'))
        cmd = (f'`python3 {os.path.abspath(__file__).replace(home, "~")} --agent {d["agent"]} . '
               f'--before {os.path.abspath(a.before).replace(home, "~")} --from {d["before_generated"][:10]} --lang {LANG} --open`')
        print(L(f'👉 复查：{due} 后，说“token 体检复查”，或运行 {cmd}', f'👉 Recheck: after {due}, say "token checkup recheck", or run {cmd}'))
    nl = next_lines(d) if mode == 'check' else []
    if nl:
        print(L('终端下一步（照抄，只给执行的选项）:', 'Terminal next step (copy as is; apply options only):'))
        for line in nl:
            print(line)

if __name__ == '__main__':
    main()
