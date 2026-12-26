"""API REST d'intégration hospitalière + tableau de bord web de MedChain.

    python api.py                 # http://127.0.0.1:8000  (tableau de bord)
    python api.py --port 8080 --byzantine 0

Bibliothèque standard uniquement (http.server) : aucune dépendance à installer.
Le serveur héberge un réseau simulé de 7 établissements (dont 1 malveillant par
défaut) et joue le rôle des clients (praticiens, patient, auditeur) : dans un
déploiement réel, chaque client signerait ses transactions lui-même.

Lecture
  GET  /api/metrics                 métriques globales + répartition des modes
  GET  /api/chain?limit=20          derniers blocs (résumé)
  GET  /api/chain/{hauteur}         bloc complet (transactions signées, votes)
  GET  /api/reputation              réputation et état de chaque validateur
  GET  /api/records                 dossiers (métadonnées, jamais les données)
  GET  /api/audit/{patient}         journal d'accès du patient
  GET  /api/actors                  acteurs de la démo
  GET  /api/integrity               vérification de la chaîne et du stockage hors chaîne
Écriture (simulation HL7/FHIR)
  POST /api/fhir                    {resource, author?}       -> ADD_RECORD (chiffrement côté client)
  POST /api/consent                 {grantee, record_id, purpose, ttl_s?, max_accesses?}
  POST /api/revoke                  {consent_id}
  POST /api/access                  {requester, record_id, purpose}
  POST /api/records/{id}/read       {requester}               -> déchiffrement conditionnel
  POST /api/break-glass             {requester, record_id, justification}
  POST /api/review                  {bg_id, verdict}
  POST /api/simulate                {n?}                      -> charge mixte
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
import threading
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from medchain.core.transaction import TxType  # noqa: E402
from medchain.fhir import RESOURCE_TO_DATA_TYPE, open_record  # noqa: E402
from medchain.simulation import AdmissionError  # noqa: E402
from medchain.scenario import World  # noqa: E402
from medchain.storage import IntegrityError  # noqa: E402

DASHBOARD = Path(__file__).resolve().parent / "dashboard" / "index.html"


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class MedChainService:
    """Logique de l'API, indépendante du transport HTTP (testable directement)."""

    def __init__(self, seed: int = 7, byzantine: int = 1, n_validators: int = 7):
        self.lock = threading.RLock()
        self.world = World(n_validators=n_validators, byzantine=byzantine, seed=seed)
        w = self.world
        self.actors = {a.id: a for a in (w.doc, w.other, w.researcher, w.patient, w.mc.auditor)}
        self._ids = itertools.count(1)

    # --- outils -------------------------------------------------------------------
    @property
    def mc(self):
        return self.world.mc

    def _actor(self, name: str | None, default=None):
        if not name:
            if default is None:
                raise ApiError(400, "acteur manquant")
            return default
        if name not in self.actors:
            raise ApiError(404, f"acteur inconnu : {name}")
        return self.actors[name]

    def _run(self, actor, tx_type: TxType, payload: dict) -> dict:
        tx = self.mc.tx(actor, tx_type, payload)
        try:
            ctx, receipt = self.mc.submit_and_run(tx)
        except AdmissionError as e:
            raise ApiError(409, f"transaction refusée à l'admission : {e}") from e
        last = self.mc.results[-1] if self.mc.results else None
        return {
            "tx_id": tx.tx_id, "type": tx_type.value,
            "context": {"mode": ctx.mode.value, "risk": ctx.risk, "rule": ctx.rule, "data_type": ctx.data_type},
            "receipt": asdict(receipt) if receipt else None,
            "block": {"height": last.height, "mode": last.mode, "proposer": last.proposer,
                      "latency_ms": round(last.latency_ms, 1), "messages": last.messages} if last else None,
        }

    @staticmethod
    def _need(body: dict, *keys):
        missing = [k for k in keys if k not in body or body[k] in (None, "")]
        if missing:
            raise ApiError(400, f"champ(s) manquant(s) : {', '.join(missing)}")

    # --- lecture --------------------------------------------------------------------
    def metrics(self) -> dict:
        m = self.mc.metrics()
        m["height"] = self.mc.chain.height
        m["sim_clock_s"] = round(self.mc.now, 3)
        m["records"] = len(self.mc.state.records)
        m["consents"] = len(self.mc.state.consents)
        m["break_glass"] = len(self.mc.state.break_glass)
        return m

    def chain(self, limit: int = 20) -> list[dict]:
        out = []
        for b in reversed(self.mc.chain.blocks[-limit:]):
            out.append({"height": b.height, "hash": b.hash, "prev": b.prev_hash, "mode": b.mode,
                        "proposer": b.proposer, "n_txs": len(b.transactions), "votes": len(b.votes),
                        "ts": b.timestamp, "types": sorted({t.tx_type.value for t in b.transactions})})
        return out

    def block(self, height: int) -> dict:
        if not 0 <= height < len(self.mc.chain.blocks):
            raise ApiError(404, f"bloc {height} introuvable")
        return self.mc.chain.blocks[height].to_dict()

    def reputation(self) -> list[dict]:
        rep = self.mc.rep
        out = []
        for name, node in self.mc.nodes.items():
            r = rep.nodes[name]
            out.append({"node": name, "behavior": node.behavior.value, "score": rep.score(name),
                        "compliance": round(r.compliance, 3), "participation": round(r.participation, 3),
                        "incidents": round(r.incidents, 3), "jailed": rep.is_jailed(name),
                        "jail_count": r.jail_count, "proposals": self.mc.engine.proposals.get(name, 0)})
        return sorted(out, key=lambda x: -x["score"])

    def records(self) -> list[dict]:
        return [{"record_id": rid, **{k: v for k, v in r.items()}} for rid, r in self.mc.state.records.items()]

    def audit(self, patient: str) -> list[dict]:
        if patient not in self.mc.state.identities:
            raise ApiError(404, f"patient inconnu : {patient}")
        return list(reversed(self.mc.state.audit_for_patient(patient)))

    def actors_list(self) -> list[dict]:
        return [{"id": a.id, "role": a.identity.role.value, "establishment": a.identity.establishment}
                for a in self.actors.values()]

    def integrity(self) -> dict:
        ok, bad = self.mc.chain.verify_integrity()
        offchain = {"checked": 0, "corrupted": []}
        for rid, r in self.mc.state.records.items():
            offchain["checked"] += 1
            try:
                self.mc.store.get(r["cid"])
            except (IntegrityError, KeyError):
                offchain["corrupted"].append(rid)
        return {"chain_ok": ok, "first_bad_block": bad, "blocks": len(self.mc.chain), "offchain": offchain}

    # --- écriture -------------------------------------------------------------------
    def add_fhir(self, body: dict) -> dict:
        resource = body.get("resource")
        if not isinstance(resource, dict) or resource.get("resourceType") not in RESOURCE_TO_DATA_TYPE:
            raise ApiError(400, f"ressource FHIR attendue parmi {sorted(RESOURCE_TO_DATA_TYPE)}")
        author = self._actor(body.get("author"), self.world.doc)
        patient = self.world.patient
        payload, sealed = self.world.gw.ingest(resource, patient.identity)
        self.world.wallet.receive_key(payload["record_id"], sealed)
        out = self._run(author, TxType.ADD_RECORD, payload)
        out["record_id"] = payload["record_id"]
        out["cid"] = payload["cid"]
        return out

    def consent(self, body: dict) -> dict:
        self._need(body, "grantee", "record_id", "purpose")
        cid = body.get("consent_id") or f"api-c-{next(self._ids)}"
        payload = {"consent_id": cid, "grantee": body["grantee"], "record_ids": [body["record_id"]],
                   "purpose": body["purpose"], "expires_at": self.mc.now + float(body.get("ttl_s", 3600)),
                   "max_accesses": int(body.get("max_accesses", 2))}
        out = self._run(self.world.patient, TxType.GRANT_CONSENT, payload)
        out["consent_id"] = cid
        return out

    def revoke(self, body: dict) -> dict:
        self._need(body, "consent_id")
        return self._run(self.world.patient, TxType.REVOKE_CONSENT, {"consent_id": body["consent_id"]})

    def access(self, body: dict) -> dict:
        self._need(body, "requester", "record_id", "purpose")
        return self._run(self._actor(body["requester"]), TxType.ACCESS_REQUEST,
                         {"record_id": body["record_id"], "purpose": body["purpose"]})

    def read(self, record_id: str, body: dict) -> dict:
        self._need(body, "requester")
        requester = self._actor(body["requester"])
        rec = self.mc.state.records.get(record_id)
        if rec is None:
            raise ApiError(404, f"dossier inconnu : {record_id}")
        try:
            sealed = self.world.wallet.release_key(record_id, requester.identity, self.mc.state, self.mc.now)
        except PermissionError as e:
            raise ApiError(403, str(e)) from e
        return {"record_id": record_id, "resource": open_record(requester, sealed, record_id, rec["cid"],
                                                                self.mc.store)}

    def break_glass(self, body: dict) -> dict:
        self._need(body, "requester", "record_id", "justification")
        bg = body.get("bg_id") or f"api-bg-{next(self._ids)}"
        out = self._run(self._actor(body["requester"]), TxType.BREAK_GLASS,
                        {"bg_id": bg, "record_id": body["record_id"], "justification": body["justification"]})
        out["bg_id"] = bg
        out["notifications"] = [n for n in self.mc.state.notifications if n["bg_id"] == bg]
        return out

    def review(self, body: dict) -> dict:
        self._need(body, "bg_id", "verdict")
        return self._run(self.mc.auditor, TxType.REVIEW_BREAK_GLASS,
                         {"bg_id": body["bg_id"], "verdict": body["verdict"]})

    def simulate(self, body: dict) -> dict:
        n = max(1, min(int(body.get("n", 50)), 2000))
        w = self.world
        for kind in w.workload(n, seed=next(self._ids)):
            self.mc.submit(w.make_tx(kind))
            self.mc.step()
        self.mc.run()
        return {"submitted": n, "metrics": self.metrics()}

    # --- routage --------------------------------------------------------------------
    ROUTES = [
        ("GET", r"/api/metrics", "metrics"),
        ("GET", r"/api/chain", "chain"),
        ("GET", r"/api/chain/(\d+)", "block"),
        ("GET", r"/api/reputation", "reputation"),
        ("GET", r"/api/records", "records"),
        ("GET", r"/api/audit/([\w.\-]+)", "audit"),
        ("GET", r"/api/actors", "actors_list"),
        ("GET", r"/api/integrity", "integrity"),
        ("POST", r"/api/fhir", "add_fhir"),
        ("POST", r"/api/consent", "consent"),
        ("POST", r"/api/revoke", "revoke"),
        ("POST", r"/api/access", "access"),
        ("POST", r"/api/records/([\w.\-]+)/read", "read"),
        ("POST", r"/api/break-glass", "break_glass"),
        ("POST", r"/api/review", "review"),
        ("POST", r"/api/simulate", "simulate"),
    ]

    def dispatch(self, method: str, path: str, query: dict, body: dict):
        for m, pattern, name in self.ROUTES:
            match = re.fullmatch(pattern, path)
            if m == method and match:
                args = list(match.groups())
                if name == "block":
                    args = [int(args[0])]
                if name == "chain":
                    args = [int(query.get("limit", ["20"])[0])]
                if method == "POST":
                    args.append(body)
                with self.lock:
                    return getattr(self, name)(*args)
        raise ApiError(404, f"route inconnue : {method} {path}")


