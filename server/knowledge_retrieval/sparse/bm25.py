"""Offline, deterministic BM25 for the versioned mixed-language corpus.

The analyzer deliberately does not use English stemming or an English
stop-word list: those defaults would silently change Chinese and mixed Chinese
and English retrieval.  CJK text is represented by stable unigrams and
adjacent bigrams; ASCII technical terms, abbreviations, and numeric units stay
intact after Unicode NFKC normalisation and lowercase conversion.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
import re
import unicodedata


ANALYZER_VERSION = "gaitlogic-mixed-bm25-1"
ANALYZER_VERSION_V2 = "gaitlogic-mixed-bm25-2"
BM25_K1 = 1.2
BM25_B = 0.75
_ASCII_TERM = re.compile(r"[a-z0-9]+(?:[._/+\-][a-z0-9]+)*", re.IGNORECASE)
_CJK_BLOCK = re.compile(r"[\u3400-\u9fff]+")

# Curated bilingual EN<->ZH endurance running terminology synonym groups.
# Only used in BM25 v2 / Context-Aware retrieval (never alters v1 BM25 scores).
BILINGUAL_SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("vo2max", "最大摄氧量", "vo2 max", "vvo2max"),
    ("lactate threshold", "threshold", "mlss", "lt2", "乳酸阈", "阈值", "最大乳酸稳态", "t配速"),
    ("lt1", "aerobic threshold", "有氧阈", "第一通气阈", "vt1"),
    ("vt2", "respiratory compensation", "第二通气阈"),
    ("polarized", "80/20", "极化训练", "极化分布"),
    ("pyramidal", "金字塔训练", "金字塔分布"),
    ("norwegian", "double threshold", "double-threshold", "挪威模式", "双阈值"),
    ("critical velocity", "critical power", "cv", "临界速度", "临界功率", "tinman"),
    ("running economy", "跑步经济性"),
    ("taper", "tapering", "赛前减量", "减量期"),
    ("periodization", "周期化", "阶段划分", "宏周期", "中周期"),
    ("overtraining", "ots", "nfor", "过度训练", "非功能性过度伸展"),
    ("hrv", "rmssd", "心率变异性"),
    ("resting heart rate", "rhr", "静息心率", "晨脉"),
    ("srpe", "session rpe", "主观疲劳度", "内部负荷"),
    ("acwr", "急慢性负荷比"),
    ("reds", "red-s", "lea", "relative energy deficiency", "相对能量不足", "低能量可用性"),
    ("menstrual cycle", "女性跑者", "月经周期"),
    ("masters", "age", "年龄", "大龄跑者", "老年跑者"),
    ("altitude", "lhtl", "高海拔", "高原训练", "高住低练"),
    ("heat", "acclimation", "高温", "热适应"),
    ("cold", "hypothermia", "低温", "失温", "寒冷"),
    ("hydration", "electrolyte", "sodium", "补液", "补水", "电解质", "钠"),
    ("carbohydrate", "fueling", "glycogen", "碳水", "补给", "糖原"),
    ("strength", "plyometric", "resistance", "力量训练", "增强式", "抗阻"),
    ("daniels", "vdot", "丹尼尔斯"),
    ("lydiard", "利迪亚德"),
    ("canova", "卡诺瓦"),
    ("hansons", "汉森"),
    ("pfitzinger", "菲青格"),
    ("magness", "马格尼斯"),
    ("hudson", "哈德森"),
    ("fitzgerald", "菲茨杰拉德"),
    ("pacing", "配速策略", "起跑配速"),
    ("long run", "长距离"),
    ("easy run", "轻松跑", "恢复跑"),
    ("injury", "return to run", "损伤", "伤病", "重返跑步"),
)


def _term_matches_query(term: str, lowered_query: str) -> bool:
    if term.isascii():
        return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", lowered_query) is not None
    return term in lowered_query


def expand_bilingual_query(query: str) -> str:
    """Expand a query with matched EN<->ZH running-science synonyms."""
    lowered = unicodedata.normalize("NFKC", query).lower()
    additions: list[str] = []
    seen: set[str] = set()
    for group in BILINGUAL_SYNONYM_GROUPS:
        if any(_term_matches_query(term, lowered) for term in group):
            for term in group:
                if not _term_matches_query(term, lowered) and term not in seen:
                    additions.append(term)
                    seen.add(term)
    if not additions:
        return query
    return f"{query} {' '.join(additions)}"


def build_weighted_field_terms(
    *,
    content: str,
    title: str = "",
    section: str = "",
    tags: tuple[str, ...] | list[str] = (),
    title_weight: int = 3,
    section_weight: int = 2,
    tag_weight: int = 2,
) -> dict[str, int]:
    """Compute integer-weighted multi-field term frequencies for BM25 v2."""
    counts: Counter[str] = Counter(BM25Analyzer.tokenize(content))
    if title:
        title_terms = BM25Analyzer.tokenize(title)
        for term in title_terms:
            counts[term] += title_weight
    if section:
        section_terms = BM25Analyzer.tokenize(section)
        for term in section_terms:
            counts[term] += section_weight
    if tags:
        tag_terms = BM25Analyzer.tokenize(" ".join(tags))
        for term in tag_terms:
            counts[term] += tag_weight
    return dict(counts)


@dataclass(frozen=True)
class Bm25Document:
    chunk_id: str
    document_id: str
    content_sha256: str
    category: str
    tags: tuple[str, ...]
    language: str
    term_frequencies: dict[str, int]
    document_length: int


class BM25Analyzer:
    """A documented, dependency-free analyzer for public knowledge chunks."""

    version = ANALYZER_VERSION

    @staticmethod
    def tokenize(text: str) -> list[str]:
        normalized = unicodedata.normalize("NFKC", text).lower()
        tokens = _ASCII_TERM.findall(normalized)
        for block in _CJK_BLOCK.findall(normalized):
            tokens.extend(block)
            tokens.extend(block[index : index + 2] for index in range(len(block) - 1))
        return tokens


class BM25Index:
    """Read-only lexical scorer.  Tie-breaking is always by chunk ID."""

    def __init__(
        self,
        documents: list[Bm25Document],
        *,
        k1: float = BM25_K1,
        b: float = BM25_B,
    ) -> None:
        if k1 <= 0 or not 0 <= b <= 1:
            raise ValueError("BM25 configuration is invalid.")
        self.documents = list(documents)
        self.k1 = k1
        self.b = b
        self.document_frequency: Counter[str] = Counter()
        for document in self.documents:
            self.document_frequency.update(document.term_frequencies)
        self.average_length = (
            sum(document.document_length for document in self.documents) / len(self.documents)
            if self.documents
            else 0.0
        )

    @property
    def config(self) -> dict[str, object]:
        return {
            "strategy": "bm25_v1",
            "analyzer_version": ANALYZER_VERSION,
            "k1": self.k1,
            "b": self.b,
        }

    @staticmethod
    def _matches(document: Bm25Document, *, categories: set[str], tags: set[str], language: str | None) -> bool:
        if categories and document.category not in categories:
            return False
        if tags and not tags.issubset(set(document.tags)):
            return False
        return language is None or document.language == language

    def search(
        self,
        query: str,
        *,
        top_k: int,
        categories: set[str] | None = None,
        tags: set[str] | None = None,
        language: str | None = None,
    ) -> list[tuple[Bm25Document, float]]:
        query_terms = Counter(BM25Analyzer.tokenize(query))
        if not query_terms or not self.documents:
            return []
        total_documents = len(self.documents)
        candidates: list[tuple[Bm25Document, float]] = []
        for document in self.documents:
            if not self._matches(
                document,
                categories=categories or set(),
                tags=tags or set(),
                language=language,
            ):
                continue
            score = 0.0
            length_ratio = document.document_length / max(self.average_length, 1.0)
            for term, query_frequency in query_terms.items():
                frequency = document.term_frequencies.get(term, 0)
                if not frequency:
                    continue
                frequency_in_corpus = self.document_frequency[term]
                inverse_document_frequency = math.log(
                    1.0 + (total_documents - frequency_in_corpus + 0.5) / (frequency_in_corpus + 0.5)
                )
                denominator = frequency + self.k1 * (1.0 - self.b + self.b * length_ratio)
                score += (
                    inverse_document_frequency
                    * (frequency * (self.k1 + 1.0) / denominator)
                    * query_frequency
                )
            if score > 0:
                candidates.append((document, score))
        candidates.sort(key=lambda item: (-item[1], item[0].chunk_id))
        return candidates[:top_k]
