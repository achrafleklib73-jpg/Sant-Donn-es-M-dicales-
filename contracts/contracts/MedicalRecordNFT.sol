// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ERC721} from "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

/// @title MedicalRecordNFT — ERC-721 : un dossier / ensemble de données cliniques = un token
/// @notice Seuls l'empreinte et une référence CHIFFRÉE vers le stockage off-chain sont on-chain
///         (minimisation). Le token appartient au patient et n'est pas transférable.
///         Droit à l'effacement : le patient peut détruire son token (crypto-shredding côté off-chain).
contract MedicalRecordNFT is ERC721, AccessControl {
    bytes32 public constant ESTABLISHMENT_ROLE = keccak256("ESTABLISHMENT_ROLE");

    enum DataType { ADMINISTRATIVE, CLINICAL, IMAGING, GENETIC, RESEARCH_ANON }

    struct Record {
        bytes32 dataHash;       // SHA-256 du contenu chiffré
        string encryptedURI;    // référence chiffrée (CID IPFS privé / stockage hospitalier)
        DataType dataType;
        uint8 sensitivity;      // 1 = faible, 2 = moyenne, 3 = élevée (génétique)
        address issuer;         // établissement émetteur
        uint64 createdAt;
    }

    mapping(uint256 => Record) private _records;
    uint256 private _nextId = 1;

    event RecordMinted(uint256 indexed tokenId, address indexed patient, address indexed issuer, DataType dataType, bytes32 dataHash);
    event RecordErased(uint256 indexed tokenId, address indexed patient);

    error NonTransferable();
    error NotRecordOwner();
    error EmptyHash();

    constructor(address admin) ERC721("MedChain Medical Record", "MREC") {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
    }

    function sensitivityOf(DataType t) public pure returns (uint8) {
        if (t == DataType.GENETIC) return 3;
        if (t == DataType.CLINICAL || t == DataType.IMAGING) return 2;
        return 1;
    }

    function mintRecord(address patient, bytes32 dataHash, string calldata encryptedURI, DataType dataType)
        external
        onlyRole(ESTABLISHMENT_ROLE)
        returns (uint256 tokenId)
    {
        if (dataHash == bytes32(0)) revert EmptyHash();
        tokenId = _nextId++;
        _records[tokenId] = Record(dataHash, encryptedURI, dataType, sensitivityOf(dataType), msg.sender, uint64(block.timestamp));
        _safeMint(patient, tokenId);
        emit RecordMinted(tokenId, patient, msg.sender, dataType, dataHash);
    }

    function getRecord(uint256 tokenId) external view returns (Record memory) {
        _requireOwned(tokenId);
        return _records[tokenId];
    }

    function dataTypeOf(uint256 tokenId) external view returns (DataType) {
        _requireOwned(tokenId);
        return _records[tokenId].dataType;
    }

    /// @notice Vérifie qu'un fichier off-chain n'a pas été altéré.
    function verifyIntegrity(uint256 tokenId, bytes32 dataHash) external view returns (bool) {
        _requireOwned(tokenId);
        return _records[tokenId].dataHash == dataHash;
    }

    /// @notice Droit à l'effacement (dans les limites légales) : seul le patient peut détruire son dossier.
    function eraseRecord(uint256 tokenId) external {
        if (ownerOf(tokenId) != msg.sender) revert NotRecordOwner();
        delete _records[tokenId];
        _burn(tokenId);
        emit RecordErased(tokenId, msg.sender);
    }

    /// @dev Soulbound : création et destruction autorisées, transferts interdits.
    function _update(address to, uint256 tokenId, address auth) internal override returns (address) {
        address from = _ownerOf(tokenId);
        if (from != address(0) && to != address(0)) revert NonTransferable();
        return super._update(to, tokenId, auth);
    }

    function supportsInterface(bytes4 interfaceId) public view override(ERC721, AccessControl) returns (bool) {
        return super.supportsInterface(interfaceId);
    }
}
