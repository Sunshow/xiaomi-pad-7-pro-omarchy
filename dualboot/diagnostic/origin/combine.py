# SPDX-License-Identifier: MIT
"""Build the M43 diagnostic, retaining the existing return and physical checks."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from layer import change, emit, ensure, pinned

ensure(Path.cwd().name=="probe" and Path.cwd().parent.name.startswith("bundle-m43.")
       and Path("/tmp") in Path.cwd().parents and Path("/.dockerenv").is_file(), "private lab")
pinned("match.inc","b03cb039b6e2d72db52d93bc979a30bee256f70e14b6cb4a7cb5e0e35f0a1ae6")
pinned("protected.h","378de98f416cf48f242354c15034da8643e90471f0670626d1996f50da382160")
pinned("together.inc","63ba06f38d937569cb82e06e663f2346aed1faafb0619cdd15859c1d73595d83")
pinned("descriptors.inc","f9ad9e24902d009e13b0dad3a286dcee6ba601c239f30d9749ecb9fb2eeffd4f")
pinned("verity.inc","074353b2263614e33ac347658f79c6600be5b5f51112032e0125ee7ca2c2259f")
pinned("origin.h","465656121e26e59ef3bacd8aa91756fcc04941d511a2868108c284582a118e77")
pinned("platform.h","1c227801881aa46c5ec4216b86c899943043d0670614705516e95111fcfe667e")
pinned("selection.cc","31b3cad75a8addde5b47c394d9feab5e8e13b7fe25181317be577dbefc27423f")
s=pinned("panel42.h","9d080c54e5feed2111f98412c1eaa5ec5e3a2aff5f69a8dc6db2494fc550cad7")
s=change(s,"    unsigned values","    const auto &o=origin::report;\n    const auto &v=volumes::audit43;\n    unsigned values")
s=change(s,"status,index38,f.labels,f.tables,f.flags,p.early,p.logical,p.late,p.current,p.next,p.ok,p.files",
         "status,f.flags,p.current,p.next,o.path,o.labels,o.present,o.size,o.alg,o.digest,o.mode,o.conflict")
s=change(s,"p.parts,p.mounted,p.unmounted,p.released,p.checks,r.maps,r.names,r.cleanup|p.cleanup,r.post,detail40,p.detail,err",
         "v.ready,v.reads,v.checked,v.removed,p.files,p.mounted,r.cleanup|p.cleanup,r.post,detail40,origin::kind,origin::phase,err?err:p.detail")
emit("panel43.h",s)
s=pinned("observe40.h","09c493f4ec4a9ef9c0a8ed1ce7a5e031fb251abe17112717d66791e2c73747ff")
s=change(s,"        detail40|=category40(s);","""        detail40|=category40(s);
        if (category40(s)&1) origin::classify(s,volumes::result.maps?8:1U<<row);""")
emit("observe43.h",s)
s=pinned("integrate42.h","d7268805f41af5b8e413a9b4ab98ade4e0ca6c20b55be9d3d69c1a87c948efbe")
s=change(s,"    volumes::Group audit;","    origin::inspect();\n    volumes::Group audit;")
s=change(s,"audit.unit[0].target,audit.unit[4].target","audit.unit[0].seal.id,audit.unit[4].seal.id")
s=change(s,"return code?code:volumes::result.post==1?0:554;",
         "return code?code:volumes::result.post==1?origin::report.refusal():554;")
emit("integrate43.h",s)
s=pinned("probe42.cc","07582d2ab0c9e65e0c71db8ddbb80d72d73cd66de9ea789800bd5570e585f344")
for old,new in [('volumes.h','protected.h'),('#include "panel42.h"','#include "origin.h"\n#include "panel43.h"'),
                ('observe40.h','observe43.h'),('#include "integrate42.h"','#include "platform.h"\n#include "integrate43.h"'),
                ('STORAGE42','STORAGE43')]:
    s=change(s,old,new)
emit("probe43.cc",s)
s=pinned("compile42.py","edcdafbe442194fa2f63574d91c8453700e8f6dcdc8617d614674c9081ca4468")
for old,new in [('M42','M43'),('bundle-m42.','bundle-m43.'),('probe42.cc','probe43.cc'),('storage=42','storage=43'),
                ('1cd9bf0506ce22beed924a406a55b2287d68fbe4ed8e7a3860eff2ec6544a4a8',
                 '49a4595432b8e9e0334468da113e21f170ce42bc675ad8f46fe4370f45766121')]:
    s=change(s,old,new)
emit("compile43.py",s)
