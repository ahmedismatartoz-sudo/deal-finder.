import os as _os

# Su alcuni servizi Render la variabile del database ha un altro nome (Render non accetta DATABASE_URL se è già
# collegata da un Blueprint): si accettano anche DATABASE_URLS e SCOVO_DB_URL.
if not _os.environ.get("DATABASE_URL"):
    for _k in ("DATABASE_URLS", "SCOVO_DB_URL", "DB_URL"):
        if _os.environ.get(_k):
            _os.environ["DATABASE_URL"] = _os.environ[_k]
            break

# 8/12 (cliente: manutenzione): Render è al limite del numero di variabili. IMPOSTAZIONI raccoglie più impostazioni in
# una sola variabile, "CHIAVE=valore;CHIAVE2=valore2" (anche a capo). Valgono solo se la variabile vera non c'è: una
# variabile già impostata su Render vince sempre. Mai chiavi segrete qui (le chiavi restano variabili a sé).
for _riga in _os.environ.get("IMPOSTAZIONI", "").replace("\n", ";").split(";"):
    _k, _sep, _v = _riga.partition("=")
    _k = _k.strip()
    if _sep and _k and _k.replace("_", "").isalnum() and _k.upper() == _k and _k not in _os.environ:
        _os.environ[_k] = _v.strip()
