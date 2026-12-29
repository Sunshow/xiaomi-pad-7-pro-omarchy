# SPDX-License-Identifier: MIT
"""Cross-check observations, not a boot authorization or device operation."""
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from cases import TESTS, MESSAGES, COMMANDS

INVALID = {'missing_disk','both','neither','disagree','bad_primary','bad_backup'}
ABSENT = 'missing_misc'
REGISTRATION = [
    'LAB directory code=3 size=200 offsets=8',
    'LAB registered vendor.boot-qti VINTF',
    'LAB directory code=2 size=164 offsets=0',
    'LAB handed original binder to reader',
]


def require(cond, what):
    if not cond:
        raise ValueError(what)


def reason(prop,table,raw,command,now,active,ok,merge):
    """A successful comparison here proves only the narrow synthetic case."""
    if prop!='_a' or now!=0:
        return 'current'
    if table!='b/3/0' or active!=1 or ok!=(1,1):
        return 'table'
    if raw!=0 or merge!=0:
        return 'snapshot'
    if command!=0:
        return 'inspect-command'
    return 'consistent'


def result(blob,binder):
    lines=blob.decode('utf8').splitlines()
    require(lines.count('LAB done')==1 and 'reboot: Power down' in lines[-1],'shutdown')
    require(not any('Kernel panic' in s or 'CANNOT LINK' in s for s in lines),'boot error')
    events=[s for s in lines if s.startswith(('LAB ','INPUT ','CLIENT ','BINDER ','READER '))]
    def take():
        require(events,'truncated')
        return events.pop(0)
    def expect(line):
        require(take()==line,line)
    observed, decisions = {}, {}
    for name,base,suffix,link in TESTS:
        expect('LAB begin '+name)
        table='?/0/0' if name in INVALID else {
            'baseline':'b/3/0', 'other':'a/3/0',
            'pending-a':'b/2/0', 'pending-b':'b/1/0'}[base]
        raw,source = MESSAGES.get(name,(0,0)) if link!='nomisc' else (-1,-1)
        cmd = -1 if link=='nomisc' else (1 if name=='old_command' else 2 if name in COMMANDS else 0)
        expect(f'INPUT tables={table} merge={raw} source={source} command={cmd}')
        prop=suffix or 'none'
        status=0
        if binder:
            expect('LAB private directory ready')
            if name==ABSENT:
                expect('LAB server exited status=6')
                status=6
            else:
                for row in REGISTRATION:
                    expect(row)
                if link=='nodisk':
                    for _ in range(2):
                        expect('READER code=7 exception=-8')
        else:
            expect('CLIENT prop='+prop)
            if name==ABSENT:
                expect('CLIENT init=0')
                status=92<<8
            else:
                expect('CLIENT init=1')
                expect('CLIENT slots=2')
        if status:
            decisions[name]='unavailable'
            observed[name]=None
        else:
            prefix=f'BINDER prop={prop} slots=2' if binder else 'CLIENT'
            match = re.fullmatch(prefix+r' suffix=_a,_b current=([01]) active=([01]) success=(-1|[01]),(-1|[01])'
                                 +(r' merge=([0-4])' if binder else ''),take())
            require(match,name+' invalid reply')
            now,active,a,b,*state=map(int,match.groups())
            expected=(int(prop=='_b'),int(base!='other' and name not in {'neither','both','missing_disk'}),
                      -1 if link=='nodisk' else int(name!='a_pending'),
                      -1 if link=='nodisk' else int(name!='b_pending'))
            observed[name]=(now,active,a,b)
            require(observed[name]==expected,name+' regression')
            if binder:
                expected_merge=0 if raw==2 and source==now else raw
                require(state==[expected_merge],name+' RPC merge status')
                decisions[name]=reason(prop,table,raw,cmd,now,active,(a,b),state[0])
        reads={'full':'64,8,0,0','nodisk':'0,8,0,0','nomisc':'0,0,0,0'}[link]
        expect(f'LAB end {name} status={status} reads={reads} unchanged=17301504')
    expect('LAB done')
    require(not events,'extra events')
    if binder:
        require([n for n,d in decisions.items() if d=='consistent']==['ab'],'unexpected acceptance')
    return observed,decisions


def test(d):
    records=[]
    for i in (2,3):
        direct=(d/f'matrix{i}.log').read_bytes()
        rpc=(d/f'binder{i}.log').read_bytes()
        libs,_=result(direct,False)
        remote,decisions=result(rpc,True)
        require(remote==libs,'Binder/ABI disagreement')
        records.append((remote,decisions))
        print('PASS',i,'paired cases',len(remote),'unchanged bytes',2*len(remote)*17301504)
    require(records[0]==records[1],'runs disagree')
    for name,decision in decisions.items():
        print(name,remote[name],decision)
    rejected=0
    for blob,binder in [(direct,False),(rpc,True)]:
        events=blob.splitlines(keepends=True)
        for i,line in enumerate(events):
            if not line.startswith((b'LAB ',b'INPUT ',b'CLIENT ',b'BINDER ',b'READER ')):
                continue
            for count in (0,2):
                sample=b''.join(events[:i]+[line]*count+events[i+1:])
                try:
                    result(sample,binder)
                except ValueError:
                    rejected+=1
                else:
                    raise ValueError('unexpected acceptance',line)
    print('PASS missing/duplicate event rejections',rejected)
    for a,b in [(b'current=0',b'current=1'),(b'active=1',b'active=0'),
                (b'success=1,1',b'success=1,0'),(b'merge=0',b'merge=3'),
                (b'command=0',b'command=1'),(b'tables=b/3/0',b'tables=?/0/0'),
                (b'prop=_a',b'prop=none'),(b'reads=64,',b'reads=0,'),
                (b'unchanged=17301504',b'unchanged=0'),(b'status=0',b'status=1')]:
        require(a in rpc,'sample')
        try:
            result(rpc.replace(a,b,1),True)
        except ValueError:
            continue
        raise ValueError(a)
    print('PASS ten changed-value rejections')

if __name__=='__main__':
    test(Path(sys.argv[1]))
