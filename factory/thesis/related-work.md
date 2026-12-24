# Related work

The chapter follows the questions the thesis answers. Keys in square brackets are entries of
[references.bib](references.bib); the sentence that supports each use is in
[references-evidence.md](references-evidence.md). The claims of novelty are tested one by one in
[novelty.md](novelty.md).

The conclusion first. Most of the parts are known: testing a grader with wrong solutions, grading
embedded work in simulation, attacking graders, and using simulated students to try a task. What we
did not find is their combination on firmware that runs in an emulated machine, with a record of
which kind of test found which defect. The weakest part, judged by this literature, is the
simulated student.

## 1. Can a grader be tested like a program?

Automatic grading is a mature field with a narrow habit. A systematic review of tools for
programming courses finds that most dynamic graders use unit tests and that few assess
maintainability, readability or documentation [@messer2024automated]. The quality of those tests
matters. Different suites for the same exercise give the same faulty solutions greatly varying
grades [@clegg2020influence]. Wrenn and others show that common ways to judge tests rest on flawed
assumptions, and observe the damage in a real introductory course [@wrenn2018who]. The problem is
not limited to teaching: in a widely used benchmark for software agents, 7.8 % of all patches
counted as correct fail the developers' own test suite [@wang2025solved].

The idea of testing the grader with deliberately wrong solutions is therefore not ours. Clegg and
others proposed in 2019 to simulate student mistakes by mutation in order to evaluate "the fairness
and completeness of an autograding configuration", and left the evaluation to future work
[@clegg2019simulating]. Challen and Nordick have since deployed it. Their system derives a grader
from a reference solution, mutates that solution to obtain incorrect submissions, and
accepts the grader only if it separates them. It has been used for nearly 800 questions and millions
of submissions [@challen2025accelerating].

A second tradition uses *wheats* and *chaffs*: several correct implementations and several curated
wrong ones. A test suite is valid if it accepts all wheats, and thorough in proportion to the chaffs
it rejects [@wrenn2019executable]. This was built to judge students' tests, but the structure is that
of a mutation matrix. Its authors also name the weakness of hand-written wrong solutions. Chaffs
designed by course staff "can suffer from expert blind spots", and they collected misconceptions
from students instead [@prasad2022making].

How far can a mutant stand for a real mistake? For open-source programs, 73 % of real faults were
coupled to mutants and 17 % were not [@just2014mutants]. For coursework, on 2,711 submissions,
generated mutants were of equal or higher quality than hand-seeded faults, and a reasonable stand-in
for the faults of students [@perretta2022use]. Bugs written by a language model are a different
matter. Without guidance, the distribution is not that of students [@macneil2024synthetic].

A correct solution run in continuous integration is routine practice too, for instance in a benchmark
of security tasks [@zhang2025cybench]. So is scoring a submission that does nothing: one checklist for
agent benchmarks reports a trivial agent with a 38 % success rate [@zhu2025establishing].

**What this thesis adds or does differently.** The method is applied to concurrent firmware judged
from the behaviour of a simulated plant, not to functions judged by return values. It adds mutants of
the *starter*, which look for a pass shorter than the lesson; we found no earlier description of
them. It also records the incident behind each rule, so a reader can see what a mutation matrix missed.

**What prior work does better.** Challen and Nordick generate their mutants, while ours are written by
hand by the same kind of author as the grader. That is the blind spot Prasad and others describe.
Wheats are several correct solutions. Our matrices rest on one reference per task, so a
grader that is too narrow for another correct design is found only by accident, when a persona
happens to write one.

## 2. When does a mutant count as killed?

The classical answer is that a test fails on the mutant. Two complications are known. Some mutants
are equivalent to the original, and detecting all of them automatically is impossible because program
equivalence is undecidable [@jia2011analysis]. People are poor judges as well. In an
analysis of a mutation-testing game, less than 10 % of manually created mutants were equivalent, and nearly
two thirds of the players could not correctly identify them [@straubinger2024empirical]. This
supports the rule that a survivor is first treated as a defect of the grader, and it warns against
trusting an argument of equivalence that was made by hand.

