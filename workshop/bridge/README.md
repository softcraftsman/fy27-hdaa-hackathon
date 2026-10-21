# GitHub Copilot bridge — one executable, bounded change

**Proposed 15 minutes; organizer timing and browser path approval pending.**
After all four Fabric-native labs; before the open hack. No live model/report
automation, CLI install, Azure authentication or workshop row export is needed.

## Readiness and scope

Use the organizer-approved browser VS Code/Codespaces environment **only after**
GitHub access, assigned Copilot license, repository permission, Python terminal
and billing policy are rehearsed with a participant account. Codespaces is the
proposed path, not a verified entitlement or mandatory first-lab prerequisite.
If it is not approved, use another organizer-verified browser Python environment
with GitHub Copilot; do not represent a Fabric-only fallback as Copilot success.

Publish only the approved `workshop\bridge` files and Gold definition excerpt
to the participant repository. No `.local` files, data, vocabulary, secrets,
tenant IDs or build repository access is needed. The fictional inline values
are test fixtures, not exported clinical rows.

## Exercise

1. **0-3 minutes:** Open the participant repository/environment. Run
   `python -B workshop/bridge/exercise.py`. It executes the supplied solution
   on four inline fictional cases: eligible=3, controlled=1, missing=1,
   rate=1/3. These are fixture expectations, not workshop KPI answers.
2. **3-8 minutes:** Open `starter.py`. Ask GitHub Copilot:
   > Implement classify_result(value, eligible) using four exclusive labels:
   > not_eligible, missing_or_invalid, controlled, not_controlled.
   > Check eligibility first. Eligible None/nonfinite/<=0/>30 values are
   > missing_or_invalid. Eligible valid results <8 are controlled, exactly 8
   > is not. Use Python standard library only. Add no APIs, data access or
   > deployment. Explain a test for each boundary.
3. **8-11 minutes:** Review the diff. Run the learner smoke exercise:
   `python -B workshop/bridge/exercise.py --challenge`. Copy the relevant focused
   assertions into your browser test runner or run the full solution tests:
   `python -B -m unittest discover -s workshop/bridge -p test_exercise.py -v`.
   For a complete learner check use the command below.
4. **11-13 minutes:** Compare with `exercise.py`; explain why missing eligible
   results stay in the denominator. Do not change the shared KPI definition
   merely to make tests pass.
5. **13-15 minutes:** Carry the pattern to the hack: specify a small behavior,
   write boundary assertions, review generated code, execute it, then compare
   aggregate results with the existing Fabric artifact/reference.

Browser Codespaces normally uses Linux paths; commands above use that browser
shell convention. In a Windows terminal use `workshop\bridge\...`.

### Full learner check (standard library)

Run from the repository root after completing `starter.py`:

```python
import importlib.util
from pathlib import Path
root = Path("workshop") / "bridge"
spec = importlib.util.spec_from_file_location("learner", root / "starter.py")
learner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(learner)
spec = importlib.util.spec_from_file_location("answer", root / "exercise.py")
answer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(answer)
for value in [None, float("nan"), float("inf"), -1, 0, 7.999, 8, 30, 30.01]:
    for eligible in [False, True]:
        assert learner.classify_result(value, eligible) == answer.classify_result(value, eligible)
print("18 learner boundary comparisons PASS")
```

## Fabric Copilot versus GitHub Copilot

Fabric Copilot assists within supported Fabric notebook/model/report experiences.
GitHub Copilot assists with versioned source code, diffs and executable tests.
Both can be wrong. Neither licenses a user, grants lakehouse permissions,
authorizes clinical advice or guarantees grounded data-agent responses.

## Recovery

At five minutes blocked on identity/environment, use the supplied solution and
run the same functions in a Fabric notebook for the code lesson. Record the
GitHub path as blocked. Stop any unused Codespace through the browser to avoid
unneeded billing. This bridge never calls cloud APIs or claims automatic
report-page/data-agent authoring.
