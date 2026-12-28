---
name: Explain a safer line of code
field: security
summary: Turn a reported code review concern into a small defensive correction.
---

1. Begin with the supplied review finding. Identify the file, function and line the reviewer marked. Quote only the minimum needed to locate it. Replace credentials and personal values with neutral labels.

2. Explain the expected protection in ordinary language. For example, an application log should record that a sign-in failed while keeping the submitted details private. Identify who could be affected if the current line remained.

3. Propose the smallest correction using a helper already present in the project. Show the replacement line with invented values where an example is needed. Preserve existing error handling and the information needed for routine diagnosis.

4. Describe a local regression test using made-up records. Specify the allowed output and what must be absent. Say whether the test has actually run.

## Check before you answer

- Did the explanation connect the change to a concrete protection?
- Are all examples free of real secrets and identifiers?
- Would the corrected line still help someone diagnose an ordinary failure?
