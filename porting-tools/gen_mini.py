#!/usr/bin/env python3
"""Generate src/mame/mini.c and src/mame/mini.mak for the 0.125 tree.

Inputs
  * mini.c of the MAME Wii 0.134u4 port (list of wanted games)
  * the 0.125 tree (driver sources + mame.mak with per-driver object deps)
Outputs
  * mini.c    : DRIVER() list in 0.125 style, only games that exist in 0.125
  * mini.mak  : filtered copy of 0.125 mame.mak with matching CPUS/SOUNDS
  * report.txt: what was kept / dropped
"""
import re, sys, os, collections

WII_MINI_C, TREE, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
CLOSURE = sys.argv[4] if len(sys.argv) > 4 else None
NEEDED = set(open(CLOSURE).read().split()) if CLOSURE else None
SRC = os.path.join(TREE, 'src')
MAME = os.path.join(SRC, 'mame')

def read(p):
    return open(p, encoding='latin-1').read().replace('\r\n', '\n')

# ---------------------------------------------------------------- wanted games
wii_games = []
seen = set()
for line in read(WII_MINI_C).split('\n'):
    m = re.match(r'\s*DRIVER\(\s*(\w+)\s*\)(.*)', line)
    if m and m.group(1) not in seen:
        seen.add(m.group(1))
        wii_games.append((m.group(1), m.group(2).strip()))

# ------------------------------------------------- game -> driver file (0.125)
game_file = {}
gre = re.compile(r'^\s*GAMEL?\s*\(\s*[^,]+,\s*(\w+)\s*,\s*(\w+)\s*,', re.M)
game_parent = {}
drv_dir = os.path.join(MAME, 'drivers')
for fn in sorted(os.listdir(drv_dir)):
    if fn.endswith('.c'):
        for g, par in gre.findall(read(os.path.join(drv_dir, fn))):
            game_file.setdefault(g, fn[:-2])
            game_parent.setdefault(g, par)

# ------------------------------------------------------------ parse mame.mak
mak = read(os.path.join(MAME, 'mame.mak'))
lines = mak.split('\n')

def logical_blocks(lines):
    """Yield (start_index, end_index) of logical lines joined by backslashes."""
    i = 0
    while i < len(lines):
        j = i
        while lines[j].rstrip().endswith('\\') and j + 1 < len(lines):
            j += 1
        yield i, j
        i = j + 1

# locate pieces
idx_cpus_hdr = next(i for i, l in enumerate(lines) if l.startswith('CPUS +='))
# go back to the comment banner that precedes the first CPUS line
hdr_end = idx_cpus_hdr
while hdr_end > 0 and lines[hdr_end - 1].startswith('#'):
    hdr_end -= 1
header = lines[:hdr_end]                       # up to the CPU banner

idx_drvlibs = next(i for i, l in enumerate(lines) if l.startswith('DRVLIBS ='))
banner = idx_drvlibs
while banner > 0 and lines[banner - 1].startswith('#'):
    banner -= 1
# end of DRVLIBS definition
j = idx_drvlibs
while lines[j].rstrip().endswith('\\'):
    j += 1
drvlibs_lines = lines[idx_drvlibs:j + 1]
libs_all = re.findall(r'\$\(MAMEOBJ\)/([\w]+\.a)', '\n'.join(drvlibs_lines))

# library blocks: "$(MAMEOBJ)/x.a: \" + continuation lines
blocks = collections.OrderedDict()
i = j + 1
tail_start = None
while i < len(lines):
    m = re.match(r'\$\(MAMEOBJ\)/([\w]+\.a):\s*\\?\s*$', lines[i])
    if m:
        name = m.group(1)
        k = i
        body = []
        while lines[k].rstrip().endswith('\\') and k + 1 < len(lines):
            k += 1
            body.append(lines[k])
        blocks[name] = body
        i = k + 1
        continue
    if lines[i].startswith('# layout dependencies'):
        tail_start = i - 1
        break
    i += 1
tail = lines[tail_start:]

