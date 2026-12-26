"""Couche exécution : machine à états appliquée aux blocs finalisés.

Règles métier santé :
- seul le patient propriétaire accorde / révoque un consentement ;
- consentement granulaire : destinataire, dossiers, finalité, échéance, nombre d'accès ;
- limitation de finalité : la recherche exige un rôle RESEARCHER, et les données
  génétiques exigent un consentement explicite ;
- chaque demande d'accès est journalisée (accordée OU refusée) ;
- break-glass : accès d'urgence toujours accordé, mais audit CRITIQUE,
  notifications multi-parties et revue obligatoire a posteriori.
"""
from __future__ import annotations

from dataclasses import dataclass

from .core.transaction import Transaction, TxType
from .identity import Identity, Role
from .zkp import is_group_element

DATA_SENSITIVITY = {"ADMINISTRATIVE": 1, "RESEARCH_ANON": 1, "CLINICAL": 2, "IMAGING": 2, "GENETIC": 3}
PURPOSES = {"CARE", "RESEARCH", "INSURANCE"}
ACCESS_WINDOW = 600          # s : durée de validité d'un accès accordé (libération de clé)
BREAK_GLASS_WINDOW = 3600    # s : durée d'un accès d'urgence
MIN_TRUST_BREAK_GLASS = 0.5  # un praticien qui a abusé du break-glass perd ce droit


class Rejected(Exception):
    pass


@dataclass
class Receipt:
    tx_id: str
    tx_type: str
    ok: bool
    detail: str
    height: int


