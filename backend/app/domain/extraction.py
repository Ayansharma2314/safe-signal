"""Rule-based information extraction plus safe merging of LLM output.

Rules always run. The LLM, when configured, can add a better title, a location
phrase and controlled-vocabulary signals. Safety fields are still normalised
here, and the LLM can never write a priority.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from .taxonomy import (
    ALLOWED_FLAGS,
    CATEGORY_META,
    CATEGORY_ORDER,
    FLAG_LABELS,
    PEOPLE_BUCKETS,
    Category,
)

_CATEGORY_TERMS: dict[str, list[tuple[str, int]]] = {
    "collision": [
        (r"\b(?:crash(?:ed|es)?|collision|collided|rear[- ]ended|hit[- ]and[- ]run|knocked down|multi[- ]vehicle|pile[- ]up|road accident)\b", 3),
        (r"衝突|事故|追突|接触|はねられ", 3),
        (r"\b(?:car|truck|lorry|bus|van|taxi|motorcycle|cyclist|scooter|vehicle)\b", 1),
    ],
    "fire": [
        (r"\b(?:fire|flames|burning|blaze|smoke|smouldering)\b", 3),
        (r"火災|火事|煙|出火|炎上", 3),
    ],
    "medical": [
        (r"\b(?:unconscious|collapsed|heart attack|seizure|not breathing|medical emergency|overdose|heatstroke)\b", 3),
        (r"倒れ|意識不明|救急|心臓発作|けいれん|熱中症", 3),
        (r"\b(?:injured|bleeding|wounded)\b", 2),
        (r"負傷|出血|けが", 2),
    ],
    "flood": [
        (r"\b(?:flood(?:ed|ing)?|submerged|burst pipe|water main|overflow(?:ing)?|standing water|water level)\b", 3),
        (r"冠水|浸水|漏水|出水|水浸し", 3),
    ],
    "crime": [
        (r"\b(?:robbery|theft|shoplifting|assault|fight(?:ing)?|vandalism|suspicious|weapon|gun|knife|break[- ]in|shooting|stabbed)\b", 3),
        (r"窃盗|強盗|暴行|けんか|不審|破壊|刺され|発砲", 3),
    ],
    "infrastructure": [
        (r"\b(?:signal failure|signal (?:box|cabinet|control box)|traffic lights?|flashing amber|power outage|power cut|streetlight|pothole|sinkhole|broken lift|elevator|escalator|out of service|barrier fault)\b", 3),
        (r"信号故障|信号機|停電|故障|陥没|破損|エレベーター|エスカレーター|運転見合わせ", 3),
    ],
    "weather": [
        (r"\b(?:storm|typhoon|heavy rain|snow|ice|lightning|high winds|heatwave|fog|hail)\b", 3),
        (r"台風|豪雨|大雪|雷|強風|濃霧|猛暑|ひょう", 3),
    ],
    "hazard": [
        (r"\b(?:debris|spill|oil spill|object on (?:the )?road|fallen tree|gas leak|chemical leak|live wire|overhead cable|broken glass)\b", 3),
        (r"落下物|散乱|油漏れ|ガス漏れ|薬品|倒木|電線|がれき", 3),
    ],
    "congestion": [
        (r"\b(?:traffic jam|congestion|gridlock|heavy traffic|standstill|backed up|long queue|delays?)\b", 2),
        (r"渋滞|混雑|遅延|立ち往生", 2),
    ],
}

_FLAG_PATTERNS: dict[str, str] = {
    "fatality": r"\b(?:fatal(?:ity)?|died|dead|death|deceased|killed)\b|死亡|死去|遺体|亡くな",
    "trapped": r"\b(?:trapped|pinned|entrap(?:ped|ment)?|stuck under)\b|閉じ込め|挟まれ|生き埋め",
    "unconscious": r"\b(?:unconscious|unresponsive|not breathing|cardiac arrest|no pulse)\b|意識不明|心肺停止|反応なし",
    "explosion": r"\b(?:explosion|exploded|blast)\b|爆発",
    "fire": r"\b(?:fire|flames|burning|blaze|smoke|smouldering)\b|火災|火事|煙|出火|炎上",
    "injury": r"\b(?:injur(?:y|ies|ed)|hurt|wounded|bleeding|casualt(?:y|ies))\b|負傷|けが|出血|重傷",
    "weapon": r"\b(?:weapon|gun|knife|armed|shooting|stabbed)\b|武器|刃物|拳銃|刺され|発砲",
    "fuel_leak": r"\b(?:fuel|gas|chemical|oil)\s+(?:leak|spill)\b|\bleaking (?:fuel|gas|oil)\b|ガス漏れ|燃料漏れ|油漏れ|薬品漏れ",
    "structural_damage": r"\b(?:structural (?:damage|collapse)|(?:building|wall|ceiling|roof|bridge|tunnel) (?:collapsed|fell)|collapsed (?:building|wall|ceiling|roof|bridge|tunnel))\b|倒壊|崩落",
    "overturned": r"\b(?:overturned|rolled over|flipped over)\b|横転|転覆",
    "many_people": r"\b(?:dozens|hundreds|crowd|large group|packed|mass evacuation)\b|大勢|多数|群衆",
    "child": r"\b(?:child|children|student|pupil|school|kindergarten)\b|児童|生徒|子ども|幼稚園",
    "blocked": r"\b(?:blocked|impassable|standstill|closed to traffic|road closed|lane closed)\b|通行止め|遮断|不通",
    "flooding": r"\b(?:flood(?:ed|ing)?|submerged|water level|burst pipe|water main|overflow(?:ing)?|standing water)\b|冠水|浸水|漏水|出水",
    "disruption": r"\b(?:delays?|delayed|queues?|backlog|slow(?:ed)?|heavy traffic|traffic jam|congestion)\b|遅延|渋滞|混雑",
    "minor": r"\b(?:pothole|debris|graffiti|streetlight|flicker|noise complaint|broken glass)\b|陥没|落下物|落書き|街灯",
}

_HAZARDS: list[tuple[str, str]] = [
    ("Fire or smoke", r"\b(?:fire|flames|burning|blaze|smoke)\b|火災|火事|煙"),
    ("Fuel, gas or chemical spill", r"\b(?:fuel|gas|chemical|oil)\s+(?:leak|spill)\b|ガス漏れ|油漏れ|薬品漏れ"),
    ("Debris on route", r"\b(?:debris|fallen tree|object on road|broken glass)\b|落下物|倒木|がれき"),
    ("Standing water", r"\b(?:flood|flooded|standing water|overflowing)\b|冠水|浸水"),
    ("Live electrical wiring", r"\b(?:live wire|power line|overhead cable)\b|電線|架線"),
]

_COMPILED_CATEGORY = {
    category: [(re.compile(pattern, re.IGNORECASE), weight) for pattern, weight in terms]
    for category, terms in _CATEGORY_TERMS.items()
}
_COMPILED_FLAGS = {flag: re.compile(pattern, re.IGNORECASE) for flag, pattern in _FLAG_PATTERNS.items()}
_COMPILED_HAZARDS = [(label, re.compile(pattern, re.IGNORECASE)) for label, pattern in _HAZARDS]

_PEOPLE_EN = re.compile(
    r"\b(\d{1,4})\s*(?:people|persons?|pedestrians?|passengers?|students?|children|workers?|civilians?|victims?|occupants?)\b",
    re.IGNORECASE,
)
_PEOPLE_WORDS = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|nine|ten|a couple of|couple of|a dozen|dozen)\s+"
    r"(?:people|persons?|pedestrians?|passengers?|students?|children|workers?|civilians?|victims?|occupants?)\b",
    re.IGNORECASE,
)
_WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "a couple of": 2,
    "couple of": 2,
    "a dozen": 12,
    "dozen": 12,
}
_PEOPLE_JP = re.compile(r"(\d{1,4})\s*人")

_MODE_TERMS: list[tuple[str, str]] = [
    ("pedestrian", r"\b(?:pedestrian|walker|footpath|crossing)\b|歩行者|横断歩道"),
    ("cyclist", r"\b(?:cyclist|bicycle|bike)\b|自転車"),
    ("rail", r"\b(?:train|subway|metro|platform|railway|rail)\b|電車|地下鉄|線路|駅のホーム"),
    ("bus", r"\b(?:bus|coach)\b|バス"),
    ("truck", r"\b(?:truck|lorry|van|delivery vehicle)\b|トラック|大型車"),
    ("motorcycle", r"\b(?:motorcycle|motorbike|scooter)\b|バイク|オートバイ"),
    ("car", r"\b(?:car|taxi|vehicle)\b|車|自動車"),
]

_GOOD_TIME = re.compile(r"\b(?:just now|just happened|right now|moments ago|currently)\b", re.IGNORECASE)
_CLEARED = re.compile(
    r"\b(?:cleared|reopened|restored|all clear|no longer|resolved|back to normal)\b|解除|復旧|片付け",
    re.IGNORECASE,
)
_NOBODY = re.compile(r"\b(?:no one|nobody|no injuries|no casualties|unoccupied|empty)\b|けが人なし|負傷者なし", re.IGNORECASE)
_NEGATION = re.compile(
    r"\b(?:no|not|without|zero|none|cannot|can't|denies|denied|unconfirmed)\b",
    re.IGNORECASE,
)
_NEGATION_EXEMPT = {"unconscious"}
_SEVERAL = re.compile(r"\b(?:several)\b", re.IGNORECASE)
_MULTIPLE = re.compile(r"\b(?:multiple|several people|small group)\b", re.IGNORECASE)
_DOZENS = re.compile(r"\b(?:dozens|hundreds|crowd|large group|packed)\b|大勢|多数", re.IGNORECASE)


@dataclass(frozen=True)
class SignalHit:
    flag: str
    evidence: str
    source: str = "rules"

    def to_dict(self) -> dict:
        return {"flag": self.flag, "label": FLAG_LABELS.get(self.flag, self.flag), "evidence": self.evidence, "source": self.source}


@dataclass
class Extraction:
    method: str = "rules"
    model: str | None = None
    latency_ms: int | None = None
    fallback_reason: str | None = None
    ignored_fields: list[str] = field(default_factory=list)
    category: str = Category.other
    category_source: str = "rules"
    category_confidence: float = 0.4
    flags: list[SignalHit] = field(default_factory=list)
    hazards: list[str] = field(default_factory=list)
    people_count: int | None = None
    people_bucket: str = "unknown"
    people_explicit: bool = False
    trapped: bool = False
    injuries_reported: bool = False
    is_ongoing: bool = True
    needs_emergency_services: bool = False
    location_text: str | None = None
    mode: str = "unknown"
    occurred_at: datetime | None = None
    title: str | None = None
    summary: str = ""
    uncertainties: list[str] = field(default_factory=list)

    def flag_keys(self) -> list[str]:
        return [signal.flag for signal in self.flags]

    def to_audit_dict(self) -> dict:
        return {
            "method": self.method,
            "model": self.model,
            "latency_ms": self.latency_ms,
            "fallback_reason": self.fallback_reason,
            "category": self.category,
            "category_source": self.category_source,
            "category_confidence": round(self.category_confidence, 2),
            "flags": [signal.to_dict() for signal in self.flags],
            "hazards": self.hazards,
            "people_count": self.people_count,
            "people_bucket": self.people_bucket,
            "people_explicit": self.people_explicit,
            "trapped": self.trapped,
            "injuries_reported": self.injuries_reported,
            "is_ongoing": self.is_ongoing,
            "needs_emergency_services": self.needs_emergency_services,
            "mode": self.mode,
            "location_text": self.location_text,
            "uncertainties": self.uncertainties,
            "ignored_fields": self.ignored_fields,
        }


def _find_flag_hits(text: str) -> list[SignalHit]:
    hits: list[SignalHit] = []
    for flag, pattern in _COMPILED_FLAGS.items():
        for match in pattern.finditer(text):
            if flag not in _NEGATION_EXEMPT:
                prefix = text[max(0, match.start() - 32) : match.start()]
                if _NEGATION.search(prefix):
                    continue
            hits.append(SignalHit(flag=flag, evidence=_clip(match.group(0), 80)))
            break
    return hits


def bucket_for_count(count: int) -> str:
    if count <= 0:
        return "none"
    if count <= 3:
        return "one_to_three"
    if count <= 10:
        return "four_to_ten"
    return "more_than_ten"


def _detect_people(text: str) -> tuple[int | None, str, bool]:
    match = _PEOPLE_EN.search(text) or _PEOPLE_JP.search(text)
    if match:
        count = int(match.group(1))
        return count, bucket_for_count(count), True
    word_match = _PEOPLE_WORDS.search(text)
    if word_match:
        count = _WORD_NUMBERS.get(word_match.group(1).lower(), 1)
        return count, bucket_for_count(count), True
    if _NOBODY.search(text):
        return 0, "none", True
    if _DOZENS.search(text):
        return None, "more_than_ten", True
    if _MULTIPLE.search(text):
        return None, "four_to_ten", True
    if _SEVERAL.search(text):
        return None, "one_to_three", True
    return None, "unknown", False


def _detect_category(text: str) -> tuple[str, float]:
    scores: dict[str, int] = {}
    for category in CATEGORY_ORDER:
        total = 0
        for pattern, weight in _COMPILED_CATEGORY.get(category, []):
            total += weight * min(3, len(pattern.findall(text)))
        scores[category] = total

    best_category = Category.other
    best_score = 0
    for category in CATEGORY_ORDER:
        if scores.get(category, 0) > best_score:
            best_category, best_score = category, scores[category]

    if best_score < 2:
        return Category.other, 0.4
    if best_score >= 4:
        confidence = 0.85
    elif best_score >= 3:
        confidence = 0.78
    else:
        confidence = 0.65
    return best_category, confidence


def _detect_mode(text: str) -> str:
    for mode, pattern in _MODE_TERMS:
        if re.search(pattern, text, re.IGNORECASE):
            return mode
    return "unknown"


def _detect_occurred_at(text: str, now: datetime) -> datetime | None:
    minute_match = re.search(r"(\d{1,3})\s*(?:min|mins|minute|minutes)\s+ago", text, re.IGNORECASE)
    if minute_match:
        return now - timedelta(minutes=int(minute_match.group(1)))
    hour_match = re.search(r"(\d{1,2})\s*(?:hour|hours|hr|hrs)\s+ago", text, re.IGNORECASE)
    if hour_match:
        return now - timedelta(hours=int(hour_match.group(1)))
    if _GOOD_TIME.search(text):
        return now
    return None


def _clip(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def extract_rules(text: str, now: datetime | None = None) -> Extraction:
    now = now or datetime.now(timezone.utc)
    normalized = unicodedata.normalize("NFKC", text or "")
    category, category_confidence = _detect_category(normalized)
    flags = _find_flag_hits(normalized)
    people_count, people_bucket, people_explicit = _detect_people(normalized)
    hazards = [label for label, pattern in _COMPILED_HAZARDS if pattern.search(normalized)]
    mode = _detect_mode(normalized)
    occurred_at = _detect_occurred_at(normalized, now)

    uncertainties: list[str] = []
    if not people_explicit:
        uncertainties.append("Number of people affected is not stated.")
    if occurred_at is None:
        uncertainties.append("Exact occurrence time is not stated.")
    if category == Category.other:
        uncertainties.append("Category could not be determined from the report.")

    flag_keys = {hit.flag for hit in flags}
    injuries = "injury" in flag_keys or "fatality" in flag_keys
    is_ongoing = not bool(_CLEARED.search(normalized))
    needs_emergency = bool(flag_keys & {"fatality", "trapped", "unconscious", "explosion", "fire", "injury", "weapon"})

    return Extraction(
        method="rules",
        category=category,
        category_source="rules",
        category_confidence=category_confidence,
        flags=flags,
        hazards=hazards,
        people_count=people_count,
        people_bucket=people_bucket,
        people_explicit=people_explicit,
        trapped="trapped" in flag_keys,
        injuries_reported=injuries,
        is_ongoing=is_ongoing,
        needs_emergency_services=needs_emergency,
        mode=mode,
        occurred_at=occurred_at,
        summary=_clip(normalized, 260),
        uncertainties=uncertainties,
    )


def merge_llm_output(
    rules: Extraction,
    data: dict,
    *,
    model: str,
    latency_ms: int | None,
    ignored_fields: list[str] | None = None,
) -> Extraction:
    """Merge validated LLM extraction into the rule result.

    Precedence: explicit operator hints > rules on safety fields > LLM.
    Category and location may come from the LLM, but flags are restricted to
    the shared vocabulary and severity is recalculated from those flags.
    """
    merged = Extraction(**{**rules.__dict__})
    merged.method = "llm"
    merged.model = model
    merged.latency_ms = latency_ms
    merged.ignored_fields = list(ignored_fields or [])

    llm_category = str(data.get("category") or "").lower()
    if llm_category in {member.value for member in Category}:
        if llm_category == rules.category:
            merged.category_confidence = max(rules.category_confidence, 0.9)
        else:
            merged.category_confidence = max(0.6, rules.category_confidence * 0.85)
        merged.category = llm_category
        merged.category_source = "llm"

    title = data.get("title")
    if isinstance(title, str) and title.strip():
        merged.title = _clip(title, 120)

    location_text = data.get("location_text")
    if isinstance(location_text, str) and location_text.strip():
        merged.location_text = _clip(location_text, 200)

    mode = str(data.get("mode") or "").lower()
    if mode in {"car", "truck", "bus", "motorcycle", "cyclist", "pedestrian", "rail", "road"}:
        merged.mode = mode

    known = {hit.flag for hit in merged.flags}
    signals = data.get("signals") or []
    if isinstance(signals, list):
        for signal in signals[:20]:
            if not isinstance(signal, dict):
                continue
            flag = str(signal.get("flag") or "").lower()
            if flag not in ALLOWED_FLAGS:
                continue
            evidence = _clip(str(signal.get("evidence") or ""), 120)
            if flag in known:
                continue
            known.add(flag)
            merged.flags.append(SignalHit(flag=flag, evidence=evidence or "model signal", source="llm"))

    flag_keys = {hit.flag for hit in merged.flags}
    merged.trapped = rules.trapped or "trapped" in flag_keys
    merged.injuries_reported = rules.injuries_reported or bool(flag_keys & {"injury", "fatality"})

    people = data.get("people") or {}
    if isinstance(people, dict):
        llm_count = people.get("count")
        if isinstance(llm_count, int) and not isinstance(llm_count, bool) and 0 <= llm_count <= 10000:
            if rules.people_count is None:
                merged.people_count = llm_count
                merged.people_bucket = bucket_for_count(llm_count)
                merged.people_explicit = True
        elif not rules.people_explicit:
            llm_bucket = str(people.get("bucket") or "")
            if llm_bucket in PEOPLE_BUCKETS:
                merged.people_bucket = llm_bucket
                merged.people_explicit = llm_bucket != "unknown"
        if bool(people.get("trapped")):
            merged.trapped = True
        if bool(people.get("injuries_reported")):
            merged.injuries_reported = True

    if merged.trapped:
        merged.people_explicit = True
        if merged.people_bucket == "unknown":
            merged.people_bucket = "one_to_three"

    hazards = data.get("hazards") or []
    if isinstance(hazards, list):
        for hazard in hazards[:8]:
            if isinstance(hazard, str) and hazard.strip():
                cleaned = _clip(hazard, 80)
                if cleaned not in merged.hazards:
                    merged.hazards.append(cleaned)

    if data.get("is_ongoing") is not None:
        merged.is_ongoing = bool(data["is_ongoing"]) and rules.is_ongoing
    if data.get("needs_emergency_services") is not None:
        merged.needs_emergency_services = bool(data["needs_emergency_services"]) or rules.needs_emergency_services

    for uncertainty in data.get("uncertainties") or []:
        if isinstance(uncertainty, str) and uncertainty.strip():
            cleaned = _clip(uncertainty, 180)
            if cleaned not in merged.uncertainties:
                merged.uncertainties.append(cleaned)

    if merged.category == Category.other:
        merged.category_confidence = min(merged.category_confidence, 0.4)

    return merged


def run_extraction(text: str, now: datetime | None = None) -> Extraction:
    """Run rules, then optionally enrich with the configured LLM."""
    rules = extract_rules(text, now=now)

    from ..config import get_settings

    settings = get_settings()
    if not settings.llm_configured:
        return rules

    from ..llm.extractor import extract_with_llm

    try:
        llm_result = extract_with_llm(text)
    except Exception as exc:  # defensive: extraction must never block ingestion
        rules.method = "llm_fallback"
        rules.fallback_reason = f"{type(exc).__name__}: {str(exc)[:160]}"
        return rules

    if not llm_result.ok or not llm_result.data:
        rules.method = "llm_fallback"
        rules.model = llm_result.model
        rules.latency_ms = llm_result.latency_ms
        rules.fallback_reason = llm_result.error or "LLM returned no usable data"
        return rules

    return merge_llm_output(
        rules,
        llm_result.data,
        model=llm_result.model,
        latency_ms=llm_result.latency_ms,
        ignored_fields=llm_result.ignored_fields,
    )
