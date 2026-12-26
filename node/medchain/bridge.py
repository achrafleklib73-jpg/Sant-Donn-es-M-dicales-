"""Pont MedChain (Python) <-> contrats Solidity (EVM), via web3.py.

Chaque opération finalisée sur la chaîne MedChain est rejouée sur les contrats :

    ADD_RECORD          -> MedicalRecordNFT.mintRecord   (par l'établissement de l'auteur)
    GRANT_CONSENT       -> ConsentManager.grantConsent    (signé par le patient, 1 appel par dossier)
    REVOKE_CONSENT      -> ConsentManager.revokeConsent
    ACCESS_REQUEST      -> ConsentManager.requestAccess   (accordé OU refusé, toujours journalisé)
    BREAK_GLASS         -> ConsentManager.breakGlass
    REVIEW_BREAK_GLASS  -> ConsentManager.reviewBreakGlass

La chaîne MedChain reste la source de vérité (consensus contextuel entre
établissements) ; l'EVM sert de couche d'ancrage publique et vérifiable
(jetons ERC-721 / ERC-20, journal d'audit). Le pont vérifie que les deux
couches prennent les mêmes décisions d'accès.

Prérequis :  cd contracts && npx hardhat compile && npx hardhat node
Chaque identité MedChain reçoit un compte Ethereum déterministe (dérivé de
son identifiant), financé et habilité par l'administrateur au premier usage.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from eth_account import Account
from web3 import Web3
from web3.logs import DISCARD

from .core.transaction import TxType
from .identity import Role

ARTIFACTS = Path(__file__).resolve().parents[2] / "contracts" / "artifacts" / "contracts"
DATA_TYPES = {"ADMINISTRATIVE": 0, "CLINICAL": 1, "IMAGING": 2, "GENETIC": 3, "RESEARCH_ANON": 4}
PURPOSES = {"CARE": 0, "RESEARCH": 1}           # INSURANCE n'existe pas on-chain : non relayé


def load_artifact(name: str) -> dict:
    path = ARTIFACTS / f"{name}.sol" / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"{path} introuvable : lancez `npx hardhat compile` dans contracts/")
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass
class BridgeOp:
    medchain_tx: str
    tx_type: str
    function: str
    gas_used: int
    medchain_decision: str
    evm_decision: str

    @property
    def consistent(self) -> bool:
        return self.medchain_decision == self.evm_decision


@dataclass
class EthBridge:
    url: str = "http://127.0.0.1:8545"
    w3: Web3 = field(init=False)
    ops: list[BridgeOp] = field(default_factory=list)

    def __post_init__(self):
        self.w3 = Web3(Web3.HTTPProvider(self.url, request_kwargs={"timeout": 10}))
        self.contracts: dict = {}
        self.accounts: dict[str, Account] = {}
        self.registered: set[str] = set()
        self.token_of: dict[str, int] = {}               # record_id MedChain -> tokenId ERC-721
        self.consents_of: dict[str, list[int]] = {}      # consent_id MedChain -> ids on-chain
        self.bg_of: dict[str, int] = {}                  # bg_id MedChain -> id on-chain
        self.synced_height = 0

    # --- connexion et déploiement -------------------------------------------------
    def connected(self) -> bool:
        try:
            return self.w3.is_connected()
        except Exception:
            return False

    @property
    def admin(self) -> str:
        return self.w3.eth.accounts[0]

    def _deploy(self, name: str, *args):
        art = load_artifact(name)
        factory = self.w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"])
        rcpt = self._wait(factory.constructor(*args).transact({"from": self.admin}))
        return self.w3.eth.contract(address=rcpt.contractAddress, abi=art["abi"])

    def deploy(self) -> dict[str, str]:
        """Même enchaînement que contracts/scripts/deploy.js."""
        a = self.admin
        records = self._deploy("MedicalRecordNFT", a)
        access = self._deploy("ConsentToken", "MedChain Access Token", "MAT", a)
        research = self._deploy("ConsentToken", "MedChain Research Right", "MRR", a)
        audit = self._deploy("AccessAuditLog", a)
        manager = self._deploy("ConsentManager", a, records.address, access.address, research.address,
                               audit.address)
        for tok in (access, research):
            self._wait(tok.functions.grantRole(tok.functions.MINTER_ROLE().call(), manager.address)
                       .transact({"from": a}))
        self._wait(audit.functions.grantRole(audit.functions.WRITER_ROLE().call(), manager.address)
                   .transact({"from": a}))
        self.contracts = {"records": records, "accessToken": access, "researchToken": research,
                          "audit": audit, "manager": manager}
        return {k: c.address for k, c in self.contracts.items()}

    def _wait(self, tx_hash):
        rcpt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
        if rcpt.status != 1:
            raise RuntimeError(f"transaction EVM échouée : {tx_hash.hex()}")
        return rcpt

    # --- comptes ----------------------------------------------------------------------
    def account(self, entity_id: str):
        if entity_id not in self.accounts:
            key = hashlib.sha256(f"medchain-eth|{entity_id}".encode()).digest()
            self.accounts[entity_id] = Account.from_key(key)
        return self.accounts[entity_id]

    def address(self, entity_id: str) -> str:
        return self.account(entity_id).address

    def ensure_registered(self, identity) -> None:
        """Finance le compte et lui donne le rôle correspondant à son rôle MedChain."""
        if identity.entity_id in self.registered:
            return
        addr = self.address(identity.entity_id)
        a = self.admin
        self._wait(self.w3.eth.send_transaction({"from": a, "to": addr, "value": self.w3.to_wei(1, "ether")}))
        m, r = self.contracts["manager"], self.contracts["records"]
        role_call = {
            Role.ESTABLISHMENT: (r, r.functions.ESTABLISHMENT_ROLE),
            Role.PRACTITIONER: (m, m.functions.PRACTITIONER_ROLE),
            Role.RESEARCHER: (m, m.functions.RESEARCHER_ROLE),
            Role.AUDITOR: (m, m.functions.AUDITOR_ROLE),
        }.get(identity.role)
        if role_call:
            contract, role = role_call
            self._wait(contract.functions.grantRole(role().call(), addr).transact({"from": a}))
        self.registered.add(identity.entity_id)

    def _send(self, entity_id: str, fn):
        """Signe localement avec la clé du compte de l'acteur (comme le ferait son portefeuille)."""
        acct = self.account(entity_id)
        tx = fn.build_transaction({"from": acct.address, "nonce": self.w3.eth.get_transaction_count(acct.address),
                                   "chainId": self.w3.eth.chain_id})
        signed = acct.sign_transaction(tx)
        return self._wait(self.w3.eth.send_raw_transaction(signed.raw_transaction))

    # --- relais des transactions MedChain --------------------------------------------------
    def sync(self, mc) -> list[BridgeOp]:
        """Rejoue sur l'EVM les blocs MedChain finalisés depuis la dernière synchronisation."""
        if not self.contracts:
            self.deploy()
        new_ops: list[BridgeOp] = []
        for block in mc.chain.blocks[self.synced_height + 1:]:
            for tx in block.transactions:
                receipt = mc.state.receipts.get(tx.tx_id)
                if receipt is None or not receipt.ok:
                    continue                        # rejeté par MedChain : rien à ancrer
                new_ops.extend(self._relay(mc, tx, receipt))
            self.synced_height = block.height
        self.ops.extend(new_ops)
        return new_ops

    def _relay(self, mc, tx, receipt) -> list[BridgeOp]:
        st, m = mc.state, self.contracts["manager"]
        p = tx.payload
        ident = st.identities.get(tx.sender)
        ops = []

        def op(fn_name, rcpt, decision_mc="OK", decision_evm="OK"):
            ops.append(BridgeOp(tx.tx_id, tx.tx_type.value, fn_name, rcpt.gasUsed, decision_mc, decision_evm))

        if tx.tx_type == TxType.ADD_RECORD:
            est_id = st.records[p["record_id"]]["establishment"]
            est = st.identities[est_id]
            patient = st.identities[p["patient"]]
            self.ensure_registered(est)
            self.ensure_registered(patient)
            rcpt = self._send(est_id, self.contracts["records"].functions.mintRecord(
                self.address(patient.entity_id), bytes.fromhex(p["data_hash"]), f"enc://{p['cid']}",
                DATA_TYPES[p["data_type"]]))
            ev = self.contracts["records"].events.RecordMinted().process_receipt(rcpt, errors=DISCARD)[0]
            self.token_of[p["record_id"]] = ev.args.tokenId
            op("mintRecord", rcpt)

        elif tx.tx_type == TxType.GRANT_CONSENT and p["purpose"] in PURPOSES:
            grantee = st.identities[p["grantee"]]
            self.ensure_registered(grantee)
            c = st.consents[p["consent_id"]]
            duration = max(60, int(c["expires_at"] - tx.timestamp))
            for rid in p["record_ids"]:
                rcpt = self._send(tx.sender, m.functions.grantConsent(
                    self.token_of[rid], self.address(grantee.entity_id), PURPOSES[p["purpose"]], duration,
                    int(c["max_accesses"]), bool(p.get("explicit_genetic", False))))
                ev = m.events.ConsentGranted().process_receipt(rcpt, errors=DISCARD)[0]
                self.consents_of.setdefault(p["consent_id"], []).append(ev.args.consentId)
                op("grantConsent", rcpt)

        elif tx.tx_type == TxType.REVOKE_CONSENT:
            for cid in self.consents_of.get(p["consent_id"], []):
                op("revokeConsent", self._send(tx.sender, m.functions.revokeConsent(cid)))

        elif tx.tx_type == TxType.ACCESS_REQUEST and p["purpose"] in PURPOSES:
            self.ensure_registered(ident)
            rcpt = self._send(tx.sender, m.functions.requestAccess(self.token_of[p["record_id"]],
                                                                   PURPOSES[p["purpose"]]))
            granted = bool(m.events.AccessGranted().process_receipt(rcpt, errors=DISCARD))
            op("requestAccess", rcpt, receipt.detail, "GRANTED" if granted else "DENIED")

        elif tx.tx_type == TxType.BREAK_GLASS:
            self.ensure_registered(ident)
            rcpt = self._send(tx.sender, m.functions.breakGlass(self.token_of[p["record_id"]], p["justification"]))
            self.bg_of[p["bg_id"]] = m.events.BreakGlassActivated().process_receipt(rcpt, errors=DISCARD)[0].args.id
            op("breakGlass", rcpt)

        elif tx.tx_type == TxType.REVIEW_BREAK_GLASS:
            self.ensure_registered(ident)
            bg_id = self.bg_of[p["bg_id"]]
            rcpt = self._send(tx.sender, m.functions.reviewBreakGlass(bg_id, p["verdict"] == "JUSTIFIED"))
            status = m.functions.breakGlasses(bg_id).call()[5]          # 2 = JUSTIFIED, 3 = ABUSIVE
            op("reviewBreakGlass", rcpt, receipt.detail, {2: "JUSTIFIED", 3: "ABUSIVE"}.get(status, "?"))

        return ops

    # --- vérifications croisées ----------------------------------------------------------
    def verify_record(self, mc, record_id: str) -> bool:
        """L'empreinte inscrite dans le jeton ERC-721 est-elle celle de la chaîne MedChain ?"""
        rec = mc.state.records[record_id]
        return self.contracts["records"].functions.verifyIntegrity(
            self.token_of[record_id], bytes.fromhex(rec["data_hash"])).call()

    def has_access(self, record_id: str, entity_id: str) -> bool:
        return self.contracts["manager"].functions.hasAccess(self.token_of[record_id],
                                                             self.address(entity_id)).call()

    def token_balance(self, entity_id: str, purpose: str = "CARE") -> int:
        tok = self.contracts["accessToken" if purpose == "CARE" else "researchToken"]
        return tok.functions.balanceOf(self.address(entity_id)).call()

    def audit_count(self) -> int:
        return self.contracts["audit"].functions.count().call()


__all__ = ["EthBridge", "BridgeOp", "load_artifact"]
