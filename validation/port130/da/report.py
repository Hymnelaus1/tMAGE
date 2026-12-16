import json,math
def nv(s):
    from lib import num; return num(s)
out=[]
rows={}
for n,dut in [('amp','amp_90'),('fdiff','wide_amp_fdiff_90')]:
    r=json.load(open(n+'/results.json')); a=r['ac']; op=r['op']; g=lambda e,k: abs(nv(op[e][k]))
    CL=1e-12; gm1=g('m1','gm'); gi=g('m2','gds'); gl=g('m4','gds')
    cout=CL+g('m2','cdtot')+g('m4','cdtot'); it=g('mt','id')
    d={}
    d['gm1']=gm1;d['gds_in']=gi;d['gds_load']=gl;d['Cout']=cout;d['Itail']=it
    d['idd']=r['dc']['idd_a'];d['P_uW']=r['dc']['idd_a']*1.2*1e6
    if n=='amp':
        ad=gm1/(gi+gl); d['Ad_pred_db']=20*math.log10(ad); d['Ad_meas_db']=a['ad_db']
        d['BW_pred']=(gi+gl)/(2*math.pi*cout); d['BW_meas']=a['bw_hz']
        d['UGF_meas']=a['ugf_hz']; d['UGF_pred(GBW)']=gm1/(2*math.pi*cout)
        d['PM_ol']=180+a['pm_ol_deg']; d['PM_lstb']=r['fol']['pm_f']
        d['Acm_db']=a['acm_db']; d['CMRR_db']=a['ad_db']-a['acm_db']
        gm3=g('m3','gm'); gt=g('mt','gds')
        d['Acm_pred_db']=20*math.log10(gt/(2*gm3)); d['CMRR_pred']=d['Ad_pred_db']-d['Acm_pred_db']
        d['PSRR_p']=a['ad_db']-a['apsp_db']; d['PSRR_n']=a['ad_db']-a['apsn_db']
        d['PSRR_p_1M']=a['ad_1m']-a['apsp_1m']
        d['Vos_mV']=(r['dc']['vout_v']-r['vcm'])*1e3
        t=r['tran_fol']; d['SR_pos']=t['sr_pos_pk']*1e-6; d['SR_neg']=abs(t['sr_neg_pk'])*1e-6
        d['SR_pred']=it/cout*1e-6; d['SR_min']=min(d['SR_pos'],d['SR_neg'])
    else:
        gmL=g('m4','gm'); G=gmL+gi+gl
        d['gm_load']=gmL
        add=gm1/G; d['AdDiff_pred_db']=20*math.log10(add); d['AdDiff_meas_db']=a['addiff_db']
        d['AdSE_pred_db']=20*math.log10(add/2); d['AdSE_meas_db']=a['ad_db']
        d['BW_pred']=G/(2*math.pi*cout); d['BW_meas_se']=a['bw_hz']; d['BW_meas_diff']=a['bwdiff_hz']
        d['Acm_se_db']=a['acm_db']; d['CMRR_se_db']=a['ad_db']-a['acm_db']
        d['PSRR_p']=a['ad_db']-a['apsp_db']; d['PSRR_n']=a['ad_db']-a['apsn_db']
        d['Vos_mV']=(r['dc']['vout_v']-r['dc']['vdn_v'])*1e3
        d['Vout_dc']=r['dc']['vout_v']
        t=r['tran_diff']; d['SR_pos']=t['sr_pos_pk']*1e-6; d['SR_neg']=abs(t['sr_neg_pk'])*1e-6
        t=r['tran_fol']; d['SRfol_pos']=t['sr_pos_pk']*1e-6; d['SRfol_neg']=abs(t['sr_neg_pk'])*1e-6
        d['SR_pred']=it/cout*1e-6; d['SR_min']=min(d['SR_pos'],d['SR_neg'])
    rows[n]=d
json.dump(rows,open('summary.json','w'),indent=1)
for n,d in rows.items():
    print(n); [print(' ',k,'%.5g'%v) for k,v in d.items()]
