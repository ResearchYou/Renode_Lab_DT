# Evidence for the references

One record per entry of [references.bib](references.bib). Every source below was opened in the
night of 24 to 25 December 2026. "Read" says which parts; nothing is cited from memory.

**How the quotes were checked.** Each source was downloaded and converted to text. A script
looked up every quote in that text, ignoring case, spaces and punctuation. All were found except
the two of `hanley1983nothing`, whose copy is a scan without text: those were read by eye from the
page image. The PDF page is the page of the downloaded copy, not always the page number printed in the journal.
Section names come from the reading and were not checked by the script.

**Preprints.** Entries of type `misc` with an arXiv number were read as preprints. Several are from
2026 and may change. Where the published version is cited but an author or arXiv copy was read, the
link points to the copy that was read.


## Automated assessment and grader quality

### `messer2024automated`

Messer, Marcus; Brown, Neil C. C.; Kölling, Michael; Shi, Miaojing. *Automated Grading and Feedback Tools for Programming Education: A Systematic Review*. ACM Transactions on Computing Education, vol. 24, no. 1, pp. 1-43, 2024. DOI 10.1145/3636515. <https://arxiv.org/abs/2306.11722>

- Read: abstract, sections 1 to 3 and 8 in part (arXiv version).
- Used for: Most graders run unit tests; few assess anything but correctness.
- “few tools assess the maintainability, readability or documentation of the source code” (abstract, PDF page 1)
- “most dynamic AATs use unit testing” (results, PDF page 12)

### `clegg2019simulating`

Clegg, Benjamin; North, Siobhán; McMinn, Phil; Fraser, Gordon. *Simulating Student Mistakes to Evaluate the Fairness of Automated Grading*. ICSE Software Engineering Education and Training (ICSE-SEET), pp. 121-125, 2019. DOI 10.1109/ICSE-SEET.2019.00021. <https://eprints.whiterose.ac.uk/id/eprint/163399/>

- Read: abstract, introduction, conclusion.
- Used for: Mutation analysis of the grader itself, proposed in 2019. Evaluation left to future work.
- “By simulating student coding mistakes, an automated technique can evaluate the fairness and completeness of an autograding configuration” (abstract, PDF page 2)
- “Our future work will be focused on developing this technique, including the implementation of our mutation operators and the evaluator itself” (conclusion, PDF page 5)

### `clegg2020influence`

Clegg, Benjamin S.; McMinn, Phil; Fraser, Gordon. *The Influence of Test Suite Properties on Automated Grading of Programming Exercises*. IEEE Conference on Software Engineering Education and Training (CSEE&T), pp. 1-10, 2020. DOI 10.1109/CSEET49119.2020.9206231. <https://eprints.whiterose.ac.uk/id/eprint/230099/>

- Read: abstract, sections I and II in part.
- Used for: Different suites give the same fault different grades; advice to check suites with real or artificial faults.
- “these test suites generate greatly varying grades” (abstract, PDF page 2)
- “checking test suites using real or artificial faults” (abstract, PDF page 2)

### `wrenn2018who`

Wrenn, John; Krishnamurthi, Shriram; Fisler, Kathi. *Who Tests the Testers? Avoiding the Perils of Automated Testing*. ACM Conference on International Computing Education Research (ICER), pp. 51-59, 2018. DOI 10.1145/3230977.3230999. <https://cs.brown.edu/~sk/Publications/Papers/Published/wkf-who-tests-testers/>

- Read: abstract, introduction, section 2.
- Used for: Common assessment models have flaws that misjudge students in real courses.
- “These theoretical flaws broadly threaten the validity of the techniques, and we actually observe them in multiple assignments of an introductory programming course” (abstract, PDF page 1)

### `wrenn2019executable`

Wrenn, John; Krishnamurthi, Shriram. *Executable Examples for Programming Problem Comprehension*. ACM Conference on International Computing Education Research (ICER), pp. 131-139, 2019. DOI 10.1145/3291279.3339416. <https://cs.brown.edu/~sk/Publications/Papers/Published/wk-examplar/>

- Read: sections 3.1 and 3.2.
- Used for: Several correct implementations (wheats) and curated buggy ones (chaffs).
- “accepting all wheats guarantees that a suite is valid and will accept all correct implementations” (section 3.1, PDF page 2)
- “The thoroughness of a suite is measured as the proportion of chaffs it rejects” (section 3.2, PDF page 3)

### `prasad2022making`

Prasad, Siddhartha; Greenman, Ben; Nelson, Tim; Wrenn, John; Krishnamurthi, Shriram. *Making Hay from Wheats: A Classsourcing Method to Identify Misconceptions*. Koli Calling International Conference on Computing Education Research, pp. 1-7, 2022. DOI 10.1145/3564721.3564726. <https://cs.brown.edu/~sk/Publications/Papers/Published/pgnwk-making-hay-wheats/paper.pdf>

- Read: abstract, section 1.
- Used for: Wrong solutions written by staff suffer from expert blind spots; misconceptions collected from students repair that.
- “when chaffs are designed by course staff, they can suffer from expert blind spots” (section 1, PDF page 2)
- “one of which had an undiscovered bug” (abstract, PDF page 1)

### `challen2025accelerating`

Challen, Geoffrey; Nordick, Ben. *Accelerating Accurate Assignment Authoring Using Solution-Generated Autograders*. ACM Technical Symposium on Computer Science Education (SIGCSE TS), pp. 227-233, 2025. DOI 10.1145/3641554.3701862. <https://arxiv.org/abs/2608.06572>

- Read: abstract, sections 1 and 2 (arXiv copy 2608.06572).
- Used for: Deployed at scale: mutants of the reference solution establish that the grader rejects wrong code.
- “authoring nearly 800 programming questions used by thousands of students to evaluate millions of submissions” (abstract, PDF page 1)
- “using the reference solution itself to generate incorrect submissions via mutation” (section 2, PDF page 3)
- “certain mutations produce identical behavior” (section 2, PDF page 3)

### `alkafaween2025automating`

Alkafaween, Umar; Albluwi, Ibrahim; Denny, Paul. *Automating Autograding: Large Language Models as Test Suite Generators for Introductory Programming*. Journal of Computer Assisted Learning, vol. 41, pp. e13100, 2025. DOI 10.1111/jcal.13100. <https://arxiv.org/abs/2411.09261>

- Read: abstract and introduction (arXiv version).
- Used for: Generated suites also find ambiguous statements.
- “the LLM-generated test suites exposed ambiguities in some problem statements” (abstract, PDF page 1)

### `wang2025solved`

Wang, You; Pradel, Michael; Liu, Zhongxin. *Are “Solved Issues” in SWE-bench Really Solved Correctly? An Empirical Study*. arXiv:2503.15223, 2025. <https://arxiv.org/abs/2503.15223>

