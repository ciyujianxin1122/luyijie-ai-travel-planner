# -*- coding: utf-8 -*-
"""RAG 检索与拒答的离线评测。

用法（项目根目录）：python scripts/eval_rag.py

评测集在 data/rag_eval_set.json：
- expected 非空：知识库有覆盖，命中判定为 Top-K 内出现期望文件；
- expected 为空：知识库未覆盖，判定为「最高相似度低于 MIN_SIM，触发引导式拒答」。

输出两个指标：
- 命中率 Hit@K：有覆盖的问题里，Top-K 至少有一块来自期望文档的比例；
- 拒答准确率：无覆盖的问题里，最高相似度低于阈值（会被拒答）的比例。
另外统计误拒率与两类问题的平均最高相似度，结果写入 data/rag_eval_result.json。
"""
import json
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "backend"))

import config  # noqa: E402
import rag  # noqa: E402


def load_cases():
    path = BASE_DIR / "data" / "rag_eval_set.json"
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def evaluate(cases):
    answerable = [c for c in cases if c["expected"]]
    unanswerable = [c for c in cases if not c["expected"]]

    details = []
    for case in cases:
        hits = rag.retrieve(case["question"], k=config.TOP_K)
        max_sim = max(h["sim"] for h in hits)
        files = [h["filename"] for h in hits]
        refused = max_sim < config.MIN_SIM
        detail = {
            "id": case["id"],
            "question": case["question"],
            "expected": case["expected"],
            "top_files": files,
            "top1_sim": hits[0]["sim"],
            "max_sim": max_sim,
            "refused": refused,
        }
        if case["expected"]:
            detail["hit"] = any(f in case["expected"] for f in files)
            detail["top1_hit"] = files[0] in case["expected"]
        else:
            detail["refused_ok"] = refused
        details.append(detail)
        print("{:>2}. {:}  max_sim={:.3f} refused={} {}".format(
            case["id"], case["question"][:22].ljust(22), max_sim,
            "Y" if refused else "N", files[0] if files else "-"))

    hit = sum(1 for d in details if d.get("hit"))
    top1 = sum(1 for d in details if d.get("top1_hit"))
    refuse_ok = sum(1 for d in details if d.get("refused_ok"))
    false_reject = sum(1 for d in details if d.get("expected") and d["refused"])
    avg_ans = sum(d["max_sim"] for d in details if d.get("expected")) / max(1, len(answerable))
    avg_un = sum(d["max_sim"] for d in details if not d.get("expected")) / max(1, len(unanswerable))

    summary = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "top_k": config.TOP_K,
        "min_sim": config.MIN_SIM,
        "embed_model": config.EMBED_MODEL,
        "answerable": len(answerable),
        "unanswerable": len(unanswerable),
        "hit_at_k": round(hit / max(1, len(answerable)), 4),
        "top1_accuracy": round(top1 / max(1, len(answerable)), 4),
        "refusal_accuracy": round(refuse_ok / max(1, len(unanswerable)), 4),
        "false_reject_rate": round(false_reject / max(1, len(answerable)), 4),
        "avg_max_sim_answerable": round(avg_ans, 4),
        "avg_max_sim_unanswerable": round(avg_un, 4),
    }
    return summary, details


def main():
    rag.seed_knowledge()
    if not rag.STATE["ready"]:
        print("知识库未就绪：" + rag.STATE["error"])
        sys.exit(1)

    summary, details = evaluate(load_cases())
    out = BASE_DIR / "data" / "rag_eval_result.json"
    out.write_text(json.dumps({"summary": summary, "details": details},
                              ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n===== 评测结果 =====")
    print("有覆盖问题 {} 条，未覆盖问题 {} 条".format(summary["answerable"], summary["unanswerable"]))
    print("命中率 Hit@{}：{:.1f}%".format(summary["top_k"], summary["hit_at_k"] * 100))
    print("Top-1 命中率：{:.1f}%".format(summary["top1_accuracy"] * 100))
    print("拒答准确率：{:.1f}%".format(summary["refusal_accuracy"] * 100))
    print("误拒率：{:.1f}%".format(summary["false_reject_rate"] * 100))
    print("平均最高相似度：有覆盖 {:.3f}，未覆盖 {:.3f}".format(
        summary["avg_max_sim_answerable"], summary["avg_max_sim_unanswerable"]))
    print("结果已写入 " + str(out.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
