"""Multilingual shared memory: one fix, every language.

A ticket in Hindi/Spanish/French/German/Portuguese is normalised to the
canonical English signal vocabulary before Triage searches Meko, so it
reuses a fix that was approved from an English ticket (and vice versa:
the stored record carries the canonical signals head). The customer reply
is rendered back in the ticket's language. Deterministic lexicon, no
external translation service — swap `normalize()` for an MT model and the
memory contract is unchanged.
"""
from __future__ import annotations
import re, unicodedata

# (phrase, canonical English signal, language)
LEXICON = [
    # Hindi (roman + Devanagari)
    ("connection pool khatm", "connection pool exhausted too many connections", "hi"),
    ("database connection nahi mil raha", "connection pool exhausted too many connections", "hi"),
    ("कनेक्शन पूल खत्म", "connection pool exhausted too many connections", "hi"),
    ("memory khatm ho gayi", "out of memory oom heap memory leak", "hi"),
    ("मेमोरी खत्म", "out of memory oom heap memory leak", "hi"),
    ("certificate expire ho gaya", "tls certificate expired ssl handshake failure", "hi"),
    ("प्रमाणपत्र समाप्त", "tls certificate expired ssl handshake failure", "hi"),
    ("dns nahi chal raha", "dns nxdomain name resolution failing", "hi"),
    ("disk bhar gayi", "disk full no space left inode", "hi"),
    ("डिस्क भर गई", "disk full no space left inode", "hi"),
    ("token expire ho gaya", "401 unauthorized token expired auth failing", "hi"),
    ("query bahut slow hai", "slow query timeout full table scan", "hi"),
    ("queue me backlog hai", "queue backlog consumer lag dead letter", "hi"),
    ("deploy ke baad crash", "deploy crashloop pod restart rollback", "hi"),
    ("rate limit lag gaya", "429 rate limit throttled quota exceeded", "hi"),
    # Spanish
    ("pool de conexiones agotado", "connection pool exhausted too many connections", "es"),
    ("demasiadas conexiones", "too many connections connection pool exhausted", "es"),
    ("sin memoria", "out of memory oom heap memory leak", "es"),
    ("certificado caducado", "tls certificate expired ssl handshake failure", "es"),
    ("certificado expirado", "tls certificate expired ssl handshake failure", "es"),
    ("error de dns", "dns nxdomain name resolution failing", "es"),
    ("disco lleno", "disk full no space left inode", "es"),
    ("token caducado", "401 unauthorized token expired auth failing", "es"),
    ("consulta lenta", "slow query timeout full table scan", "es"),
    ("cola atrasada", "queue backlog consumer lag dead letter", "es"),
    ("despliegue falla", "deploy crashloop pod restart rollback", "es"),
    ("límite de velocidad", "429 rate limit throttled quota exceeded", "es"),
    ("limite de velocidad", "429 rate limit throttled quota exceeded", "es"),
    # French
    ("pool de connexions épuisé", "connection pool exhausted too many connections", "fr"),
    ("trop de connexions", "too many connections connection pool exhausted", "fr"),
    ("mémoire insuffisante", "out of memory oom heap memory leak", "fr"),
    ("certificat expiré", "tls certificate expired ssl handshake failure", "fr"),
    ("erreur dns", "dns nxdomain name resolution failing", "fr"),
    ("disque plein", "disk full no space left inode", "fr"),
    ("jeton expiré", "401 unauthorized token expired auth failing", "fr"),
    ("requête lente", "slow query timeout full table scan", "fr"),
    ("file d'attente bloquée", "queue backlog consumer lag dead letter", "fr"),
    ("déploiement en échec", "deploy crashloop pod restart rollback", "fr"),
    ("limite de débit", "429 rate limit throttled quota exceeded", "fr"),
    # German
    ("verbindungspool erschöpft", "connection pool exhausted too many connections", "de"),
    ("zu viele verbindungen", "too many connections connection pool exhausted", "de"),
    ("speicher voll", "out of memory oom heap memory leak", "de"),
    ("zertifikat abgelaufen", "tls certificate expired ssl handshake failure", "de"),
    ("dns-fehler", "dns nxdomain name resolution failing", "de"),
    ("festplatte voll", "disk full no space left inode", "de"),
    ("token abgelaufen", "401 unauthorized token expired auth failing", "de"),
    ("langsame abfrage", "slow query timeout full table scan", "de"),
    ("warteschlange gestaut", "queue backlog consumer lag dead letter", "de"),
    ("deployment stürzt ab", "deploy crashloop pod restart rollback", "de"),
    ("ratenlimit erreicht", "429 rate limit throttled quota exceeded", "de"),
    # Portuguese
    ("pool de conexões esgotado", "connection pool exhausted too many connections", "pt"),
    ("muitas conexões", "too many connections connection pool exhausted", "pt"),
    ("sem memória", "out of memory oom heap memory leak", "pt"),
    ("certificado expirado", "tls certificate expired ssl handshake failure", "pt"),
    ("erro de dns", "dns nxdomain name resolution failing", "pt"),
    ("disco cheio", "disk full no space left inode", "pt"),
    ("token expirado", "401 unauthorized token expired auth failing", "pt"),
    ("consulta lenta", "slow query timeout full table scan", "pt"),
    ("fila atrasada", "queue backlog consumer lag dead letter", "pt"),
    ("deploy falhando", "deploy crashloop pod restart rollback", "pt"),
    ("limite de taxa", "429 rate limit throttled quota exceeded", "pt"),
]