- Read: abstract, introduction.
- Used for: Wrong solutions accepted by a widely used test-based judge.
- “causes 7.8% of all patches to count as “correct” while failing the developer-written test suite” (abstract, PDF page 1)

### `zhu2025establishing`

Zhu, Yuxuan; Jin, Tengjun; Pruksachatkun, Yada; Zhang, Andy; Liu, Shu; Cui, Sasha; others. *Establishing Best Practices for Building Rigorous Agentic Benchmarks*. arXiv:2507.02825, 2025. <https://arxiv.org/abs/2507.02825>

- Read: introduction and checklist.
- Used for: Scoring a do-nothing submission as a check on the judge.
- “This trivial agent achieves a 38% success rate and outperforms a GPT-4o-based agent” (introduction, PDF page 2)


## Mutation analysis

### `jia2011analysis`

Jia, Yue; Harman, Mark. *An Analysis and Survey of the Development of Mutation Testing*. IEEE Transactions on Software Engineering, vol. 37, no. 5, pp. 649-678, 2011. DOI 10.1109/TSE.2010.62. <https://doi.org/10.1109/TSE.2010.62>

- Read: sections I, II and IV in part (author copy).
- Used for: Definition of equivalent mutants; equivalence is undecidable.
- “Automatically detecting all equivalent mutants is impossible” (section II, PDF page 4)
- “because program equivalence is undecidable” (section II, PDF page 4)

### `just2014mutants`

Just, René; Jalali, Darioush; Inozemtseva, Laura; Ernst, Michael D.; Holmes, Reid; Fraser, Gordon. *Are Mutants a Valid Substitute for Real Faults in Software Testing?*. ACM SIGSOFT International Symposium on Foundations of Software Engineering (FSE), pp. 654-665, 2014. DOI 10.1145/2635868.2635929. <https://homes.cs.washington.edu/~mernst/pubs/mutation-effectiveness-fse2014.pdf>

- Read: introduction and contributions.
- Used for: Mutants stand for most real faults and miss some.
- “The results show the existence of a coupling effect for 73% of real faults” (introduction, PDF page 2)
- “17% of real faults are not coupled to mutants” (introduction, PDF page 2)

### `perretta2022use`

Perretta, James; DeOrio, Andrew; Guha, Arjun; Bell, Jonathan. *On the Use of Mutation Analysis for Evaluating Student Test Suite Quality*. ACM SIGSOFT International Symposium on Software Testing and Analysis (ISSTA), pp. 263-275, 2022. DOI 10.1145/3533767.3534217. <https://doi.org/10.1145/3533767.3534217>

- Read: abstract, sections 1 and 2.
- Used for: In coursework, generated mutants are at least as good as hand-seeded faults.
- “mutants produced by open-source mutation analysis tools are of equal or higher quality than manually-seeded faults and a reasonably good stand-in for real faults in student implementations” (abstract, PDF page 1)
- “Using a dataset of 2,711 student assignment submissions” (abstract, PDF page 1)

### `straubinger2024empirical`

Straubinger, Philipp; Degenhart, Alexander; Fraser, Gordon. *An Empirical Evaluation of Manually Created Equivalent Mutants*. arXiv:2404.09241, 2024. <https://arxiv.org/abs/2404.09241>

- Read: abstract, summaries of RQ 1 to 3.
- Used for: People misjudge equivalence of hand-written mutants.
- “less than 10% of manually created mutants are equivalent” (abstract, PDF page 1)
- “a significant portion of developers struggle to accurately identify equivalent mutants” (abstract, PDF page 1)

### `shi2019mitigating`

Shi, August; Bell, Jonathan; Marinov, Darko. *Mitigating the Effects of Flaky Tests on Mutation Testing*. ACM SIGSOFT International Symposium on Software Testing and Analysis (ISSTA), 2019. DOI 10.1145/3293882.3330568. <https://mir.cs.illinois.edu/marinov/publications/ShiETAL19FlakyMutation.pdf>

- Read: abstract, introduction.
- Used for: A kill that depends on the run is a known problem with a known remedy, reruns.
- “mutation scores vary by four percentage points on average between repeated executions, and 9% of mutant-test pairs have an unknown status” (abstract, PDF page 1)

### `bartocci2023property`

Bartocci, Ezio; Mariani, Leonardo; Nickovic, Dejan; Yadav, Drishti. *Property-Based Mutation Testing*. arXiv:2301.13615; accepted at IEEE ICST 2023, 2023. <https://arxiv.org/abs/2301.13615>

- Read: abstract, introduction.
- Used for: A kill counts only when the mutant violates the property under test; embedded software.
- “a mutant is meaningfully-killed with respect to a property only if it causes the violation of that property” (abstract, PDF page 1)

### `zhu2018mutation`

Zhu, Qianqian; Zaidman, Andy. *Mutation Testing for Physical Computing*. IEEE International Conference on Software Quality, Reliability and Security (QRS), pp. 289-300, 2018. DOI 10.1109/QRS.2018.00042. <https://azaidman.github.io/publications/zhuQRS2018.pdf>

- Read: abstract, parts of the evaluation.
- Used for: Mutants of hardware-facing code survive when the rig does not observe the pin.
- “20 mutants are related to a pin that the hardware monitor did not track” (evaluation, PDF page 10)
- “These 20 mutants could be killed if we monitor the states of the LED pin and add specific assertions for it” (evaluation, PDF page 10)


## Security of graders

### `mares2021security`

Mareš, Martin. *Security of Grading Systems*. Olympiads in Informatics, vol. 15, pp. 37-52, 2021. DOI 10.15388/ioi.2021.04. <https://ucw.cz/~mj/papers/secgrad.pdf>

- Read: whole paper skimmed, sections 1, 4 and the conclusion read.
- Used for: The shared-process weakness, stated and declared unfixable in 2021, with attacks on library functions and grader state.
- “A shared address space within a single process makes for a very poor security boundary” (section 4, PDF page 6)
- “attempts at fixing them are futile, because a proper security boundary between two machinecode programs inside the same process is impossible to maintain” (section 4.3, PDF page 8)
- “All checking of correctness should be done outside the sandbox after the solution stops” (section 4.3, PDF page 8)

### `kratzke2019smart`

Kratzke, Nane. *Smart Like a Fox: How Clever Students Trick Dumb Automated Programming Assignment Assessment Systems*. International Conference on Computer Supported Education (CSEDU), pp. 15-26, 2019. DOI 10.5220/0007424800150026. <https://scitepress.org/PublishedPapers/2019/74248/pdf/index.html>

