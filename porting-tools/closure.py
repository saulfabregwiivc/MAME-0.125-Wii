#!/usr/bin/env python3
"""Symbol closure over the MAME 0.125 driver-level objects.

usage: closure.py <obj-root-of-full-build> <mini.o> <out.txt>
Starts from the undefined symbols of mini.o and repeatedly adds every
object (mame/{drivers,audio,machine,video}/*.o) that defines a symbol some
selected object needs. Writes 'dir/name' lines.
"""
import sys, os, subprocess, collections
root, mini_o, out = sys.argv[1:4]
dirs = ['drivers', 'audio', 'machine', 'video']
objs = {}
for d in dirs:
    p = os.path.join(root, 'mame', d)
    if os.path.isdir(p):
        for f in os.listdir(p):
            if f.endswith('.o'):
                objs[d + '/' + f[:-2]] = os.path.join(p, f)

def nm(path):
    r = subprocess.run(['nm', '-g', path], capture_output=True, text=True).stdout
    defs, und, com = set(), set(), set()
    for l in r.splitlines():
        parts = l.split()
        if len(parts) == 2 and parts[0] in ('U', 'w', 'v'):
            if parts[0] == 'U':
                und.add(parts[1])
        elif len(parts) == 3:
            t, n = parts[1], parts[2]
            if t == 'C':
                com.add(n)
            elif t.upper() in 'TDRBSGV' or t in 'WwVi':
                defs.add(n)
    return defs, und, com

info = {k: nm(v) for k, v in objs.items()}
definer = collections.defaultdict(set)
commonder = collections.defaultdict(set)
for k, (d, u, c) in info.items():
    for s in d:
        definer[s].add(k)
    for s in c:
        commonder[s].add(k)

_, start_und, _ = nm(mini_o)
need = set()
queue = []
def want(sym):
    ds = definer.get(sym)
    if not ds:
        return
    for k in ds:
        if k not in need:
            need.add(k)
            queue.append(k)
for s in start_und:
    want(s)
while queue:
    k = queue.pop()
    for s in info[k][1]:
        want(s)
open(out, 'w').write('\n'.join(sorted(need)) + '\n')
print('objects in closure:', len(need), 'of', len(objs))

# ---- also find sound/CPU cores that driver-level objects call directly
import re
tree = sys.argv[4]          # 0.125 source tree (for sound.mak / cpu.mak)
def parse_groups(makpath, var, objvar_re):
    res = collections.defaultdict(set)        # object path -> set(names)
    names = None
    for l in open(makpath, encoding='latin-1').read().replace('\r\n', '\n').split('\n'):
        m = re.match(r'ifneq \(\$\(filter ([^,]*),\$\(%s\)\),\)' % var, l)
        if m:
            names = m.group(1).split()
            continue
        if l.startswith('endif'):
            names = None
            continue
        if names and re.match(r'\s*%sOBJS \+=' % var[:-1], l):
            for t in re.findall(r'\$\((?:SOUNDOBJ|CPUOBJ)\)/([\w\./\-]+)\.o', l):
                res[t].update(names)
    return res
snd_groups = parse_groups(os.path.join(tree, 'src/emu/sound/sound.mak'), 'SOUNDS', None)
cpu_groups = parse_groups(os.path.join(tree, 'src/emu/cpu/cpu.mak'), 'CPUS', None)

def collect(subdir, groups):
    base = os.path.join(root, 'emu', subdir)
    found = {}
    for dp, dn, fn in os.walk(base):
        for f in fn:
            if f.endswith('.o'):
                rel = os.path.relpath(os.path.join(dp, f), base)[:-2]
                found[rel] = os.path.join(dp, f)
    sym = collections.defaultdict(set)
    for rel, path in found.items():
        d, u, c = nm(path)
        for s_ in d:
            sym[s_].add(rel)
    return sym
snd_sym = collect('sound', snd_groups)
cpu_sym = collect('cpu', cpu_groups)
need_snd, need_cpu = set(), set()
all_und = set()
for k in need:
    all_und |= info[k][1]
for s_ in all_und:
    for rel in snd_sym.get(s_, ()):
        for nme in snd_groups.get(rel, ()):
            need_snd.add(nme)
    for rel in cpu_sym.get(s_, ()):
        for nme in cpu_groups.get(rel, ()):
            need_cpu.add(nme)
open(out + '.types', 'w').write('\n'.join(['SOUND ' + x for x in sorted(need_snd)] + ['CPU ' + x for x in sorted(need_cpu)]) + '\n')
print('direct sound refs:', len(need_snd), ' direct cpu refs:', len(need_cpu))
