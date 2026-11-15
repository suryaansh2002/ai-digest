import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import ts from 'typescript';

const input = new URL('../art/pose-style-runtime.ts', import.meta.url);
const target = new URL('../../docs/issue-21/phase-2/runtime.js', import.meta.url);
const result = ts.transpileModule(readFileSync(input, 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
});
// The helper has no runtime imports. Keep the browser wrapper confined to its own exports.
if (/require\(/.test(result.outputText)) throw new Error('Pose helper must remain dependency-free');
const text = `(function(){const exports={};\n${result.outputText}\nwindow.PoseStyleRuntime=exports;})();\n`;
if (process.argv.includes('--check')) {
  if (readFileSync(target, 'utf8') !== text) throw new Error('Stale pose review helper');
} else {
  mkdirSync(new URL('./', target), { recursive: true });
  writeFileSync(target, text);
}
console.log(
  `${process.argv.includes('--check') ? 'Checked' : 'Wrote'} standalone choreography helper`,
);