- Read: abstract, sections 1 and 3 in part.
- Used for: Real students did this: 3,300 submissions, including printed grades (point injection).
- “Overﬁtting solutions (63%)” (results, figure 4 text)
- “more than 3300 submissions” (abstract)
- “Point injection attack” (introduction, listing 1)

### `gast2025realworld`

Gast, Stefan; Felix, Sebastian Daniel; Steinmaurer, Alexander; Juffinger, Jonas; Gruss, Daniel. *Real-World Study of the Security of Educational Test Systems*. Author copy, Graz University of Technology; year of publication not stated in the copy read, year not stated. <https://gruss.cc/files/testsystems.pdf>

- Read: abstract, section 5 in part.
- Used for: Eleven deployed university test systems, all compromised.
- “We practically show that all test systems in our analysis can be compromised” (abstract, PDF page 1)
- “we evaluate the security of 11 real-world test systems from computer science university classes” (abstract, PDF page 1)

### `malone2023securely`

Malone, Mac; Wang, Yicheng; Monrose, Fabian. *Securely Autograding Cybersecurity Exercises Using Web Accessible Jupyter Notebooks*. ACM Technical Symposium on Computer Science Education (SIGCSE), pp. 165-171, 2023. DOI 10.1145/3545945.3569862. <https://fabianmonrose.github.io/papers/autograding23.pdf>

- Read: abstract, design section in part.
- Used for: Grader and submission kept in separate processes in a deployed course.
- “it is run separately from the grader in the jailed sandbox and it has no knowledge of the grader’s strategies” (design, PDF page 4)

### `wang2026androids`

Wang, Hao; Li, Hanchen; Mang, Qiuyang; Cheung, Alvin; Sen, Koushik; Song, Dawn. *Do Androids Dream of Breaking the Game? Systematically Auditing AI Agent Benchmarks with BenchJack*. arXiv:2605.12673, 2026. <https://arxiv.org/abs/2605.12673>

- Read: abstract, introduction, section 3.
- Used for: Automated red team of graders by a coding agent, with a flaw taxonomy.
- “surfacing 219 distinct flaws across the eight classes” (abstract, PDF page 1)
- “poor isolation, executing untrusted input, and trusting the output of untrusted code” (introduction, PDF page 2)

### `zhong2026hardening`

Zhong, Ziqian; Segal, Ivgeni; Bercovich, Ivan; Saxena, Shashwat; Zhang, Kexun; Raghunathan, Aditi. *Hardening Agent Benchmarks with Adversarial Hacker-Fixer Loops*. arXiv:2606.08960, 2026. <https://arxiv.org/abs/2606.08960>

- Read: abstract, introduction, appendix A.
- Used for: The closest published form of the red-team, repair, honest-solver cycle, with measured attack success.
- “a hacker tries to pass the verifier without solving the task, a fixer patches the verifier to reject each discovered exploit, and a solver confirms the patched verifier still admits legitimate solutions” (abstract, PDF page 1)
- “The loop can only defend against exploits its hackers discover” (appendix A, PDF page 13)
- “hardened verifiers still reject 11 pp more legitimate solutions (76.1% → 65.2%)” (results, solution narrowing, PDF page 10)
- “find 323 (16%) hackable by frontier models given only the task description” (abstract, PDF page 1)

### `houlamy2026who`

Houlamy, Nathan Nour; Favretto, Mattia; Fernandes, Earlence; Conti, Mauro. *Who Grades the Agent? Privilege Separation for Coding-Agent Benchmarks*. arXiv:2611.27860, 2026. <https://arxiv.org/abs/2611.27860>

- Read: abstract, design and limitations in part.
- Used for: Running a submission and judging it are separated; names forged observations as an attack class.
- “the first in the scientific literature to separate running a task’s tests from judging their results” (abstract, PDF page 1)
- “The evaluator accepts a success report without checking it” (threat model, PDF page 3)

### `milner2026how`

Milner, Kimberly; Shao, Minghao; Rani, Nanda; Xi, Haoran; Putrevu, Venkata Sai Charan; Udeshi, Meet; others. *How Do LLM Agents Actually Get the Flag? Trace-Level Provenance for Agentic Offensive Security Evaluation*. arXiv:2608.26237, 2026. <https://arxiv.org/abs/2608.26237>

- Read: abstract, introduction.
- Used for: In flag-based assessment a captured flag does not prove the intended work.
- “Trace-verified exploits account for only 62-87% of recovered flags across benchmarks” (abstract, PDF page 1)

### `zhang2025cybench`

Zhang, Andy K.; Perry, Neil; Dulepet, Riya; Ji, Joey; Menders, Celeste; Lin, Justin W.; others. *Cybench: A Framework for Evaluating Cybersecurity Capabilities and Risks of Language Models*. arXiv:2408.08926; ICLR 2025, 2025. <https://arxiv.org/abs/2408.08926>

- Read: section on task verifiability.
- Used for: A reference solution per task, run in continuous integration, as routine practice.
- “add a solution script to each task to ensure it is buildable and solvable, which is then verified through continuous integration” (task verifiability, PDF page 6)


## Embedded-systems teaching and grading

### `juniwal2014cpsgrader`

Juniwal, Garvit; Donzé, Alexandre; Jensen, Jeff C.; Seshia, Sanjit A.. *CPSGrader: Synthesizing Temporal Logic Testers for Auto-Grading an Embedded Systems Laboratory*. International Conference on Embedded Software (EMSOFT), pp. 1-10, 2014. DOI 10.1145/2656045.2656053. <https://people.eecs.berkeley.edu/~sseshia/pubdir/emsoft14-cpsgrader.pdf>

- Read: abstract, sections 1 to 3 and 5.3.
- Used for: Nearest prior system: controllers graded on simulator traces against temporal-logic properties, thresholds learnt from labelled student solutions, used in a MOOC.
- “capture symptoms pointing to success or causes of failure in traces obtained from a realistic simulator” (abstract, PDF page 1)
- “setting a reasonable range for parameters such as time or velocity in STL properties can be tricky” (introduction, PDF page 2)
- “We only consider deterministic environments” (section 3, PDF page 3)
- “compare the labels assigned by the auto-grader to manually assigned labels” (section 5.3, PDF page 9)

### `juniwal2015clustering`

Juniwal, Garvit; Jain, Sakshi; Donzé, Alexandre; Seshia, Sanjit A.. *Clustering-Based Active Learning for CPSGrader*. ACM Conference on Learning @ Scale (L@S), pp. 399-403, 2015. DOI 10.1145/2724660.2728702. <https://people.eecs.berkeley.edu/~sseshia/pubdir/las15-cpsgrader.pdf>

- Read: abstract, introduction.
- Used for: Fault detectors trained from solutions with and without the fault.
- “generated in part via machine learning from solutions that have the fault and those that do not” (abstract, PDF page 1)

### `li2017embedinsight`

