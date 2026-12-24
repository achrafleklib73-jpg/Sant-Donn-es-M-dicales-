const { expect } = require("chai");
const { ethers } = require("hardhat");
const { loadFixture, time } = require("@nomicfoundation/hardhat-toolbox/network-helpers");
const { deployAll } = require("../scripts/deploy");

const DataType = { ADMINISTRATIVE: 0, CLINICAL: 1, IMAGING: 2, GENETIC: 3, RESEARCH_ANON: 4 };
const Purpose = { CARE: 0, RESEARCH: 1 };
const Action = { CONSENT_GRANTED: 0, CONSENT_REVOKED: 1, ACCESS_GRANTED: 2, ACCESS_DENIED: 3, BREAK_GLASS: 4, REVIEW_JUSTIFIED: 5, REVIEW_ABUSIVE: 6 };
const HOUR = 3600;
const hash = (s) => ethers.keccak256(ethers.toUtf8Bytes(s));

async function fixture() {
  const [admin, hopital, patient, docteur, chercheur, auditeur, intrus] = await ethers.getSigners();
  const c = await deployAll(admin);
  await c.records.grantRole(await c.records.ESTABLISHMENT_ROLE(), hopital.address);
  await c.manager.grantRole(await c.manager.PRACTITIONER_ROLE(), docteur.address);
  await c.manager.grantRole(await c.manager.PRACTITIONER_ROLE(), intrus.address);
  await c.manager.grantRole(await c.manager.RESEARCHER_ROLE(), chercheur.address);
  await c.manager.grantRole(await c.manager.AUDITOR_ROLE(), auditeur.address);
  await c.records.connect(hopital).mintRecord(patient.address, hash("glycemie"), "enc://cid-clinique", DataType.CLINICAL);
  await c.records.connect(hopital).mintRecord(patient.address, hash("brca1"), "enc://cid-genetique", DataType.GENETIC);
  return { ...c, admin, hopital, patient, docteur, chercheur, auditeur, intrus };
}

describe("MedicalRecordNFT (ERC-721)", function () {
  it("mint par un établissement : métadonnées, sensibilité, intégrité", async function () {
    const { records, patient, hopital } = await loadFixture(fixture);
    expect(await records.ownerOf(1)).to.equal(patient.address);
    const r = await records.getRecord(2);
    expect(r.sensitivity).to.equal(3);
    expect(r.issuer).to.equal(hopital.address);
    expect(await records.verifyIntegrity(1, hash("glycemie"))).to.equal(true);
    expect(await records.verifyIntegrity(1, hash("falsifie"))).to.equal(false);
  });

  it("refuse le mint par un acteur non habilité", async function () {
    const { records, intrus, patient } = await loadFixture(fixture);
    await expect(records.connect(intrus).mintRecord(patient.address, hash("x"), "u", DataType.CLINICAL))
      .to.be.revertedWithCustomError(records, "AccessControlUnauthorizedAccount");
  });

  it("dossier non transférable (soulbound)", async function () {
    const { records, patient, intrus } = await loadFixture(fixture);
    await expect(records.connect(patient).transferFrom(patient.address, intrus.address, 1))
      .to.be.revertedWithCustomError(records, "NonTransferable");
  });

  it("droit à l'effacement : seul le patient détruit son dossier", async function () {
    const { records, patient, intrus } = await loadFixture(fixture);
    await expect(records.connect(intrus).eraseRecord(1)).to.be.revertedWithCustomError(records, "NotRecordOwner");
    await expect(records.connect(patient).eraseRecord(1)).to.emit(records, "RecordErased");
    await expect(records.ownerOf(1)).to.be.revertedWithCustomError(records, "ERC721NonexistentToken");
  });
});

describe("ConsentToken (ERC-20)", function () {
  it("0 décimale, mint réservé au ConsentManager, non transférable", async function () {
    const { accessToken, manager, patient, docteur, intrus } = await loadFixture(fixture);
    expect(await accessToken.decimals()).to.equal(0);
    await expect(accessToken.connect(intrus).mint(intrus.address, 5))
      .to.be.revertedWithCustomError(accessToken, "AccessControlUnauthorizedAccount");
    await manager.connect(patient).grantConsent(1, docteur.address, Purpose.CARE, HOUR, 3, false);
    expect(await accessToken.balanceOf(docteur.address)).to.equal(3);
    await expect(accessToken.connect(docteur).transfer(intrus.address, 1))
      .to.be.revertedWithCustomError(accessToken, "NonTransferable");
  });
});

