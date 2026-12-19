#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Public copy: command-line tool that records tasks, goals and pending decisions as JSON files read by a local
# dashboard page. User-facing strings are in Russian (the researcher's language). Machine choices: mac | gpu | mac+gpu.
"""Запись задач, целей и решений для дашборда (http://127.0.0.1:8790). Примеры: dashboard/README_ru.md

  dash.py task add ID --title .. --why .. --gives .. --machine mac|gpu|mac+gpu --owner ЧАТ [--status running|queued] ...
  dash.py task useful ID --useful 'команда' [--useful-hours N] [--useful-min X] [--bad-max Y] | task useful ID --off
  dash.py task start ID [--pid N] | progress ID DONE TOTAL | note ID "текст" | pause ID | block ID | done ID --result ".." [--fail|--cancel]
  dash.py goal set ID [--now ..] [--need ..] [--num A B] [--status todo|progress|blocked|risk|done] [--note ..]
  dash.py dec add --kind decision|advice|change|reminder --title .. [--detail ..] [--from ЧАТ] [--pri 1..3] [--due ГГГГ-ММ-ДД]
  dash.py dec close ID [--result ..] [--drop]
  dash.py list
"""
import argparse, glob, json, os, re, sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
TASKS = os.path.join(HERE, 'tasks')


def now_iso(delta=None):
    t = datetime.now().astimezone()
    if delta:
        t += delta
    return t.isoformat(timespec='seconds')


def when(s):
    """now | +3h | +90m | +2d | ISO"""
    if not s:
        return None
    if s == 'now':
        return now_iso()
    m = re.match(r'^\+(\d+(?:\.\d+)?)([mhdмчд])$', s)
    if m:
        v, u = float(m.group(1)), m.group(2)
        return now_iso(timedelta(minutes=v) if u in 'mм' else timedelta(hours=v) if u in 'hч' else timedelta(days=v))
    datetime.fromisoformat(s.replace(' ', 'T', 1))  # проверка формата
    return s


def read(path, default):
    try:
        return json.load(open(path, encoding='utf-8'))
    except FileNotFoundError:
        return default


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp%d' % os.getpid()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write('\n')
    os.replace(tmp, path)


def tpath(i):
    if not re.match(r'^[A-Za-z0-9_.-]{1,60}$', i):
        sys.exit('ID задачи: латиница, цифры, - _ . (до 60 знаков)')
    return os.path.join(TASKS, i + '.json')


def set_useful(t, a):
    """Сторож полезного выхода: команда печатает «годных всего» и «сбойных всего» (README_ru.md)."""
    u = dict(t.get('useful') or {})
    if getattr(a, 'useful', None):
        u['cmd'] = a.useful
    for k, f in (('hours', 'useful_hours'), ('min', 'useful_min'), ('bad_max', 'bad_max')):
        v = getattr(a, f, None)
        if v is not None:
            u[k] = v
    if u and not u.get('cmd'):
        sys.exit('для сторожа нужна --useful "команда"')
    if u:
        u.setdefault('hours', 6.0)
        u.setdefault('min', 1.0)
        t['useful'] = u


def task(a):
    p = tpath(a.id)
    t = read(p, None)
    if a.act != 'add' and t is None:
        sys.exit('нет задачи %s (сначала task add)' % a.id)
    if t is None:
        t = {'id': a.id, 'status': 'queued', 'created': now_iso()}
    if a.act == 'add':
        for k in ('title', 'why', 'gives', 'machine', 'owner', 'status', 'out', 'note', 'after', 'gpu_match', 'mac_match'):
            v = getattr(a, k, None)
            if v is not None:
                t[k] = v
        if a.p9 is not None:
            t['p9_share'] = a.p9
        if a.goal:
            t['goal'] = a.goal
        if a.pid:
            t['pids'] = a.pid
        if a.order is not None:
            t['order'] = a.order
        if a.est_hours is not None:
            t['est_hours'] = a.est_hours
        if a.eta:
            t['eta'] = when(a.eta)
        if a.started:
            t['started'] = when(a.started)
        pr = None
        if a.log:
            pr = {'type': 'log_regex', 'file': a.log, 'regex': a.regex or r'(\d+)\s*(?:/|из)\s*(\d+)'}
            if a.total is not None:
                pr['total'] = a.total
            if a.percent:
                pr['percent'] = True
            if a.swap:
                pr['swap'] = True
        elif a.files:
            pr = {'type': 'files', 'glob': a.files, 'total': a.total}
        elif a.cmd:
            pr = {'type': 'cmd', 'cmd': a.cmd}
        elif a.done is not None:
            pr = {'type': 'manual', 'done': a.done, 'total': a.total}
        if pr:
            if a.unit:
                pr['unit'] = a.unit
            t['progress'] = pr
        set_useful(t, a)
        if t.get('status') == 'running' and not t.get('started'):
            t['started'] = now_iso()
        for k in ('title', 'why', 'gives'):
            if not t.get(k):
                print('внимание: не заполнено поле %s' % k)
    elif a.act == 'useful':
        if a.off:
            t.pop('useful', None)
        else:
            set_useful(t, a)
            if not t.get('useful'):
                sys.exit('нужна --useful "команда" (или --off)')
    elif a.act == 'start':
        t['status'] = 'running'
        t['started'] = now_iso()
        t.pop('finished', None)
        if a.pid:
            t['pids'] = a.pid
    elif a.act == 'progress':
        pr = t.get('progress') or {}
        if pr.get('type', 'manual') != 'manual':
            pr = {'type': 'manual', **({'unit': pr['unit']} if pr.get('unit') else {})}
        pr['done'], pr['total'] = a.done_n, a.total_n
        t['progress'] = pr
    elif a.act == 'note':
        t['note'] = a.text
    elif a.act in ('pause', 'block'):
        t['status'] = 'paused' if a.act == 'pause' else 'blocked'
    elif a.act == 'done':
        t['status'] = 'failed' if a.fail else 'cancelled' if a.cancel else 'done'
        t['finished'] = now_iso()
        if a.result:
            t['result'] = a.result
    if a.act in ('pause', 'block', 'start', 'progress') and getattr(a, 'note', None):
        t['note'] = a.note
    t['updated'] = now_iso()
    write(p, t)
    print('ok: %s [%s] %s' % (t['id'], t.get('status'), t.get('title', '')))


