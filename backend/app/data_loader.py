from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class KnowledgeChunk:
    id: str
    document_id: str
    title: str
    category: str
    text: str


def _split_front_matter(raw: str) -> tuple[dict[str, str], str]:
    if not raw.startswith("---"):
        return {}, raw.strip()
    _, header, body = raw.split("---", 2)
    metadata: dict[str, str] = {}
    for line in header.strip().splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            metadata[key.strip()] = value.strip()
    return metadata, body.strip()


def load_chunks(data_dir: Path) -> list[KnowledgeChunk]:
    chunks: list[KnowledgeChunk] = []
    for path in sorted((data_dir / "policies").glob("*.md")):
        metadata, body = _split_front_matter(path.read_text(encoding="utf-8"))
        doc_id = metadata.get("id", path.stem)
        doc_title = metadata.get("title", doc_id)
        category = metadata.get("category", "general")
        sections = [section.strip() for section in body.split("## ") if section.strip()]
        for index, section in enumerate(sections, start=1):
            heading, _, text = section.partition("\n")
            clean_text = " ".join(text.strip().split()) if text.strip() else heading.strip()
            chunks.append(
                KnowledgeChunk(
                    id=f"{doc_id}#{index}",
                    document_id=doc_id,
                    title=f"{doc_title} · {heading.strip()}",
                    category=category,
                    text=clean_text,
                )
            )
    if not chunks:
        raise RuntimeError(f"No knowledge chunks found under {data_dir / 'policies'}")
    return chunks


def load_orders(data_dir: Path) -> dict[str, dict[str, str]]:
    return json.loads((data_dir / "orders.json").read_text(encoding="utf-8"))