_STOP = {
    "es": "el la los las de en y está no se ha con por para".split(),
    "fr": "le la les de en et est ne se avec pour sur".split(),
    "de": "der die das und ist nicht mit für auf den".split(),
    "pt": "o a os as de em e está não com por para".split(),
    "hi": "hai nahi ho gaya gayi me ke baad bahut".split(),
}

def _fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s.lower())
                   if not unicodedata.combining(c))

def _tokens(s: str) -> list[str]:
    stops = {w for v in _STOP.values() for w in v}
    return [t for t in re.findall(r"[a-z0-9]+", _fold(s)) if t not in stops]

def _phrase_matches(phrase: str, low: str, text_tokens: list[str]) -> bool:
    # Exact, or accent/stopword-tolerant: "le pool de connexions est
    # épuisé" matches lexicon "pool de connexions épuisé".
    if phrase in low:
        return True
    pt = _tokens(phrase)
    return bool(pt) and any(text_tokens[i:i + len(pt)] == pt
                            for i in range(len(text_tokens) - len(pt) + 1))

def normalize(text: str, language: str | None = None) -> dict:
    """Detect language + append canonical signals for Meko search/classify."""
    low = text.lower()
    text_tokens = _tokens(text)
    votes: dict[str, int] = {}
    matched, canonical_bits = [], []
    if re.search(r"[\u0900-\u097F]", text):
        votes["hi"] = votes.get("hi", 0) + 3
    for phrase, canonical, lang in LEXICON:
        if _phrase_matches(phrase, low, text_tokens):
            votes[lang] = votes.get(lang, 0) + 3
            matched.append(phrase)
            if canonical not in canonical_bits:
                canonical_bits.append(canonical)
    words = set(re.findall(r"[a-zà-ÿ]+", low))
    for lang, stops in _STOP.items():
        hits = len(words & set(stops))
        if hits >= 2:
            votes[lang] = votes.get(lang, 0) + hits
    lang = language or (max(votes, key=votes.get) if votes else "en")
    canonical = text if not canonical_bits else text + " | " + " ".join(canonical_bits)
    return {"language": lang, "canonical": canonical, "matched_phrases": matched,
            "shared_memory": bool(canonical_bits)}

_REPLIES = {
    "en": ("This is a known issue ({key}). Verified fix: {fix} We are applying it now and will confirm: {verify}",
           "We have identified the cause ({key}): {cause} Fix in progress: {fix}",
           "This needs a specialist. We have escalated it with the full context attached; you will not need to repeat anything."),
    "hi": ("Yeh ek known issue hai ({key}). Verified fix: {fix} Hum abhi apply kar rahe hain, phir confirm karenge: {verify}",
           "Cause mil gaya hai ({key}): {cause} Fix chal raha hai: {fix}",
           "Iske liye specialist chahiye. Humne poori context ke saath escalate kar diya hai; aapko kuch repeat nahi karna padega."),
    "es": ("Es un problema conocido ({key}). Corrección verificada: {fix} La estamos aplicando y confirmaremos: {verify}",
           "Identificamos la causa ({key}): {cause} Corrección en curso: {fix}",
           "Esto necesita un especialista. Lo escalamos con todo el contexto; no tendrá que repetir nada."),
    "fr": ("C'est un problème connu ({key}). Correctif vérifié : {fix} Nous l'appliquons et confirmerons : {verify}",
           "Cause identifiée ({key}) : {cause} Correctif en cours : {fix}",
           "Cela nécessite un spécialiste. Nous avons escaladé avec tout le contexte ; vous n'aurez rien à répéter."),
    "de": ("Dies ist ein bekanntes Problem ({key}). Verifizierte Lösung: {fix} Wir wenden sie jetzt an und bestätigen: {verify}",
           "Ursache gefunden ({key}): {cause} Lösung läuft: {fix}",
           "Hierfür ist ein Spezialist nötig. Wir haben mit dem vollständigen Kontext eskaliert; Sie müssen nichts wiederholen."),
    "pt": ("Este é um problema conhecido ({key}). Correção verificada: {fix} Estamos aplicando e confirmaremos: {verify}",
           "Causa identificada ({key}): {cause} Correção em andamento: {fix}",
           "Isso precisa de um especialista. Escalamos com todo o contexto; você não precisará repetir nada."),
}

def customer_reply(language: str, status: str, key: str, fix: str,
                   cause: str = "", verify: str = "") -> str:
    known, fresh, escalated = _REPLIES.get(language, _REPLIES["en"])
    tpl = known if status == "reused" else escalated if "escalat" in status else fresh
    return tpl.format(key=key, fix=fix, cause=cause, verify=verify)
