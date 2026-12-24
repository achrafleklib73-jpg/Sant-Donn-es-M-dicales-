"""MedChain — blockchain médicale légère à Consensus Médical Contextuel.

Couches (architecture modulaire exigée par l'énoncé) :
    réseau      -> network.py
    consensus   -> context.py, consensus/, reputation.py, node.py
    exécution   -> execution.py
    stockage    -> core/chain.py, storage.py
    application -> identity.py, fhir.py, simulation.py
"""
__version__ = "0.3.0"
