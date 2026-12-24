// Déploiement local de la suite MedChain :  npx hardhat run scripts/deploy.js
const fs = require("fs");
const path = require("path");
const { ethers, network } = require("hardhat");

async function deployAll(admin) {
  const records = await ethers.deployContract("MedicalRecordNFT", [admin.address]);
  const accessToken = await ethers.deployContract("ConsentToken", ["MedChain Access Token", "MAT", admin.address]);
  const researchToken = await ethers.deployContract("ConsentToken", ["MedChain Research Right", "MRR", admin.address]);
  const audit = await ethers.deployContract("AccessAuditLog", [admin.address]);
  const manager = await ethers.deployContract("ConsentManager", [
    admin.address, await records.getAddress(), await accessToken.getAddress(),
    await researchToken.getAddress(), await audit.getAddress(),
  ]);
  const m = await manager.getAddress();
  await accessToken.grantRole(await accessToken.MINTER_ROLE(), m);
  await researchToken.grantRole(await researchToken.MINTER_ROLE(), m);
  await audit.grantRole(await audit.WRITER_ROLE(), m);
  return { records, accessToken, researchToken, audit, manager };
}

async function main() {
  const [admin] = await ethers.getSigners();
  const c = await deployAll(admin);
  const out = {};
  for (const [k, v] of Object.entries(c)) out[k] = await v.getAddress();
  console.log(`Réseau ${network.name}`, out);
  fs.writeFileSync(path.join(__dirname, "..", `deployments.${network.name}.json`), JSON.stringify(out, null, 2));
}

module.exports = { deployAll };

if (require.main === module) {
  main().catch((e) => {
    console.error(e);
    process.exitCode = 1;
  });
}
