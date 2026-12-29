"""Layer 3A: Conflict-Aware Entity Graph & Coreference Resolver for LEVADYNE Core v2.

Solves two critical enterprise coreference requirements:
1. Conflict-Aware Same-First-Name Resolution:
   - If a document contains BOTH 'Deniz Yalçın' and 'Deniz Yılmaz', a standalone 'Deniz'
     or 'Deniz Hanım' is NEVER silently conflated into the first cluster.
   - Instead, it checks explicit canonical_name from Model B; if still ambiguous across 2+ nodes,
     it emits an `AmbiguousReference` routed to the human Review Queue.
2. Abbreviation & Alias Binding:
   - 'ESOGÜ' with `canonical_name="Eskişehir Osmangazi Üniversitesi"` merges into the same
     `EntityNode` as 'Eskişehir Osmangazi Üniversitesi'.
   - Chronological 1-based numbering (`[Kişi 1]`, `[Kurum 1]`, etc.) strictly follows first document appearance.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Sequence

from levadyne_core.ingestion.unicode_norm import tr_lower
from levadyne_core.schemas.document import CanonicalDocumentIR
from levadyne_core.schemas.entities import (
    AmbiguousReference,
    EntityCategory,
    EntityNode,
    VerifiedEntity,
)

# Leading titles & trailing honorifics ignored when computing core person tokens
_TITLE_WORDS = {
    "prof", "prof.", "doç", "doç.", "dr", "dr.", "uzm", "uzm.", "yrd", "yrd.",
    "araş", "araş.", "arş", "arş.", "gör", "gör.", "öğr", "öğr.", "av", "av.",
    "psk", "psk.", "başhemşire", "hemşire", "sayın", "stajyer",
    "bey", "hanım", "hoca", "hocam", "abla", "abi", "teyze", "amca",
}


def _core_tokens(name: str) -> tuple[str, ...]:
    parts = [tr_lower(p.strip(".,;:()[]")) for p in name.split()]
    cleaned = [p for p in parts if p and p not in _TITLE_WORDS]
    return tuple(cleaned) if cleaned else (tr_lower(name.strip()),)


def build_entity_graph(
    doc: CanonicalDocumentIR,
    entities: Sequence[VerifiedEntity],
    existing_ambiguous: Sequence[AmbiguousReference] = (),
) -> tuple[list[EntityNode], list[AmbiguousReference]]:
    """Cluster verified entities into conflict-aware EntityNodes with sequential numbering."""
    block_order = {b.block_id: idx for idx, b in enumerate(doc.blocks)}

    def _sort_key(ent: VerifiedEntity) -> tuple[int, int]:
        if ent.span is None:
            return (999999, 0)
        return (block_order.get(ent.span.block_id, 999999), ent.span.start)

    by_category: dict[EntityCategory, list[VerifiedEntity]] = defaultdict(list)
    for ent in entities:
        by_category[ent.category].append(ent)

    all_nodes: list[EntityNode] = []
    ambiguous_out: list[AmbiguousReference] = list(existing_ambiguous)
    amb_counter = len(ambiguous_out)

    for cat, cat_ents in by_category.items():
        if cat == EntityCategory.PERSON:
            nodes, new_amb = _cluster_persons_conflict_aware(cat_ents, start_amb_idx=amb_counter)
            ambiguous_out.extend(new_amb)
            amb_counter += len(new_amb)
        else:
            nodes = _cluster_non_person_with_aliases(cat, cat_ents)

        # Sort mentions inside each node chronologically
        for node in nodes:
            node.mentions.sort(key=_sort_key)

        # Sort nodes by earliest document appearance
        nodes.sort(key=lambda n: _sort_key(n.mentions[0]) if n.mentions else (999999, 0))

        # Assign 1-based sequential index and propagate canonical_id
        for seq_idx, node in enumerate(nodes, start=1):
            node.sequential_index = seq_idx
            node.entity_id = f"{cat.value.lower()}_{seq_idx}"
            for m in node.mentions:
                m.canonical_id = node.entity_id
                m.canonical_name = node.canonical_name
            all_nodes.append(node)

    # Deduplicate ambiguous references by (normalized exact_text)
    dedup_amb: list[AmbiguousReference] = []
    seen_amb: set[str] = set()
    for a in ambiguous_out:
        k = tr_lower(a.exact_text)
        if k not in seen_amb:
            seen_amb.add(k)
            dedup_amb.append(a)

    all_nodes.sort(key=lambda n: (n.category.value, n.sequential_index))
    return all_nodes, dedup_amb


def _cluster_persons_conflict_aware(
    mentions: Sequence[VerifiedEntity],
    start_amb_idx: int = 0,
) -> tuple[list[EntityNode], list[AmbiguousReference]]:
    """Cluster PERSON mentions while detecting 2+ same-first-name collisions."""
    # Sort multi-token full names first so they anchor canonical nodes before single-token mentions
    ordered = sorted(
        mentions,
        key=lambda m: (len(_core_tokens(m.canonical_name or m.root_surface)), len(m.canonical_name or m.root_surface)),
        reverse=True,
    )

    groups: list[dict[str, object]] = []
    ambiguous: list[AmbiguousReference] = []
    amb_idx = start_amb_idx

    for m in ordered:
        target_name = m.canonical_name or m.root_surface
        toks = _core_tokens(target_name)
        tok_set = set(toks)

        # 1. Exact token match first
        exact_matches = [g for g in groups if set(g["tokens"]) == tok_set]  # type: ignore[arg-type]
        if len(exact_matches) == 1:
            _attach_to_group(exact_matches[0], m, target_name)
            continue

        # 2. Single-token mention (e.g., "Deniz" or "Mert") -> check ALL matching multi-token groups!
        if len(toks) == 1:
            matching_groups = [
                g for g in groups
                if toks[0] in set(g["tokens"])  # type: ignore[arg-type]
            ]
            if len(matching_groups) == 1:
                _attach_to_group(matching_groups[0], m, target_name)
                continue
            elif len(matching_groups) > 1:
                # COLLISION DETECTED: 2+ people share this first name!
                # Do NOT silently merge into the first cluster -> route to Review Queue!
                amb_idx += 1
                cand_names = [str(g["canonical"]) for g in matching_groups]
                ambiguous.append(
                    AmbiguousReference(
                        ref_id=f"amb_{amb_idx}",
                        block_id=m.span.block_id if m.span else "",
                        exact_text=m.exact_text,
                        span=m.span,
                        candidate_names=cand_names,
                        confidence=0.50,
                        rationale=(
                            f"'{m.exact_text}' ifadesi belgedeki birden fazla kişiyle eşleşiyor: "
                            f"{', '.join(cand_names)}. Lütfen doğru kişiyi onaylayın."
                        ),
                    )
                )
                continue

        # 3. Multi-token subset/superset sharing the same given name (prevents married couple collision)
        subset_matches = [
            g for g in groups
            if toks[0] == g["tokens"][0]  # type: ignore[index]
            and (tok_set.issubset(set(g["tokens"])) or set(g["tokens"]).issubset(tok_set))  # type: ignore[arg-type]
        ]
        if len(subset_matches) == 1:
            _attach_to_group(subset_matches[0], m, target_name)
            continue

        # 4. Create new canonical person node
        groups.append(
            {
                "tokens": toks,
                "canonical": target_name,
                "aliases": {m.root_surface},
                "mentions": [m],
            }
        )

    nodes: list[EntityNode] = []
    for idx, g in enumerate(groups, start=1):
        nodes.append(
            EntityNode(
                entity_id=f"person_{idx}",
                category=EntityCategory.PERSON,
                canonical_name=str(g["canonical"]),
                aliases=sorted(str(a) for a in g["aliases"]),  # type: ignore[attr-defined]
                mentions=list(g["mentions"]),  # type: ignore[arg-type]
            )
        )
    return nodes, ambiguous


def _attach_to_group(grp: dict[str, object], m: VerifiedEntity, target_name: str) -> None:
    mentions_list: list[VerifiedEntity] = grp["mentions"]  # type: ignore[assignment]
    aliases_set: set[str] = grp["aliases"]  # type: ignore[assignment]
    mentions_list.append(m)
    aliases_set.add(m.root_surface)
    if len(target_name) > len(str(grp["canonical"])):
        grp["canonical"] = target_name
        grp["tokens"] = _core_tokens(target_name)


def _cluster_non_person_with_aliases(
    category: EntityCategory,
    mentions: Sequence[VerifiedEntity],
) -> list[EntityNode]:
    """Cluster ORGANIZATION, LOCATION, and deterministic entities by normalized canonical_name.

    Automatically binds abbreviations (e.g. 'ESOGÜ' with canonical 'Eskişehir Osmangazi Üniversitesi')
    to the full organization node.
    """
    groups: dict[str, dict[str, object]] = {}
    for m in mentions:
        canon = (m.canonical_name or m.root_surface).strip()
        key = tr_lower(canon)
        if key not in groups:
            groups[key] = {
                "canonical": canon,
                "aliases": {m.root_surface},
                "abbreviations": set(),
                "mentions": [m],
            }
        else:
            groups[key]["mentions"].append(m)  # type: ignore[attr-defined]
            groups[key]["aliases"].add(m.root_surface)  # type: ignore[attr-defined]
            if len(canon) > len(str(groups[key]["canonical"])):
                groups[key]["canonical"] = canon

        if m.root_surface.isupper() and 2 <= len(m.root_surface) <= 10 and tr_lower(m.root_surface) != key:
            groups[key]["abbreviations"].add(m.root_surface)  # type: ignore[attr-defined]

    nodes: list[EntityNode] = []
    for idx, g in enumerate(groups.values(), start=1):
        nodes.append(
            EntityNode(
                entity_id=f"{category.value.lower()}_{idx}",
                category=category,
                canonical_name=str(g["canonical"]),
                aliases=sorted(str(a) for a in g["aliases"]),  # type: ignore[attr-defined]
                abbreviations=sorted(str(ab) for ab in g["abbreviations"]),  # type: ignore[attr-defined]
                mentions=list(g["mentions"]),  # type: ignore[arg-type]
            )
        )
    return nodes


def build_replacement_map(
    nodes: Sequence[EntityNode],
    label_format: str = "standard",
) -> dict[str, str]:
    """Generate `block_id:start:end -> "[Kişi 1]'in"` replacement dictionary for active nodes."""
    rep: dict[str, str] = {}
    for node in nodes:
        if not node.is_active:
            continue
        rendered_lbl = node.format_label(label_format)
        for m in node.mentions:
            if m.span is None:
                continue
            key = f"{m.span.block_id}:{m.span.start}:{m.span.end}"
            if label_format == "block":
                rep[key] = rendered_lbl
            elif m.suffix:
                apo = m.apostrophe or "'"
                rep[key] = f"{rendered_lbl}{apo}{m.suffix}"
            else:
                rep[key] = rendered_lbl
    return rep
