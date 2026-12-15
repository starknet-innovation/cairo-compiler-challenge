// Read the exact Starknet.js installed by Jezero's pinned TypeScript bindings.
const fs = require("node:fs");
const [sdkDir, sierra, casm] = process.argv.slice(2);
const { hash } = require(sdkDir);
const { version } = require(sdkDir + "/package.json");
if (version !== "10.8.0") throw new Error("Unexpected starknet version");
const sk = JSON.parse(fs.readFileSync(sierra, "utf8"));
const ck = JSON.parse(fs.readFileSync(casm, "utf8"));
console.log(JSON.stringify({
  class_hash: hash.computeSierraContractClassHash(sk),
  compiled_class_hash: hash.computeCompiledClassHashBlake(ck),
  legacy_compiled_class_hash: hash.computeCompiledClassHashPoseidon(ck),
  starknet_js: version,
}));