def objs(line):
    return re.findall(r'\$\((\w+)\)/([\w\.\-]+)\.o', line)

def driver_of(line):
    for var, name in objs(line):
        if var == 'DRIVERS':
            return name
    return None

# files that are #included by another driver (galdrvr.c -> galaxian.c ...)
alias = {}
for l in tail:
    m = re.match(r'\$\(DRIVERS\)/(\w+)\.o:\s*\$\(MAMESRC\)/drivers/(\w+)\.c', l)
    if m:
        alias[m.group(2)] = m.group(1)
for g in list(game_file):
    game_file[g] = alias.get(game_file[g], game_file[g])

# --------------------------------------------------- select games and files
kept_games, dropped_nofile, dropped_nomak = [], [], []
mak_drivers = set()
for body in blocks.values():
    for l in body:
        d = driver_of(l)
        if d:
            mak_drivers.add(d)

files_kept = set()
for g, cmt in wii_games:
    f = game_file.get(g)
    if f is None:
        dropped_nofile.append(g)
    elif f not in mak_drivers:
        dropped_nomak.append((g, f))
    else:
        kept_games.append((g, cmt))
        files_kept.add(f)

# clones need their parent in the driver list (-validate complains otherwise):
# add parents that live in a kept file; drop clones whose parent cannot be added
kept_names = set(g for g, _ in kept_games)
dropped_noparent = []
changed = True
while changed:
    changed = False
    for g, cmt in list(kept_games):
        par = game_parent.get(g, '0')
        if par not in ('0', '') and par not in kept_names:
            if par in game_file and game_file[par] in files_kept:
                kept_games.append((par, '')); kept_names.add(par); changed = True
            else:
                kept_games.remove((g, cmt)); kept_names.discard(g)
                dropped_noparent.append(g); changed = True
added_parents = [g for g, c in kept_games if c == '' and g not in seen]

# ------------------------------------------------------ filtered lib blocks
var_dir = {'DRIVERS': 'drivers', 'AUDIO': 'audio', 'MACHINE': 'machine', 'VIDEO': 'video'}
tok_re = re.compile(r'\$\((\w+)\)/([\w\.\-]+)\.o')
out_blocks = collections.OrderedDict()
for name, body in blocks.items():
    keep = []
    for l in body:
        toks = tok_re.findall(l)
        if not toks:
            continue
        if NEEDED is not None:
            toks = [t for t in toks if (var_dir.get(t[0], '?') + '/' + t[1]) in NEEDED]
            if not toks:
                continue
            keep.append('\t' + ' '.join('$(%s)/%s.o' % t for t in toks) + ' \\')
        else:
            d = driver_of(l)
            if d is None or d in files_kept:
                keep.append(l)
    if NEEDED is not None:
        if keep:
            out_blocks[name] = keep
    elif any(driver_of(l) for l in keep) or name == 'shared.a':
        out_blocks[name] = keep

# ------------------------------------------------ CPU / SOUND type discovery
objfiles = set()
for body in out_blocks.values():
    for l in body:
        for var, name in objs(l):
            objfiles.add((var, name))
cpu_re = re.compile(r'MDRV_CPU_(?:ADD_TAG|REPLACE)\s*\(\s*(?:"[^"]*"|\w+)\s*,\s*(\w+)|MDRV_CPU_ADD\s*\(\s*(\w+)')
snd_re = re.compile(r'MDRV_SOUND_(?:ADD_TAG|REPLACE)\s*\(\s*(?:"[^"]*"|\w+)\s*,\s*(\w+)|MDRV_SOUND_ADD\s*\(\s*(\w+)')
snd_extra = {'TMS5200': 'TMC0285', 'TMC0285': 'TMS5200'}  # 5220intf.c needs both
cpu_alias = {'R4600LE': 'R4600', 'R4650LE': 'R4650', 'R4700LE': 'R4700', 'R5000LE': 'R5000', 'QED5271LE': 'QED5271', 'RM7000LE': 'RM7000'}
cpus, sounds = set(), set()
cpu_users, snd_users = collections.defaultdict(set), collections.defaultdict(set)
for var, name in objfiles:
    d = var_dir.get(var)
    if not d:
        continue
    p = os.path.join(MAME, d, name + '.c')
    if not os.path.exists(p):
        continue
    t = read(p)
    for a, b in cpu_re.findall(t):
        c = cpu_alias.get(a or b, a or b)
        cpus.add(c); cpu_users[c].add(name)
    for a, b in snd_re.findall(t):
        s_ = a or b
        sounds.add(s_); snd_users[s_].add(name)

