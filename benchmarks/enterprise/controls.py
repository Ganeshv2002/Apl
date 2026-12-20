"""Trusted preflight only. Never give this module to a participant."""
from workloads import TASKS, SIZES, compile_run, expected, generate, inputs, update

FIXES = [
    {'charge':'min(x / 10, 475)'},
    {'discount':'x * 7 / 100'},
    {'base_credit':'min(x / 20, 400)','bonus_credit':'min(max(x - 5000, 0) / 50, 150)'},
    {'common':'min(x / 8, 800)','retail':'common(x)','partner':'common(x)'},
    {'taxable':'max(x - 750, 0)'},
    {'threshold':'max(x - 1000, 0)','cashback':'min(threshold(x) / 25, 425)'},
    {'plan0':'min(x / 3, 200)'}
]


def main():
    for case in range(1,8):
        starter = TASKS[case-1][0]
        fixed = update(case,0,starter,FIXES[case-1])
        for apl in [True,False]:
            files = generate(case,fixed,apl)
            if sum(s.count('\n') for s in files.values())!=SIZES[case-1]:
                raise ValueError(case)
            values = inputs(case,0)
            output,error = compile_run(case,fixed,apl,values)
            if error or output!=[expected(case,x) for x in values]:
                raise ValueError((case,apl,error,output[:3]))
            print(case,'apl' if apl else 'rust',len(output),flush=True)


if __name__=='__main__':
    main()
