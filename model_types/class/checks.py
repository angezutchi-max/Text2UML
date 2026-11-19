"""Contrôles spécifiques au descripteur de diagramme de classes."""
from src.validation.coherence_checks import verifier_coherence_classes

def executer_controles(modele):
    return verifier_coherence_classes(modele)
