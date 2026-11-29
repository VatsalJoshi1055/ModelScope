"""Free-tier text models verified against Groq on 2026-11-27.

Audio, speech, classifier, and safeguard models are excluded. Llama and Gemma
are not on the current Groq free-tier text rate table, so they are not called.
"""

FREE_TEXT_MODELS = [
    {
        "id": "openai/gpt-oss-20b",
        "label": "GPT-OSS 20B",
        "rpm": 30,
        "rpd": 1000,
        "tpm": 8000,
        "tpd": 200000,
    },
    {
        "id": "openai/gpt-oss-120b",
        "label": "GPT-OSS 120B",
        "rpm": 30,
        "rpd": 1000,
        "tpm": 8000,
        "tpd": 200000,
    },
    {
        "id": "qwen/qwen3.8-27b",
        "label": "Qwen 3.8 27B",
        "rpm": 30,
        "rpd": 1000,
        "tpm": 8000,
        "tpd": 200000,
    },
]

MODEL_IDS = [model["id"] for model in FREE_TEXT_MODELS]
LABELS = {model["id"]: model["label"] for model in FREE_TEXT_MODELS}


def label_for(model_id: str) -> str:
    return LABELS.get(model_id, model_id)
