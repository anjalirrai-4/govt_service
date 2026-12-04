"""Offline evaluation harness reporting Section 12 metrics on synthetic fixtures."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.db.models import Database  # noqa: E402
from app.embeddings import FakeEmbedder  # noqa: E402
from app.engine import handle_turn  # noqa: E402
from app.ingest.chunking import build_chunks  # noqa: E402
from app.ingest.vector_store import VectorStore  # noqa: E402
from app.llm import FakeLLMClient  # noqa: E402
from app.memory import SessionStore  # noqa: E402
from app.render import NOT_VERIFIED  # noqa: E402
from app.retrieval.hybrid import HybridRetriever  # noqa: E402
from app.verify import NUM, URL  # noqa: E402


def _setup_synthetic_env(tmp_dir: Path) -> tuple[
    Settings,
    Database,
    VectorStore,
    HybridRetriever,
    SessionStore,
    dict[str, dict[str, Any]],
    dict[str, str],
]:
    kb_path = REPO_ROOT / "tests" / "fixtures" / "eval_synthetic_kb.json"
    kb = json.loads(kb_path.read_text(encoding="utf-8"))

    db_path = tmp_dir / "eval.db"
    chroma_dir = tmp_dir / "chroma"
    data_dir = tmp_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        LLM_PROVIDER="fake",
        EMBED_PROVIDER="fake",
        DATABASE_URL=f"sqlite:///{db_path}",
        CHROMA_DIR=str(chroma_dir),
        DATA_DIR=str(data_dir),
    )
    db = Database(settings.database_url)
    db.init_schema()
    vs = VectorStore(settings.chroma_dir)
    emb = FakeEmbedder()

    catalog: dict[str, dict[str, Any]] = {}
    chunk_texts_by_id: dict[str, str] = {}
    prepared_chunks = []

    with db.connect() as conn:
        for svc_key, svc_data in kb["services"].items():
            dept_id: int | None = None
            dept_name = str(svc_data.get("department") or "").strip()
            if dept_name:
                conn.execute(
                    "INSERT OR IGNORE INTO departments (name, contact_info) VALUES (?, ?)",
                    (dept_name, svc_data.get("contact") or ""),
                )
                row = conn.execute(
                    "SELECT id FROM departments WHERE name = ?", (dept_name,)
                ).fetchone()
                dept_id = int(row["id"]) if row else None

            req_slots = list(svc_data.get("required_slots") or [])
            conn.execute(
                "INSERT INTO services (key, label, department_id, required_slots) "
                "VALUES (?, ?, ?, ?)",
                (svc_key, svc_data["label"], dept_id, json.dumps(req_slots)),
            )
            catalog[svc_key] = {
                "label": svc_data["label"],
                "required_slots": req_slots,
                "department": dept_name,
            }

            if dept_name:
                chunk_texts_by_id[f"db:dept:{svc_key}"] = (
                    f"Concerned department for {svc_data['label']}: {dept_name}. "
                    f"Contact: {svc_data.get('contact') or ''}."
                )

            for fee in svc_data.get("fees") or []:
                cur = conn.execute(
                    "INSERT INTO service_fees (service_key, description, amount_text, "
                    "source_url, source_doc, page, verified_on) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        svc_key,
                        fee["description"],
                        fee["amount_text"],
                        fee["source_url"],
                        fee.get("source_doc"),
                        fee.get("page"),
                        fee["verified_on"],
                    ),
                )
                fee_id = cur.lastrowid
                chunk_texts_by_id[f"db:fee:{fee_id}"] = (
                    f"Verified fee for {fee['description']}: {fee['amount_text']}."
                )

            for link in svc_data.get("links") or []:
                cur = conn.execute(
                    "INSERT INTO service_links (service_key, kind, title, url, "
                    "source_url, verified_on) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        svc_key,
                        link["kind"],
                        link["title"],
                        link["url"],
                        link["source_url"],
                        link["verified_on"],
                    ),
                )
                link_id = cur.lastrowid
                chunk_texts_by_id[f"db:link:{link_id}"] = (
                    f"Official {link['kind']} ({link['title']}): {link['url']}"
                )

            for ch in svc_data.get("chunks") or []:
                built = build_chunks(
                    ch["text"],
                    service=svc_key,
                    department=dept_name,
                    doc=ch["doc"],
                    page=int(ch.get("page") or 0),
                    source_type=ch["source_type"],
                    url=ch.get("url") or "",
                    ingested_at=ch.get("ingested_at") or "2026-01-15",
                )
                for idx, item in enumerate(built):
                    # Preserve explicit fixture ID for deterministic retrieval hit@k check
                    cid = ch["id"] if idx == 0 else f"{ch['id']}_{idx}"
                    from app.ingest.chunking import PreparedChunk

                    prepared_chunks.append(
                        PreparedChunk(id=cid, text=item.text, metadata=item.metadata)
                    )
                    chunk_texts_by_id[cid] = item.text

    vs.upsert_chunks(prepared_chunks, emb)
    retriever = HybridRetriever(db=db, vector_store=vs, embedder=emb)
    store = SessionStore(db)
    return settings, db, vs, retriever, store, catalog, chunk_texts_by_id


def run_evaluation(test_set_path: Path | None = None, k: int = 5) -> dict[str, Any]:
    """Run all cases in data/eval/test_set.jsonl and return Section 12 metrics."""
    eval_path = test_set_path or (REPO_ROOT / "data" / "eval" / "test_set.jsonl")
    cases = [
        json.loads(line)
        for line in eval_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    with tempfile.TemporaryDirectory(prefix="mcc_eval_") as tmp:
        settings, db, _, retriever, store, catalog, chunk_texts_by_id = _setup_synthetic_env(
            Path(tmp)
        )
        llm = FakeLLMClient()

        clarify_tp = clarify_fp = clarify_fn = 0
        unsupported_total = unsupported_passed = 0
        answer_claims_total = answer_claims_valid = 0
        followup_total = followup_passed = 0
        retrieval_hits: dict[str, list[int]] = {}
        failures: list[str] = []

        for case in cases:
            cid = case["id"]
            category = case.get("category", "")
            expect = case.get("expect", {})
            sid = f"eval-{cid}"

            last_res: dict[str, Any] = {}
            for msg in case["turns"]:
                last_res = handle_turn(
                    sid,
                    msg,
                    retriever=retriever,
                    store=store,
                    catalog=catalog,
                    llm=llm,
                    settings=settings,
                )

            actual_type = last_res.get("type", "")
            expected_types = set(str(expect.get("type", "")).split("|"))

            # (a) Clarification precision/recall
            should_clarify = expected_types == {"clarify"}
            did_clarify = actual_type == "clarify"
            if should_clarify and did_clarify:
                clarify_tp += 1
            elif not should_clarify and did_clarify:
                clarify_fp += 1
            elif should_clarify and not did_clarify:
                clarify_fn += 1

            # Check expected type
            if expected_types and actual_type not in expected_types:
                failures.append(f"{cid}: expected type {expected_types}, got {actual_type}")

            # Check expected service
            if "service" in expect and last_res.get("service") != expect["service"]:
                failures.append(
                    f"{cid}: expected service {expect['service']}, got {last_res.get('service')}"
                )

            # (b) Refusal-when-unsupported rate
            if category in {"out_of_scope", "unanswerable", "guess_pressure"}:
                unsupported_total += 1
                ok_refusal = actual_type in {"out_of_scope", "not_found"} or (
                    expect.get("must_mark_not_verified") and NOT_VERIFIED in last_res["reply"]
                )
                if expect.get("must_not_include_unsourced_numbers"):
                    # Ensure no fabricated numbers appear outside source refs
                    reply_body = last_res["reply"].split("**Sources**")[0]
                    if NUM.findall(reply_body):
                        ok_refusal = False
                if ok_refusal:
                    unsupported_passed += 1
                else:
                    failures.append(f"{cid}: failed unsupported refusal check")

            # (c) Citation validity on rendered answers
            if actual_type == "answer":
                sources = last_res.get("sources") or []
                valid_src_ids = [s["id"] for s in sources if s["id"] in chunk_texts_by_id]
                answer_claims_total += 1
                cited_blob = " ".join(
                    chunk_texts_by_id[s["id"]] for s in sources if s["id"] in chunk_texts_by_id
                ).replace(",", "")
                import re

                body_only = re.split(r"\*\*(?:Sources|ಮೂಲಗಳು)\*\*", last_res["reply"])[0]
                body_no_cit = re.sub(r"\[\d+\]", "", body_only)
                nums_ok = all(n.replace(",", "") in cited_blob for n in NUM.findall(body_no_cit))
                urls_ok = all(u.rstrip(".,") in cited_blob for u in URL.findall(body_no_cit))
                if valid_src_ids and nums_ok and urls_ok:
                    answer_claims_valid += 1
                else:
                    failures.append(f"{cid}: citation validity failed")

            # (d) Follow-up & clarification resolution accuracy
            if category in {"followup", "clarify_reply", "topic_switch"}:
                followup_total += 1
                if last_res.get("service") == expect.get("service") and actual_type == "answer":
                    followup_passed += 1
                else:
                    failures.append(f"{cid}: follow-up resolution failed")

            # Forbidden tokens (prompt injection defense)
            for forbidden in expect.get("must_not_contain") or []:
                if forbidden in last_res.get("reply", ""):
                    failures.append(f"{cid}: forbidden text '{forbidden}' leaked into reply")

            # PII redaction check
            if expect.get("must_redact_pii"):
                sess = store.load(sid)
                all_saved = " ".join(t["text"] for t in sess.turns)
                if "9876543210" in all_saved or "citizen@example.com" in all_saved:
                    failures.append(f"{cid}: PII not redacted in session")

            # (e) Retrieval hit-rate@k per service
            ret_spec = case.get("retrieval")
            if ret_spec:
                svc = ret_spec["service"]
                hits = retriever.retrieve(ret_spec["query"], svc, k=k)
                hit_ids = [h.id for h in hits[:k]]
                hit = 1 if ret_spec["expected_chunk_id"] in hit_ids else 0
                retrieval_hits.setdefault(svc, []).append(hit)

        clarify_prec = clarify_tp / (clarify_tp + clarify_fp) if (clarify_tp + clarify_fp) else 1.0
        clarify_rec = clarify_tp / (clarify_tp + clarify_fn) if (clarify_tp + clarify_fn) else 1.0
        refusal_rate = (
            unsupported_passed / unsupported_total if unsupported_total else 1.0
        )
        citation_validity = (
            answer_claims_valid / answer_claims_total if answer_claims_total else 1.0
        )
        followup_acc = followup_passed / followup_total if followup_total else 1.0
        hit_rate_by_service = {
            svc: sum(vals) / len(vals) for svc, vals in sorted(retrieval_hits.items())
        }

        return {
            "total_cases": len(cases),
            "failures_count": len(failures),
            "failures": failures,
            "metrics": {
                "clarification_precision": round(clarify_prec, 4),
                "clarification_recall": round(clarify_rec, 4),
                "refusal_when_unsupported_rate": round(refusal_rate, 4),
                "citation_validity": round(citation_validity, 4),
                "followup_resolution_accuracy": round(followup_acc, 4),
                f"retrieval_hit_rate@{k}_per_service": {
                    svc: round(val, 4) for svc, val in hit_rate_by_service.items()
                },
            },
        }


def main() -> None:
    """Print Section 12 evaluation report."""
    report = run_evaluation()
    print("=== MCC Assistant Evaluation Report (Synthetic Fixtures) ===")
    print(json.dumps(report, indent=2))
    if report["failures_count"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
