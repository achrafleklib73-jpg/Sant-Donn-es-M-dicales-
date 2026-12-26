"""API REST : routes de lecture, flux FHIR -> consentement -> accès -> lecture, erreurs."""
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api import serve  # noqa: E402


@pytest.fixture(scope="module")
def base():
    httpd = serve("127.0.0.1", 0, seed=7, byzantine=1)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def call(base, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_tableau_de_bord_et_lecture(base):
    with urllib.request.urlopen(base + "/") as r:
        assert r.status == 200 and b"MedChain" in r.read()
    s, m = call(base, "/api/metrics")
    assert s == 200 and m["height"] >= 1 and m["safety_violations"] == 0
    s, rep = call(base, "/api/reputation")
    assert s == 200 and len(rep) == 7
    s, chain = call(base, "/api/chain?limit=3")
    assert s == 200 and len(chain) == 3
    s, blk = call(base, f"/api/chain/{chain[0]['height']}")
    assert s == 200 and blk["hash"] == chain[0]["hash"]
    assert call(base, "/api/integrity")[1]["chain_ok"] is True


def test_flux_fhir_consentement_acces_lecture(base):
    _, actors = call(base, "/api/actors")
    patient = next(a["id"] for a in actors if a["role"] == "PATIENT")
    s, r = call(base, "/api/fhir", {"resource": {
        "resourceType": "Observation", "status": "final", "subject": {"reference": f"Patient/{patient}"},
        "code": {"coding": [{"system": "http://loinc.org", "code": "8480-6", "display": "PAS"}]},
        "valueQuantity": {"value": 128, "unit": "mmHg"}}})
    assert s == 200 and r["receipt"]["ok"] and r["context"]["mode"] == "STANDARD"
    rid = r["record_id"]
    assert call(base, f"/api/records/{rid}/read", {"requester": "dr.b"})[0] == 403      # pas encore d'accès
    assert call(base, "/api/consent", {"grantee": "dr.b", "record_id": rid, "purpose": "CARE"})[1]["receipt"]["ok"]
    assert call(base, "/api/access", {"requester": "dr.b", "record_id": rid, "purpose": "CARE"})[1]["receipt"]["detail"] == "GRANTED"
    s, data = call(base, f"/api/records/{rid}/read", {"requester": "dr.b"})
    assert s == 200 and data["resource"]["valueQuantity"]["value"] == 128
    _, audit = call(base, f"/api/audit/{patient}")
    assert audit[0]["event"] == "ACCESS" and audit[0]["decision"] == "GRANTED"


def test_break_glass_mode_urgence_et_genetique_strict(base):
    _, recs = call(base, "/api/records")
    clinical = next(r["record_id"] for r in recs if r["data_type"] == "CLINICAL")
    s, r = call(base, "/api/break-glass", {"requester": "dr.b", "record_id": clinical, "justification": "SAU"})
    assert s == 200 and r["context"]["mode"] == "URGENCE" and len(r["notifications"]) >= 3
    _, actors = call(base, "/api/actors")
    patient = next(a["id"] for a in actors if a["role"] == "PATIENT")
    s, r = call(base, "/api/fhir", {"resource": {"resourceType": "MolecularSequence",
                                                 "patient": {"reference": f"Patient/{patient}"}, "type": "dna"}})
    assert s == 200 and r["context"]["mode"] == "STRICT"


def test_erreurs(base):
    assert call(base, "/api/fhir", {"resource": {"resourceType": "Inconnu"}})[0] == 400
    assert call(base, "/api/access", {"requester": "personne", "record_id": "x", "purpose": "CARE"})[0] == 404
    assert call(base, "/api/consent", {"grantee": "dr.b"})[0] == 400
    assert call(base, "/api/chain/99999")[0] == 404
    assert call(base, "/api/nimporte")[0] == 404


def test_simulation_de_charge(base):
    s, r = call(base, "/api/simulate", {"n": 40})
    assert s == 200 and r["metrics"]["tx_pending"] == 0 and r["metrics"]["safety_violations"] == 0
