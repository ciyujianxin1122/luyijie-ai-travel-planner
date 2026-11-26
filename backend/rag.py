# -*- coding: utf-8 -*-
"""RAG 核心：语义切分 → 向量化（带磁盘缓存）→ 余弦 Top-K 检索。

说明：本模块复用自课程实验4（RAG）的成熟实现，改进点：
- 段落优先切分，避免把一句话从中间截断；
- 向量结果按内容哈希缓存到 data/embed_cache.json，重启不重复调用；
- 多文档管理，引用可定位到「文件名 + 第几块 + 相似度」。
"""
import hashlib
import json
import re
import threading

import numpy as np

import config
import llm
from db import get_db, rows_to_dicts

_LOCK = threading.RLock()
CACHE_PATH = config.DATA_DIR / "embed_cache.json"

STATE = {
    "chunks": [],
    "matrix": None,
    "ready": False,
    "error": "知识库尚未初始化",
}


# ===================== 切分 =====================

def split_text(text, size=None, overlap=None):
    """段落优先的定长切分，块间保留尾部重叠，保证语义连续。"""
    size = size or config.CHUNK_SIZE
    overlap = config.CHUNK_OVERLAP if overlap is None else overlap
    if size <= 0:
        raise ValueError("CHUNK_SIZE 必须大于 0")
    if overlap >= size:
        overlap = max(0, size // 5)

    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks = []
    buf = ""

    for para in paragraphs:
        if len(para) > size:
            if buf:
                chunks.append(buf.strip())
                buf = ""
            start = 0
            while start < len(para):
                piece = para[start:start + size].strip()
                if piece:
                    chunks.append(piece)
                if start + size >= len(para):
                    break
                start += size - overlap
            continue

        if not buf:
            buf = para
        elif len(buf) + len(para) + 2 <= size:
            buf = buf + "\n\n" + para
        else:
            tail = buf[-overlap:] if overlap else ""
            chunks.append(buf.strip())
            if len(tail) + len(para) + 2 <= size:
                buf = tail + "\n\n" + para
            else:
                buf = para

    if buf.strip():
        chunks.append(buf.strip())

    # 去空白并在块前补上标题行（若原文首行像标题），提高检索可读性
    return [c for c in chunks if c.strip()]


# ===================== 入库 =====================

def ingest_document(filename, text):
    """写入/替换一份文档与切分块（同文件名覆盖）。"""
    filename = (filename or "未命名.txt").replace("\\", "/").split("/")[-1]
    chunks = split_text(text)
    if not chunks:
        raise ValueError("文档内容为空或无法切分")

    with get_db() as conn:
        old = conn.execute("SELECT id FROM documents WHERE filename = ?", (filename,)).fetchone()
        if old:
            conn.execute("DELETE FROM documents WHERE id = ?", (old["id"],))
        cur = conn.execute(
            "INSERT INTO documents (filename, chunk_count) VALUES (?, ?)",
            (filename, len(chunks)),
        )
        doc_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO chunks (doc_id, chunk_index, content) VALUES (?, ?, ?)",
            [(doc_id, i + 1, c) for i, c in enumerate(chunks)],
        )
    return {"id": doc_id, "filename": filename, "chunk_count": len(chunks)}


def delete_document(doc_id):
    with get_db() as conn:
        row = conn.execute("SELECT id FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    return True


def list_documents():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, filename, chunk_count, created_at FROM documents ORDER BY id"
        ).fetchall()
    return rows_to_dicts(rows)


def seed_knowledge():
    """把 knowledge/ 下的预置资料同步入库（新增或块数变化的文档才重新入库），随后建索引。

    相比“仅首次入库”：后续新增的资料文件会在下次启动时自动进入知识库，
    无需手动删除 travel.db；内容未变的文档直接跳过，避免重复切分。
    """
    changed = 0
    if config.KNOWLEDGE_DIR.exists():
        with get_db() as conn:
            existing = {
                row["filename"]: row["chunk_count"]
                for row in conn.execute("SELECT filename, chunk_count FROM documents").fetchall()
            }
        files = sorted(
            [p for p in config.KNOWLEDGE_DIR.iterdir()
             if p.is_file() and p.suffix.lower() in config.ALLOWED_EXT]
        )
        for path in files:
            try:
                text = path.read_text(encoding="utf-8")
                if existing.get(path.name) == len(split_text(text)):
                    continue  # 已入库且切分块数一致，视为未变化
                ingest_document(path.name, text)
                changed += 1
            except Exception as exc:  # 单个文档失败不影响其他文档
                print(f"[知识库] 预置文档 {path.name} 入库失败：{exc}")
    if changed:
        print(f"[知识库] 同步完成：{changed} 篇文档写入数据库")
    rebuild_index()