def goal(a):
    p = os.path.join(HERE, 'goals.json')
    g = read(p, {'groups': []})
    for gr in g.get('groups', []):
        for it in gr.get('items', []):
            if it.get('id') == a.id:
                for k in ('now', 'need', 'status', 'note'):
                    v = getattr(a, k)
                    if v is not None:
                        it[k] = v
                if a.num:
                    it['num'] = a.num
                it['asof'] = now_iso()[:10]
                g['updated'] = now_iso()
                write(p, g)
                print('ok: %s' % a.id)
                return
    sys.exit('нет цели %s; список: dash.py list' % a.id)


def dec(a):
    p = os.path.join(HERE, 'decisions.json')
    d = read(p, {'items': []})
    items = d.setdefault('items', [])
    if a.act == 'add':
        i = a.id or 'D%d' % (max([int(m.group(1)) for m in (re.match(r'^D(\d+)$', x.get('id', '')) for x in items) if m] or [0]) + 1)
        if any(x.get('id') == i for x in items):
            sys.exit('уже есть %s' % i)
        it = {'id': i, 'kind': a.kind, 'title': a.title, 'status': 'open', 'date': now_iso()[:10]}
        for k, v in (('detail', a.detail), ('from', a.frm), ('pri', a.pri), ('due', a.due), ('file', a.file)):
            if v is not None:
                it[k] = v
        items.append(it)
        print('ok: %s' % i)
    else:
        for it in items:
            if it.get('id') == a.id:
                it['status'] = 'dropped' if a.drop else 'done'
                it['closed'] = now_iso()[:10]
                if a.result:
                    it['result'] = a.result
                print('ok: %s закрыт' % a.id)
                break
        else:
            sys.exit('нет пункта %s' % a.id)
    d['updated'] = now_iso()
    write(p, d)


def listing(a):
    print('ЗАДАЧИ')
    for f in sorted(glob.glob(os.path.join(TASKS, '*.json'))):
        t = read(f, {})
        print('  %-22s %-9s %-11s %s' % (t.get('id'), t.get('status'), t.get('machine', ''), (t.get('title') or '')[:70]))
    print('ЦЕЛИ')
    for gr in read(os.path.join(HERE, 'goals.json'), {}).get('groups', []):
        for it in gr.get('items', []):
            print('  %-12s %-9s %s' % (it.get('id'), it.get('status'), (it.get('title') or '')[:70]))
    print('РЕШЕНИЯ')
    for it in read(os.path.join(HERE, 'decisions.json'), {}).get('items', []):
        print('  %-6s %-8s %-9s %s' % (it.get('id'), it.get('status'), it.get('kind'), (it.get('title') or '')[:70]))