def make_handler(service: MedChainService):
    class Handler(BaseHTTPRequestHandler):
        server_version = "MedChainAPI/1.0"

        def log_message(self, fmt, *args):    # journal HTTP silencieux
            pass

        def _send(self, status: int, obj=None, content: bytes | None = None, ctype="application/json"):
            data = content if content is not None else json.dumps(obj, ensure_ascii=False, default=str).encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _handle(self, method: str):
            url = urlparse(self.path)
            if method == "GET" and url.path in ("/", "/index.html"):
                return self._send(200, content=DASHBOARD.read_bytes(), ctype="text/html")
            body = {}
            if method == "POST":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    body = json.loads(self.rfile.read(length) or b"{}")
                except json.JSONDecodeError:
                    return self._send(400, {"error": "JSON invalide"})
                if not isinstance(body, dict):
                    return self._send(400, {"error": "objet JSON attendu"})
            try:
                self._send(200, service.dispatch(method, url.path, parse_qs(url.query), body))
            except ApiError as e:
                self._send(e.status, {"error": str(e)})
            except (KeyError, ValueError, TypeError) as e:
                self._send(HTTPStatus.BAD_REQUEST, {"error": f"requête invalide : {e}"})

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8000, **kw) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(MedChainService(**kw)))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="API REST + tableau de bord MedChain")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--byzantine", type=int, default=1, help="nombre d'établissements malveillants (défaut 1)")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    httpd = serve(args.host, args.port, seed=args.seed, byzantine=args.byzantine)
    print(f"MedChain : tableau de bord sur http://{args.host}:{args.port}  (Ctrl+C pour arrêter)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