# ===================== 向量缓存与索引 =====================

def _cache_key(content):
    digest = hashlib.sha1(content.encode("utf-8")).hexdigest()
    return f"{config.EMBED_MODEL}:{digest}"


def _load_cache():
    if not CACHE_PATH.exists():
        return {}
    try:
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_cache(cache):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CACHE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CACHE_PATH)


def rebuild_index():
    """从数据库重建内存索引；只对缓存缺失的块调用 Embedding。"""
    with _LOCK:
        with get_db() as conn:
            rows = conn.execute(
                """SELECT c.id, c.doc_id, c.chunk_index, c.content, d.filename
                   FROM chunks c JOIN documents d ON d.id = c.doc_id
                   ORDER BY c.doc_id, c.chunk_index"""
            ).fetchall()
        chunks = rows_to_dicts(rows)
        if not chunks:
            STATE.update(chunks=[], matrix=None, ready=False, error="知识库为空，请先上传资料")
            return

        cache = _load_cache()
        vectors = {}
        missing = []
        for chunk in chunks:
            key = _cache_key(chunk["content"])
            if key in cache and cache[key]:
                vectors[chunk["id"]] = cache[key]
            else:
                missing.append(chunk)

        if missing:
            try:
                fresh = llm.embed([c["content"] for c in missing])
            except llm.LLMError as exc:
                STATE.update(chunks=chunks, matrix=None, ready=False,
                             error=f"向量化失败：{exc.message}")
                return
            for chunk, vector in zip(missing, fresh):
                vectors[chunk["id"]] = vector
                cache[_cache_key(chunk["content"])] = vector
            _save_cache(cache)

        try:
            matrix = np.array([vectors[c["id"]] for c in chunks], dtype=np.float32)
        except KeyError:
            STATE.update(chunks=chunks, matrix=None, ready=False, error="索引不完整，请重建知识库")
            return
        norms = np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-9
        matrix = matrix / norms

        STATE.update(chunks=chunks, matrix=matrix, ready=True, error="")
        print(f"[知识库] 索引就绪：{len(chunks)} 个块，{len(missing)} 个新向量化")


def status():
    with get_db() as conn:
        docs = conn.execute("SELECT COUNT(*) AS c FROM documents").fetchone()["c"]
    return {
        "ready": bool(STATE["ready"]),
        "chunks": len(STATE["chunks"]),
        "documents": docs,
        "error": STATE["error"],
        "embed_model": config.EMBED_MODEL,
        "top_k": config.TOP_K,
    }


# ===================== 检索 =====================

def retrieve(question, k=None):
    """返回 Top-K 片段：文件名、块号、相似度、内容预览。"""
    k = k or config.TOP_K
    with _LOCK:
        if not STATE["ready"] or STATE["matrix"] is None:
            raise llm.LLMError("kb", STATE["error"] or "知识库未就绪", 503)
        chunks = list(STATE["chunks"])
        matrix = STATE["matrix"]

    query = (question or "").strip()
    if not query:
        raise llm.LLMError("request", "检索问题不能为空", 400)

    query_vector = np.array(llm.embed([query])[0], dtype=np.float32)
    query_vector = query_vector / (np.linalg.norm(query_vector) + 1e-9)
    sims = matrix @ query_vector
    top_ids = np.argsort(sims)[::-1][:k]

    results = []
    for rank, idx in enumerate(top_ids, start=1):
        chunk = chunks[int(idx)]
        results.append({
            "rank": rank,
            "chunk_id": chunk["id"],
            "doc_id": chunk["doc_id"],
            "filename": chunk["filename"],
            "chunk_index": chunk["chunk_index"],
            "sim": round(float(sims[idx]), 4),
            "content": chunk["content"],
            "preview": chunk["content"][:160] + ("…" if len(chunk["content"]) > 160 else ""),
        })
    return results
