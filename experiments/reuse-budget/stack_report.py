"""Audit this Windows x64 Clang build. These are static owned-frame estimates,
not a runtime stack high-water measurement or a firmware-target stack budget.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path,default=HERE/'results-2026-11-30')
    p.add_argument('--assembly',type=Path,default=ROOT/'build/reuse-budget/kernels.s')
    args = p.parse_args()
    meta = json.loads((args.results/'metadata.json').read_text(encoding='utf-8'))
    assert hashlib.sha256(args.assembly.read_bytes()).hexdigest() == meta['assembly_sha256']
    su = args.results/'kernels.su'
    assert hashlib.sha256(su.read_bytes()).hexdigest() == meta['data_sha256']['kernels.su']
    frames = {}
    for line in su.read_text().splitlines():
        location, size, qualifier = line.split('\t')
        assert qualifier == 'static', 'Dynamic frame: manual analysis required'
        frames[location.rsplit(':',1)[1]] = int(size)
    assembly = args.assembly.read_text(encoding='utf-8')
    bodies = dict(re.findall(r'^\.seh_proc (\S+)\n(.*?)^\s*\.seh_endproc',assembly,re.M|re.S))
    # Check the compiler .su meaning against the real generated prologue:
    # pushed registers + stackalloc. On this build it excludes the 8-byte
    # incoming return address. The caller's home area is not added a second time.
    details = {}
    excerpts = []
    for symbol, size in frames.items():
        body = bodies[symbol]
        prologue = body.split('.seh_endprologue')[0]
        allocated = sum(map(int,re.findall(r'\.seh_stackalloc (\d+)',prologue)))
        allocated += 8*len(re.findall(r'\.seh_pushreg ',prologue))
        assert allocated == size, (symbol,allocated,size)
        calls = re.findall(r'^\s*callq\s+(\S+)',body,re.M)
        tails = re.findall(r'^\s*jmp\s+(\S+).*TAILCALL',body,re.M)
        details[symbol] = dict(frame_bytes=size, return_address_bytes=8, calls=calls, tail_calls=tails)
        excerpts.append(symbol+'\n'+ '\n'.join(line for line in body.splitlines()
                        if re.search(r'\.seh_(pushreg|stackalloc|endprologue)|\bcallq\b|TAILCALL',line)))
    def symbol(fragment):
        matches = [s for s in frames if fragment in s]
        assert len(matches) == 1, (fragment,matches)
        return matches[0]
    def frame(fragment):
        return frames[symbol(fragment)]+8
    # Fail closed if code generation changes the audited call graph.
    pw = symbol('reuse_budget18evaluate_recursive')
    api = symbol('SharedPlan14recursive_into')
    assert api in details[pw]['calls']
    packed = {b:symbol('packed_detail18evaluate_recursiveILb'+str(b)) for b in (0,1)}
    compact = {b:symbol('shared_gh_detail9recursiveILb'+str(b)) for b in (0,1)}
    for b in (0,1):
        assert set(details[packed[b]]['calls']) == {packed[0],packed[b]}
        assert set(details[compact[b]]['calls']) == {packed[0],compact[b]}
        assert not details[packed[b]]['tail_calls'] and not details[compact[b]]['tail_calls']
    brute_wrapper = symbol('reuse_budget14evaluate_brute')
    assert symbol('brute_force_circulant_into') in details[brute_wrapper]['tail_calls']
    for frag in ('shared_gh_detail9iterative','packed_detail18evaluate_iterative'):
        assert 'memmove' in details[symbol(frag)]['calls']
        assert 'memmove' in details[symbol(frag)]['tail_calls']
    check = frame('SharedPlan5check')
    wrapper_recursive = frame('reuse_budget18evaluate_recursive')+frame('SharedPlan14recursive_into')
    wrapper_iterative = frame('reuse_budget18evaluate_iterative')
    rows = []
    for kind in ('toeplitz','circulant','unit-circulant'):
        for exponent in range(11):
            n, depth = 1 << exponent, max(1,exponent)
            for variant in ('brute','expanded_iterative','compact_iterative','expanded_recursive','compact_recursive'):
                unit = int(kind == 'unit-circulant')
                shared = variant.startswith('compact') and kind != 'toeplitz'
                is_recursive = variant.endswith('recursive')
                unknown = ''
                if variant == 'brute':
                    if kind == 'toeplitz':
                        value = frame('reuse_budget14evaluate_brute')+frame('brute_force_toeplitz_into')+frame('detail14check_toeplitz')
                    else:
                        value = max(frame('reuse_budget14evaluate_brute'),frame('brute_force_circulant_into'))
                elif is_recursive:
                    # A path can switch from shared G/H to packed F, but cannot
                    # switch back. Use the maximum over every switch depth.
                    packed_size = frames[packed[0]]+8
                    own = frames[compact[unit] if shared else packed[unit]]+8
                    path = max(k*own+(depth-k)*packed_size for k in range(1,depth+1))
                    value = wrapper_recursive+max(check,path)
                else:
                    helper = frame('shared_gh_detail9iterative' if shared else 'packed_detail18evaluate_iterative')
                    nested = frame('shared_gh_detail16multiply_compact') if shared else 0
                    value = wrapper_iterative+max(check,helper+nested)
                    # M includes memmove's incoming return address and own frame.
                    unknown = f'max({value}, {wrapper_iterative+helper} + M_memmove)'
                rows.append(dict(N=n,kind=kind,variant=variant,recursive_frames=depth if is_recursive else 0,
                                 owned_stack_path_bound_bytes=value,external_stack_formula=unknown,
                                 scope='valid input; excludes caller objects, caller home area, exceptions, interrupts and external runtime frames'))
    with (args.results/'stack-estimates.csv').open('w',newline='',encoding='utf-8') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    (args.results/'stack-frames.json').write_text(json.dumps(details,indent=2)+'\n',encoding='utf-8')
    (args.results/'stack-assembly-excerpts.txt').write_text('\n\n'.join(excerpts)+'\n',encoding='utf-8')
    print('PASS: all .su frames match assembly prologues; audited recursion and tail-call graph; 165 static estimates')

if __name__ == '__main__':
    main()
