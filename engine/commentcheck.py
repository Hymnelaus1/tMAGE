"""Script checks for LLM-written sentences in the report and the tech brief (Task 2, user decision 2026-12-22). All three heuristics are DENEYSEL: no book source.
Rule (b) Turkish: a sentence needs at least 2 Turkish markers (Turkish letters c-cedilla, g-breve, dotless i, o-umlaut, s-cedilla, u-umlaut, or a word of TR_WORDS) and more Turkish than English function words (EN_WORDS).
Rule (c) cause or consequence: the sentence must contain a stem of CAUSE_STEMS (a sentence that only restates a value, with no reason or consequence, is dropped).
Rule (a) item: the sentence must cite an item id that exists in the report data (warning W#, observation O#, diagnosis G#, second run V1, failed/unmeasurable test id, non-ok tech check c#).
Drop reasons are counted by the callers under the keys of REASONS."""
import re

TR_CHARS = set("çğıöşüÇĞİÖŞÜ")
TR_WORDS = {"ve", "bir", "bu", "için", "ile", "olarak", "değil", "daha", "çok", "ama", "veya", "olan", "gibi", "kadar", "göre", "var", "yok", "de", "da", "ki", "her", "ise",
            "olduğu", "olabilir", "sonra", "önce", "nedeniyle", "çünkü", "ancak", "yani", "ayrıca", "hem", "mi", "mı", "ne", "den", "dan"}
EN_WORDS = {"the", "of", "is", "are", "and", "to", "with", "for", "this", "that", "which", "may", "can", "be", "because", "not", "in", "on", "by", "at", "it", "as", "was", "has", "have", "but", "or"}
CAUSE_STEMS = ("çünkü", "nedeniyle", "neden", "yüzünden", "dolayı", "sonucu", "sonucunda", "olduğundan", "olduğu için", "bu yüzden", "yüzden", "etkile", "bozar", "bozul", "yol açar", "yol aç",
               "azalt", "artır", "düşür", "yükselt", "sınırla", "gerektir", "risk", "kaynaklan", "sebep", "önler", "engelle", "güvenilmez", "güvenilir değil", "geçersiz", "yanlış", "sapma", "olabilir", "olur ")
REASONS = {"not_turkish": "Türkçe değil", "no_item": "belirli bir maddeye (kimlik) bağlı değil", "item_not_for_test": "madde bu teste ait değil (düz ok ölçüm yorumu)",
           "restates_value": "yalnız değeri tekrarlıyor (neden/sonuç yok)", "number": "sayı ya da isim veride yok", "limit": "cümle sınırı aşıldı"}


def _lower(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def is_turkish(s):
    words = re.findall(r"[A-Za-zçğıöşüÇĞİÖŞÜ]+", s)
    tr = sum(1 for w in words if _lower(w) in TR_WORDS or any(c in TR_CHARS for c in w))
    en = sum(1 for w in words if w.lower() in EN_WORDS)
    return tr >= 2 and tr > en


def has_cause(s):
    t = _lower(s) + " "
    return any(k in t for k in CAUSE_STEMS)


def cited_ids(s, allowed):
    toks = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", s))
    return toks & set(allowed)