if CLOSURE and os.path.exists(CLOSURE + '.types'):
    for l in open(CLOSURE + '.types').read().split('\n'):
        if l.startswith('SOUND '):
            sounds.add(l[6:])
        elif l.startswith('CPU '):
            cpus.add(l[4:])
for k, v in snd_extra.items():
    if k in sounds:
        sounds.add(v)

# map type names -> names accepted by cpu.mak / sound.mak
cpu_mak = read(os.path.join(SRC, 'emu', 'cpu', 'cpu.mak'))
snd_mak = read(os.path.join(SRC, 'emu', 'sound', 'sound.mak'))
cpu_names = set(re.findall(r'\b([A-Z0-9_]+)\b', ' '.join(re.findall(r'filter ([^,]*),\$\(CPUS\)', cpu_mak))))
snd_names = set(re.findall(r'\b([A-Z0-9_]+)\b', ' '.join(re.findall(r'filter ([^,]*),\$\(SOUNDS\)', snd_mak))))
unknown_cpu = sorted(c for c in cpus if c not in cpu_names)
unknown_snd = sorted(s for s in sounds if s not in snd_names)

# keep the order of the original lists
def ordered(kind, wanted):
    res = []
    for l in lines:
        m = re.match(r'%s \+= (\w+)' % kind, l)
        if m and m.group(1) in wanted and m.group(1) not in res:
            res.append(m.group(1))
    return res
cpu_list = ordered('CPUS', cpus)
snd_list = ordered('SOUNDS', sounds)
missing_cpu = sorted(set(cpus) - set(cpu_list))
missing_snd = sorted(set(sounds) - set(snd_list))

# ----------------------------------------------------------------- write mini.mak
o = []
o.append('###########################################################################')
o.append('#')
o.append('#   mini.mak')
o.append('#')
o.append('#   MAME Wii "mini" subtarget, regenerated on top of the MAME 0.125 sources.')
o.append('#   Game list: taken from the MAME Wii 0.134u4 mini.c, reduced to the games')
o.append('#   that exist in 0.125. Object dependencies come from 0.125 mame.mak.')
o.append('#')
o.append('###########################################################################')
o.append('')
o.extend(header[:])
# strip the "mini/shared" introduction duplicates if any
o.append('#-------------------------------------------------')
o.append('# CPU cores required by the games in mini.c')
o.append('#-------------------------------------------------')
o.append('')
for c in cpu_list:
    o.append('CPUS += %s' % c)
o.append('')
o.append('#-------------------------------------------------')
o.append('# sound cores required by the games in mini.c')
o.append('#-------------------------------------------------')
o.append('')
for s in snd_list:
    o.append('SOUNDS += %s' % s)
o.append('')
o.append('')
o.append('#-------------------------------------------------')
o.append('# driver libraries; mini.o contains the list of drivers')
o.append('#-------------------------------------------------')
o.append('')
o.append('DRVLIBS = \\')
o.append('\t$(MAMEOBJ)/mini.o \\')
o.append('\t$(MAMEOBJ)/mini.a')
o.append('')
o.append('')
o.append('#-------------------------------------------------')
o.append('# driver objects: everything the games in mini.c')
o.append('# need, grouped as in the 0.125 mame.mak. They all go')
o.append('# in ONE archive so that objects shared between')
o.append('# manufacturers resolve regardless of order.')
o.append('#-------------------------------------------------')
o.append('')
order = [x for x in libs_all if x in out_blocks]
for name in order:
    o.append('# %s' % name[:-2])
    o.append('MINIOBJS += \\')
    body = out_blocks[name]
    for l in body:
        o.append(l)
    o.append('')
