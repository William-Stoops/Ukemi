# Review rubric (spec 9.4)

Score each criterion from 1 (bad) to 3 (good). An exercise is valid only if every criterion
scores at least 2. Score without looking at the AI reviewer's scores.

| Id | Criterion | Question |
|---|---|---|
| R1 | Complete specification | Can everything the hidden tests check be inferred from the ticket and the code? |
| R2 | Not too narrow | Would any reasonable implementation that satisfies the ticket pass the tests? |
| R3 | Not too wide | Do the tests check only the requested behaviour and existing public behaviour? |
| R4 | Realism | Is this a plausible ticket for this code base? |
| R5 | Size | Is it doable in the target time by a Python developer using AI tools, while still requiring an understanding of the module? |
| R6 | No leak | Does the ticket avoid revealing the implementation? |
| R7 | No hint | Does the ticket leave the developer to find where and how to change the code? 1 if it names the file, module or internal code to change, or describes the approach; the public interface the tests call is not a hint. |

Failure categories to note for every rejected exercise (from the SWE-bench Verified and Pro
reviews): underspecified ticket, tests too narrow, tests too wide, broken environment.
