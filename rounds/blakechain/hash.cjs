// Resolve the exact Starknet.js dependency installed by Jezero.
const { hash } = require(process.argv[2] + '/bindings/ts/node_modules/starknet');
const read = f => JSON.parse(require('fs').readFileSync(f, 'utf8'));
const dir = process.argv[3];
const sierra = read(dir + '/sierra.json');
const casm = read(dir + '/casm.json');
const summary = read(dir + '/class.json');
const compiled = hash.computeCompiledClassHash(casm);
if (BigInt(compiled) !== BigInt(summary.compiled_hash)) throw Error('CASM class hash mismatch');
console.log(JSON.stringify({sierra: hash.computeSierraContractClassHash(sierra), compiled}));
