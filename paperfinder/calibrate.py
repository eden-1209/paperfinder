"""§5.4 calibration probes: reproduce NOISE_FLOOR and DUP_COSINE measurements."""
from __future__ import annotations

import json

import numpy as np

from . import config, embed

QUERY_PROBE = "bone density loss and microgravity adaptation in astronauts during long duration spaceflight"

ON_TOPIC_PROBES = [
    "Bone mineral density declines during long-duration spaceflight. Microgravity reduces mechanical loading on the skeleton, accelerating osteoblast suppression and trabecular bone loss in astronauts aboard orbital stations despite resistive exercise countermeasures.",
    "Skeletal unloading in spaceflight causes rapid calcium excretion and measurable femur and spine bone loss. Crew members exposed to prolonged microgravity require pharmacological and exercise protocols to prevent osteoporosis.",
]

OFF_TOPIC_PROBES = [
    "Sourdough bread fermentation relies on wild yeasts and lactic acid bacteria. Flour hydration, ambient temperature, and kneading schedules determine crumb structure, crust blistering, and acetic flavor development.",
    "Medieval cathedral flying buttresses redirected lateral vault thrusts into exterior piers. Gothic stone masons achieved taller stained-glass windows by separating structural load paths from enclosing masonry walls.",
    "Municipal bond yield curves reflect tax-exempt investor demand and local credit ratings. State treasuries adjust maturity ladders to manage refinancing risk during changing interest-rate regimes.",
]

DUP_PAIR = (
    "Preprint version: Graph neural networks accurately predict molecular solubility across benchmark chemical datasets using message passing over atomic bond graphs and learned edge representations.",
    "Graph neural networks accurately predict molecular solubility across benchmark chemical datasets using message passing over atomic bond graphs and learned edge representations.",
)

DISTINCT_SAME_FIELD = (
    "Graph neural networks accurately predict molecular solubility across benchmark chemical datasets using message passing over atomic bond graphs and learned edge representations.",
    "Temporal link prediction on social citation networks leverages dynamic Hawkes processes and random-walk node embeddings to forecast emerging collaborations across research communities.",
)


def run_calibration(embedder_name: str = "auto") -> dict:
    """Run §5.4 probes on the selected embedder (or both if available)."""
    backends: list[embed.Embedder] = []
    if embedder_name == "auto":
        try:
            e = embed.Model2VecEmbedder()
            e._load()
            backends.append(e)
        except Exception:
            pass
        backends.append(embed.TfidfEmbedder())
    else:
        backends.append(embed.get_embedder(embedder_name))

    report: dict[str, dict] = {}
    for emb in backends:
        corpus = [QUERY_PROBE] + ON_TOPIC_PROBES + OFF_TOPIC_PROBES
        vecs = emb.encode(corpus)
        q = vecs[0]
        on_sims = embed.cosine_to_query(q, vecs[1:1 + len(ON_TOPIC_PROBES)])
        off_sims = embed.cosine_to_query(q, vecs[1 + len(ON_TOPIC_PROBES):])

        dup_vecs = emb.encode([DUP_PAIR[0], DUP_PAIR[1]])
        dup_cos = float(np.clip(dup_vecs[0] @ dup_vecs[1], 0.0, 1.0))

        dist_vecs = emb.encode([DISTINCT_SAME_FIELD[0], DISTINCT_SAME_FIELD[1]])
        dist_cos = float(np.clip(dist_vecs[0] @ dist_vecs[1], 0.0, 1.0))

        off_mean = float(np.mean(off_sims))
        on_mean = float(np.mean(on_sims))
        report[emb.name] = {
            "off_topic_sims": [round(float(x), 4) for x in off_sims],
            "on_topic_sims": [round(float(x), 4) for x in on_sims],
            "off_topic_mean": round(off_mean, 4),
            "on_topic_mean": round(on_mean, 4),
            "midpoint_noise_floor": round(0.5 * (off_mean + on_mean), 4),
            "configured_noise_floor": config.NOISE_FLOOR.get(emb.name),
            "dup_pair_cosine": round(dup_cos, 4),
            "distinct_pair_cosine": round(dist_cos, 4),
            "configured_dup_cosine": config.DUP_COSINE,
        }

    return {"calibration": report}


def format_calibration(data: dict) -> str:
    return json.dumps(data, indent=2)