def stale(a):
    """08.12: задачи, которые висят без вестей (для ежечасного обхода архитектора). Только чтение.
    Идёт/пауза: нет записи dash.py и сдвига прогресса > 24 ч, или «похоже, закончилась» (100 % / процесс пропал > 30 мин).
    В очереди: нет записи > 72 ч. Ручной датчик прогресса (--done/--total) старше 24 ч у идущей задачи."""
    import time, urllib.request
    live = {}
    try:
        st = json.load(urllib.request.urlopen('http://127.0.0.1:8790/api/state', timeout=5))
        live = {t['id']: t for t in st.get('tasks', [])}
    except Exception as e:
        print('DASH внимание: страница не ответила (%s), сужу только по файлам' % str(e)[:60])
    now = time.time()
    n = 0
    for f in sorted(os.listdir(TASKS)):
        if not f.endswith('.json'):
            continue
        t = read(os.path.join(TASKS, f), {})
        s_ = t.get('status')
        if s_ not in ('running', 'paused', 'blocked', 'queued'):
            continue
        v = live.get(t.get('id'), {})
        try:
            upd = datetime.fromisoformat(t.get('updated')).timestamp()
        except Exception:
            upd = 0
        age_h = (now - upd) / 3600
        news_h = (now - v['news_ts']) / 3600 if v.get('news_ts') else age_h
        why = []
        if s_ in ('running', 'paused', 'blocked'):
            md = v.get('maybe_done')
            if md:
                why.append('похоже, закончилась (%s)' % md.get('why'))
            if news_h > 24:
                why.append('без вестей %.0f ч' % news_h)
            if s_ == 'running' and (t.get('progress') or {}).get('type') == 'manual' and age_h > 24:
                why.append('ручной прогресс не обновлялся %.0f ч' % age_h)
        elif age_h > 72:
            why.append('в очереди без записи %.0f сут' % (age_h / 24))
        if why:
            n += 1
            print('DASH stale %s [%s] %s — %s (владелец: %s)' % (t['id'], s_, (t.get('title') or '')[:60], '; '.join(why), t.get('owner') or '?'))
    if n:
        print('DASH: %d задач без вестей — обновить или закрыть: dashboard/dash.py task done ID --result "..." (README_ru.md)' % n)
    else:
        print('DASH: задач без вестей нет')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='what', required=True)
    t = sub.add_parser('task').add_subparsers(dest='act', required=True)
    x = t.add_parser('add')
    x.add_argument('id')
    for k in ('title', 'why', 'gives', 'owner', 'out', 'note', 'after', 'p9', 'log', 'regex', 'files', 'cmd', 'unit', 'eta', 'started'):
        x.add_argument('--' + k)
    x.add_argument('--machine', choices=['mac', 'gpu', 'mac+gpu'])
    x.add_argument('--status', choices=['running', 'queued', 'paused', 'blocked', 'done', 'failed', 'cancelled'])
    x.add_argument('--gpu-match', dest='gpu_match')
    x.add_argument('--mac-match', dest='mac_match')
    x.add_argument('--goal', action='append')
    x.add_argument('--pid', action='append', type=int)
    x.add_argument('--order', type=int)
    x.add_argument('--est-hours', dest='est_hours', type=float)
    x.add_argument('--done', type=float)
    x.add_argument('--total', type=float)
    x.add_argument('--percent', action='store_true')
    x.add_argument('--swap', action='store_true')
    ua = x
    x = t.add_parser('useful'); x.add_argument('id'); x.add_argument('--off', action='store_true')
    for x in (ua, x):
        x.add_argument('--useful', help='команда: печатает «годных всего» и «сбойных всего»; раз в 10 мин, предел 60 с')
        x.add_argument('--useful-hours', dest='useful_hours', type=float, help='окно, ч (по умолчанию 6)')
        x.add_argument('--useful-min', dest='useful_min', type=float, help='наименьший прирост годных за окно (по умолчанию 1)')
        x.add_argument('--bad-max', dest='bad_max', type=float, help='наибольшая доля сбойных в приросте, %%')
    x = t.add_parser('start'); x.add_argument('id'); x.add_argument('--pid', action='append', type=int); x.add_argument('--note')
    x = t.add_parser('progress'); x.add_argument('id'); x.add_argument('done_n', type=float); x.add_argument('total_n', type=float); x.add_argument('--note')
    x = t.add_parser('note'); x.add_argument('id'); x.add_argument('text')
    for k in ('pause', 'block'):
        x = t.add_parser(k); x.add_argument('id'); x.add_argument('--note')
    x = t.add_parser('done'); x.add_argument('id'); x.add_argument('--result'); x.add_argument('--fail', action='store_true'); x.add_argument('--cancel', action='store_true')
    g = sub.add_parser('goal').add_subparsers(dest='act', required=True)
    x = g.add_parser('set'); x.add_argument('id')
    for k in ('now', 'need', 'note'):
        x.add_argument('--' + k)
    x.add_argument('--status', choices=['todo', 'progress', 'blocked', 'risk', 'done'])
    x.add_argument('--num', nargs=2, type=float)
    d = sub.add_parser('dec').add_subparsers(dest='act', required=True)
    x = d.add_parser('add')
    x.add_argument('--id'); x.add_argument('--kind', required=True, choices=['decision', 'advice', 'change', 'reminder'])
    x.add_argument('--title', required=True); x.add_argument('--detail'); x.add_argument('--from', dest='frm')
    x.add_argument('--pri', type=int); x.add_argument('--due'); x.add_argument('--file')
    x = d.add_parser('close'); x.add_argument('id'); x.add_argument('--result'); x.add_argument('--drop', action='store_true')
    sub.add_parser('list')
    sub.add_parser('stale', help='задачи без вестей (для обхода)')
    a = ap.parse_args()
    {'task': task, 'goal': goal, 'dec': dec, 'list': listing, 'stale': stale}[a.what](a)
    if a.what not in ('list', 'stale'):
        try:  # сразу передать изменения сборщику и поднять помощника, если он не работает
            import dashsync
            dashsync.sync_once(run_probes=False)
            dashsync.start()
        except Exception as e:
            print('внимание: на страницу изменение попадёт позже (%s)' % e)


if __name__ == '__main__':
    main()
