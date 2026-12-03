"""Run preallocated C++ evaluators; preserve historical experiment results."""
import argparse
import csv
import hashlib
import io
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess
import time
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
KINDS = ('toeplitz', 'circulant', 'unit-circulant')

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bin-dir', type=Path, default=ROOT/'build/reuse-budget')
    p.add_argument('--output', type=Path, default=HERE/'results-2026-11-30')
    p.add_argument('--repeats', type=int, default=11)
    args = p.parse_args()
    if args.repeats < 3:
        p.error('at least three repeats required')
    args.output.mkdir(parents=True, exist_ok=False)
    suffix = '.exe' if os.name == 'nt' else ''
    binaries = {name: args.bin_dir/(name+suffix) for name in ('shared_gh_test','reuse_memory','reuse_compare')}
    sources = [ROOT/'cpp/dynamic_matrix.hpp', ROOT/'cpp/packed_matrix.hpp', ROOT/'tools/tracked_heap.hpp',
               ROOT/'tools/vector_allocation_probe.hpp',
               ROOT/'tests/fixtures.txt', *[HERE.parent/'shared-gh'/f for f in ('problem.hpp','shared_matrix.hpp','test.cpp')],
               *[HERE/f for f in ('kernels.hpp','kernels.cpp','compare.cpp','memory.cpp','build.ps1','run.py')]]
    source_hashes = {f.relative_to(ROOT).as_posix(): sha(f) for f in sources}
    historic = {f.relative_to(ROOT).as_posix(): sha(f) for f in (HERE.parent/'shared-gh/results').glob('*') if f.is_file()}
    meta = dict(report_date='2026-11-30', timezone='Asia/Taipei', started_utc=datetime.now(timezone.utc).isoformat(),
                platform=platform.platform(), machine=platform.machine(), processor=platform.processor(),
                logical_cpu_count=os.cpu_count(), seed=20261130, repeats=args.repeats,
                compiler='Zig 0.13.0 / Clang 18.1.6; see compiler logs',
                flags='-std=c++17 -O3 -Wall -Wextra -Wpedantic -fno-lto; kernels also -fstack-usage',
                target='Zig native default; same host for all variants; not a firmware target',
                calibration='discarded doubling batches; min 128, max 262144; target >= 5 ms; multiple of 16',
                measurement='public *_into evaluation plus call/loop/input indexing; no setup, allocation, checksum or counters',
                sampling='11 sizes; 1 matrix per kind/size; 16 rotating vectors; shuffled variant order each repeat',
                empty_control='loop, argument passing and an out-of-line empty function; descriptive only, not subtracted',
                limitations=['no CPU affinity or frequency lock', 'no cache flushing', 'not per-call latency percentiles'],
                source_sha256=source_hashes, binary_sha256={n:sha(f) for n,f in binaries.items()}, commands=[], logs={})
    if os.name == 'nt':
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
            meta['cpu_name'] = winreg.QueryValueEx(key,'ProcessorNameString')[0].strip()
    def run(name, parameters):
        command = [str(binaries[name]), *map(str,parameters)]
        start = time.perf_counter()
        r = subprocess.run(command,cwd=ROOT,capture_output=True,text=True,check=True)
        meta['commands'].append(dict(name=name,arguments=list(map(str,parameters)),seconds=time.perf_counter()-start))
        meta['logs'][name+(':'+str(parameters[0]) if parameters else '')] = r.stderr
        print(r.stderr.strip() or r.stdout.strip(),flush=True)
        return r.stdout
    test = run('shared_gh_test',['tests/fixtures.txt'])
    (args.output/'correctness.log').write_text(test,encoding='utf-8')
    memory = run('reuse_memory',[])
    rows = list(csv.DictReader(io.StringIO(memory)))
    assert len(rows) == 165
    assert all(int(r['reuse_allocations_16_calls']) == int(r['reuse_extra_peak_bytes']) == 0 for r in rows)
    (args.output/'memory.csv').write_text(memory,encoding='utf-8')
    for kind in KINDS:
        print('Timing '+kind,flush=True)
        raw = run('reuse_compare',[kind,args.repeats])
        rows = list(csv.DictReader(io.StringIO(raw)))
        assert len(rows) == 11*6*args.repeats
        assert len({(r['N'],r['variant'],r['repeat']) for r in rows}) == len(rows)
        assert all(float(r['ns_per_call']) > 0 and int(r['iterations'])%16 == 0 for r in rows)
        (args.output/f'raw-{kind}.csv').write_text(raw,encoding='utf-8')
    shutil.copyfile(args.bin_dir/'kernels.su',args.output/'kernels.su')
    # Keep assembly outside committed results; stack_report emits the small audited excerpts.
    meta['assembly_sha256'] = sha(args.bin_dir/'kernels.s')
    meta['object_sha256'] = sha(args.bin_dir/'kernels.obj')
    assert source_hashes == {f.relative_to(ROOT).as_posix(): sha(f) for f in sources}, 'sources changed during run'
    assert historic == {f.relative_to(ROOT).as_posix(): sha(f) for f in (HERE.parent/'shared-gh/results').glob('*') if f.is_file()}, 'historical results changed'
    meta['historical_results_unchanged'] = True
    meta['finished_utc'] = datetime.now(timezone.utc).isoformat()
    meta['data_sha256'] = {f.name:sha(f) for f in args.output.iterdir() if f.is_file()}
    (args.output/'metadata.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Saved verified raw data and metadata: '+str(args.output),flush=True)

if __name__ == '__main__':
    main()