describe("ConsentManager — consentement granulaire", function () {
  it("seul le patient propriétaire peut consentir", async function () {
    const { manager, docteur, intrus } = await loadFixture(fixture);
    await expect(manager.connect(intrus).grantConsent(1, docteur.address, Purpose.CARE, HOUR, 1, false))
      .to.be.revertedWithCustomError(manager, "NotPatient");
  });

  it("accès accordé -> jeton brûlé, fenêtre d'accès, journal", async function () {
    const { manager, accessToken, audit, patient, docteur } = await loadFixture(fixture);
    await manager.connect(patient).grantConsent(1, docteur.address, Purpose.CARE, HOUR, 2, false);
    await expect(manager.connect(docteur).requestAccess(1, Purpose.CARE)).to.emit(manager, "AccessGranted");
    expect(await accessToken.balanceOf(docteur.address)).to.equal(1);
    expect(await manager.hasAccess(1, docteur.address)).to.equal(true);
    const log = await audit.entriesOfPatient(patient.address);
    expect(log.map((e) => Number(e.action))).to.deep.equal([Action.CONSENT_GRANTED, Action.ACCESS_GRANTED]);
  });

  it("accès sans consentement : refusé mais journalisé (WARNING)", async function () {
    const { manager, audit, patient, intrus } = await loadFixture(fixture);
    await expect(manager.connect(intrus).requestAccess(1, Purpose.CARE)).to.emit(manager, "AccessDenied");
    const log = await audit.entriesOfPatient(patient.address);
    expect(Number(log[0].action)).to.equal(Action.ACCESS_DENIED);
    expect(Number(log[0].level)).to.equal(1);
    expect(await manager.hasAccess(1, intrus.address)).to.equal(false);
  });

  it("nombre d'accès limité", async function () {
    const { manager, patient, docteur } = await loadFixture(fixture);
    await manager.connect(patient).grantConsent(1, docteur.address, Purpose.CARE, HOUR, 1, false);
    await expect(manager.connect(docteur).requestAccess(1, Purpose.CARE)).to.emit(manager, "AccessGranted");
    await expect(manager.connect(docteur).requestAccess(1, Purpose.CARE)).to.emit(manager, "AccessDenied");
  });

  it("consentement temporaire : refus après expiration + nettoyage des jetons", async function () {
    const { manager, accessToken, patient, docteur } = await loadFixture(fixture);
    await manager.connect(patient).grantConsent(1, docteur.address, Purpose.CARE, HOUR, 2, false);
    await expect(manager.expireConsent(1)).to.be.revertedWithCustomError(manager, "NotExpired");
    await time.increase(HOUR + 1);
    await expect(manager.connect(docteur).requestAccess(1, Purpose.CARE)).to.emit(manager, "AccessDenied");
    await manager.expireConsent(1);
    expect(await accessToken.balanceOf(docteur.address)).to.equal(0);
  });

  it("révocation : jetons brûlés, accès coupé immédiatement", async function () {
    const { manager, accessToken, patient, docteur } = await loadFixture(fixture);
    await manager.connect(patient).grantConsent(1, docteur.address, Purpose.CARE, HOUR, 3, false);
    await manager.connect(docteur).requestAccess(1, Purpose.CARE);
    await expect(manager.connect(patient).revokeConsent(1)).to.emit(manager, "ConsentRevoked");
    expect(await accessToken.balanceOf(docteur.address)).to.equal(0);
    expect(await manager.hasAccess(1, docteur.address)).to.equal(false);
    await expect(manager.connect(docteur).requestAccess(1, Purpose.CARE)).to.emit(manager, "AccessDenied");
    await expect(manager.connect(patient).revokeConsent(1)).to.be.revertedWithCustomError(manager, "AlreadyRevoked");
  });

  it("limitation de finalité : soins != recherche", async function () {
    const { manager, patient, docteur } = await loadFixture(fixture);
    await manager.connect(patient).grantConsent(1, docteur.address, Purpose.CARE, HOUR, 1, false);
    await expect(manager.connect(docteur).requestAccess(1, Purpose.RESEARCH)).to.emit(manager, "AccessDenied");
    await expect(manager.connect(patient).grantConsent(1, docteur.address, Purpose.RESEARCH, HOUR, 1, false))
      .to.be.revertedWithCustomError(manager, "ResearchRequiresResearcher");
  });

  it("recherche sur données génétiques : consentement explicite obligatoire", async function () {
    const { manager, researchToken, patient, chercheur } = await loadFixture(fixture);
    await expect(manager.connect(patient).grantConsent(2, chercheur.address, Purpose.RESEARCH, HOUR, 1, false))
      .to.be.revertedWithCustomError(manager, "GeneticRequiresExplicitConsent");
    await manager.connect(patient).grantConsent(2, chercheur.address, Purpose.RESEARCH, HOUR, 1, true);
    expect(await researchToken.balanceOf(chercheur.address)).to.equal(1);
    await expect(manager.connect(chercheur).requestAccess(2, Purpose.RESEARCH)).to.emit(manager, "AccessGranted");
  });

  it("un nouveau consentement remplace l'ancien (pas de cumul de jetons)", async function () {
    const { manager, accessToken, patient, docteur } = await loadFixture(fixture);
    await manager.connect(patient).grantConsent(1, docteur.address, Purpose.CARE, HOUR, 5, false);
    await manager.connect(patient).grantConsent(1, docteur.address, Purpose.CARE, HOUR, 2, false);
    expect(await accessToken.balanceOf(docteur.address)).to.equal(2);
  });
});

