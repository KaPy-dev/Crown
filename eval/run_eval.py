import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import yaml


@dataclass
class ModeReport:
    mode: str
    total: int = 0
    hit_at_1: int = 0
    hit_at_3: int = 0
    hit_at_5: int = 0
    reciprocal_ranks: list[float] = field(default_factory=list)
    misses: list[str] = field(default_factory=list)

    @property
    def mrr(self) -> float:
        if not self.reciprocal_ranks:
            return 0.0
        return sum(self.reciprocal_ranks) / len(self.reciprocal_ranks)

    def as_dict(self) -> dict:
        return {
            "mode": self.mode,
            "questions": self.total,
            "hit@1": round(self.hit_at_1 / self.total, 3) if self.total else 0.0,
            "hit@3": round(self.hit_at_3 / self.total, 3) if self.total else 0.0,
            "hit@5": round(self.hit_at_5 / self.total, 3) if self.total else 0.0,
            "mrr": round(self.mrr, 3),
            "misses": self.misses,
        }


def matches(hit: dict, expect_headings: list[str], expect_text: list[str]) -> bool:
    heading = hit.get("heading_path", "")
    text = hit.get("text", "")
    heading_ok = any(marker in heading for marker in expect_headings) if expect_headings else True
    text_ok = any(marker in text for marker in expect_text) if expect_text else True
    return heading_ok or text_ok


def upload(client: httpx.Client, base_url: str, path: Path) -> str:
    with path.open("rb") as handle:
        response = client.post(
            f"{base_url}/documents",
            files={"file": (path.name, handle, "text/markdown")},
            data={"title": path.stem},
        )
    response.raise_for_status()
    return response.json()["document_id"]


def wait_indexed(client: httpx.Client, base_url: str, document_id: str, timeout: float) -> dict:
    deadline = timeout
    step = 2.0
    import time

    while deadline > 0:
        response = client.get(f"{base_url}/documents/{document_id}")
        response.raise_for_status()
        payload = response.json()
        if payload["status"] == "indexed":
            return payload
        if payload["status"] == "failed":
            raise RuntimeError(f"indexing failed: {payload.get('error')}")
        time.sleep(step)
        deadline -= step
    raise TimeoutError("document was not indexed in time")


def evaluate_retrieval(
    client: httpx.Client, base_url: str, cases: list[dict], mode: str, top_k: int
) -> ModeReport:
    report = ModeReport(mode=mode)
    for case in cases:
        response = client.post(
            f"{base_url}/search",
            json={"question": case["question"], "top_k": top_k, "mode": mode},
        )
        response.raise_for_status()
        hits = response.json()["hits"]
        rank = None
        for position, hit in enumerate(hits, start=1):
            if matches(hit, case.get("expect_headings", []), case.get("expect_text", [])):
                rank = position
                break
        report.total += 1
        if rank is None:
            report.reciprocal_ranks.append(0.0)
            report.misses.append(case["question"])
            continue
        report.reciprocal_ranks.append(1.0 / rank)
        if rank <= 1:
            report.hit_at_1 += 1
        if rank <= 3:
            report.hit_at_3 += 1
        if rank <= 5:
            report.hit_at_5 += 1
    return report


def evaluate_answers(client: httpx.Client, base_url: str, dataset: dict) -> dict:
    answered = 0
    grounded = 0
    for case in dataset["answerable"]:
        response = client.post(f"{base_url}/query", json={"question": case["question"]})
        response.raise_for_status()
        payload = response.json()
        if not payload["refused"]:
            answered += 1
            if payload["citations"]:
                grounded += 1

    false_answers = []
    for case in dataset["unanswerable"]:
        response = client.post(f"{base_url}/query", json={"question": case["question"]})
        response.raise_for_status()
        payload = response.json()
        if not payload["refused"]:
            false_answers.append({"question": case["question"], "answer": payload["answer"]})

    total_answerable = len(dataset["answerable"])
    total_unanswerable = len(dataset["unanswerable"])
    return {
        "answerable": total_answerable,
        "answer_rate": round(answered / total_answerable, 3) if total_answerable else 0.0,
        "grounded_rate": round(grounded / total_answerable, 3) if total_answerable else 0.0,
        "unanswerable": total_unanswerable,
        "false_answer_rate": (
            round(len(false_answers) / total_unanswerable, 3) if total_unanswerable else 0.0
        ),
        "false_answers": false_answers,
    }


def render_markdown(retrieval: list[dict], generation: dict) -> str:
    lines = ["## Retrieval", "", "| mode | hit@1 | hit@3 | hit@5 | MRR |", "|---|---|---|---|---|"]
    for report in retrieval:
        lines.append(
            f"| {report['mode']} | {report['hit@1']} | {report['hit@3']} "
            f"| {report['hit@5']} | {report['mrr']} |"
        )
    lines += [
        "",
        "## Generation",
        "",
        "| metric | value |",
        "|---|---|",
        f"| answer rate (answerable) | {generation['answer_rate']} |",
        f"| grounded rate (with citations) | {generation['grounded_rate']} |",
        f"| false answer rate (unanswerable) | {generation['false_answer_rate']} |",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--dataset", default="eval/questions.yaml")
    parser.add_argument("--document", default=None)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--skip-upload", action="store_true")
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--markdown-out", default=None)
    args = parser.parse_args()

    dataset = yaml.safe_load(Path(args.dataset).read_text(encoding="utf-8"))
    document_path = Path(args.document or dataset["document"])

    with httpx.Client(timeout=300.0) as client:
        if not args.skip_upload:
            document_id = upload(client, args.base_url, document_path)
            indexed = wait_indexed(client, args.base_url, document_id, args.timeout)
            print(f"indexed document {document_id}: {indexed['chunk_count']} chunks")

        retrieval = [
            evaluate_retrieval(
                client, args.base_url, dataset["answerable"], mode, args.top_k
            ).as_dict()
            for mode in ("vector", "fts", "hybrid")
        ]
        generation = evaluate_answers(client, args.base_url, dataset)

    result = {"retrieval": retrieval, "generation": generation}
    print(json.dumps(result, ensure_ascii=False, indent=2))

    markdown = render_markdown(retrieval, generation)
    print()
    print(markdown)

    if args.json_out:
        Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json_out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if args.markdown_out:
        Path(args.markdown_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.markdown_out).write_text(markdown, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
