import json,re,subprocess,sys
from pathlib import Path
src=Path('/home/hym/tmagev3/validation/recs/e11.py').read_text().split("res={}")[0]
src=src.replace("subprocess.run(['hspice','-i',tag+'.sp','-o',tag],capture_output=True)","subprocess.run(['bash','-c','source /home/hym/tmagev3/config/env.sh >/dev/null 2>&1; hspice -i %s.sp -o %s'%(tag,tag)],capture_output=True)")
exec(src)
import os; os.makedirs('meas',exist_ok=True); os.chdir('meas')
REF={'FCO90':62.04}
for n,ref in REF.items():
    c=json.load(open(f'../new/{n}.card.json')); c['dut_file']=c['dut_file']
    c['dut_file']=os.path.relpath(c['dut_file'],R) if os.path.isabs(c['dut_file']) else c['dut_file']
    [print(v,*gain(c,n,v)) for v in (0.72,0.73,0.75)]