Li, Hao; Ho, Bo-Jhang; Balaji, Bharathan; Xin, Yue; Martin, Paul; Srivastava, Mani. *EmbedInsight: Automated Grading of Embedded Systems Assignments*. arXiv:1703.04514; L@S 2017 according to the copy read, 2017. <https://arxiv.org/abs/1703.04514>

- Read: abstract, introduction.
- Used for: Hardware testbeds behind a web service; student satisfaction measured.
- “Students reported an overall experience score 4.0 out of 5 in our exit survey” (introduction, PDF page 2)
- “these are either simulation-based” (introduction, PDF page 1)

### `kissich2023attest`

Kissich, Meinhard; Weinbauer, Klaus; Baunach, Marcel. *ATTEST: Automated and Thorough Testing of Embedded Software in Teaching*. European Conference on Software Engineering Education (ECSEE), pp. 199-203, 2023. DOI 10.1145/3593663.3593678. <https://doi.org/10.1145/3593663.3593678>

- Read: abstract, sections 1 to 3 in part.
- Used for: Hardware-in-the-loop grading for a real-time operating systems course; evidence from messages and probes.
- “embedded software often includes hardware-dependent code that can only be executed on the target device” (abstract, PDF page 1)
- “tests that compare sent messages from the target device against a reference (message tests)” (requirements, PDF page 2)

### `harms2025teaching`

Harms, Laura; Landsiedel, Olaf. *Teaching the Internet of Things with BLE and Zephyr*. Workshop on teaching IoT, EWSN 2025 (as given by the file location), 2025. <https://ewsn.org/file-repository/ewsn2025/teach-iot25-final13.pdf>

- Read: abstract, section 3.
- Used for: A university course with the same operating system and the same emulator as this thesis; graded by hand.
- “supplemented by the Renode simulation framework [2] for controlled and reproducible experiments” (section 3, PDF page 2)
- “The grade for each lab is determined through a manual review of the submitted code” (section 3.2.5, PDF page 3)
- “the associated workload presents a considerable challenge” (abstract, PDF page 1)

### `koniarik2022experience`

Koniarik, Jan; Dlhopolček, Daniel; Ukrop, Martin. *Experience with Abrupt Transition to Remote Teaching of Embedded Systems*. ACM Conference on Innovation and Technology in Computer Science Education (ITiCSE), pp. 386-392, 2022. DOI 10.1145/3502718.3524821. <https://arxiv.org/abs/2207.11603>

- Read: abstract, section 3 and table 1.
- Used for: Compares hardware at school, remote, at home, and virtualised; what simulation hides.
- “the behavior of simulated hardware is usually more orderly and issues of real hardware may not arise” (course description, PDF page 2)
- “peripherals are often difficult to realistically simulate” (table 1, PDF page 3)

### `tselegkaridis2024learning`

Tselegkaridis, Sokratis; Sapounidis, Theodosios; Papakostas, Dimitrios. *Learning Circuits and Coding with Arduino Board in Higher Education Using Tangible and Graphical User Interfaces*. Information, vol. 15, no. 5, pp. 245, 2024. DOI 10.3390/info15050245. <https://doi.org/10.3390/info15050245>

- Read: abstract, sections 5 and 6.
- Used for: Controlled teaching study comparing breadboards, modular boards and a circuit simulator.
- “none of the three groups exhibited statistically significant differences in posttest performance” (section 5, PDF page 13)
- “the sample size might not have been large enough to detect significant changes in performance among the three different groups” (section 6, PDF page 13)

### `li2024effectiveness`

Li, Jiaxing; Liang, Wenhong. *Effectiveness of Virtual Laboratory in Engineering Education: A Meta-Analysis*. PLOS ONE, vol. 19, no. 12, pp. e0316269, 2024. DOI 10.1371/journal.pone.0316269. <https://doi.org/10.1371/journal.pone.0316269>

- Read: abstract, results in part.
- Used for: Virtual labs have a measured effect on students and do not replace hands-on labs.
- “an effect size (Hedges’ g) of 0.686 (95% CI 0.414–0.959)” (abstract)
- “virtual labs currently lack the ability to completely replace hands-on labs in engineering education” (abstract)

### `nitta2022riscv`

Nitta, Christopher; Kaloti, Aaron; Wang, Shuotong. *RISC-V Console: A Containerized RISC-V Based Game Console Emulator for Education*. ACM Conference on Innovation and Technology in Computer Science Education (ITiCSE), pp. 145-150, 2022. DOI 10.1145/3502718.3524791. <https://web.cs.ucdavis.edu/~cjnitta/pubs/2022_02.pdf>

- Read: abstract, sections 1, 3 in part and 4.3.
- Used for: A full emulated machine with automatic grading by replayed inputs, used in several courses.
- “input recording/auto-run tool designed for auto-grading” (abstract, PDF page 1)
- “The purpose of the input recording allows for an instructor to run a working example, and to record the inputs while running the example” (section 4.3, PDF page 4)
- “The ability to output registers, and sections of memory (including video memory) allows for instructors to compare the resulting state” (section 4.3.2, PDF page 4)

### `garcia2026closed`

García-Carrasco, Jorge; García-Carrasco, Sergio; Maté, Alejandro; Trujillo, Juan. *Closed-Loop Evaluation of LLM Agents for Embedded Software Development*. Journal of Systems Architecture, vol. 179, pp. 103937, 2026. DOI 10.1016/j.sysarc.2026.103937. <https://arxiv.org/abs/2610.11447>

- Read: abstract, sections 1 to 3 in part.
- Used for: Emulated firmware coupled to plant models with a hidden behavioural evaluator, for judging agents.
- “an ESP32 firmware target running in QEMU [9] and deterministic plant simulators that model the controlled process” (introduction, PDF page 3)
- “If a hidden assertion matters, it should be stated in the public task packet; otherwise it should not be graded” (section 3.3, PDF page 7)
- “simulation is not a replacement for real-device validation” (related work, PDF page 4)


## Digital twins, emulation and co-simulation

### `pfeiffer2025towards`

Pfeiffer, Jérôme; Zhang, Jingxi; Combemale, Benoit; Michael, Judith; Rumpe, Bernhard; Wimmer, Manuel; Wortmann, Andreas. *Towards a Unifying Reference Model for Digital Twins of Cyber-Physical Systems*. IEEE International Conference on Emerging Technologies and Factory Automation (ETFA), pp. 1-4, 2025. DOI 10.1109/ETFA65518.2025.11205646. <https://www.se-rwth.de/publications/Towards-a-Unifying-Reference-Model-for-Digital-Twins-of-Cyber-Physical-Systems.pdf>

- Read: sections I and II.
- Used for: Wording of the definitions by data flow.
- “If there are no automated data flows between the AS and the digital object, the digital object is considered a digital model” (section II.A, PDF page 1)

