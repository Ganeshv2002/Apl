"""Design experiment only. No new APL syntax or compiler proof claims."""
import ctypes.util
import unittest

from apl_verify import MAX, solve


def obligations(step=1, increment=2, limit=MAX//2, start=0, bound=2):
    """Count n items at two units each, using mathematical integers plus i64 checks."""
    if any(type(v) is not int or v < 0 for v in (step,increment,limit,start,bound)):
        raise ValueError('Expected nonnegative integer parameters')
    declarations = f"""
    (set-option :timeout 3000)
    (declare-const x0 Int)
    (declare-const x1 Int)
    (declare-const x2 Int)
    (define-fun safe ((v Int)) Bool (and (<= (- {MAX+1}) v) (<= v {MAX})))
    (define-fun inv ((i Int) (acc Int)) Bool
        (and (<= 0 i) (<= i x0) (= acc (* {bound} i))))
    (define-fun next_i () Int (+ x1 {step}))
    (define-fun next_acc () Int (+ x2 {increment}))
    (assert (and (<= 0 x0) (<= x0 {limit}) (safe x0)))
    """
    state = '(and (inv x1 x2) (safe x1) (safe x2))'
    body = f'(and {state} (< x1 x0))'
    exit_state = f'(and {state} (>= x1 x0))'
    goals = {
        'initialization': ('true', f'(and (safe {start}) (inv 0 {start}))'),
        'preservation': (body, '(inv next_i next_acc)'),
        'safety': (body, '(and (safe next_i) (safe next_acc))'),
        'progress': (body, '(and (>= (- x0 x1) 0) (< (- x0 next_i) (- x0 x1)))'),
        'exit': (exit_state, '(= x2 (* 2 x0))'),
    }
    variables = {'x0':'length','x1':'cursor','x2':'total'}
    results = {}
    for name,(assumption,goal) in goals.items():
        script = declarations+f'(assert {assumption})'
        feasible,_ = solve(script,{})
        if feasible != 'sat':
            results[name] = ('unreachable' if feasible=='unsat' else 'unknown',{})
            continue
        status,model = solve(script+f'(assert (not {goal}))',variables)
        results[name] = ({'sat':'counterexample','unsat':'proved','unknown':'unknown'}[status],model)
    return results


@unittest.skipUnless(ctypes.util.find_library('z3'), 'Z3 unavailable')
class LoopDesign(unittest.TestCase):
    def test_correct_loop(self):
        self.assertEqual([v[0] for v in obligations().values()],['proved']*5)

    def test_mutants(self):
        for name,params in [('initialization',dict(start=1)),
                            ('preservation',dict(increment=3)),
                            ('safety',dict(limit=MAX)),
                            ('progress',dict(step=0,increment=0)),
                            ('exit',dict(bound=1,increment=1))]:
            with self.subTest(obligation=name):
                status, model = obligations(**params)[name]
                self.assertEqual(status,'counterexample')
                self.assertIn('length',model)
        self.assertEqual(obligations(limit=0)['progress'][0],'unreachable')
