"""Post-generation claim validation.

The model is not trusted to obey the prompt. After every draft we extract the
claims it makes — skills, employers, titles, metrics — and compare them with the
stored profile and the supplied source text. A draft with an unsupported claim
is never persisted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

#: Recognised technical skills. A term here that is absent from the member's
#: profile may not appear in generated prose. Deliberately excludes ambiguous
#: verbs ("go", "r") to avoid false positives in ordinary sentences.
SKILL_LEXICON: frozenset[str] = frozenset(
    {
        "airflow",
        "android",
        "angular",
        "ansible",
        "aws",
        "azure",
        "bash",
        "c#",
        "c++",
        "css",
        "django",
        "docker",
        "elasticsearch",
        "excel",
        "fastapi",
        "figma",
        "flask",
        "flutter",
        "gcp",
        "git",
        "github actions",
        "graphql",
        "golang",
        "html",
        "java",
        "javascript",
        "jenkins",
        "kafka",
        "kotlin",
        "kubernetes",
        "laravel",
        "linux",
        "mysql",
        "next.js",
        "node.js",
        "numpy",
        "oracle",
        "pandas",
        "php",
        "postgresql",
        "prisma",
        "python",
        "pytorch",
        "rails",
        "react",
        "redis",
        "ruby",
        "rust",
        "sass",
        "scala",
        "scikit-learn",
        "spark",
        "spring",
        "sql",
        "svelte",
        "swift",
        "tailwind",
        "terraform",
        "tensorflow",
        "typescript",
        "vue",
        "webpack",
        "wordpress",
    }
)

# `%` is punctuation, so a trailing \b after the whole alternation would never
# match "40% " (there is no word boundary between "%" and a space). Each word
# unit therefore carries its own boundary while the percent sign does not.
_METRIC_PATTERN = re.compile(
    r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*"
    r"(%|percent\b|x\b|k\b|m\b|million\b|billion\b|users\b|customers\b|clients\b|"
    r"people\b|engineers\b|teams\b|hours\b|days\b|weeks\b|months\b|years\b)",
    re.IGNORECASE,
)

_STRICT_METRIC_PATTERN = re.compile(
    r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*"
    r"(%|percent\b|x\b|k\b|m\b|million\b|billion\b|users\b|customers\b|clients\b|"
    r"people\b|engineers\b|teams\b)",
    re.IGNORECASE,
)

_EMPLOYER_PATTERN = re.compile(r"\bat\s+((?:[A-Z][\w&.'-]*)(?:\s+(?:[A-Z][\w&.'-]*)){0,3})")

_TITLE_PATTERN = re.compile(
    r"\b(?:as\s+(?:a|an)\s+|role\s+of\s+|position\s+of\s+)"
    r"([A-Z][\w/&.+-]*(?:\s+[A-Z][\w/&.+-]*){0,4})"
)

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "at",
        "but",
        "for",
        "i",
        "in",
        "it",
        "my",
        "of",
        "on",
        "our",
        "that",
        "the",
        "this",
        "to",
        "we",
        "with",
        "your",
    }
)

#: Capitalised words after "at" that are not employers.
_EMPLOYER_FALSE_POSITIVES = frozenset(
    {
        "all",
        "home",
        "least",
        "scale",
        "the",
        "work",
    }
)


@dataclass(frozen=True)
class Claim:
    """One unsupported claim found in generated text."""

    kind: str
    value: str


@dataclass(frozen=True)
class ProfileFacts:
    """Facts the member actually supplied."""

    summary: str = ""
    skills: tuple[str, ...] = ()
    employers: tuple[str, ...] = ()
    titles: tuple[str, ...] = ()
    achievements: tuple[str, ...] = ()
    education: tuple[str, ...] = ()

    @classmethod
    def from_profile(cls, profile: Any | None) -> ProfileFacts:
        if profile is None:
            return cls()
        experience = profile.experience or []
        employers: list[str] = []
        titles: list[str] = []
        for item in experience:
            if not isinstance(item, dict):
                continue
            company = item.get("company")
            if isinstance(company, str) and company.strip():
                employers.append(company.strip())
            for key in ("role", "title"):
                value = item.get(key)
                if isinstance(value, str) and value.strip():
                    titles.append(value.strip())
        education: list[str] = []
        for item in profile.education or []:
            if not isinstance(item, dict):
                continue
            for key in ("institution", "degree"):
                value = item.get(key)
                if isinstance(value, str) and value.strip():
                    education.append(value.strip())
        return cls(
            summary=profile.summary or "",
            skills=tuple(s.strip() for s in (profile.skills or []) if s.strip()),
            employers=tuple(employers),
            titles=tuple(titles),
            achievements=tuple(a.strip() for a in (profile.achievements or []) if a.strip()),
            education=tuple(education),
        )

    @property
    def blob(self) -> str:
        parts = [self.summary, *self.skills, *self.employers, *self.titles]
        parts.extend(self.achievements)
        parts.extend(self.education)
        return "\n".join(parts)


@dataclass(frozen=True)
class JobFacts:
    role_title: str = ""
    company: str = ""
    jd_text: str = ""
    skills: tuple[str, ...] = field(default=())

    @classmethod
    def from_job(cls, job: Any) -> JobFacts:
        return cls(
            role_title=job.role_title or "",
            company=job.company or "",
            jd_text=job.jd_text or "",
            skills=tuple(job.skills or []),
        )


def _normalise(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold()).strip()


def _mentions(text: str, term: str) -> bool:
    pattern = rf"(?<![\w+#]){re.escape(term)}(?![\w+#])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _normalise_number(raw: str) -> str:
    return raw.replace(",", "").rstrip(".")


def _metric_numbers(text: str, *, strict: bool = False) -> set[str]:
    pattern = _STRICT_METRIC_PATTERN if strict else _METRIC_PATTERN
    return {_normalise_number(match.group(1)) for match in pattern.finditer(text)}


def _trim_capitalised(phrase: str) -> str:
    tokens = phrase.split()
    while tokens and tokens[-1].casefold() in _STOPWORDS:
        tokens.pop()
    return " ".join(tokens)


def _employers_in(text: str) -> list[str]:
    found: list[str] = []
    for match in _EMPLOYER_PATTERN.finditer(text):
        phrase = _trim_capitalised(match.group(1))
        if not phrase or phrase.casefold() in _EMPLOYER_FALSE_POSITIVES:
            continue
        found.append(phrase)
    return found


def _titles_in(text: str) -> list[str]:
    found: list[str] = []
    for match in _TITLE_PATTERN.finditer(text):
        phrase = _trim_capitalised(match.group(1))
        if phrase:
            found.append(phrase)
    return found


def _allowed_phrase(phrase: str, allowed: tuple[str, ...] | list[str]) -> bool:
    wanted = _normalise(phrase)
    if not wanted:
        return True
    for candidate in allowed:
        norm = _normalise(candidate)
        if norm and (wanted in norm or norm in wanted):
            return True
    return False


def _skill_claims(
    text: str,
    *,
    allowed_skills: set[str],
    extra_candidates: set[str],
    check_gap_skills: bool,
) -> list[Claim]:
    claims: list[Claim] = []
    candidates = set(SKILL_LEXICON)
    if check_gap_skills:
        candidates |= extra_candidates
    for term in sorted(candidates):
        if term in allowed_skills:
            continue
        if _mentions(text, term):
            claims.append(Claim("skill", term))
    return claims


def find_job_claims(
    content: str,
    *,
    profile: ProfileFacts,
    job: JobFacts,
    check_gap_skills: bool = True,
) -> list[Claim]:
    """Return unsupported claims in a job draft.

    `check_gap_skills` is false for interview-prep study guides, where naming a
    topic to revise is not an assertion of experience.
    """
    allowed_skills = {_normalise(skill) for skill in profile.skills}
    summary_skills = {term for term in SKILL_LEXICON if _mentions(profile.blob, term)}
    allowed_skills |= summary_skills
    gap_candidates = {_normalise(skill) for skill in job.skills}
    if not check_gap_skills:
        # An interview study guide may name a topic to revise; that is not a
        # claim of experience. Invented skills outside the job brief are still
        # caught by the lexicon check below.
        allowed_skills |= gap_candidates

    claims = _skill_claims(
        content,
        allowed_skills=allowed_skills,
        extra_candidates=gap_candidates,
        check_gap_skills=check_gap_skills,
    )

    allowed_employers = [*profile.employers, job.company]
    for phrase in _employers_in(content):
        if not _allowed_phrase(phrase, allowed_employers):
            claims.append(Claim("employer", phrase))

    allowed_titles = [*profile.titles, job.role_title]
    for phrase in _titles_in(content):
        if not _allowed_phrase(phrase, allowed_titles):
            claims.append(Claim("title", phrase))

    allowed_numbers = _metric_numbers(profile.blob) | _metric_numbers(job.jd_text)
    for number in _metric_numbers(content):
        if number not in allowed_numbers:
            claims.append(Claim("metric", number))

    return claims


def find_outreach_claims(text: str, *, allowed_text: str) -> list[Claim]:
    """Return claims that are not backed by the pasted text or the profile."""
    allowed_lower = _normalise(allowed_text)
    claims: list[Claim] = []
    for term in sorted(SKILL_LEXICON):
        if _mentions(text, term) and not _mentions(allowed_lower, term):
            claims.append(Claim("skill", term))
    for phrase in _employers_in(text):
        if _normalise(phrase) not in allowed_lower:
            claims.append(Claim("employer", phrase))
    for phrase in _titles_in(text):
        if _normalise(phrase) not in allowed_lower:
            claims.append(Claim("title", phrase))
    allowed_numbers = _metric_numbers(allowed_text, strict=True)
    for number in _metric_numbers(text, strict=True):
        if number not in allowed_numbers:
            claims.append(Claim("metric", number))
    return claims