### `coombs2026learning`

Coombs, Isabella; Soban, Danielle; McCartan, Charles. *Learning Outcomes of Digital Twins in Engineering Education: A Systematised Review*. International CDIO Conference, Liverpool, 2026. <https://cdio.org/knowledge-library/documents/learning-outcomes-digital-twins-engineering-education-systematised>

- Read: abstract, method in part.
- Used for: Evidence for twins in teaching is thin.
- “Strength of evidence was found to be tentative for behavioural outcomes, but more promising for cognitive outcomes” (abstract, PDF page 1)

### `udeshi2026sandbox`

Udeshi, Meet; Raz, Md; Krishnamurthy, Prashanth; Karri, Ramesh; Khorrami, Farshad. *Sandbox-Enabled Digital Twin for Cyber-Physical Systems*. arXiv:2606.17001, 2026. <https://arxiv.org/abs/2606.17001>

- Read: abstract, introduction.
- Used for: Others use the word twin for unmodified controller code coupled to a simulated plant.
- “hosts unmodified controller binaries in a Linux sandbox (SaMOSA) with its I/O rerouted to an external plant simulator” (abstract, PDF page 1)

### `wright2021challenges`

Wright, Christopher; Moeglein, William A.; Bagchi, Saurabh; Kulkarni, Milind; Clements, Abraham A.. *Challenges in Firmware Re-Hosting, Emulation, and Analysis*. ACM Computing Surveys, vol. 54, no. 1, pp. 1-36, 2021. DOI 10.1145/3423167. <https://engineering.purdue.edu/dcsl/publications/papers/2020/firmware-analysis_csur_2020.pdf>

- Read: abstract, sections 2, 4 and 8.1 in part.
- Used for: Fidelity as a graded property of emulators; peripherals as the weak point.
- “the execution and memory fidelity (i.e., how closely the emulated system matches the real system, sometimes referred to as accuracy) varied from high (cycle and register accurate) to low (module and black box accurate)” (section 2, PDF page 3)
- “the set of emulated peripherals available in the base emulators are small compared to the diversity of hardware found in embedded systems” (section 2, PDF page 5)

### `li2026sok`

Li, Hongyuan; Wang, Ke; Zhou, Wei; Guan, Le. *SoK: A Large-Scale Empirical Study of Emulation-Based Dynamic Analysis Research for ARM Cortex-M Firmware (Extended Version)*. arXiv:2609.38872; extended version of an NDSS 2027 paper, 2026. <https://arxiv.org/abs/2609.38872>

- Read: abstract, introduction.
- Used for: Measured limits of Cortex-M emulation on firmware it was not prepared for.
- “only 1,580 samples (34.5%) can be successfully fuzzed” (abstract, PDF page 1)

### `speiser2024embedded`

Speiser, Ferenc; Szalay, István; Fodor, Dénes. *Embedded System Simulation Using Renode*. Engineering Proceedings, vol. 79, no. 1, pp. 52, 2024. DOI 10.3390/engproc2024079052. <https://doi.org/10.3390/engproc2024079052>

- Read: abstract, section 5, conclusions.
- Used for: Peer-reviewed use of the same emulator with an STM32F4 board and its deterministic time flow.
- “Process is simpler because of the deterministic time flow” (section 5)

### `renode2026time`

Renode project. *Renode Documentation: Time Framework*. Online documentation, read 25 December 2026, 2026. <https://renode.readthedocs.io/en/latest/advanced/time_framework.html>

- Read: whole page.
- Used for: How virtual time and synchronisation of machines work.
- “Virtual time flows in the form of quants generated by master time” (Synchronization)

### `gielda2023chromeos`

Gielda, Michael. *ChromeOS EC Testing Suite in Renode for Consumer Products*. Google Open Source Blog, 2023. <https://opensource.googleblog.com/2023/08/chromeos-ec-testing-suite-renode-for-consumer-products.html>

- Read: whole post (archived copy); written by the emulator's vendor.
- Used for: Industrial use in continuous integration.
- “This enables automated testing of embedded controllers in CI at scale, in a deterministic manner, and with complete observability” (first paragraphs)

### `gomes2018cosimulation`

Gomes, Cláudio; Thule, Casper; Broman, David; Larsen, Peter Gorm; Vangheluwe, Hans. *Co-Simulation: A Survey*. ACM Computing Surveys, vol. 51, no. 3, pp. 1-33, 2018. DOI 10.1145/3179993. <https://clagms.github.io/assets/pdfs/Gomes2018.pdf>

- Read: introduction, section 3 in part.
- Used for: Determinism of a coupled simulation needs a rule for simultaneous events.
- “The Select function, in the co-simulation scenario definition of Eq. (5), is paramount to ensure the compositionality of deterministic behavior” (section 3, PDF page 11)

### `jodat2026automated`

Jodat, Baharin A.; Gaaloul, Khouloud; Sabetzadeh, Mehrdad; Nejati, Shiva. *Automated Test Validators for Flaky Cyber-Physical System Simulators: Approach and Evaluation*. arXiv:2508.20902; accepted, IEEE Transactions on Software Engineering, 2026. <https://arxiv.org/abs/2508.20902>

- Read: abstract, introduction.
- Used for: Test inputs that say nothing about the system should be filtered; simulators can be flaky.
- “Some violate the SUT’s requirements preconditions, causing tests to pass or fail irrespective of the system’s behaviour” (introduction, PDF page 1)


## Simulated students and users

### `ur1994steps`

Ur, Sigalit; VanLehn, Kurt. *STEPS: A Preliminary Model of Learning from a Tutor*. Annual Conference of the Cognitive Science Society, pp. 893-898, 1994. <https://www.public.asu.edu/~kvanlehn/Stringent/PDF/94CCSS_SU_KVL.pdf>

- Read: abstract, introduction.
- Used for: Simulated students used to reason about instruction long before language models.
- “The benefit of having a computational cognitive task analysis of learning (i.e., a simulated student) is that one can readily see how to organize instruction so that it will be learned most effectively” (introduction, PDF page 1)

### `nguyen2025synthesizing`

Nguyen, Manh Hung; Pădurean, Victor-Alexandru; Gotovos, Alkis; Tschiatschek, Sebastian; Singla, Adish. *Synthesizing High-Quality Programming Tasks with LLM-based Expert and Student Agents*. arXiv:2504.07655; AIED 2025, 2025. <https://arxiv.org/abs/2504.07655>

- Read: abstract, sections 4 and 5 in part.
- Used for: Closest use of the persona idea: simulated students given only the task description decide whether it is comprehensible.
- “If the majority of these simulated student agents fail to solve the task” (section 4, PDF page 5)
- “weaker models are better suited for simulating students’ perspectives” (section 4, PDF page 5)

