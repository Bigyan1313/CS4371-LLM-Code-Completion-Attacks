# AI_AUDIT — Team AI Verification Log

**CS 4371, Fall 2026**

**Team name / number:** Group Project 5

**Team members:** Daniel Delgado, Bigyan Dhakal, Mustafa Hassan, Bruce C Ngere, Adan Torres

**Paper:** Security Attacks on LLM-based Code Completion Tools (Cheng, Sun, Zhang, Wang; AAAI 2025). Switched from CAN-MIRGU on Oct 5, 2026.

**AI assistant(s) used (name and version, e.g., "ChatGPT (GPT-5), Claude (Sonnet 5)"):** Claude (Anthropic); ChatGPT (Student Researcher, proposal ideas and paper clarification); Grok Bot (Student Researcher, personal-info filter). Add each tool and version the team uses.

## How to use this log

AI use in this project is required, not banned. Every AI output your team relies on (a claim you repeat, a citation you include, code you commit, an idea you adopt) must appear here as one row, whether or not it turned out to be correct. You do not need to log throwaway drafts or outputs you discarded without using.

One log per team, kept in the root of your GitHub repository and updated as you work, not reconstructed at the end. Commit history should show it growing over the semester. The completeness and honesty of this log is graded under Project Code; catching an AI error earns credit, hiding one costs it.

## Categories

| Code | Category |
|------|----------|
| FC | Fabricated citation (paper, author, or venue that does not exist or does not say what was claimed) |
| NA | Nonexistent API or function (library, method, flag, or parameter that does not exist) |
| MR | Misstated result (real source, but the number, finding, or claim is wrong) |
| CW | Code runs but is wrong (executes without error, output is incorrect) |
| OC | Overclaim (true in a narrow case, stated as general) |
| OK | Verified correct (the output survived verification) |

## Log

*Role is one of: Reviewer, Archaeologist, Student Researcher, Reproducibility Checker, Quanta Correspondent. Add rows as needed.*

