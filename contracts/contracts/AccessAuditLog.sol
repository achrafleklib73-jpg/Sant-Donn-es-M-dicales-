// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

/// @title AccessAuditLog — journal d'accès immuable et interrogeable par le patient
/// @notice Append-only : aucune fonction de modification ou de suppression.
contract AccessAuditLog is AccessControl {
    bytes32 public constant WRITER_ROLE = keccak256("WRITER_ROLE");

    enum Action { CONSENT_GRANTED, CONSENT_REVOKED, ACCESS_GRANTED, ACCESS_DENIED, BREAK_GLASS, REVIEW_JUSTIFIED, REVIEW_ABUSIVE }
    enum Level { INFO, WARNING, CRITICAL }

    struct Entry {
        uint256 recordId;
        address actor;
        address patient;
        Action action;
        Level level;
        uint8 purpose;
        uint64 timestamp;
    }

    Entry[] private _entries;
    mapping(address => uint256[]) private _byPatient;

    event Logged(uint256 indexed index, uint256 indexed recordId, address indexed patient, address actor, Action action, Level level);

    constructor(address admin) {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
    }

    function log(uint256 recordId, address actor, address patient, Action action, Level level, uint8 purpose)
        external
        onlyRole(WRITER_ROLE)
    {
        uint256 idx = _entries.length;
        _entries.push(Entry(recordId, actor, patient, action, level, purpose, uint64(block.timestamp)));
        _byPatient[patient].push(idx);
        emit Logged(idx, recordId, patient, actor, action, level);
    }

    function count() external view returns (uint256) {
        return _entries.length;
    }

    function entry(uint256 index) external view returns (Entry memory) {
        return _entries[index];
    }

    /// @notice Le patient (ou un auditeur) consulte l'historique complet des accès à ses données.
    function entriesOfPatient(address patient) external view returns (Entry[] memory out) {
        uint256[] storage ids = _byPatient[patient];
        out = new Entry[](ids.length);
        for (uint256 i = 0; i < ids.length; i++) out[i] = _entries[ids[i]];
    }
}
