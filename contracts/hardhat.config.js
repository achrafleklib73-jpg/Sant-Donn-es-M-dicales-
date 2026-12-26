require("@nomicfoundation/hardhat-toolbox");

/** @type import('hardhat/config').HardhatUserConfig */
module.exports = {
  solidity: {
    version: "0.8.28",
    settings: { optimizer: { enabled: true, runs: 200 }, evmVersion: "cancun" },
  },
  networks: {
    // nœud local lancé par `npx hardhat node` (utilisé par le pont Python node/bridge_demo.py)
    localhost: { url: "http://127.0.0.1:8545" },
  },
  // REPORT_GAS=1 npx hardhat test  -> tableau des coûts dans gas-report.txt
  gasReporter: {
    enabled: process.env.REPORT_GAS === "1",
    outputFile: "gas-report.txt",
    noColors: true,
    showMethodSig: false,
  },
};