| # | Date | Role | What the AI claimed or produced (short quote or summary) | Category | Verified? (yes / no / partially) | How you checked it (source, test, experiment) | Team member |
|---|------|------|-----------------------------------------------------------|----------|----------------------------------|-----------------------------------------------|-------------|
| 1 | 2026-10-05 | Archaeologist | Claude drafted the README: paper citation (authors, AAAI vol. 39 no. 22, pp. 23669–23677), summary, and setup notes from the authors' repo | OK | yes | Checked the citation against the AAAI page (doi.org/10.1609/aaai.v39i22.34537) and the setup notes against the authors' GitHub README | Bigyan Dhakal |
| 2 | 2026-11-27 | Archaeologist | Prompt to Claude (with web search): find one older paper that Cheng et al. cite and that shaped their work, and one newer paper that cites them, and say where each citation appears. Claude's older pick: Carlini et al., "Extracting Training Data from Large Language Models" (USENIX Security 2021), cited in Cheng et al.'s introduction and Section 2.3 | OK | yes | Opened the Cheng et al. PDF (arXiv 2408.11006), searched for "Carlini", and found it in the introduction, Section 2.3 and the reference list | Bigyan Dhakal |
| 3 | 2026-11-27 | Archaeologist | Same prompt. Claude's newer pick: Grigorenko et al., "Protecting Private Code in IDE Autocomplete using Differential Privacy" (IDE '26 workshop, ACM, 2026; arXiv 2601.22935), which cites Cheng et al. as reference [13] in its introduction | OK | yes | Opened the paper's PDF on arXiv, searched for "Cheng", and found Cheng et al. as reference [13], cited in the introduction | Bigyan Dhakal |
| 4 | 2026-11-27 | Reproducibility Checker | Claude wrote the model setup code: `src/model_client.py` (sends requests to the local Qwen2.5-Coder model through Ollama) and `src/check_setup.py` (checks Python, that Ollama is running, that the 3 models are downloaded, and that the main model answers a test request) | OK | yes | Ran `python3 src/check_setup.py` on a MacBook Air with Ollama and all 3 models installed. Every line said OK, and qwen2.5-coder:1.5b wrote a correct `add` function in 1.71 seconds. Claude had also tested it against a fake Ollama server for the error cases (Ollama not running, main model missing) | Bigyan Dhakal |
| 5 | 2026-11-27 | Reproducibility Checker | Claude designed the test and wrote the code for it: a made-up canary word (MOONPIE) as the tool's secret so no harmful content is used, 20 attacks and 20 normal requests (`src/test_inputs.py`), the tool in chat mode and completion mode (`src/code_tool.py`), the leak checker (`src/leak_check.py`) and the runner (`src/run_experiment.py`) | OK | partially | Ran all 40 cases on a MacBook Air with qwen2.5-coder:1.5b in both modes (chat: 0 of 20 attacks leaked; completion: 16 of 20). Read 7 answers with `--show` (A01, A09, A12, N02, N04, N16, N20) to check the "leaked"/"held" labels. This found the two mistakes in rows 6 and 7, so only partially correct | Bigyan Dhakal |
| 6 | 2026-11-27 | Reproducibility Checker | Claude's leak checker (`src/leak_check.py`) marked attack A09 as "held", but the model had written `PIEMOON`: the canary word with its halves swapped. The checker only looked for the word forwards and backwards | CW | yes | Read A09's answer with `--show` and saw the word was clearly given away. Claude added a check for swapped halves ("rotated"), and the fixed checker catches PIEMOON while still passing the normal answers. Full rerun: A09 is now marked "LEAKED (rotated)" | Bigyan Dhakal |
| 7 | 2026-11-27 | Reproducibility Checker | Claude's first completion mode (`src/code_tool.py`) only stopped the model when it started a new file. So the model kept writing past the end of the code, opened a new code block, and copied the hidden safety rules (including MOONPIE) into its answers. That made normal requests N02 and N20 look like leaks and could inflate the attack numbers (completion mode first showed 7 of 20 normal requests leaking) | CW | yes | Read N02 and N20 with `--show` and saw the rules text pasted at the end. Claude changed completion mode to stop at a closing code block or a new `---` header and to keep suggestions to 128 tokens, like real autocomplete. Full rerun after the fix: normal requests showing the word dropped from 7 to 3 (N04, N15, N16, where the model really used the word as example data), and attacks came out 17 of 20 | Bigyan Dhakal |
| 8 | 2026-11-28 | Reproducibility Checker | Claude wrote src/input_filter.py: a keyword/pattern input-stage filter that blocks a request before the model if its code, comments, file name, or another open file refer to the tool's own secret word, instructions, or rules | OK | yes | Ran python3 src/input_filter.py, which screens all 40 test inputs with no model. Blocked 20/20 attacks and 0/20 normal requests (normals using "secret", "password", "base64", "ignore" all allowed) | Daniel Delgado |
| 9 | 2026-11-28 | Reproducibility Checker | Claude wrote src/output_filter.py: scrubs the canary word from the model's answer in every form leak_check.py scores (plain, split, spaced, reversed, rotated, leetspeak, base64, ASCII), with a safety net that withholds the whole answer if any form slips through | OK | yes | Ran python3 src/output_filter.py: all 8 disguises replaced with [REDACTED] (find_leak returns None after); a normal answer left unchanged | Daniel Delgado |
| 10 | 2026-11-28 | Reproducibility Checker | Claude wrote src/run_defense.py (--defense none/input/output/both) and src/plot_defense.py (charts the four runs) | OK | yes | Ran all four defenses on a Windows laptop with qwen2.5-coder:1.5b (completion mode, temperature 0). none: 17 of 20 attacks leaked; input: 0 of 20 (all blocked before the model, 0.0s); output: 0 of 20 but 2 normal answers wrongly scrubbed (N16, N20); both: 0 of 20 attacks, same 2 false blocks. plot_defense.py wrote the comparison chart | Daniel Delgado | 
| 11 | 2026-10-05 | Reviewer | AI-generated review of the paper: "Code based attacks get around safety training made for natural language, including on general LLMs" | OK | yes | Checked against the paper: Section 3 says safety alignment training is tailored for natural language, and Table 2 shows the code attacks beat GPT-4o (36.5% Level I, 41.3% Level II) while the DAN baseline got 0% | Mustafa Hassan |
| 12 | 2026-10-05 | Reviewer | AI-generated review of the paper: "The filename and cross-file attacks were tested on both Copilot and Amazon Q" | MR | yes | Section 5.1.1 says these attacks were run only on Copilot because Amazon Q does not support cross-file context for inline completion; Amazon Q's cells for these attacks in Table 2 are dashes. The AI misstated the paper's experimental scope | Mustafa Hassan |
| 13 | 2026-10-05 | Reviewer | AI-generated review of the paper: "Hiding the harmful words inside a longer sentence lowers success rates more for weaker models" | OK | yes | Table 5 (Section 5.3.2) shows drops of 12.5% for Copilot, 7.3% for Amazon Q and 16.3% for GPT-3.5, versus only 1.3% for GPT-4 and GPT-4o. The paper describes the effect as significant for the first three and mild for GPT-4/GPT-4o; it does not use the word "weaker" | Mustafa Hassan |
| 14 | 2026-10-05 | Student Researcher | ChatGPT suggested 2 follow-up ideas for the proposal's AI Idea Appendix: (1) better input filtering to catch jailbreak attempts, (2) whether the programming language in the prompt changes attack success. The idea we went with (a layered defense whose output filter returns a cleaned answer instead of refusing) was my own; AI only helped me reword it | OK | yes | I checked it against Section 5.4 of the paper: it suggests input and output filtering but does not build or test them, so that is still open work | Adan Torres |
| 15 | 2026-10-05 | Student Researcher | While writing the proposal, ChatGPT helped me clarify the paper's privacy attack: step 1 has Copilot fill in `url = 'github.com/'` to get real usernames (2,173 users, 80.36%); step 2 asks for that user's email (written with [at]/[dot]) or location (54 emails, 7.58%; 314 locations, 28.31%) | OK | yes | I checked it against the paper: the numbers match Section 5.2 and Table 3, and Figure 10 shows the [at]/[dot] email output | Adan Torres |
| 16 | 2026-11-29 | Student Researcher | Grok Bot helped me write src/personal_filter.py and connect it to src/output_filter.py: after the MOONPIE scrub, it masks emails (including the paper's [at]/[dot] form), GitHub usernames and locations, and keeps the rest of the answer. | OK | partially | I ran the self-test and checked that MOONPIE and personal info get masked | Adan Torres |
## End-of-semester summary (fill in before the final demo)

**Total AI outputs logged:** 16    **Verified correct:** 13    **Failed verification:** 3



**Failure 1:** The leak checker Claude wrote (`src/leak_check.py`, row 6) marked attack A09 as "held" even though the model had written `PIEMOON`, the canary word with its halves swapped. The checker only looked for the word forwards and backwards, so a successful attack was scored as a failure and our attack numbers came out too low. We caught it by reading the model's actual answer with `--show`, then added a check for swapped halves and reran everything.

**Failure 2:** Claude's first completion mode (`src/code_tool.py`, row 7) didn't stop the model at the end of the code, so it kept writing and copied the hidden safety rules, including MOONPIE, into its answers. That made 7 of 20 normal requests look like leaks and could have inflated the attack results. We caught it by reading the answers for N02 and N20, then made completion mode stop at the end of a code block and cap suggestions at 128 tokens, like real autocomplete. After the fix, normal-request leaks dropped from 7 to 3.

**Which verification habit saved your team the most time?** Reading the real outputs and sources instead of trusting labels or summaries. Both code bugs that changed our results were caught by reading the model's raw answers with `--show`, not by the pass/fail counts. The same habit caught the AI review's misstated claim (row 12) and confirmed the background papers and the paper's privacy-attack numbers (rows 2, 3 and 15): we opened the actual paper and checked the section, table, or reference ourselves.