The second complication is that tests are not always repeatable. Shi and others measured mutation
scores that vary by four percentage points between repeated executions, with 9 % of mutant-test pairs
of unknown status, and use reruns to reduce the effect [@shi2019mitigating]. In our lab, runs are
repeatable for a fixed seed and phase, and the variation is introduced on purpose by drawing them.
The problem is nevertheless the same: one failing run does not prove that the grader catches the mistake.

A kill can also happen for the wrong reason. Bartocci and others count a mutant as "meaningfully
killed" with respect to a property only if it violates that property [@bartocci2023property]. This is
the rule we reached after a mutant was caught by an unrelated check. Hardware adds a third problem.
In a study of programs that drive physical pins, 20 mutants concerned a pin that
the monitor did not watch, and could be killed once it was watched [@zhu2018mutation]. We met the
same thing as fault plans that never put the firmware in the situation a rule is about.

**What this thesis adds or does differently.** It joins the three conditions into one acceptance rule
for graders: the failing check runs on trusted evidence, concerns the broken rule, and fails on every
seed and phase tried. It adds a condition of conduct, that neither the mutant, the expected table nor
the reference is changed to make the numbers agree.

**What prior work does better.** The kill criteria above are defined formally and measured on many
programs. Ours are rules of practice, tested on ten tasks by the people who wrote them.

## 3. Which evidence may a grader believe?

Our finding that a participant's code can forge the result of a native test suite is a new instance of
an old one. Mareš described it for programming contests in 2021: a shared address space inside
a single process "makes for a very poor security boundary" [@mares2021security]. The paper lists
replacing library functions and copying back the grader's state, and concludes that attempts to
repair such graders are futile. All checking should be done outside the sandbox after the
solution stops. Our journal of five repaired and re-opened forgeries is what that paper predicts.

Such attacks are not hypothetical. Among more than 3,300 submissions by first-year students, Kratzke
found overfitted solutions, evasion of the problem, and grade statements injected into the grader's
output [@kratzke2019smart]. Injection was rare, about 1 % of the cheats. A study of 11 test systems in
use at universities compromised every one [@gast2025realworld]. In courses, the known remedy is to run
the submission separately from the grader, without knowledge of its strategy
[@malone2023securely].

The same questions are now asked about benchmarks for software agents, and that work is close to
our red team. BenchJack audits benchmarks with a coding agent and reports 219 flaws in eight classes,
among them "trusting the output of untrusted code" [@wang2026androids]. Zhong and others run a cycle of
three agents: one attacks the verifier, one repairs it, and one confirms that honest solutions still
pass. They found 16 % of the tasks they examined to be open to attack from the task description alone
[@zhong2026hardening]. They also report a cost: on one benchmark the hardened verifiers
rejected 11 points more legitimate solutions. SplitBench separates running the tests from judging
their results, and names "forged observations" as a class of attack [@houlamy2026who]. In
capture-the-flag tasks, traces confirm the intended exploit for only 62 to 87 % of the flags obtained
[@milner2026how]. A result reached is not proof of the work intended.

**What this thesis adds or does differently.** It describes a split that these papers do not discuss:
code compiled twice, for the host suite and for the target, can be honest in one build and hostile in
the other. The answer is to read evidence from the emulated hardware, such as flash contents and bus
traffic, and to ask for each check whether the participant could have written what it reads.

**What prior work does better.** SplitBench and Mareš give a design that closes the whole class. Our
last known attack on the native suite is still open, and the evidence audit exists for one scenario of
ten. Zhong and others measure attack success before and after repair over many tasks. We report twelve
red-team sessions and single successes. Reading results from the emulated machine is itself not new:
an earlier teaching emulator exports registers and memory for grading [@nitta2022riscv].

## 4. How is embedded work taught and graded at scale?

There are three families. The first puts real boards behind a service. EmbedInsight grades on hardware
testbeds and reports an experience score of 4.0 out of 5 from students [@li2017embedinsight]. ATTEST
tests a real-time operating systems course on target devices, comparing messages sent by the device with
a reference, and measuring with probes where needed [@kissich2023attest].

