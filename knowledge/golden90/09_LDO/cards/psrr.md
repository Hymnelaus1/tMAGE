# psrr — LDO PSRR

**Amaç:** 1 kHz / 100 kHz / 1 MHz, ILOAD=1 mA.

## Setup kuralları
- Vin'e `ac 1`
- 1 MHz = `1meg`

## Çalışan tb: `tb_psrr.sp`

## .meas kalıbı
```
.meas ac vdb_1k find vdb(vout) at=1k
.meas ac vdb_100k find vdb(vout) at=100k
.meas ac vdb_1m find vdb(vout) at=1meg
.meas ac psrr_1k_db param='-vdb_1k'
.meas ac psrr_100k_db param='-vdb_100k'
.meas ac psrr_1m_db param='-vdb_1m'
```

## Beklenen aralık (golden ± tol)
- `vdb_1k`: -60.6298 .. -49.6062 
- `vdb_100k`: -64.974 .. -53.1606 
- `vdb_1m`: -80.0959 .. -65.533 
- `psrr_1k_db`: 54.618 .. 55.618 dB
- `psrr_100k_db`: 58.5673 .. 59.5673 dB
- `psrr_1m_db`: 72.3145 .. 73.3145 dB

## LLM pitfall'ları
- Vref/vbias DC ideal kaynak olmalı (AC 0).