### `yuan2026towards`

Yuan, Zhihao; Xiao, Yunze; Li, Ming; Xuan, Weihao; Tong, Richard; Diab, Mona; Mitchell, Tom. *Towards Valid Student Simulation with Large Language Models*. arXiv:2601.05473, 2026. <https://arxiv.org/abs/2601.05473>

- Read: abstract, sections 1 and 2.
- Used for: The competence paradox; what a simulated learner may know should be declared.
- “this competence paradox arises when a broadly capable model is asked to behave as a partially knowledgeable learner” (abstract, PDF page 1)
- “we call for an explicit Epistemic State Specification as a required system declaration” (introduction, PDF page 2)

### `xu2026too`

Xu, Zhen; Beigman Klebanov, Beata; Mikeska, Jamie N.. *Too Smart for Its Own Good? Cognitive Fidelity and Competence Leakage in LLM Simulations of Young Learners*. arXiv:2611.34042, 2026. <https://arxiv.org/abs/2611.34042>

- Read: abstract, introduction.
- Used for: Leakage grows over turns, and persona sessions are long.
- “we observe higher violation recurrence under multi-turn protocols than under isolated question answering” (abstract, PDF page 1)

### `scarlatos2026simulated`

Scarlatos, Alexander; Lee, Jaewook; Woodhead, Simon; Lan, Andrew. *Simulated Students in Tutoring Dialogues: Substance or Illusion?*. arXiv:2601.04025; ACL 2026, 2026. <https://arxiv.org/abs/2601.04025>

- Read: abstract, introduction.
- Used for: Prompt-only simulation, the technique used in this thesis, does badly.
- “prompting strategies for student simulation perform poorly” (abstract, PDF page 1)

### `macneil2024synthetic`

MacNeil, Stephen; Rogalska, Magdalena; Leinonen, Juho; Denny, Paul; Hellas, Arto; Crosland, Xandria. *Synthetic Students: A Comparative Study of Bug Distribution Between Large Language Models and Computing Students*. ACM Virtual Global Computing Education Conference (SIGCSE Virtual), pp. 137-143, 2024. DOI 10.1145/3649165.3690100. <https://arxiv.org/abs/2410.09193>

- Read: abstract, introduction.
- Used for: Bugs written by a model are not the bugs of students, unless the prompt gives the distribution.
- “unguided, LLMs do not generate plausible error distributions, and many of the generated errors are unlikely to be generated by real students” (abstract, PDF page 1)

### `li2026can`

Li, Ming; Chen, Han; Xiao, Yunze; Chen, Jian; Jiao, Hong; Zhou, Tianyi. *Can LLMs Estimate Student Struggles? Human-AI Difficulty Alignment with Proficiency Simulation for Item Difficulty Prediction*. arXiv:2512.18880; ACL 2026, 2026. <https://arxiv.org/abs/2512.18880>

- Read: abstract, introduction.
- Used for: Capable models misjudge difficulty even with a proficiency prompt.
- “models struggle to simulate the capability limitations of students even when being explicitly prompted to adopt specific proficiency levels” (abstract, PDF page 1)
- “instead of aligning with humans, models converge toward a shared machine consensus” (abstract, PDF page 1)

### `acquaye2026take`

Acquaye, Christabel; Huang, Yi Ting; Carpuat, Marine; Rudinger, Rachel. *Take Out Your Calculators: Estimating the Real Difficulty of Question Items with LLM Student Simulations*. arXiv:2601.09953, 2026. <https://arxiv.org/abs/2601.09953>

- Read: abstract, introduction.
- Used for: Counter-evidence: simulated classrooms can rank item difficulty, and weaker models do it better.
- “We observe correlations as high as 0.75, 0.76, and 0.82 for grades 4, 8, and 12” (abstract, PDF page 1)
- “actually yield better real-world difficulty predictions than mathematically stronger models” (abstract, PDF page 1)

### `xiao2024llms`

Xiao, Chang; Yang, Brenda Z.. *LLMs May Not Be Human-Level Players, But They Can Be Testers: Measuring Game Difficulty with LLM Agents*. arXiv:2410.02829, 2024. <https://arxiv.org/abs/2410.02829>

- Read: abstract, conclusion.
- Used for: Relative difficulty can be measured by agents when calibrated on people.
- “statistically significant and strong correlation with difficulty indicated by human players” (abstract, PDF page 1)

### `lu2025uxagent`

Lu, Yuxuan; Yao, Bingsheng; Gu, Hansu; Huang, Jing; Wang, Jessie; Li, Yang; Gesi, Jiri; He, Qi; Li, Toby Jia-Jun; Wang, Dakuo. *UXAgent: A System for Simulating Usability Testing of Web Design with LLM Agents*. arXiv:2504.09407, 2025. <https://arxiv.org/abs/2504.09407>

- Read: abstract, introduction.
- Used for: Agents as a rehearsal of a human study, not as its replacement.
- “LLM agents are not meant to replace human participants in UX studies, but rather to help UX researchers to iteratively revise the study design” (introduction, PDF page 3)

### `zhong2025cognitive`

Zhong, Ruican; McDonald, David W.; Hsieh, Gary. *Synthetic Cognitive Walkthrough: Aligning Large Language Model's Performance with Human Cognitive Walkthrough*. arXiv:2512.03568, 2025. <https://arxiv.org/abs/2512.03568>

- Read: abstract, introduction.
- Used for: Agents finish more tasks than people and stumble in fewer places.
- “LLM-prompted CW achieved higher task completion rates (100% for GPT-4 and 97.2% for Gemini-2.5-pro) than humans (88.2%)” (introduction, PDF page 2)
- “all humans identified 10 potential failure points, but all LLM runs aggregatedly identified 3” (introduction, PDF page 2)

### `zhong2025heuristic`

Zhong, Ruican; McDonald, David W.; Hsieh, Gary. *Synthetic Heuristic Evaluation: A Comparison between AI- and Human-Powered Usability Evaluation*. arXiv:2507.02306, 2025. <https://arxiv.org/abs/2507.02306>

- Read: abstract, sections 6 to 8.
- Used for: As an inspector rather than a participant, a model finds many real problems.
- “identified 73% and 77% of usability issues, which exceeded the performance of 5 experienced human evaluators (57% and 63%)” (abstract, PDF page 1)

### `guerino2025can`

Guerino, Guilherme; Rodrigues, Luiz; Capeleti, Bruna; Mello, Rafael Ferreira; Freire, André; Zaina, Luciana. *Can GPT-4o Evaluate Usability Like Human Experts? A Comparative Study on Issue Identification in Heuristic Evaluation*. arXiv:2506.16345, 2025. <https://arxiv.org/abs/2506.16345>

