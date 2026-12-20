"""Run verified APL binaries under local process and replay contracts."""
import contextlib
import hashlib
import json
import os
import resource
import sqlite3
import subprocess
import time
from pathlib import Path


def policy(entry):
    path = entry.with_suffix('.policy.json')
    value = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(value, dict) or value.keys() - {'wall_ms', 'address_mib', 'idempotent'}:
        raise ValueError('Unknown policy field')
    if type(value.get('idempotent', False)) is not bool:
        raise ValueError('Expected Boolean idempotent')
    for key in ('wall_ms', 'address_mib'):
        if key in value and (type(value[key]) is not int or not 1 <= value[key] <= 2**31-1):
            raise ValueError(f'Invalid {key}')
    return value


def run(binary, inputs, limits, schedule=None, tracing=False):
    def restrict():
        size = limits['address_mib'] * 1024**2
        resource.setrlimit(resource.RLIMIT_AS, (size, size))

    env = os.environ.copy()
    env.pop('APL_SCHEDULE', None)
    if schedule is not None:
        if not isinstance(schedule, list) or any(type(x) is not str for x in schedule):
            raise ValueError('Invalid schedule')
        env['APL_SCHEDULE'] = ' '.join(schedule)
    ms = limits.get('wall_ms', 10000 if tracing else None)
    start = time.monotonic_ns()
    try:
        proc = subprocess.run([binary, *map(str, inputs)], env=env, capture_output=True, text=True,
                              timeout=ms/1000 if ms else None,
                              preexec_fn=restrict if 'address_mib' in limits else None)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Execution exceeded wall time') from exc
    elapsed = (time.monotonic_ns()-start)/1e6
    if ms and elapsed > ms:
        raise ValueError('Execution exceeded wall time')
    if proc.returncode:
        raise ValueError(f'Native execution failed ({proc.returncode}) {proc.stderr[-180:]}')
    events = proc.stderr.splitlines()
    if schedule is not None and schedule != events:
        raise ValueError('Replay event mismatch')
    return dict(result=int(proc.stdout), events=events, wall_ms=round(elapsed, 3))


def execute(entry, source, compiler, build, folder, args):
    limits = policy(entry)
    tracing = bool(args.record or args.replay)
    if args.key is not None and (not args.key.strip() or tracing):
        raise ValueError('Use a nonempty key for ordinary runs only')
    if limits.get('idempotent') and not args.key:
        raise ValueError('Policy requires --key')
    digest = hashlib.sha256(source).hexdigest()
    inputs = args.inputs
    replay = None
    if args.replay:
        replay = json.loads(args.replay.read_text())
        if not isinstance(replay, dict) or replay['revision'] != digest or inputs:
            raise ValueError('Replay requires matching source and recorded inputs')
        inputs = replay['inputs']
        if not isinstance(replay['events'], list):
            raise ValueError('Invalid events')
    if not isinstance(inputs, list) or any(type(v) is not int or not -2**63 <= v < 2**63 for v in inputs):
        raise ValueError('Invalid i64 arguments')
    binary, _ = build(compiler, source, folder, tracing)
    if args.key:
        # Keep the lock until the result commits. Never persist failures.
        args.ledger.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.closing(sqlite3.connect(args.ledger, timeout=30)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS results (program TEXT, id TEXT, payload TEXT, value INTEGER, PRIMARY KEY(program,id))')
            db.execute('BEGIN IMMEDIATE')
            key = (str(entry.resolve()), args.key)
            payload = json.dumps([digest, inputs, limits], sort_keys=True)
            row = db.execute('SELECT payload,value FROM results WHERE program=? AND id=?', key).fetchone()
            if row:
                if row[0] != payload:
                    raise ValueError('Key already bound to different source, policy or inputs')
                return dict(result=row[1], reused=True)
            result = run(binary, inputs, limits)
            db.execute('INSERT INTO results VALUES (?,?,?,?)', (*key, payload, result['result']))
            return dict(result, reused=False)
    result = run(binary, inputs, limits, replay['events'] if replay else None, tracing)
    if replay and result['result'] != replay['result']:
        raise ValueError('Replay result mismatch')
    if args.record:
        trace = dict(revision=digest, inputs=inputs, events=result['events'], result=result['result'])
        with args.record.open('x') as out:
            json.dump(trace, out)
    return result
