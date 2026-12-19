"""Replay two manually reviewed, tool-free P02 responses. No arbitrary submissions."""
import itertools
import json
from pathlib import Path
import subprocess as sp
import tempfile

APL = 'min(limit, balance - min(balance, credit))'
RUST = 'balance.checked_sub(balance.min(credit)).unwrap().min(limit)'
ROOT = Path(__file__).parent/'fixtures'


def replay():
    values = (0,1,20,60,95,2**63-1)
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        compiler = dest/'aplc'
        sp.run(['rustc','--edition=2021','-O','compiler/aplc.rs','-o',compiler],check=True)
        apl = (ROOT/'P02.apl').read_text().replace('return balance - min(balance, credit)','return '+APL)
        rs = (ROOT/'P02.rs').read_text().replace(RUST.removesuffix('.min(limit)'),RUST)
        rs += '''
fn main() {
    let v:Vec<i64> = std::env::args().skip(1).map(|s|s.parse().unwrap()).collect();
    println!("{}",solve(v[0],v[1],v[2]));
}
'''
        (dest/'case.apl').write_text(apl)
        (dest/'case.rs').write_text(rs)
        sp.run([compiler,'build',dest/'case.apl','-o',dest/'apl'],check=True)
        sp.run(['rustc','--edition=2021','-O','-C','overflow-checks=yes',
                dest/'case.rs','-o',dest/'rust'],check=True)
        result = {}
        for arm in ['apl','rust']:
            passed = 0
            for a,b,c in itertools.product(values,repeat=3):
                output = sp.check_output([dest/arm,str(a),str(b),str(c)],timeout=3)
                if output != f'{min(max(a-b,0),c)}\n'.encode():
                    raise ValueError((arm,a,b,c,output))
                passed += 1
            result[arm] = passed
        return result


if __name__=='__main__':
    print(json.dumps(replay()))
