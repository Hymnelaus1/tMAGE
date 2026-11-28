# psrr — PSRR

**Amaç:** |vref/vdd| 1 kHz ve 1 MHz.

## Setup kuralları
- VDD kaynağına `ac 1`; vbias DC sabit
- CL=1 pF
- PSRR = -vdb(vref)

## Çalışan tb: `tb_psrr.sp`

## .meas kalıbı
```
.meas ac psrr_dc_db param='-vdb_dc'
.meas ac vdb_dc find vdb(vref) at=1
.meas ac psrr_1k_db param='-vdb_1k'
.meas ac vdb_1k find vdb(vref) at=1k
.meas ac psrr_1m_db param='-vdb_1m'
.meas ac vdb_1m find vdb(vref) at=1meg
```

## Beklenen aralık (golden ± tol)
- `psrr_dc_db`: 35.3604 .. 36.3604 dB
- `vdb_dc`: -39.4465 .. -32.2744 
- `psrr_1k_db`: 35.3601 .. 36.3601 dB
- `vdb_1k`: -39.4461 .. -32.274 
- `psrr_1m_db`: 15.6831 .. 16.6831 dB
- `vdb_1m`: -17.8014 .. -14.5648 

## LLM pitfall'ları
- AC'yi vbias'a koymak yanlış.
- 1 MHz için `1meg` (`1m` = milli!).
