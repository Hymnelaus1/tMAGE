* 06_LNA ft: M1 transit frequency (Razavi Fig 11.27 setup: gate driven by ac current, drain at ac ground), biased as in the LNA (Vgs, Vds from tb_op)
* EXPECT_SAT: m1
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
vg g0 0 dc 0.393
lg g0 g 1g
ib 0 g dc 0 ac 1u
vd d 0 0.66 ac 0
m1 d g 0 0 n12 w=240u l=0.1u nf=120
.op
.ac dec 40 1g 300g
.meas ac ft_hz when im(vd)=1u
.meas ac h21_lf find im(vd) at=1g
.end
