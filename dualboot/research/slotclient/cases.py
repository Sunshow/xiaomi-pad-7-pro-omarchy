# SPDX-License-Identifier: MIT
"""Synthetic Bionic and GPT data, never loaded into a tablet boot image."""
from struct import pack, pack_into

# The active bit and the current property vary independently. The last
# examples deliberately lack information and must not be accepted as A.
TESTS = [
    ('ab', 'baseline', '_a', 'full'),
    ('ba', 'other', '_b', 'full'),
    ('aa', 'other', '_a', 'full'),
    ('bb', 'baseline', '_b', 'full'),
    ('a_pending', 'pending-a', '_a', 'full'),
    ('b_pending', 'pending-b', '_b', 'full'),
    ('missing_prop', 'baseline', '', 'full'),
    ('missing_disk', 'baseline', '_b', 'nodisk'),
    ('missing_misc', 'baseline', '_a', 'nomisc'),
    ('neither', 'inactive', '_b', 'full'),
    ('both', 'both', '_b', 'full'),
    ('disagree', 'split', '_a', 'full'),
    ('bad_primary', 'primary-crc', '_a', 'full'),
    ('bad_backup', 'backup-crc', '_a', 'full'),
    ('unknown', 'baseline', '_a', 'full'),
    ('on_source', 'baseline', '_a', 'full'),
    ('on_target', 'baseline', '_a', 'full'),
    ('merging', 'baseline', '_a', 'full'),
    ('cancelled', 'baseline', '_a', 'full'),
    ('old_command', 'baseline', '_a', 'full'),
    ('recovery', 'baseline', '_a', 'full'),
    ('invalid_prop', 'baseline', '_x', 'full'),
]

MESSAGES = {
    'unknown': (1,0), 'on_source': (2,0), 'on_target': (2,1),
    'merging': (3,1), 'cancelled': (4,1),
}
COMMANDS = {'old_command':'bootonce-bootloader','recovery':'boot-recovery'}


def area(suffix, directory=False):
    """Legacy single-file property format supported by AOSP android-15.0.0_r1.
    Only for a standalone read-only component test. No property service.
    """
    if suffix not in ('', '_a', '_b', '_x'):
        raise ValueError('property input')
    props = {'ro.hardware':'muyu-lab', 'ro.boot.hardware':'muyu-lab',
             'ro.board.platform':'cliffs', 'ro.boot.bootdevice':'synthetic.ufshc'}
    if suffix:
        props['ro.boot.slot_suffix'] = suffix
    if directory:
        # Only exposed by the guest after the private directory is accepting
        # requests. Does not describe the presence or result of a HAL.
        props['servicemanager.ready'] = 'true'
    data = bytearray(20 + 92)  # root trie node and the dirty value backup
    nodes = {():0}
    def add(contents):
        start = len(data)
        data.extend(contents)
        data.extend(bytes(-len(data) % 4))
        return start
    def reference(offset, dest):
        if data[offset:offset+4] != bytes(4):
            raise ValueError('duplicate property key')
        pack_into('<I',data,offset,dest)
    for name, value in props.items():
        key = tuple(name.split('.'))
        for j in range(1,len(key)+1):
            if key[:j] not in nodes:
                label = key[j-1].encode('ascii')
                nodes[key[:j]] = add(pack('<5I',len(label),0,0,0,0)+label+b'\0')
        v = value.encode('ascii')
        reference(nodes[key]+4,add(pack('<I92s',len(v)<<24,v)+name.encode('ascii')+b'\0'))
    for parent, offset in nodes.items():
        children = [k for k in nodes if k and k[:-1]==parent]
        # A sorted right chain is a valid Bionic search tree.
        link = offset + 16
        for k in sorted(children,key=lambda k:(len(k[-1]),k[-1])):
            reference(link,nodes[k])
            link = nodes[k] + 12
    result = bytearray(128*1024)
    pack_into('<4I',result,0,len(data),len(props),0x504f5250,0xfc6ed0ab)
    result[128:128+len(data)] = data
    return bytes(result)


def samples(table, smoke, binder=False):
    selection = TESTS[:1] if smoke else TESTS
    rows, entries = [],[]
    for name, case, suffix, link in selection:
        value,_ = table(case)
        if len(value)!=9*4096 or value[4096:4104]!=b'EFI PART':
            raise ValueError('fixture format')
        entries.append(('samples/'+name,0o100400,value,0,0))
        status,source=MESSAGES.get(name,(0,0))
        rows.append('{"%s","%s",%d,%d,%d,%d,"%s"},'%
                    (name,suffix,link!='nodisk',link!='nomisc',status,source,COMMANDS.get(name,'')))
    for suffix in ('','_a','_b','_x'):
        entries.append(('samples/prop'+suffix,0o100444,area(suffix,binder),0,0))
    return '\n'.join(rows)+'\n', entries
