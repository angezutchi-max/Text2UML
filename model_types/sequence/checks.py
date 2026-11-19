"""Contrôles spécifiques au descripteur de diagramme de séquence."""
from src.validation.coherence_checks import verifier_coherence_sequences

def executer_controles(modele):
    return verifier_coherence_sequences(modele)