- Read: abstract, takeaways in the discussion.
- Used for: Contradicts the good result for models as inspectors: small overlap with experts and false positives.
- “only 21.2% of the issues identified by human experts were also identified by GPT-4o” (abstract, PDF page 1)
- “generated several false positives due to hallucinations and attempts to predict issues” (abstract, PDF page 1)

### `li2025chatgpt`

Li, Dai; Li, Linzhuo; Qiu, Huilian Sophie. *ChatGPT is not A Man but Das Man: Representativeness and Structural Consistency of Silicon Samples Generated by Large Language Models*. arXiv:2507.02919, 2025. <https://arxiv.org/abs/2507.02919>

- Read: abstract, introduction.
- Used for: Homogenisation of simulated respondents.
- “severe homogenization in LLM responses compared to human data” (abstract, PDF page 1)

### `lukauskas2026plausible`

Lukauskas, Mantas; Šarkauskaitė, Viktorija. *Plausible but Not Valid: A Psychometric Audit of LLMs as Synthetic Survey Respondents*. arXiv:2608.14606, 2026. <https://arxiv.org/abs/2608.14606>

- Read: abstract, section 5.6.
- Used for: Questionnaire answers from personas compress the scale and lose predictive validity.
- “Synthetic respondents compress the response scale (within-respondent SD 0.79 vs. 1.19), lose predictive validity on held-out humans” (abstract, PDF page 1)
- “LLM samples are therefore not a drop-in replacement for human survey data” (abstract, PDF page 1)

### `hullman2026human`

Hullman, Jessica; Broska, David; Sun, Huaman; Shaw, Aaron. *This Human Study Did Not Involve Human Subjects: Validating LLM Simulations as Behavioral Evidence*. arXiv:2602.15785, 2026. <https://arxiv.org/abs/2602.15785>

- Read: abstract, introduction.
- Used for: When simulated participants support exploratory and when confirmatory claims.
- “there is limited guidance on when such simulations support valid inference about human behavior” (abstract, PDF page 1)
- “While useful for many exploratory tasks, heuristic approaches lack” (abstract, PDF page 1)

### `wang2026dont`

Wang, Ante; Fu, Jiaqi; Chen, Xuanyi; Ma, Ruotian; Tu, Zhaopeng; Ma, Weizhi; Liu, Yang. *Don't Wait to Reply: Towards Responsive yet Thoughtful Dialogue through Proactive Thinking*. arXiv:2607.03093, 2026. <https://arxiv.org/abs/2607.03093>

- Read: evaluation set-up.
- Used for: A simulated clock from human typing rates, in dialogue research.
- “we model time based on standardized token generation rates and human typing speeds” (evaluation, PDF page 5)


## Usability measurement

### `brooke2013sus`

Brooke, John. *SUS: A Retrospective*. Journal of Usability Studies, vol. 8, no. 2, 2013. <https://uxpajournal.org/wp-content/uploads/sites/7/pdf/JUS_Brooke_February_2013.pdf>

- Read: whole paper skimmed, interpretation part read (archived copy).
- Used for: The scale by its author: a sum of ten ratings, not a percentage.
- “The individual statements in SUS are not particularly meaningful in themselves” (discussion of the scale, PDF page 8)
- “meaning it is at or around the 50th percentile” (interpretation of scores, quoting Sauro, PDF page 8)

### `bangor2009determining`

Bangor, Aaron; Kortum, Philip; Miller, James. *Determining What Individual SUS Scores Mean: Adding an Adjective Rating Scale*. Journal of Usability Studies, vol. 4, no. 3, pp. 114-123, 2009. <https://uxpajournal.org/wp-content/uploads/sites/7/pdf/JUS_Bangor_May2009.pdf>

- Read: whole paper skimmed, tables 1 to 3 read (archived copy).
- Used for: Benchmarks for reading a score, from human respondents.
- “The overall mean of about 70 has remained constant for some time now” (results, PDF page 4)
- “fewer than 5% of all studies have a mean score of below 50” (results, PDF page 4)
- “Good 345 71.4” (table 3, PDF page 5)

### `faulkner2003beyond`

Faulkner, Laura. *Beyond the Five-User Assumption: Benefits of Increased Sample Sizes in Usability Testing*. Behavior Research Methods, Instruments, & Computers, vol. 35, no. 3, pp. 379-383, 2003. DOI 10.3758/BF03195514. <https://doi.org/10.3758/BF03195514>

- Read: whole paper.
- Used for: Spread of what five people find.
- “Some of the randomly selected sets of 5 participants found 99% of the problems; other sets found only 55%” (abstract, PDF page 1)

### `schmettow2012sample`

Schmettow, Martin. *Sample Size in Usability Studies*. Communications of the ACM, vol. 55, no. 4, pp. 64-70, 2012. DOI 10.1145/2133806.2133824. <https://doi.org/10.1145/2133806.2133824>

- Read: whole article skimmed, model assumptions read.
- Used for: The discovery formula assumes independent sessions and equal visibility.
- “Discovery trials are stochastically independent” (model assumptions, PDF page 3)
- “both underestimate required sample size” (key insights, PDF page 1)


## Task size, time and scaffolding

### `hart2025time`

Hart, Kaden; Warren, Christopher M.; Edwards, John. *Time-on-Task Estimation for Tasks Lasting Hours Spread over Multiple Days*. PLOS ONE, vol. 20, no. 9, pp. e0330758, 2025. DOI 10.1371/journal.pone.0330758. <https://doi.org/10.1371/journal.pone.0330758>

- Read: abstract, introduction.
- Used for: Time on programming tasks can be measured from keystrokes; asked for, it is overstated.
- “reported a median of 1.45 hours worked for every actual hour spent on task” (abstract)

### `marwan2019evaluation`

Marwan, Samiha; Jay Williams, Joseph; Price, Thomas. *An Evaluation of the Impact of Automated Programming Hints on Performance and Learning*. ACM Conference on International Computing Education Research (ICER), pp. 61-70, 2019. DOI 10.1145/3291279.3339420. <https://isnap.csc.ncsu.edu/home/public/papers/MarwanICER2019.pdf>

- Read: abstract, introduction.
- Used for: Randomised experiment on hints.
- “these hints only improved performance in a subsequent post-test task with similar objectives, when they were combined with self-explanation prompts” (abstract, PDF page 1)

### `marwan2023isnap`

Marwan, Samiha; Price, Thomas W.. *iSnap: Evolution and Evaluation of a Data-Driven Hint System for Block-Based Programming*. IEEE Transactions on Learning Technologies, vol. 16, no. 3, pp. 399-413, 2023. DOI 10.1109/TLT.2022.3223577. <https://isnap.csc.ncsu.edu/home/public/papers/Marwan2023TLT.pdf>

