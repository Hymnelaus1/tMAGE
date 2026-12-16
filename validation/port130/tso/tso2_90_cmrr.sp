.option post=2 measdgt=7
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include '/home/hym/tmagev3/circuits/tso/tso2_90.inc'
vdd vdd 0 1.2
vddp vddp 0 1.2 ac 1
vss vss 0 0
vind vipd 0 0.375 ac 1
xd vipd vnd vod vdd vss tso2_90
ld vod vnd 1meg
cd vnd 0 1meg
cld vod 0 1e-12
vinc vipc 0 0.375 ac 1
xc vipc vnc voc vdd vss tso2_90
lc voc vnc 1meg
cc vnc vca 1meg
vcx vca 0 0 ac 1
clc voc 0 1e-12
vinp vipp 0 0.375 ac 0
xp vipp vnp vop vddp vss tso2_90
lp vop vnp 1meg
cp vnp 0 1meg
clp vop 0 1e-12
.ac dec 20 1 1g
.meas ac ad_db find vdb(vod) at=100
.meas ac acm_db find vdb(voc) at=100
.meas ac aps_db find vdb(vop) at=100
.meas ac ad1k find vdb(vod) at=1k
.meas ac acm1k find vdb(voc) at=1k
.meas ac aps1k find vdb(vop) at=1k
.meas ac ad100k find vdb(vod) at=100k
.meas ac acm100k find vdb(voc) at=100k
.meas ac aps100k find vdb(vop) at=100k
.end
