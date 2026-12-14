from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from fastapi import HTTPException, UploadFile
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from backend.guards import clean

MAX_BYTES = 5 * 1024 * 1024


def extract(file: UploadFile) -> str:
    ext = Path(file.filename or "").suffix.lower()
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "Maximum resume size is 5 MiB.")
    stream = BytesIO(content)
    try:
        if ext == ".pdf" and content.startswith(b"%PDF-"):
            pdf = PdfReader(stream)
            if pdf.is_encrypted or len(pdf.pages) > 20:
                raise HTTPException(422, "Upload an unencrypted PDF of at most 20 pages.")
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        elif ext == ".docx":
            with ZipFile(stream) as archive:
                if sum(f.file_size for f in archive.infolist()) > 25 * 1024**2:
                    raise HTTPException(413, "Expanded DOCX exceeds 25 MiB.")
            doc = Document(stream)
            lines = [p.text for p in doc.paragraphs]
            lines.extend(cell.text for t in doc.tables for row in t.rows for cell in row.cells)
            text = "\n".join(lines)
        elif ext == ".txt" and b"\x00" not in content:
            text = content.decode("utf-8-sig")
        else:
            raise HTTPException(415, "Expected PDF, DOCX or UTF-8 TXT.")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "Cannot parse resume.") from None
    if not 30 <= len(text.strip()) <= 50000:
        raise HTTPException(422, "Resume needs 30–50000 readable characters. OCR is unavailable.")
    return clean(text)


def ingest(index, encoder, session: str, text: str) -> int:
    splitter = RecursiveCharacterTextSplitter(chunk_size=600, chunk_overlap=90)
    chunks = splitter.split_text(text)
    vectors = encoder(chunks)
    index.add(
        ids=[f"{session}:{i}" for i in range(len(chunks))],
        documents=chunks,
        embeddings=[v.tolist() for v in vectors],
        metadatas=[{"session": session, "chunk": i} for i in range(len(chunks))],
    )
    return len(chunks)
