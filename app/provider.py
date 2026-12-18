from typing import Protocol
import time
from .models import ProviderInput, Prediction, ServiceError

TERMS = {
    "wifi": ("wi-fi", "wifi", "вайф", "інтернет", "мереж", "бездротов"),
    "account": ("парол", "акаунт", "увійти", "обліков", "вхід"),
    "printer": ("принтер", "друк", "картридж", "тонер", "папір"),
    "classroom": ("проєктор", "проектор", "hdmi", "екран", "проєкц", "дошк"),
}

def mentioned_categories(text):
    text = text.casefold()
    return [category for category, terms in TERMS.items() if any(term in text for term in terms)]

def lexical(text):
    matches = mentioned_categories(text)
    return matches[0] if len(matches)==1 else "unknown"

class Provider(Protocol):
    def predict(self, request: ProviderInput) -> Prediction | dict: ...

class Mock:
    def __init__(self, settings):
        self.settings = settings

    def predict(self, request):
        time.sleep(self.settings.mock_delay)
        failure = self.settings.mock_failure
        if failure == "invalid_output":
            return {"category":"unrecognized"}
        if failure != "none":
            raise ServiceError(failure)
        return Prediction(category=lexical(request.text))

class E5:
    def __init__(self, settings):
        import json
        import torch
        from sentence_transformers import SentenceTransformer
        from .context import DATA

        torch.set_num_threads(2)
        self.model = SentenceTransformer(settings.model, revision=settings.model_revision, local_files_only=True, trust_remote_code=False)
        profiles = json.loads((DATA/"profile.json").read_text(encoding="utf-8"))
        self.categories = [category for category, examples in profiles.items() for _ in examples]
        self.references = self.model.encode(
            ["passage: "+example for examples in profiles.values() for example in examples],
            normalize_embeddings=True,
        )
        self.cards = json.loads((DATA/"cards.json").read_text(encoding="utf-8"))
        self.card_vectors = self.model.encode(
            ["passage: "+card["title"]+" "+card["note"] for card in self.cards],
            normalize_embeddings=True,
        )

    def vector(self, request):
        from .context import render
        return self.model.encode(render(request), normalize_embeddings=True)

    def predict(self, request):
        mentioned = mentioned_categories(request.text)
        if len(mentioned)>1:
            return Prediction(category="unknown")
        vector = self.vector(request)
        scores = {}
        for category, score in zip(self.categories, self.references @ vector, strict=True):
            scores[category] = max(float(score), scores.get(category, -1.0))
        first, second = sorted(scores, key=scores.get, reverse=True)[:2]
        explicit = lexical(request.text)
        if explicit != "unknown" and scores[explicit] >= scores[first]-0.025:
            first = explicit
        elif scores[first]<0.82 or scores[first]-scores[second]<0.012:
            first = "unknown"
        return Prediction(category=first)

    def find_card(self, request, category):
        import numpy as np
        order = np.argsort(self.card_vectors @ self.vector(request))[::-1]
        ranked = [self.cards[i] for i in order[:2]]
        semantic = next((card["id"] for card in ranked if card["category"]==category), None)
        if semantic:
            return semantic
        text = request.text.casefold()
        return next((card["id"] for card in self.cards if card["category"]==category
                     and any(term in text for term in card["terms"])), None)

class Recorded:
    def __init__(self):
        import json
        from pathlib import Path
        path = Path(__file__).resolve().parents[1]/"eval"/"recordings.json"
        self.responses = json.loads(path.read_text(encoding="utf-8"))

    def predict(self, request):
        if request.text not in self.responses:
            raise ServiceError("unavailable")
        return Prediction.model_validate(self.responses[request.text])

def build(settings):
    if settings.provider == "e5":
        return E5(settings)
    if settings.provider == "recorded":
        return Recorded()
    return Mock(settings)
