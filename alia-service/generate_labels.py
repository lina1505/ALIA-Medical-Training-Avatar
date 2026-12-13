# generate_labels.py
import json
import random
import httpx

random.seed(42)

def generate_entry(label: int) -> dict:
    """
    Génère des features réalistes selon le label.
    label 0 = pas stressé
    label 1 = stressé
    """
    if label == 0:
        return {
            "features": [
                round(random.uniform(0.1, 0.4), 3),  # vocal_stress_score
                round(random.uniform(0.1, 0.4), 3),  # rppg_stress_score
                round(random.uniform(0.1, 0.4), 3),  # emotion_stress_score
                round(random.uniform(0.1, 0.4), 3),  # vlm_stress_level
                round(random.uniform(5.0, 20.0), 2), # pitch_std
                round(random.uniform(0.005, 0.02), 4),# energy_mean
                round(random.uniform(60.0, 75.0), 1),# heart_rate
                1.0,                                  # has_speech
                random.choice([0.0, 1.0]),            # face_detected
            ],
            "label": 0
        }
    else:
        return {
            "features": [
                round(random.uniform(0.6, 1.0), 3),  # vocal_stress_score
                round(random.uniform(0.6, 1.0), 3),  # rppg_stress_score
                round(random.uniform(0.6, 1.0), 3),  # emotion_stress_score
                round(random.uniform(0.6, 1.0), 3),  # vlm_stress_level
                round(random.uniform(40.0, 80.0), 2),# pitch_std
                round(random.uniform(0.06, 0.15), 4),# energy_mean
                round(random.uniform(85.0, 120.0), 1),# heart_rate
                1.0,                                  # has_speech
                random.choice([0.0, 1.0]),            # face_detected
            ],
            "label": 1
        }

# Générer 200 entrées — 100 label 0, 100 label 1
entries = []
for _ in range(100):
    entries.append(generate_entry(0))
for _ in range(100):
    entries.append(generate_entry(1))

# Mélanger
random.shuffle(entries)

print(f"✅ {len(entries)} entrées générées")
print(f"   Label 0 : {sum(1 for e in entries if e['label'] == 0)}")
print(f"   Label 1 : {sum(1 for e in entries if e['label'] == 1)}")

# ── Envoyer à alia_service ────────────────────────────────────────
print("\nEnvoi vers /label/bulk...")
r = httpx.post(
    "http://localhost:8001/label/bulk",
    json={"entries": entries},
    timeout=30.0,
)
print(f"Status : {r.status_code}")
print(f"Réponse : {r.json()}")

# ── Ré-entraîner le modèle ────────────────────────────────────────
print("\nRé-entraînement XGBoost...")
r2 = httpx.post(
    "http://localhost:8001/fusion/train?min_samples=20",
    timeout=30.0,
)
print(f"Status : {r2.status_code}")
print(f"Réponse : {r2.json()}")

print("\n✅ Modèle ré-entraîné sur 200 cas !")