o.append('$(MAMEOBJ)/mini.a: $(MINIOBJS)')
o.append('')
o.append('')
# tail: layout deps + misc deps, only for kept drivers
o.append('#-------------------------------------------------')
o.append('# layout / misc dependencies')
o.append('#-------------------------------------------------')
o.append('')
ti = 0
tl = tail
while ti < len(tl):
    # collect a logical line
    k = ti
    while tl[k].rstrip().endswith('\\') and k + 1 < len(tl):
        k += 1
    chunk = tl[ti:k + 1]
    m = re.match(r'\$\(DRIVERS\)/([\w]+)\.o:', chunk[0])
    if m and (('drivers/' + m.group(1)) in NEEDED if NEEDED is not None else m.group(1) in files_kept):
        o.extend(chunk)
        o.append('')
    ti = k + 1
open(os.path.join(OUT, 'mini.mak'), 'w', encoding='latin-1', newline='').write('\n'.join(o).rstrip('\n') + '\n')

# ----------------------------------------------------------------- write mini.c
c = []
c.append('''/***************************************************************************

    mini.c

    mamedriv.c substitute file for the "mini" MAME Wii builds
    (MAME 0.125 base).

    The list of used drivers. Drivers have to be included here to be
    recognized by the executable.

    To save some typing, we use a hack here. This file is recursively
    #included twice, with different definitions of the DRIVER() macro. The
    first one declares external references to the drivers; the second one
    builds an array storing all the drivers.

***************************************************************************/

#include "driver.h"

#ifndef DRIVER_RECURSIVE

#define DRIVER_RECURSIVE

/* step 1: declare all external references */
#define DRIVER(NAME) extern game_driver driver_##NAME;
#include "mini.c"

/* step 2: define the drivers[] array */
#undef DRIVER
#define DRIVER(NAME) &driver_##NAME,
const game_driver * const drivers[] =
{
#include "mini.c"
	0	/* end of array */
};

#else	/* DRIVER_RECURSIVE */
''')
for g, cmt in kept_games:
    c.append('\tDRIVER( %s )%s' % (g, ('\t' + cmt) if cmt else ''))
c.append('')
c.append('#endif /* DRIVER_RECURSIVE */')
open(os.path.join(OUT, 'mini.c'), 'w', encoding='latin-1', newline='').write('\n'.join(c) + '\n')

# ---------------------------------------------------------------- report
r = []
r.append('games in Wii 0.134u4 mini.c : %d' % len(wii_games))
r.append('games kept for 0.125        : %d' % len(kept_games))
r.append('  dropped, game not in 0.125: %d' % len(dropped_nofile))
r.append('  dropped, driver file not in mame.mak: %d' % len(dropped_nomak))
r.append('  dropped, parent unavailable: %d' % len(dropped_noparent))
r.append('  parents added back: %d' % len(added_parents))
r.append('driver source files kept    : %d' % len(files_kept))
r.append('driver libraries kept       : %d of %d' % (len(out_blocks), len(libs_all) + 0))
r.append('CPU cores (%d): %s' % (len(cpu_list), ' '.join(cpu_list)))
r.append('SOUND cores (%d): %s' % (len(snd_list), ' '.join(snd_list)))
r.append('CPU types used but not in cpu list : %s' % ' '.join(missing_cpu))
r.append('SOUND types used but not in sound list: %s' % ' '.join(missing_snd))
r.append('CPU types unknown to cpu.mak : %s' % ' '.join(unknown_cpu))
r.append('SOUND types unknown to sound.mak : %s' % ' '.join(unknown_snd))
r.append('')
r.append('--- games dropped (not in 0.125) ---')
r.append(' '.join(dropped_nofile))
r.append('')
r.append('--- games dropped (driver file not buildable) ---')
r.append(' '.join('%s(%s)' % x for x in dropped_nomak))
open(os.path.join(OUT, 'report.txt'), 'w').write('\n'.join(r) + '\n')
print('\n'.join(r[:12]))
