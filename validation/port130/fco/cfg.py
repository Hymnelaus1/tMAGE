# ported by worker
V={}
V['fcpm']=dict(name='fcpm_90', bias_pins=False, vcm=0.72,
  P=dict(L={i:0.5 for i in range(1,9)},
         W={1:3,2:8,3:4,4:4,5:36,6:36,7:36,8:36}, Rb=10000,
         B=dict(m17=(2,0.5),mn17=(0.4,2.2),m18=(2,0.5),mn18=(0.3,2.5))))
V['fcpml']=dict(name='fcpml_90', bias_pins=True, vcm=0.72, bias_vals=(0.58,0.64),
  P=dict(L={i:1.0 for i in range(1,9)},
         W={1:12,2:12,3:9,4:12,5:54,6:54,7:54,8:99}, Rb=12000))
