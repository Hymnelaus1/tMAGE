#!/bin/bash
# sequential: 4 invocations x 18 runs
cd /home/hym/tmagev3
source config/env.sh
URL=http://100.113.87.120:11434
for M in qwen3:8b qwen3:4b-instruct; do
 for V in V1 V2; do
  tag=f0$(echo $V | tr 'V' 'v')
  python3 validation/llm_f0/run_f0.py --variant $V --url $URL --models $M --repeats 3 --tag $tag \
    --only TSO90,FCO90,tso1_90,tso2_90,fcpm_90,fcpml_90 \
    --bias TSO90:ibias_ua=20,fcpml_90:vbias_v=0.58,fcpml_90:vbias2_v=0.64 --execute || { echo "STOP rc=$?"; exit 1; }
 done
done
echo ALLDONE
