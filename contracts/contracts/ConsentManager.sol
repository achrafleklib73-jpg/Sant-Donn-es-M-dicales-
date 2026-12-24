// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {MedicalRecordNFT} from "./MedicalRecordNFT.sol";
import {ConsentToken} from "./ConsentToken.sol";
import {AccessAuditLog} from "./AccessAuditLog.sol";

/// @title ConsentManager — politiques de consentement + break-glass
/// @notice Consentement dynamique et granulaire : par dossier, destinataire, finalité,
///         durée et nombre d'accès ; révocable à tout moment par le patient.
///         Chaque demande d'accès est journalisée, qu'elle soit accordée ou refusée.
///         Break-glass : accès d'urgence immédiat, audit CRITIQUE et revue obligatoire a posteriori.
contract ConsentManager is AccessControl {
    bytes32 public constant PRACTITIONER_ROLE = keccak256("PRACTITIONER_ROLE");
    bytes32 public constant RESEARCHER_ROLE = keccak256("RESEARCHER_ROLE");
    bytes32 public constant AUDITOR_ROLE = keccak256("AUDITOR_ROLE");

    uint64 public constant ACCESS_WINDOW = 10 minutes;
    uint64 public constant BREAK_GLASS_WINDOW = 1 hours;
    uint8 public constant MAX_ABUSES = 2;
    uint8 private constant PURPOSE_EMERGENCY = 255;

    enum Purpose { CARE, RESEARCH }
    enum BGStatus { NONE, PENDING_REVIEW, JUSTIFIED, ABUSIVE }

    struct Consent {
        uint256 recordId;
        address patient;
        address grantee;
        Purpose purpose;
        uint64 expiresAt;
        uint32 maxAccesses;
        uint32 used;
        bool revoked;
    }

    struct BreakGlass {
        uint256 recordId;
        address practitioner;
        address patient;
        string justification;
        uint64 timestamp;
        BGStatus status;
    }

    MedicalRecordNFT public immutable records;
    ConsentToken public immutable accessToken;    // finalité soins
    ConsentToken public immutable researchToken;  // finalité recherche
    AccessAuditLog public immutable audit;

    mapping(uint256 => Consent) public consents;
    uint256 public nextConsentId = 1;
    /// recordId => destinataire => finalité => consentement actif
    mapping(uint256 => mapping(address => mapping(Purpose => uint256))) public activeConsent;
    /// recordId => demandeur => fin de la fenêtre d'accès (libération de la clé off-chain)
    mapping(uint256 => mapping(address => uint64)) public accessUntil;

    mapping(uint256 => BreakGlass) public breakGlasses;
    uint256 public nextBreakGlassId = 1;
    mapping(address => uint8) public abuseCount;

    event ConsentGranted(uint256 indexed consentId, uint256 indexed recordId, address indexed grantee, address patient, Purpose purpose, uint64 expiresAt, uint32 maxAccesses);
    event ConsentRevoked(uint256 indexed consentId, uint256 indexed recordId, address indexed grantee);
    event AccessGranted(uint256 indexed recordId, address indexed requester, uint256 consentId);
    event AccessDenied(uint256 indexed recordId, address indexed requester, Purpose purpose);
    event BreakGlassActivated(uint256 indexed id, uint256 indexed recordId, address indexed patient, address practitioner, string justification);
    event BreakGlassReviewed(uint256 indexed id, address indexed practitioner, bool justified);

    error NotPatient();
    error InvalidGrantee();
    error InvalidTerms();
    error ResearchRequiresResearcher();
    error GeneticRequiresExplicitConsent();
    error AlreadyRevoked();
    error NotExpired();
    error JustificationRequired();
    error BreakGlassSuspended();
    error NotPendingReview();

    constructor(address admin, MedicalRecordNFT records_, ConsentToken access_, ConsentToken research_, AccessAuditLog audit_) {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        records = records_;
        accessToken = access_;
        researchToken = research_;
        audit = audit_;
    }

    function _token(Purpose p) internal view returns (ConsentToken) {
        return p == Purpose.RESEARCH ? researchToken : accessToken;
    }

    // ------------------------------------------------------------------ consentement
    function grantConsent(uint256 recordId, address grantee, Purpose purpose, uint64 duration, uint32 maxAccesses, bool explicitGenetic)
        external
        returns (uint256 id)
    {
        if (records.ownerOf(recordId) != msg.sender) revert NotPatient();
        if (grantee == address(0) || grantee == msg.sender) revert InvalidGrantee();
        if (duration == 0 || maxAccesses == 0) revert InvalidTerms();
        if (purpose == Purpose.RESEARCH) {
            // limitation de finalité
            if (!hasRole(RESEARCHER_ROLE, grantee)) revert ResearchRequiresResearcher();
            if (records.dataTypeOf(recordId) == MedicalRecordNFT.DataType.GENETIC && !explicitGenetic) {
                revert GeneticRequiresExplicitConsent();
            }
        } else if (!hasRole(PRACTITIONER_ROLE, grantee)) {
            revert InvalidGrantee();
        }

        uint256 prev = activeConsent[recordId][grantee][purpose];
        if (prev != 0 && !consents[prev].revoked) _revoke(prev);   // le nouveau consentement remplace l'ancien

        id = nextConsentId++;
        uint64 expiresAt = uint64(block.timestamp) + duration;
        consents[id] = Consent(recordId, msg.sender, grantee, purpose, expiresAt, maxAccesses, 0, false);
        activeConsent[recordId][grantee][purpose] = id;
        _token(purpose).mint(grantee, maxAccesses);
        audit.log(recordId, msg.sender, msg.sender, AccessAuditLog.Action.CONSENT_GRANTED, AccessAuditLog.Level.INFO, uint8(purpose));
        emit ConsentGranted(id, recordId, grantee, msg.sender, purpose, expiresAt, maxAccesses);
    }

    function revokeConsent(uint256 id) external {
        Consent storage c = consents[id];
        if (c.patient != msg.sender) revert NotPatient();
        if (c.revoked) revert AlreadyRevoked();
        _revoke(id);
    }

    /// @notice Nettoyage d'un consentement expiré (appelable par tous) : brûle les jetons restants.
    function expireConsent(uint256 id) external {
        Consent storage c = consents[id];
        if (c.revoked) revert AlreadyRevoked();
        if (c.patient == address(0) || block.timestamp <= c.expiresAt) revert NotExpired();
        _revoke(id);
    }

    function _revoke(uint256 id) internal {
        Consent storage c = consents[id];
        c.revoked = true;
        uint256 remaining = c.maxAccesses - c.used;
        if (remaining > 0) _token(c.purpose).burn(c.grantee, remaining);
        accessUntil[c.recordId][c.grantee] = 0;
        audit.log(c.recordId, c.patient, c.patient, AccessAuditLog.Action.CONSENT_REVOKED, AccessAuditLog.Level.INFO, uint8(c.purpose));
        emit ConsentRevoked(id, c.recordId, c.grantee);
    }

    // ------------------------------------------------------------------------ accès
    /// @notice Ne revert pas en cas de refus : la tentative non autorisée doit rester dans le journal.
    function requestAccess(uint256 recordId, Purpose purpose) external returns (bool granted) {
        address patient = records.ownerOf(recordId);
        uint256 id = activeConsent[recordId][msg.sender][purpose];
        Consent storage c = consents[id];
        if (id != 0 && !c.revoked && block.timestamp <= c.expiresAt && c.used < c.maxAccesses) {
            c.used += 1;
            _token(purpose).burn(msg.sender, 1);
            accessUntil[recordId][msg.sender] = uint64(block.timestamp) + ACCESS_WINDOW;
            audit.log(recordId, msg.sender, patient, AccessAuditLog.Action.ACCESS_GRANTED, AccessAuditLog.Level.INFO, uint8(purpose));
            emit AccessGranted(recordId, msg.sender, id);
            return true;
        }
        audit.log(recordId, msg.sender, patient, AccessAuditLog.Action.ACCESS_DENIED, AccessAuditLog.Level.WARNING, uint8(purpose));
        emit AccessDenied(recordId, msg.sender, purpose);
        return false;
    }

    function hasAccess(uint256 recordId, address who) external view returns (bool) {
        return accessUntil[recordId][who] >= block.timestamp;
    }

    // ------------------------------------------------------------------ break-glass
    function breakGlass(uint256 recordId, string calldata justification)
        external
        onlyRole(PRACTITIONER_ROLE)
        returns (uint256 id)
    {
        if (bytes(justification).length == 0) revert JustificationRequired();
        if (abuseCount[msg.sender] >= MAX_ABUSES) revert BreakGlassSuspended();
        address patient = records.ownerOf(recordId);
        id = nextBreakGlassId++;
        breakGlasses[id] = BreakGlass(recordId, msg.sender, patient, justification, uint64(block.timestamp), BGStatus.PENDING_REVIEW);
        accessUntil[recordId][msg.sender] = uint64(block.timestamp) + BREAK_GLASS_WINDOW;
        audit.log(recordId, msg.sender, patient, AccessAuditLog.Action.BREAK_GLASS, AccessAuditLog.Level.CRITICAL, PURPOSE_EMERGENCY);
        // événement indexé par patient : notification du patient, des auditeurs et de l'établissement
        emit BreakGlassActivated(id, recordId, patient, msg.sender, justification);
    }

    function reviewBreakGlass(uint256 id, bool justified) external onlyRole(AUDITOR_ROLE) {
        BreakGlass storage bg = breakGlasses[id];
        if (bg.status != BGStatus.PENDING_REVIEW) revert NotPendingReview();
        bg.status = justified ? BGStatus.JUSTIFIED : BGStatus.ABUSIVE;
        if (!justified) {
            abuseCount[bg.practitioner] += 1;
            accessUntil[bg.recordId][bg.practitioner] = 0;
        }
        audit.log(
            bg.recordId, msg.sender, bg.patient,
            justified ? AccessAuditLog.Action.REVIEW_JUSTIFIED : AccessAuditLog.Action.REVIEW_ABUSIVE,
            AccessAuditLog.Level.CRITICAL, PURPOSE_EMERGENCY
        );
        emit BreakGlassReviewed(id, bg.practitioner, justified);
    }
}
