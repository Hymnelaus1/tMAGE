# comp_kickback — giriş tepki (kickback)

**Amaç:** Girişler 1 kΩ kaynak direnciyle sürülürken clk kenarı sonrası girişte oluşan tepe bozulma.
**Setup:** `rsp sp inp 1k`, `rsn sn inn 1k` (kaynak düğümü sp/sn ideal). Ölçüm: `.meas tran kb_p_max_v max par('v(inp)-v(sp)') from=0.05n to=2n` (+min, inn için de, ve diferansiyel `(v(inp)-v(inn))-(v(sp)-v(sn))`).
**Beklenen (Vid = 10 mV):** inp tepe |ΔV| = 99.8 mV (min −99.8, max +77.9 mV); diferansiyel tepe 16.2 mV. Büyük kısmı ortak mod (tail/input-pair Cgs-Cgd üzerinden clk kuplajı), diferansiyel kısım küçük.
**LLM tuzakları:** (1) kaynağı direnç olmadan ideal sürmek → kickback 0 görünür; (2) v(inp) mutlak değerine bakmak, kaynak düğümüyle farkı almamak; (3) sadece diferansiyel veya sadece tek-uç raporlamak; hangisi olduğu belirtilmeli.