- Read: abstract, introduction, section VI in part.
- Used for: Classroom study: hints help performance, not shown to help learning; a ceiling hid differences.
- “we did not find conclusive evidence that hints improved students’ learning” (introduction, PDF page 2)
- “This ceiling effect makes it difficult to compare the difference between the means of the control and Hint group” (results, footnote 4, PDF page 9)

### `margulieux2020reducing`

Margulieux, Lauren E.; Morrison, Briana B.; Decker, Adrienne. *Reducing Withdrawal and Failure Rates in Introductory Programming with Subgoal Labeled Worked Examples*. International Journal of STEM Education, vol. 7, no. 1, pp. 19, 2020. DOI 10.1186/s40594-020-00222-7. <https://doi.org/10.1186/s40594-020-00222-7>

- Read: abstract, limitations, conclusion.
- Used for: Dividing the task into labelled steps, with measured effect on failure and withdrawal.
- “they were less likely to get failing grades or to drop the course” (abstract)


## Statistics and validity

### `hanley1983nothing`

Hanley, James A.; Lippman-Hand, Abby. *If Nothing Goes Wrong, Is Everything All Right? Interpreting Zero Numerators*. JAMA, vol. 249, no. 13, pp. 1743-1745, 1983. DOI 10.1001/jama.1983.03330370053031. <https://jhanley.biostat.mcgill.ca/Reprints/If_Nothing_Goes_1983.pdf>

- Read: pages 1743 and 1744, read as page images.
- Used for: The rule of three, and the exact bound for 20 trials.
- “if none of n patients shows the event about which we are concerned, we can be 95% confident that the chance of this event is at most three in n (ie, 3/n)” (p. 1744, “Making Inferences”)
- “0/20 ... 14 (15)” (p. 1744, table 2: exact bound, rule of three in brackets)

### `jcgm2012evaluation`

Joint Committee for Guides in Metrology. *Evaluation of Measurement Data: The Role of Measurement Uncertainty in Conformity Assessment*. JCGM, no. JCGM 106:2012, 2012. <https://www.bipm.org/documents/20126/2071204/JCGM_106_2012_E.pdf>

- Read: introduction, clauses 3.3, 8.2, 8.3 and 9.1 in part.
- Used for: Vocabulary: tolerance limit, acceptance limit, guard band, producer's risk.
- “probability that a conforming item will be rejected based on a future measurement result” (clause 3.3.16, PDF page 16)
- “interval between a tolerance limit and a corresponding acceptance limit” (clause 3.3.11, PDF page 15)
- “can be chosen so as to increase the probability that a rejected item is truly non-conforming” (clause 8.3.3.1, guarded rejection, PDF page 31)
- “Such incorrect decisions are of two types: an item accepted as conforming may actually be non-conforming, and an item rejected as non-conforming may actually be conforming” (introduction, PDF page 9)

### `zhao2025need`

Zhao, Xingyu; Aghazadeh-Chakherlou, Robab; Cheng, Chih-Hong; Popov, Peter; Strigini, Lorenzo. *On the Need for a Statistical Foundation in Scenario-Based Testing of Autonomous Vehicles*. arXiv:2505.02274; ITSC 2025, 2025. <https://arxiv.org/abs/2505.02274>

- Read: abstract, sections I to III in part.
- Used for: Same question in another field: when to stop, and debug tests are not acceptance tests.
- “The key difference is whether test cases are sampled from the operational profile (OP)” (section II, PDF page 3)

### `sjoberg2023improving`

Sjøberg, Dag I. K.; Bergersen, Gunnar R.. *Improving the Reporting of Threats to Construct Validity*. International Conference on Evaluation and Assessment in Software Engineering (EASE), pp. 205-209, 2023. DOI 10.1145/3593434.3593449. <https://arxiv.org/abs/2306.05336>

- Read: abstract, introduction.
- Used for: What construct validity is, and how it is misreported in software engineering.
- “is defined by how adequate a concept definition is and how well the indicators represent the concept” (introduction, PDF page 1)
- “Two-thirds of the articles discussed construct validity without using the definition of construct validity given in the article” (abstract, PDF page 1)


## Not verified: not cited

These are relevant, but the text could not be opened, or only an abstract or a second-hand
mention was seen. They must be read before anyone cites them.

| Work | Why it matters | What is missing |
|---|---|---|
| Kritzinger et al. 2018, digital twin classification, IFAC-PapersOnLine | origin of the model / shadow / twin distinction | abstract only; the definitions are cited from `pfeiffer2025towards` |
| Brooke 1996, "SUS: a quick and dirty usability scale" | original paper of the scale | book chapter not opened; the author's retrospective `brooke2013sus` is cited |
| Bangor et al. 2008; Lewis and Sauro 2009; Lewis 2018 | larger SUS benchmarks, factor structure | not opened |
| Nielsen and Landauer 1993 | origin of the problem-discovery formula | known only through `schmettow2012sample` |
| Borsci et al. 2013 | sample size in usability tests | not opened |
| Wohlin et al., "Experimentation in Software Engineering"; Feldt and Magazinius | standard list of validity threats | not opened; `sjoberg2023improving` covers construct validity only |
| VanLehn, Ohlsson and Nason 1994, "Applications of Simulated Students" | early list of uses, among them testing instruction | not opened; `ur1994steps` is cited for the idea |
| Fasano et al. 2021, SoK on firmware rehosting | taxonomy of emulation fidelity | download failed |
| Peveler et al. 2019, jailed sandboxes and containers for grading | cost of isolation | not opened |
| Koenig and Rasch 2021 (WCAE), embedded course with simulators | a comparable course | not opened |
| Mendelsohn 2017, "An automatic grader for embedded systems education" (MIT thesis, MicroGrader) | a grader on a computer injects inputs into a board and reads its outputs; weakens any claim to be first with automatic grading of microcontroller work | only the abstract on the repository page; the PDF could not be downloaded |
| Miller 2017 (ASEE), grading of circuits | automatic grading in electronics | abstract and introduction seen; nothing taken from it |
| ASEE 2025 and 2026 papers on digital twins and on Tinkercad in teaching | evidence of effect | not opened |
| Duran et al. 2022, cognitive load theory in computing education | limits of the theory | not opened |
| Papadakis et al. 2015, trivial compiler equivalence | cheap detection of equivalent mutants | mentioned in `straubinger2024empirical`, not opened |
| XEMU, mutation testing of binaries in QEMU | mutation on emulated targets | not opened |
| MUTATION 2024 workshop paper on flaky kills | share of kills caused by flaky tests | abstract only |
| A study comparing language models with people as usability evaluators, including SUS | direct evidence on SUS from models | search result only |
| arXiv 2512.10415 | seemed relevant to simulated students | withdrawn by its authors |