class WorldState:
    def __init__(self):
        self.identities: dict[str, Identity] = {}
        self.used_nonces: set[tuple[str, int]] = set()
        self.records: dict[str, dict] = {}
        self.consents: dict[str, dict] = {}
        self.break_glass: dict[str, dict] = {}
        self.grants: dict[tuple[str, str], float] = {}     # (demandeur, dossier) -> expiration
        self.audit_log: list[dict] = []
        self.notifications: list[dict] = []
        self.receipts: dict[str, Receipt] = {}
        self.practitioner_trust: dict[str, float] = {}
        self.reputation_events: list[tuple[str, str]] = []   # (établissement, événement) -> moteur de réputation

    # ------------------------------------------------------------------ genèse
    def register_genesis(self, identity: Identity) -> None:
        self.identities[identity.entity_id] = identity

    # ---------------------------------------------- validation (côté validateur)
    def precheck(self, tx: Transaction) -> tuple[bool, str]:
        """Contrôles objectifs faits par chaque validateur avant de voter.

        Une violation ici est une PREUVE de mauvais comportement du proposeur
        (signature falsifiée, rejeu, usurpation d'identité).
        """
        if not tx.verify_signature():
            return False, "signature invalide"
        if (tx.sender, tx.nonce) in self.used_nonces:
            return False, "rejeu (nonce déjà utilisé)"
        ident = self.identities.get(tx.sender)
        if ident is not None and ident.sign_pub != tx.sender_pub:
            return False, "usurpation d'identité (clé ne correspondant pas)"
        return True, "ok"

    # ------------------------------------------------------------- exécution
    def apply(self, tx: Transaction, now: float, height: int) -> Receipt:
        self.used_nonces.add((tx.sender, tx.nonce))
        handler = getattr(self, "_" + tx.tx_type.value.lower())
        try:
            detail = handler(tx, now, height) or "ok"
            rec = Receipt(tx.tx_id, tx.tx_type.value, True, detail, height)
        except Rejected as e:
            rec = Receipt(tx.tx_id, tx.tx_type.value, False, str(e), height)
        self.receipts[tx.tx_id] = rec
        return rec

    def _actor(self, tx: Transaction, *roles: Role) -> Identity:
        ident = self.identities.get(tx.sender)
        if ident is None or not ident.active:
            raise Rejected("émetteur inconnu ou désactivé")
        if ident.sign_pub != tx.sender_pub:
            raise Rejected("clé de l'émetteur incorrecte")
        if roles and ident.role not in roles:
            raise Rejected(f"rôle {ident.role.value} non autorisé")
        return ident

    def _audit(self, height, now, event, actor, record=None, decision=None, purpose=None, level="INFO"):
        patient = self.records[record]["patient"] if record in self.records else None
        self.audit_log.append({
            "height": height, "ts": now, "event": event, "actor": actor, "patient": patient,
            "record": record, "purpose": purpose, "decision": decision, "level": level,
        })

    def _establishment_of(self, entity_id: str) -> str | None:
        ident = self.identities.get(entity_id)
        return ident.establishment if ident else None

    # --- handlers ------------------------------------------------------------
    def _register_identity(self, tx, now, height):
        p = tx.payload
        if p["entity_id"] in self.identities:
            raise Rejected("identité déjà enregistrée")
        role = Role(p["role"])
        if role == Role.PATIENT:
            # auto-inscription : le patient prouve la possession de sa clé
            if p["entity_id"] != tx.sender or p["sign_pub"] != tx.sender_pub:
                raise Rejected("un patient s'inscrit lui-même")
        elif role in (Role.PRACTITIONER, Role.RESEARCHER):
            est = self._actor(tx, Role.ESTABLISHMENT)
            if p.get("establishment") != est.entity_id:
                raise Rejected("un établissement n'inscrit que ses propres praticiens")
        else:
            raise Rejected("établissements et auditeurs : inscription à la genèse uniquement")
        self.identities[p["entity_id"]] = Identity(
            p["entity_id"], role, p["sign_pub"], p["enc_pub"], p.get("establishment"))
        if role in (Role.PRACTITIONER, Role.RESEARCHER):
            self.practitioner_trust[p["entity_id"]] = 1.0
        return f"{role.value} inscrit"

    def _add_record(self, tx, now, height):
        author = self._actor(tx, Role.PRACTITIONER)
        p = tx.payload
        if p["record_id"] in self.records:
            raise Rejected("dossier déjà existant")
        patient = self.identities.get(p["patient"])
        if patient is None or patient.role != Role.PATIENT:
            raise Rejected("patient inconnu")
        if p["data_type"] not in DATA_SENSITIVITY:
            raise Rejected("type de donnée inconnu")
        self.records[p["record_id"]] = {
            "patient": p["patient"], "author": author.entity_id, "establishment": author.establishment,
            "data_type": p["data_type"], "cid": p["cid"], "data_hash": p["data_hash"], "created": now,
        }
        self._audit(height, now, "RECORD_CREATED", author.entity_id, p["record_id"])
        return "dossier créé"

    def _grant_consent(self, tx, now, height):
        patient = self._actor(tx, Role.PATIENT)
        p = tx.payload
        if p["consent_id"] in self.consents:
            raise Rejected("consentement déjà existant")
        grantee = self.identities.get(p["grantee"])
        if grantee is None:
            raise Rejected("destinataire inconnu")
        if p["purpose"] not in PURPOSES:
            raise Rejected("finalité inconnue")
        if p["expires_at"] <= now:
            raise Rejected("échéance déjà passée")
        for rid in p["record_ids"]:
            rec = self.records.get(rid)
            if rec is None or rec["patient"] != patient.entity_id:
                raise Rejected(f"dossier {rid} n'appartient pas au patient")
            if p["purpose"] == "RESEARCH" and rec["data_type"] == "GENETIC" and not p.get("explicit_genetic"):
                raise Rejected("recherche sur données génétiques : consentement explicite requis")
        if p["purpose"] == "RESEARCH" and grantee.role != Role.RESEARCHER:
            raise Rejected("finalité recherche réservée aux chercheurs")
        zk_pub = p.get("zk_pub")
        if zk_pub is not None:
            try:
                valid_key = is_group_element(int(zk_pub, 16))
            except (TypeError, ValueError):
                valid_key = False
            if not valid_key:
                raise Rejected("clé de preuve ZK invalide (hors du sous-groupe)")
        self.consents[p["consent_id"]] = {
            "patient": patient.entity_id, "grantee": p["grantee"], "record_ids": list(p["record_ids"]),
            "purpose": p["purpose"], "expires_at": p["expires_at"], "max_accesses": p.get("max_accesses", 1),
            "used": 0, "revoked": False, "granted_at": now, "zk_pub": zk_pub,
        }
        for rid in p["record_ids"]:
            self._audit(height, now, "CONSENT_GRANTED", patient.entity_id, rid, purpose=p["purpose"])
        return "consentement accordé"

    def _revoke_consent(self, tx, now, height):
        patient = self._actor(tx, Role.PATIENT)
        c = self.consents.get(tx.payload["consent_id"])
        if c is None or c["patient"] != patient.entity_id:
            raise Rejected("consentement introuvable pour ce patient")
        if c["revoked"]:
            raise Rejected("déjà révoqué")
        c["revoked"], c["revoked_at"] = True, now
        for rid in c["record_ids"]:
            self.grants.pop((c["grantee"], rid), None)   # retire aussi les accès en cours
            self._audit(height, now, "CONSENT_REVOKED", patient.entity_id, rid, purpose=c["purpose"])
        return "consentement révoqué"

    def find_valid_consent(self, requester: str, record_id: str, purpose: str, now: float) -> str | None:
        for cid, c in self.consents.items():
            if (c["grantee"] == requester and record_id in c["record_ids"] and c["purpose"] == purpose
                    and not c["revoked"] and now <= c["expires_at"] and c["used"] < c["max_accesses"]):
                return cid
        return None

    def _access_request(self, tx, now, height):
        req = self._actor(tx, Role.PRACTITIONER, Role.RESEARCHER)
        rid, purpose = tx.payload["record_id"], tx.payload["purpose"]
        if rid not in self.records:
            raise Rejected("dossier inconnu")
        cid = self.find_valid_consent(req.entity_id, rid, purpose, now)
        if cid:
            self.consents[cid]["used"] += 1
            self.grants[(req.entity_id, rid)] = now + ACCESS_WINDOW
            self._audit(height, now, "ACCESS", req.entity_id, rid, "GRANTED", purpose)
            return "GRANTED"
        # tentative non autorisée : journalisée et pénalisée
        self.practitioner_trust[req.entity_id] = max(0.0, self.practitioner_trust.get(req.entity_id, 1.0) - 0.1)
        if req.establishment:
            self.reputation_events.append((req.establishment, "unauthorized_access"))
        self._audit(height, now, "ACCESS", req.entity_id, rid, "DENIED", purpose, level="WARNING")
        return "DENIED"

    def _break_glass(self, tx, now, height):
        req = self._actor(tx, Role.PRACTITIONER)
        p = tx.payload
        if p["record_id"] not in self.records:
            raise Rejected("dossier inconnu")
        if not p.get("justification"):
            raise Rejected("justification obligatoire")
        if self.practitioner_trust.get(req.entity_id, 1.0) < MIN_TRUST_BREAK_GLASS:
            raise Rejected("droit de break-glass suspendu (abus antérieurs)")
        if p["bg_id"] in self.break_glass:
            raise Rejected("break-glass déjà déclaré")
        rec = self.records[p["record_id"]]
        self.grants[(req.entity_id, p["record_id"])] = now + BREAK_GLASS_WINDOW
        self.break_glass[p["bg_id"]] = {
            "practitioner": req.entity_id, "record_id": p["record_id"], "justification": p["justification"],
            "ts": now, "status": "PENDING_REVIEW",
        }
        self._audit(height, now, "BREAK_GLASS", req.entity_id, p["record_id"], "GRANTED", "EMERGENCY", "CRITICAL")
        # escalade : notification multi-parties
        auditors = [i.entity_id for i in self.identities.values() if i.role == Role.AUDITOR]
        for target in [rec["patient"], rec["establishment"], *auditors]:
            self.notifications.append({"to": target, "event": "BREAK_GLASS", "bg_id": p["bg_id"],
                                       "by": req.entity_id, "record": p["record_id"], "ts": now})
        return "GRANTED (urgence)"

    def _review_break_glass(self, tx, now, height):
        auditor = self._actor(tx, Role.AUDITOR)
        bg = self.break_glass.get(tx.payload["bg_id"])
        if bg is None or bg["status"] != "PENDING_REVIEW":
            raise Rejected("aucun break-glass en attente de revue")
        verdict = tx.payload["verdict"]
        if verdict not in ("JUSTIFIED", "ABUSIVE"):
            raise Rejected("verdict invalide")
        bg["status"], bg["reviewed_by"] = verdict, auditor.entity_id
        if verdict == "ABUSIVE":
            pid = bg["practitioner"]
            self.practitioner_trust[pid] = max(0.0, self.practitioner_trust.get(pid, 1.0) - 0.4)
            self.grants.pop((pid, bg["record_id"]), None)
            est = self._establishment_of(pid)
            if est:
                self.reputation_events.append((est, "abusive_break_glass"))
        self._audit(height, now, "BREAK_GLASS_REVIEW", auditor.entity_id, bg["record_id"], verdict,
                    level="CRITICAL")
        return verdict

    # ------------------------------------------------------------- requêtes
    def has_access(self, requester: str, record_id: str, now: float) -> bool:
        return self.grants.get((requester, record_id), -1) >= now

    def audit_for_patient(self, patient_id: str) -> list[dict]:
        """Journal d'accès interrogeable par le patient."""
        return [e for e in self.audit_log if e["patient"] == patient_id]
