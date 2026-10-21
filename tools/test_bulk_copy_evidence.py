from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class BulkCopyEvidenceTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK required")
    def test_counts_bulk_completion_and_fallback_without_emitting_log_values(self):
        source = Path(__file__).with_name("HdaaBulkCopyEvidence.java")
        harness = """
import java.util.Arrays;
import java.util.logging.Level;
import java.util.logging.Logger;

public class EvidenceTest {
    public static void main(String[] args) {
        Logger parent = Logger.getLogger("com.microsoft.sqlserver.jdbc");
        parent.setLevel(Level.WARNING);
        parent.setUseParentHandlers(true);
        Logger bulk = Logger.getLogger("com.microsoft.sqlserver.jdbc.SQLServerBulkCopy");
        Logger statement = Logger.getLogger("com.microsoft.sqlserver.jdbc.internals.SQLServerStatement");
        HdaaBulkCopyEvidence.begin();
        bulk.entering("com.microsoft.sqlserver.jdbc.SQLServerBulkCopy", "writeToServer", "WITHHELD");
        bulk.exiting("com.microsoft.sqlserver.jdbc.SQLServerBulkCopy", "writeToServer", "WITHHELD");
        statement.fine("Falling back to the original implementation for Batch Insert.");
        Logger exception = Logger.getLogger("com.microsoft.sqlserver.jdbc.internals.SQLServerException");
        exception.fine("*** SQLException: test eyJfixture.payload.signature");
        String[] diagnostics = HdaaBulkCopyEvidence.exceptions();
        if (diagnostics.length != 1 || !diagnostics[0].contains("[REDACTED]")
                || diagnostics[0].contains("eyJfixture")) throw new AssertionError();
        int[] counts = HdaaBulkCopyEvidence.end();
        if (!Arrays.equals(counts, new int[] {1, 1, 1})) throw new AssertionError();
        if (parent.getLevel() != Level.WARNING || !parent.getUseParentHandlers())
            throw new AssertionError("Logger configuration was not restored");
        HdaaBulkCopyEvidence.begin();
        if (!Arrays.equals(HdaaBulkCopyEvidence.end(), new int[] {0, 0, 0}))
            throw new AssertionError("Counters leaked between paths");
        boolean rejected = false;
        try { HdaaBulkCopyEvidence.end(); }
        catch (IllegalStateException expected) { rejected = true; }
        if (!rejected) throw new AssertionError("Inactive end was accepted");
        System.out.println("PASS");
    }
}
"""
        with tempfile.TemporaryDirectory() as directory:
            test = Path(directory) / "EvidenceTest.java"
            test.write_text(harness, encoding="ascii")
            compile_result = subprocess.run(
                [shutil.which("javac"), "--release", "11", "-d", directory,
                 str(source), str(test)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
            run = subprocess.run(
                [shutil.which("java"), "-cp", directory, "EvidenceTest"],
                capture_output=True, text=True, timeout=30,
            )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "PASS")
        self.assertEqual(run.stderr, "")


if __name__ == "__main__":
    unittest.main()