The second family simulates. The nearest system to ours is CPSGrader, published in 2014
[@juniwal2014cpsgrader]. It grades robot controllers for an online course by running them in a
realistic simulator and checking the traces against properties in temporal logic. The
authors name a problem we also met, that choosing the range of times and velocities in a property
"can be tricky". They solve it by learning the parameters from labelled student solutions, and
compare the grader's labels with manual ones. A later paper reduces the labelling effort by clustering
[@juniwal2015clustering]. They consider only deterministic environments.

The third family runs the real binary in an emulated machine. Nitta and others built a RISC-V console
for operating-systems and machine-level courses, with recorded inputs replayed for automatic grading
[@nitta2022riscv]. Harms and Landsiedel teach wireless networks with the same operating system and
emulator as this thesis, but grade by manual review of the code and call the workload a considerable
challenge [@harms2025teaching]. García-Carrasco and others couple firmware in QEMU to deterministic
plant models with a hidden behavioural evaluator, on five tasks and 420 runs [@garcia2026closed]. Their
purpose is to compare software agents, not to teach, yet they state our rule for statements: if a
hidden assertion matters, it should be stated in the task, otherwise it should not be graded.

Does work without a board teach as well? A meta-analysis finds a positive effect of virtual
laboratories in engineering (Hedges' g 0.686), and concludes that they cannot completely replace hands-on
ones [@li2024effectiveness]. In a study with 110 students, groups using breadboards, modular boards and
a circuit simulator did not differ significantly after the exercises, though the authors warn that the
sample may have been too small to show it [@tselegkaridis2024learning]. Teachers who moved a course
online report that simulated hardware is "more orderly" and that issues of real
hardware may not arise [@koniarik2022experience].

**What this thesis adds or does differently.** The participant's unchanged target binary runs against
plant and bus models, with faults and start phases drawn per run, and the grader itself is the object
of study. We found no teaching system that combines these.

**What prior work does better.** All of the teaching systems above were used by students. CPSGrader
reports accuracy against manual labels on real solutions, which is stronger evidence than any
number in this thesis about our graders. We have no human submission.

## 5. Is it a digital twin, and how far can it be trusted?

By a strict definition it is not. A widely used scheme separates three cases by the flow of data
between the object and its digital counterpart. Without automated flow it is a digital *model*;
with flow from the object it is a *shadow*; with flow in both directions it is a *twin*
[@pfeiffer2025towards]. Our emulated board, bus and plant have no physical counterpart connected to
them. They are a digital model of a board, executing real firmware. No scenario reaches the
second level.

Others use the word more loosely, as our project does. Udeshi and others call a system a digital twin
when unmodified controller binaries exchange signals with an external plant simulator
[@udeshi2026sandbox]. That fits our lab, and the thesis may keep the word if it says once which meaning it
uses. A review of twins in engineering education found only tentative evidence for behavioural
outcomes, more promising for cognitive ones [@coombs2026learning]. The label promises no learning effect.

The emulator has a record of its own. Renode has been used in academic work with an STM32F4 board
[@speiser2024embedded] and, according to its vendor, to test the embedded controllers of
consumer laptops in continuous integration [@gielda2023chromeos]. Its repeatability comes from virtual
time that a master source grants to each machine in quanta, with communication between machines handled
while all of them wait [@renode2026time]. This may explain an artefact in our records: frames sent
at once arrive in the order in which the machines were created, not by bus priority. The co-simulation literature
treats this as a general matter. An explicit rule for choosing among simultaneous
events is needed for deterministic composition [@gomes2018cosimulation].

Repeatable is not faithful. The survey by Wright and others describes fidelity of execution and memory
as ranging from cycle and register accurate to module level, and notes how few peripherals
emulators offer compared with real hardware [@wright2021challenges]. In a recent study of 4,571
firmware samples for the same processor family, only 34.5 % could be fuzzed by at least one emulation
tool [@li2026sok]. That measures unknown firmware, whereas our tasks are written for the emulator. It
still limits what a pass says about a real board.

**What this thesis adds or does differently.** It uses the determinism of the emulator to vary one
thing at a time, seed or phase, and so to separate a defect of the grader from a defect of the
firmware. It lists the differences from hardware that were met.

**What prior work does better.** Hardware-in-the-loop graders need no argument about fidelity. We
compared nothing with a physical board.

## 6. What can simulated students show?

Simulated students are older than language models. In 1994 Ur and VanLehn argued that their benefit is
to show how to organise instruction [@ur1994steps]. The use closest to ours is PyTaskSyn
[@nguyen2025synthesizing]. Twenty simulated students receive only the description of a programming
task, and the task counts as comprehensible if at least half of them solve it. That is our argument that
a failed session may be a fault of the statement. Generated test suites have exposed ambiguous
statements as well [@alkafaween2025automating].

The criticism is strong, and it applies to us. A capable model asked to act as a learner with partial
knowledge meets a "competence paradox" [@yuan2026towards]. Prompting alone, which is our technique,
performs poorly at imitating students in tutoring dialogues [@scarlatos2026simulated]. In simulations of
young learners, violations of the assumed knowledge recur more often over many turns than in
isolated questions [@xu2026too], and our sessions are long. Told to adopt a level of proficiency,
models still fail to share the limits of students, and converge toward "a shared machine consensus"
[@li2026can]. Our beginner personas, who write compact and correct firmware, are a further case.

Usability research says the same about users. In cognitive walkthroughs, models completed 97 to 100 % of
the tasks against 88 % for people, and all model runs together found 3 potential failure points where
the people found 10 [@zhong2025cognitive]. Answers simulated for social surveys are severely homogeneous
[@li2025chatgpt]. A general guide on simulated participants holds that they suit exploration, while
claims about human behaviour need validation against people [@hullman2026human]. The authors of
UXAgent draw the same line. Agents help to revise the design of a study and do not replace its
participants [@lu2025uxagent].

There is evidence on the other side. Simulated classrooms predicted the difficulty of school mathematics
questions with correlations of 0.75 to 0.82, and weaker models did better than stronger ones
[@acquaye2026take]. The difficulty that agents met in games correlated strongly with that of human players
[@xiao2024llms]. Used as an inspector and not as a participant, a model found 73 and 77 % of the
usability issues in two applications, more than five experts together [@zhong2025heuristic]. Another
study found only 21.2 % of the experts' issues in the model's list, and several false positives
[@guerino2025can]. So order may be recoverable where data from people exist to check it. We have none.

**What this thesis adds or does differently.** The personas do the whole task, over hours of modelled
time, with a compiler, an emulator and a paid hint ladder, and each failure is traced to the code before the statement is
blamed. They are used to find defects, and the thesis lists what they missed, including a deleted lock
that twelve sessions did not notice. The typing clock limits speed. It does not limit knowledge, and
clocks based on human typing speed exist elsewhere [@wang2026dont].

**What prior work does better.** PyTaskSyn uses a weaker model on purpose. The difficulty studies
compare with people. We use one capable model for all characters and compare with nobody.

## 7. What do the questionnaire scores and the number of sessions mean?

The System Usability Scale yields one number from ten ratings. Its author writes that the individual
statements are not particularly meaningful in themselves [@brooke2013sus]. From studies with people, the
overall mean is about 70, fewer than 5 % of studies have a mean below 50, and the adjective "good" goes
with a mean of 71.4 [@bangor2009determining]. Our mean of 70.7 for passed sessions therefore looks
ordinary, and 39.2 for failed ones very low.

Neither reading is safe. Respondents simulated by language models compress the response scale, with a
standard deviation of 0.79 against 1.19 within a person, and lose predictive validity
[@lukauskas2026plausible]. We found no study that validates this scale with simulated respondents. Within
this thesis the scores may be used to notice that a session went badly, and not to compare a scenario
with published benchmarks.

The number of sessions needs similar care. Random groups of five people found between 55 and 99 % of the
problems in one study [@faulkner2003beyond]. The usual formula assumes independent sessions
[@schmettow2012sample]. Sessions with one model are not independent, so neither the formula nor a
rule of "five users" says how many personas are enough.

**What this thesis adds or does differently.** It reports the scores separately for passes and fails,
and shows that they mostly follow the outcome. It uses them as a signal inside a round only.

**What prior work does better.** Every benchmark cited here comes from people.

## 8. How large should a task be, and does help help?

We looked for a published relation between the number of lines a student must change and the time needed,
and found none that supports our limit on lines per planned minute. That limit is a local rule derived from the
typing clock. Real time can be measured. Hart and others estimate it from keystrokes, and report that students
in a first programming course claimed a median of 1.45 hours for each hour actually spent
[@hart2025time]. So neither our clock nor a survey is a substitute for logging.

Dividing the work into named steps has a measured effect. Students taught with subgoal labels were less
likely to fail or leave the course, although their average on exams was not better
[@margulieux2020reducing]; sections were not assigned at random. This is in favour of splitting a large
scenario into levels, but it comes from worked examples and not from laboratory tasks.

For hints the evidence is mixed. In a controlled experiment, they improved immediate performance, and
improved a later similar task only when combined with prompts for self-explanation
[@marwan2019evaluation]. A classroom study found no conclusive evidence of learning, and in one
comparison a ceiling effect hid possible differences [@marwan2023isnap]. We have a ceiling of
our own: 107 of 122 passes used no hint.

**What this thesis adds or does differently.** It counts the size of a task from starter to reference and
states it before a round. It treats a level that no persona can fail as a failed measurement.

**What prior work does better.** These are effects on learners. Our hint ladders and task sizes are untested
in that sense.

## 9. Where should a limit sit, and how often may a correct solution fail?

Metrology has the vocabulary. The guide on conformity assessment separates the *tolerance limit*, which
is the requirement, from the *acceptance limit*, which is the decision, and calls the interval between
them a guard band. The probability that a conforming item will be rejected is the producer's risk
[@jcgm2012evaluation]. A student with a correct solution is the producer. When the acceptance limit lies outside the tolerance, rejected
items are more certainly non-conforming; the guide calls this guarded rejection, and it
is the direction our rule on limits asks for.

The analogy is not complete, and the thesis should say so. In metrology the uncertainty is in the
measurement. In our simulator the true state of the plant is known. The variation is in what a correct
solution achieves under different draws. A limit that such a solution sometimes misses may mean that
the solution is not good enough, or that the requirement cannot be met with the given sensors. Only a
calculation from the sensors decides which.

For runs without a failure, the rule of three gives an upper 95 % bound of 3/n. The original paper also
tabulates the exact value for 20 trials, 14 % [@hanley1983nothing]. The same question is discussed for
autonomous vehicles. Zhao and others separate testing to find defects from testing to accept, and the
difference is whether the cases are drawn as they will occur in use [@zhao2025need]. Our phases on a
grid are of the first kind, so the bound does not strictly apply to them. Work on simulators for
cyber-physical systems adds that some test inputs violate the preconditions of the requirements and then
pass or fail irrespective of the system [@jodat2026automated]. This is the reason for a third
verdict, the void run. We found no paper that treats it as a verdict in teaching.

**What this thesis adds or does differently.** It applies the vocabulary of false rejection to a
grader and gives a case where the reference passed all its draws and was still too close to the limit. It adds the phase
between the participant's schedule and the fault plan as a dimension to sweep.

**What prior work does better.** The guide computes risks from probability distributions. We have
calculated one for one limit, and otherwise count passes.

## 10. How strong is the evidence of this thesis?

Construct validity asks whether an indicator represents the concept it is used for. Two thirds of the
software engineering articles in one review discussed it without using the definition they gave
[@sjoberg2023improving]. For us the question is concrete. A killed mutant indicates that
one mistake is caught, not that a grader is fair. A persona's pass indicates that the statement is
sufficient for a capable reader, not that a student could do it. A score on the usability scale from a
model indicates little beyond the outcome. The chapters on results use the indicators in these senses
only, and [open-questions.md](open-questions.md) lists the studies that would support more.
