# PS5 Architecture Diagram & Pipeline Design

```mermaid
flowchart LR
    C["Client / Swagger UI"] -->|POST /api/v1/documents/extract| API["FastAPI Gateway"]
    API --> VAL["Upload & Container Validation\n(.pdf, <=10MB, %PDF- magic, <=20 pages)"]
    VAL -->|Invalid| HTTP["HTTP 400/413/415/422"]
    VAL -->|Valid PDF| ING["Ingestion Layer\n(pdfplumber layout + PyMuPDF fallback)"]
    ING -->|Chars/page >= 40| NATIVE["Native Text Mode"]
    ING -->|Chars/page < 40| SCAN["Scanned PDF Detected\nRender 180 DPI PNG Pages"]
    NATIVE --> EXT["LLM Extractor (temp=0.0)\nGemini Multimodal + Ollama Fallback"]
    SCAN --> EXT
    EXT --> VLD["Validation & Grounding Layer\n1. Pydantic Field Schema\n2. Substring Quote Grounding\n3. Arithmetic Check (subtotal + tax == total)"]
    VLD --> RESP["Structured JSON Response\n(data + field statuses + confidence + warnings)"]
```

## Separation of Concerns
1. **Ingestion (`app/ingestion.py`):** Pure PDF/image extraction without LLM calls.
2. **Extraction (`app/llm_extractor.py`):** Prompts the LLM at `temperature=0.0` to return typed field wrappers with verbatim `source_quote` evidence.
3. **Validation (`app/validator.py`):** Independently verifies schema types, checks whether extracted values/quotes actually exist in the document text, and flags arithmetic discrepancies as `ambiguous`.
