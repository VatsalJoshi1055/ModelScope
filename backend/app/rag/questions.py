"""Ten objective questions whose answers exist only in the Harborline corpus."""

RAG_QUESTIONS = [
    {
        "id": "rag-01",
        "source_document": "badge-policy",
        "matcher": "exact",
        "answers": ["amber"],
        "prompt": "What color is the visitor badge for the map room?",
    },
    {
        "id": "rag-02",
        "source_document": "badge-policy",
        "matcher": "exact",
        "answers": ["hl-map-17"],
        "prompt": "What is the printed code on the map room visitor badge?",
    },
    {
        "id": "rag-03",
        "source_document": "boiler-room",
        "matcher": "exact",
        "answers": ["b-12"],
        "prompt": "What is the boiler room identifier?",
    },
    {
        "id": "rag-04",
        "source_document": "boiler-room",
        "matcher": "exact",
        "answers": ["cedar latch"],
        "prompt": "What is the emergency shutoff phrase for the boiler?",
    },
    {
        "id": "rag-05",
        "source_document": "boiler-room",
        "matcher": "numeric",
        "answers": ["86"],
        "prompt": "What is the boiler pressure limit in psi?",
    },
    {
        "id": "rag-06",
        "source_document": "lantern-grant",
        "matcher": "numeric",
        "answers": ["48250"],
        "prompt": "What is the Lantern Annex Grant amount in dollars?",
    },
    {
        "id": "rag-07",
        "source_document": "lantern-grant",
        "matcher": "one_of",
        "answers": ["i. voss", "i voss"],
        "prompt": "Who is the project lead for the Lantern Annex Grant?",
    },
    {
        "id": "rag-08",
        "source_document": "lantern-grant",
        "matcher": "exact",
        "answers": ["la-7741"],
        "prompt": "What is the finance account code for the Lantern Annex Grant?",
    },
    {
        "id": "rag-09",
        "source_document": "catalog-server",
        "matcher": "exact",
        "answers": ["reed-03.harborline.internal"],
        "prompt": "What is the catalog server hostname?",
    },
    {
        "id": "rag-10",
        "source_document": "catalog-server",
        "matcher": "exact",
        "answers": ["02:10"],
        "prompt": "What time does the nightly catalog backup window start?",
    },
]
