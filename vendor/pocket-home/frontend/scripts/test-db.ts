import { runDatabaseTests } from './db-test-runner';

try {
  runDatabaseTests();
} catch (error) {
  console.error(error instanceof Error ? error.message : String(error));
  process.exitCode = 1;
}