describe("ConsentManager — break-glass", function () {
  it("accès d'urgence immédiat, événement de notification, audit CRITIQUE", async function () {
    const { manager, audit, patient, docteur } = await loadFixture(fixture);
    await expect(manager.connect(docteur).breakGlass(1, "patient inconscient aux urgences"))
      .to.emit(manager, "BreakGlassActivated").withArgs(1, 1, patient.address, docteur.address, "patient inconscient aux urgences");
    expect(await manager.hasAccess(1, docteur.address)).to.equal(true);
    const log = await audit.entriesOfPatient(patient.address);
    expect(Number(log[0].action)).to.equal(Action.BREAK_GLASS);
    expect(Number(log[0].level)).to.equal(2);
    await time.increase(HOUR + 1);
    expect(await manager.hasAccess(1, docteur.address)).to.equal(false);
  });

  it("justification obligatoire, réservé aux praticiens", async function () {
    const { manager, docteur, chercheur } = await loadFixture(fixture);
    await expect(manager.connect(docteur).breakGlass(1, "")).to.be.revertedWithCustomError(manager, "JustificationRequired");
    await expect(manager.connect(chercheur).breakGlass(1, "x"))
      .to.be.revertedWithCustomError(manager, "AccessControlUnauthorizedAccount");
  });

  it("revue a posteriori : 2 abus -> droit de break-glass suspendu", async function () {
    const { manager, intrus, auditeur, docteur } = await loadFixture(fixture);
    for (let i = 1; i <= 2; i++) {
      await manager.connect(intrus).breakGlass(1, "curiosité");
      await expect(manager.connect(auditeur).reviewBreakGlass(i, false)).to.emit(manager, "BreakGlassReviewed");
    }
    expect(await manager.hasAccess(1, intrus.address)).to.equal(false);
    await expect(manager.connect(intrus).breakGlass(1, "urgence")).to.be.revertedWithCustomError(manager, "BreakGlassSuspended");
    await expect(manager.connect(docteur).reviewBreakGlass(1, true))
      .to.be.revertedWithCustomError(manager, "AccessControlUnauthorizedAccount");
    await expect(manager.connect(auditeur).reviewBreakGlass(1, true))
      .to.be.revertedWithCustomError(manager, "NotPendingReview");
  });
});

describe("AccessAuditLog", function () {
  it("écriture réservée au ConsentManager (journal non falsifiable)", async function () {
    const { audit, intrus, patient } = await loadFixture(fixture);
    await expect(audit.connect(intrus).log(1, intrus.address, patient.address, 0, 0, 0))
      .to.be.revertedWithCustomError(audit, "AccessControlUnauthorizedAccount");
  });
});
