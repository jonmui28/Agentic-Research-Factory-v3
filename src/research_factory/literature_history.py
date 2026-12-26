"""Screen a frozen collection before any research role sees search results."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .model_roles import _citation_key
from .role_contracts import MAX_DOCUMENTS, LiteratureDocument

ARXIV = re.compile(r"(?<![\w.])(?:\d{4}\.\d{4,5}|[a-z-]+/\d{7})(?:v[1-9]\d*)?(?!\w)", re.I)
DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/:a-z0-9]+", re.I)
URL = re.compile(r"https?://[^\s<>\"']+", re.I)


def fingerprint(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def normalized(text):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold().replace("_", " ")))


def https(value):
    if not isinstance(value, str) or any(c.isspace() or c in "<>\\" for c in value):
        return False
    try:
        parts = urlsplit(value)
        return bool(parts.scheme == "https" and parts.hostname and parts.username is None)
    except ValueError:
        return False


def day(value):
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


def identifiers(text):
    decoded = unquote(text).lower().replace("10.48550/arxiv.", "arxiv:")
    keys = {"doi:" + x.rstrip(".,)") for x in DOI.findall(decoded)}
    for match in ARXIV.findall(decoded):
        keys.add("arxiv:" + re.sub(r"v\d+$", "", match))
    for url in URL.findall(decoded):
        keys.add(url.split("?")[0].split("#")[0].removesuffix(".pdf").rstrip("/"))
    return keys


def target_keys(target):
    titles = [target.get("title"), *target.get("alternate_titles", [])]
    links = [target.get("url"), *target.get("alternate_urls", [])]
    if not all(isinstance(s, str) and normalized(s) for s in titles) or not all(map(https, links)):
        raise ValueError("Supply the target paper's title and HTTPS URL, including any known aliases.")
    return [normalized(s) for s in titles], identifiers(" ".join(links))


def mentions_target(text, target):
    titles, keys = target_keys(target)
    words = " " + normalized(unquote(text)) + " "
    return bool(keys & identifiers(text)) or any(f" {title} " in words for title in titles)


def exclusion(doc, target, cutoff):
    if not isinstance(doc, dict):
        return "invalid_record"
    title, url, text = (doc.get(key) for key in ("title", "url", "text"))
    if isinstance(title, str) and isinstance(url, str) and mentions_target(title + " " + url, target):
        return "target"
    published = day(doc.get("published"))
    if published is None:
        return "unknown_publication_date"
    if published >= cutoff:
        return "on_or_after_cutoff"
    version = day(doc.get("version_date"))
    if version is None or version < published:
        return "unknown_or_inconsistent_version"
    if version >= cutoff:
        return "on_or_after_cutoff_version"
    if not https(doc.get("date_source")):
        return "missing_date_evidence"
    if not https(url) or not isinstance(title, str) or not isinstance(text, str):
        return "invalid_document"
    parts = urlsplit(url)
    if parts.query or parts.fragment or "%" in parts.path:
        return "unfrozen_url"
    host = parts.hostname.rstrip(".")
    if host == "arxiv.org" or host.endswith(".arxiv.org"):
        match = re.fullmatch(r"/(?:abs|pdf)/(.+?)(v[1-9]\d*)(?:\.pdf)?", parts.path)
        if not match or not ARXIV.fullmatch(match[1]):
            return "unversioned_preprint"
        serial = match[1].split("/")[-1][:4]
        if published.strftime("%y%m") != serial or (match[2] == "v1" and version != published):
            return "inconsistent_preprint_date"
    if mentions_target(text, target):
        return "target_reference"
    if not normalized(title) or not text.strip() or set(doc) - {
        "url", "title", "text", "published", "version_date", "date_source"
    }:
        return "invalid_document"
    try:
        check_packet([title, text], target, [url])
    except ValueError:
        return "unapproved_reference"
    try:
        LiteratureDocument(url=url, title=title, text=text)
    except ValueError:
        return "invalid_document"
    return None


def screen(policy, candidates, queries):
    if not isinstance(policy, dict) or set(policy) - {"target", "corpus"}:
        raise ValueError("Expected a historical literature policy with target and optional corpus.")
    target = policy.get("target")
    if not isinstance(target, dict) or set(target) - {
        "first_public", "title", "url", "alternate_titles", "alternate_urls"
    } or any(not isinstance(target.get(k, []), list) for k in ("alternate_titles", "alternate_urls")):
        raise ValueError("Invalid historical target metadata.")
    _, target_ids = target_keys(target)
    cutoff = day(target.get("first_public"))
    if not cutoff or cutoff > date.today():
        raise ValueError("The target requires its earliest public date in YYYY-MM-DD.")
    for key in target_ids:
        if not key.startswith("arxiv:"):
            continue
        stamp = key.rsplit("/", 1)[-1].rsplit(":", 1)[-1][:4]
        year = int(stamp[:2])
        month = (1900 + year if year >= 91 else 2000 + year, int(stamp[2:]))
        if (cutoff.year, cutoff.month) > month:
            raise ValueError("The target date is later than its arXiv preprint month.")
    if not isinstance(candidates, list):
        raise ValueError("Historical literature requires a dated JSON list of candidates.")
    ledger = {"mode": "historical", "policy": policy, "policy_sha256": fingerprint(policy),
              "corpus_sha256": fingerprint(candidates), "queries": queries, "sources": []}
    if not isinstance(queries, list) or any(not isinstance(q, str) or not q.strip() for q in queries):
        raise ValueError("Supply nonempty literature query strings.")
    terms = {word for q in queries for word in normalized(q).split() if len(word) > 2}
    ranked = []
    for i, candidate in enumerate(candidates):
        meta = candidate if isinstance(candidate, dict) else {}
        entry = {k: meta.get(k) for k in ("url", "title", "published", "version_date", "date_source")}
        entry.update(index=i, sha256=fingerprint(candidate), cited_as=[], sent_to=[])
        ledger["sources"].append(entry)
        reason = exclusion(candidate, target, cutoff)
        if reason:
            entry["decision"] = reason
            continue
        words = set(normalized(candidate["title"] + " " + candidate["text"]).split())
        entry["matching_terms"] = sorted(terms & words)
        ranked.append((-len(entry["matching_terms"]), i))
    documents = []
    seen = set()
    for _, i in sorted(ranked):
        candidate = candidates[i]
        entry = ledger["sources"][i]
        keys = identifiers(candidate["url"]) | {"title:" + normalized(candidate["title"])}
        if seen & keys:
            entry["decision"] = "duplicate"
        elif len(documents) == MAX_DOCUMENTS:
            entry["decision"] = "input_limit"
        else:
            seen.update(keys)
            entry["decision"] = "admitted"
            documents.append({k: candidate[k] for k in ("title", "url", "text")})
    ledger["admitted_order"] = [doc["url"] for doc in documents]
    return ledger, documents


def load_policy(path: Path, documents):
    policy = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(policy, dict):
        raise ValueError("A historical policy must be a JSON object.")
    if "corpus" in policy:
        if documents is not None:
            raise ValueError("Choose one frozen corpus in the policy or on the command line.")
        if not isinstance(policy["corpus"], str) or not policy["corpus"].strip():
            raise ValueError("Specify a path to the frozen corpus.")
        documents = json.loads((path.parent / policy["corpus"]).read_text(encoding="utf-8-sig"))
    return policy, documents


def check_packet(packet, target, permitted_urls):
    """Reject recognizable references to the target or an unrecorded publication."""
    allowed = set(permitted_urls)
    known = identifiers(" ".join(allowed))
    for line in strings(packet):
        if mentions_target(line, target):
            raise ValueError("Historical evidence contains a withheld paper reference.")
        if any(link.rstrip(".,);]") not in allowed for link in URL.findall(line)):
            raise ValueError("Historical evidence contains an unapproved URL.")
        other_ids = identifiers(line) - known
        if any(k.startswith(("arxiv:", "doi:")) for k in other_ids):
            raise ValueError("Historical evidence contains an unapproved publication identifier.")


def strings(data):
    if isinstance(data, dict):
        for item in data.values():
            yield from strings(item)
    elif isinstance(data, list):
        for item in data:
            yield from strings(item)
    elif isinstance(data, str):
        yield data


class SourceLedger:
    """Private coordinator state. Only admitted documents enter a role request."""

    def __init__(self, policy, documents, queries):
        self.policy = policy
        self.documents = documents
        if policy is not None:
            self.data, self.documents = screen(policy, documents, queries)
        else:
            self.data = {"mode": "live" if documents is None else "corpus",
                         "queries": queries, "sources": []}
            for doc in documents or []:
                self.data["sources"].append({
                    "title": doc["title"], "url": doc["url"], "sha256": fingerprint(doc),
                    "decision": "supplied", "cited_as": [], "sent_to": [],
                })
        self.by_url = {doc["url"]: doc["title"] for doc in self.documents or []}
        self.citation_ids = set()
        self.blocked_titles = set()
        if policy is not None:
            allowed_titles = {normalized(t) for t in self.by_url.values()}
            for source in self.data["sources"]:
                title = source["title"]
                if isinstance(title, str) and normalized(title) and normalized(title) not in allowed_titles:
                    self.blocked_titles.add(normalized(title))

    def validate(self, packet, *, check_citations=False):
        if self.policy is not None:
            check_packet(packet, self.policy["target"], self.by_url)
            for line in strings(packet):
                words = " " + normalized(line) + " "
                if check_citations and set(re.findall(r"\bL[1-9]\d*\b", line)) - self.citation_ids:
                    raise ValueError("Historical evidence cites an unknown literature source ID.")
                if any(f" {title} " in words for title in self.blocked_titles):
                    raise ValueError("Historical evidence names a paper outside the screened selection.")

    def record_search(self, trace):
        if self.data["mode"] != "live":
            return
        actions = trace.get("search_actions", [])
        self.data["search_actions"] = actions
        discovered = {}
        for action in actions:
            for url in [*action["results"], action["url"]]:
                if url:
                    discovered.setdefault(url, []).append(action["type"])
        for url, operations in discovered.items():
            self.data["sources"].append({"url": url, "actions": operations, "decision": "live",
                                         "cited_as": [], "sent_to": ["literature_researcher"]})

    def record_delivery(self, role_id, packet):
        if role_id == "literature_researcher":
            urls = {item["url"] for item in packet.get("documents") or []}
        else:
            urls = {item["url"] for item in packet.get("literature", {}).get("sources", [])}
        for entry in self.data["sources"]:
            if entry["url"] in urls and entry["decision"] in {"admitted", "supplied", "live"}:
                if role_id not in entry["sent_to"]:
                    entry["sent_to"].append(role_id)

    def record_review(self, review):
        self.data["reported_citations"] = [
            {field: source[field] for field in ("id", "title", "url")} for source in review["sources"]
        ]
        for source in review["sources"]:
            self.citation_ids.add(source["id"])
            if self.policy is not None and self.by_url.get(source["url"]) != source["title"]:
                raise ValueError("A historical citation must match an admitted URL and title exactly.")
            for entry in self.data["sources"]:
                if entry["decision"] in {"live", "admitted", "supplied"} and (
                    _citation_key(entry["url"]) == _citation_key(source["url"])
                ):
                    entry["cited_as"].append(source["id"])
                    if entry["decision"] == "live":
                        entry["title"] = source["title"]
