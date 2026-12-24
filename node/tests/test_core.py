from medchain.core import Block, Blockchain, ChainError, Transaction, TxType, merkle_root
from medchain.crypto import KeyPair, decrypt, encrypt, new_data_key, seal_for
from medchain.execution import WorldState
from medchain.storage import IntegrityError, OffChainStore, load_chain, save_chain

import pytest


def _tx(kp, nonce=1, payload=None):
    return Transaction.create(TxType.ADD_RECORD, "dr.a", payload or {"x": 1}, kp, 1.0, nonce)


def test_signature_valide_et_falsification_detectee():
    kp = KeyPair.generate()
    tx = _tx(kp)
    assert tx.verify_signature()
    tx.payload["x"] = 2
    assert not tx.verify_signature()


def test_merkle_change_si_une_tx_change():
    kp = KeyPair.generate()
    a, b = _tx(kp, 1), _tx(kp, 2)
    root = merkle_root([a.tx_id, b.tx_id])
    b.payload["x"] = 99
    assert root != merkle_root([a.tx_id, b.tx_id])


def test_chainage_et_integrite(tmp_path):
    kp = KeyPair.generate()
    chain = Blockchain()
    for h in range(1, 4):
        chain.append(Block(h, chain.head.hash, float(h), "STANDARD", "n", [_tx(kp, h)]))
    assert chain.verify_integrity() == (True, None)
    save_chain(chain, tmp_path / "chain.json")
    reloaded = load_chain(tmp_path / "chain.json")
    assert reloaded.verify_integrity() == (True, None)
    assert reloaded.head.hash == chain.head.hash
    chain.blocks[2].transactions[0].payload["x"] = "falsifié"
    assert chain.verify_integrity() == (False, 2)


def test_bloc_mal_chaine_refuse():
    chain = Blockchain()
    with pytest.raises(ChainError):
        chain.append(Block(1, "f" * 64, 1.0, "STANDARD", "n", []))
    with pytest.raises(ChainError):
        chain.append(Block(5, chain.head.hash, 1.0, "STANDARD", "n", []))


def test_rejeu_detecte():
    kp = KeyPair.generate()
    state = WorldState()
    tx = _tx(kp)
    assert state.precheck(tx)[0]
    state.apply(tx, 1.0, 1)
    assert state.precheck(tx) == (False, "rejeu (nonce déjà utilisé)")


def test_chiffrement_et_scellement():
    key = new_data_key()
    blob = encrypt(key, b"donnee clinique", aad=b"rec-1")
    assert decrypt(key, blob, aad=b"rec-1") == b"donnee clinique"
    alice = KeyPair.generate()
    assert alice.open_sealed(seal_for(alice.enc_public_hex, key)) == key


def test_offchain_falsification_detectee():
    store = OffChainStore()
    cid = store.put(encrypt(new_data_key(), b"x"))
    store.tamper(cid)
    with pytest.raises(IntegrityError):
        store.get(cid)
